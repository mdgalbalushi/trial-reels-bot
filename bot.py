"""
Free Trial-Reels bot (Buzzfy-style):
  1) reads your recent Reels + their insights
  2) picks the best performers
  3) makes edited variants with ffmpeg (zoom / hook / canvas / speed)
  4) publishes each variant as an Instagram TRIAL REEL (non-followers first)
Runs on GitHub Actions for free. No paid APIs needed.

Usage:
  python bot.py                      # normal run (uses env secrets)
  python bot.py --test-variants a.mp4  # only build variants locally, no API
  python bot.py --refresh-token      # print a refreshed long-lived token (Instagram Login)
"""
import glob, json, os, pathlib, random, subprocess, sys, time, datetime
import requests
from PIL import Image, ImageDraw, ImageFont
import arabic_reshaper
from bidi.algorithm import get_display

ROOT = pathlib.Path(__file__).resolve().parent
CFG = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
STATE_F = ROOT / "state" / "posted.json"
WORK = ROOT / "work"
WORK.mkdir(exist_ok=True)

TOKEN = os.environ.get("IG_TOKEN", "")
IG_ID = os.environ.get("IG_USER_ID", "")
HOST = os.environ.get("IG_GRAPH_HOST", "graph.instagram.com")  # or graph.facebook.com
VER = os.environ.get("IG_API_VERSION", "v23.0")
API = f"https://{HOST}/{VER}"
DRY = os.environ.get("DRY_RUN", "0") == "1"
GEMINI = os.environ.get("GEMINI_API_KEY", "")


def log(*a):
    print(datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None).strftime("%H:%M:%S"), *a, flush=True)


# ---------------------------------------------------------------- Graph API
def api(method, path, **params):
    params["access_token"] = TOKEN
    url = path if path.startswith("http") else f"{API}/{path}"
    if method == "GET":
        r = requests.get(url, params=params, timeout=60)
    else:
        r = requests.post(url, data=params, timeout=60)
    j = r.json()
    if "error" in j:
        raise RuntimeError(f"{path}: {j['error'].get('message')}")
    return j


def my_reels():
    since = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None) - datetime.timedelta(days=CFG["lookback_days"])
    fields = "id,caption,media_type,media_product_type,media_url,permalink,timestamp,like_count,comments_count"
    j = api("GET", f"{IG_ID}/media", fields=fields, limit=50)
    out = []
    while True:
        for m in j.get("data", []):
            ts = datetime.datetime.strptime(m["timestamp"][:19], "%Y-%m-%dT%H:%M:%S")
            if ts < since:
                return out
            if m.get("media_product_type") == "REELS" and m.get("media_url"):
                out.append(m)
        nxt = j.get("paging", {}).get("next")
        if not nxt:
            return out
        j = requests.get(nxt, timeout=60).json()


def score(m):
    try:
        j = api("GET", f"{m['id']}/insights", metric="views,shares,saved")
        v = {}
        for d in j["data"]:
            val = d.get("total_value", {}).get("value")
            if val is None:
                val = d.get("values", [{}])[0].get("value", 0)
            v[d["name"]] = val or 0
        return v.get("views", 0) + 20 * v.get("shares", 0) + 10 * v.get("saved", 0)
    except Exception as e:
        log("insights fallback", m["id"], e)
        return 10 * m.get("like_count", 0) + 20 * m.get("comments_count", 0)


def publish_trial(path, caption):
    trial = json.dumps({"graduation_strategy": CFG["graduation_strategy"]})
    c = api("POST", f"{IG_ID}/media", media_type="REELS", upload_type="resumable",
            caption=caption[:2200], trial_params=trial)
    cid = c["id"]
    uri = c.get("uri") or f"https://rupload.facebook.com/ig-api-upload/{VER}/{cid}"
    size = os.path.getsize(path)
    with open(path, "rb") as f:
        r = requests.post(uri, data=f, timeout=900, headers={
            "Authorization": f"OAuth {TOKEN}", "offset": "0", "file_size": str(size)})
    if not r.ok:
        raise RuntimeError(f"upload failed: {r.text[:300]}")
    for _ in range(60):  # up to ~10 min of processing
        s = api("GET", cid, fields="status_code,status")
        if s.get("status_code") == "FINISHED":
            break
        if s.get("status_code") in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"processing failed: {s}")
        time.sleep(10)
    p = api("POST", f"{IG_ID}/media_publish", creation_id=cid)
    return p["id"]


# ---------------------------------------------------------------- text
def find_font():
    if CFG.get("font") and os.path.exists(CFG["font"]):
        return CFG["font"]
    for pat in ["/usr/share/fonts/**/NotoSansArabic-Bold.ttf", "/usr/share/fonts/**/*Arabic*Bold*.ttf",
                "/usr/share/fonts/**/DejaVuSans-Bold.ttf", "/usr/share/fonts/**/*.ttf"]:
        hits = glob.glob(pat, recursive=True)
        if hits:
            return hits[0]
    raise RuntimeError("no font found")


from PIL import features
RAQM = features.check("raqm")  # Pillow with raqm shapes Arabic itself


def shape(t):
    return t if RAQM else get_display(arabic_reshaper.reshape(t))


def text_png(text, out, width=980, size=68):
    font = ImageFont.truetype(find_font(), size)
    tmp = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
    words, lines, cur = text.split(), [], ""
    for w in words:  # wrap on logical text, measure shaped text
        test = (cur + " " + w).strip()
        if tmp.textlength(shape(test), font=font) > width - 60 and cur:
            lines.append(cur); cur = w
        else:
            cur = test
    lines.append(cur)
    lh = int(size * 1.35)
    h = lh * len(lines) + 50
    img = Image.new("RGBA", (width, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, width - 1, h - 1], radius=28, fill=(0, 0, 0, 150))
    for i, ln in enumerate(lines):
        s = shape(ln)
        tw = d.textlength(s, font=font)
        kw = {"direction": "rtl"} if RAQM and any("\u0600" <= ch <= "\u06ff" for ch in ln) else {}
        d.text(((width - tw) / 2, 22 + i * lh), s, font=font, fill="white",
               stroke_width=3, stroke_fill="black", **kw)
    img.save(out)
    return out


def make_hook(caption):
    if GEMINI:
        try:
            prompt = ("اكتب جملة افتتاحية واحدة قصيرة جداً (أقل من 8 كلمات) تشد المشاهد لريل إنستغرام "
                      f"بنفس لغة هذا الوصف، بدون إيموجي أو علامات تنصيص:\n{(caption or '')[:600]}")
            r = requests.post(
                "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent",
                params={"key": GEMINI}, timeout=60,
                json={"contents": [{"parts": [{"text": prompt}]}]})
            t = r.json()["candidates"][0]["content"]["parts"][0]["text"].strip().strip('"')
            if 2 < len(t) < 80:
                return t
        except Exception as e:
            log("gemini hook fallback:", e)
    return random.choice(CFG["hooks"])


# ---------------------------------------------------------------- ffmpeg
def has_audio(src):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries",
                        "stream=index", "-of", "csv=p=0", src], capture_output=True, text=True)
    return bool(r.stdout.strip())


FIT = "scale=1080:1920:force_original_aspect_ratio=decrease,pad=1080:1920:(ow-iw)/2:(oh-ih)/2,setsar=1"
FILL = "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,setsar=1"

VARIANTS = {
    # name: (filter_complex, speed, needs_text)
    "zoom":   (f"[0:v]{FILL},scale=1188:2112,crop=1080:1920,eq=contrast=1.05:saturation=1.1,setpts=PTS/{{sp}}[v]", 1.04, False),
    "hook":   (f"[0:v]{FIT},setpts=PTS/{{sp}}[b];[b][1:v]overlay=(W-w)/2:H*0.16:enable='lt(t,3.5)'[v]", 1.0, True),
    "canvas": (f"[0:v]split[a][b];[a]{FILL},boxblur=20:2,eq=brightness=-0.08[bg];[b]scale=900:1600:force_original_aspect_ratio=decrease[fg];"
               f"[bg][fg]overlay=(W-w)/2:(H-h)/2+110[c];[c][1:v]overlay=(W-w)/2:60,setpts=PTS/{{sp}}[v]", 1.0, True),
    "speed":  (f"[0:v]{FILL},crop=iw*0.95:ih*0.95,scale=1080:1920,hflip,setpts=PTS/{{sp}}[b];"
               f"[b][1:v]overlay=(W-w)/2:H*0.72:enable='lt(t,3)'[v]", 1.08, True),
}


def build_variant(src, name, hook, out):
    fc, sp, needs_text = VARIANTS[name]
    fc = fc.replace("{sp}", str(sp))
    cmd = ["ffmpeg", "-y", "-v", "error", "-i", src]
    if needs_text:
        cmd += ["-loop", "1", "-i", text_png(hook, str(WORK / f"{name}_txt.png"))]
    else:
        fc = fc  # no 2nd input
    cmd += ["-filter_complex", fc, "-map", "[v]"]
    if has_audio(src):
        cmd += ["-map", "0:a", "-af", f"atempo={sp}", "-c:a", "aac", "-b:a", "128k"]
    cmd += ["-t", str(CFG["max_seconds"]), "-shortest", "-r", "30", "-c:v", "libx264", "-preset", "veryfast",
            "-crf", "21", "-pix_fmt", "yuv420p", "-movflags", "+faststart", out]
    subprocess.run(cmd, check=True)
    return out


def download(url, out):
    with requests.get(url, stream=True, timeout=300) as r:
        r.raise_for_status()
        with open(out, "wb") as f:
            for chunk in r.iter_content(1 << 20):
                f.write(chunk)
    return out


# ---------------------------------------------------------------- main
def load_state():
    return json.loads(STATE_F.read_text()) if STATE_F.exists() else []


def run():
    if not TOKEN or not IG_ID:
        sys.exit("Missing IG_TOKEN / IG_USER_ID")
    state = load_state()
    mine = {s["posted_id"] for s in state}
    today = datetime.date.today().isoformat()
    done_today = sum(1 for s in state if s["at"].startswith(today))
    budget = CFG["daily_count"] - done_today
    if budget <= 0:
        return log("daily quota already used")

    reels = [m for m in my_reels() if m["id"] not in mine]
    if not reels:
        return log("no source reels found in lookback window")
    for m in reels:
        m["score"] = score(m)
    top = sorted(reels, key=lambda m: m["score"], reverse=True)[:CFG["top_n"]]
    log("top sources:", [(m["permalink"], m["score"]) for m in top])

    used = {(s["source"], s["variant"]): s["at"] for s in state}
    pairs = [(m, v) for m in top for v in CFG["variants"]]
    # never-used first, then oldest-used; keep source order (best first)
    pairs.sort(key=lambda p: used.get((p[0]["id"], p[1]), ""))
    picked, seen_src = [], set()
    for m, v in pairs:  # spread across different sources when possible
        if m["id"] not in seen_src or len(seen_src) >= len(top):
            picked.append((m, v)); seen_src.add(m["id"])
        if len(picked) >= budget:
            break

    for m, v in picked:
        try:
            src = download(m["media_url"], str(WORK / f"{m['id']}.mp4"))
            hook = make_hook(m.get("caption"))
            out = build_variant(src, v, hook, str(WORK / f"{m['id']}_{v}.mp4"))
            caption = f"{hook}\n\n{m.get('caption') or ''}".strip()
            if DRY:
                log("DRY RUN, built", out); continue
            pid = publish_trial(out, caption)
            log("published trial reel", pid, "from", m["permalink"], "variant", v)
            state.append({"source": m["id"], "variant": v, "posted_id": pid, "hook": hook,
                          "at": datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None).isoformat(timespec="seconds")})
            STATE_F.write_text(json.dumps(state, ensure_ascii=False, indent=1))
            time.sleep(CFG.get("gap_seconds", 60))
        except Exception as e:
            log("FAILED", m["id"], v, e)


def refresh_token():
    r = requests.get("https://graph.instagram.com/refresh_access_token",
                     params={"grant_type": "ig_refresh_token", "access_token": TOKEN}, timeout=60).json()
    print(r["access_token"])


if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "--test-variants":
        for v in VARIANTS:
            log("built", build_variant(sys.argv[2], v, random.choice(CFG["hooks"]), str(WORK / f"test_{v}.mp4")))
    elif len(sys.argv) > 1 and sys.argv[1] == "--refresh-token":
        refresh_token()
    else:
        run()
