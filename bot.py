"""
Free Trial-Reels bot (Buzzfy-style):
  Burst mode (default schedule): 10+ min after each new reel, publish 30 trial variants of it.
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
STATE_F.parent.mkdir(exist_ok=True)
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


import urllib.parse
_u = urllib.parse.urlparse(os.environ.get("SUPABASE_URL", "").strip())
SB_URL = f"{_u.scheme}://{_u.netloc}" if _u.netloc else ""  # drop /rest/v1 etc.
SB_KEY = os.environ.get("SUPABASE_KEY", "")
BUCKET = "reels"


def sb_headers(extra=None):
    h = {"apikey": SB_KEY}
    if not SB_KEY.startswith("sb_"):  # legacy JWT keys also go in Authorization
        h["Authorization"] = f"Bearer {SB_KEY}"
    h.update(extra or {})
    return h


def supabase_upload(path):
    requests.post(f"{SB_URL}/storage/v1/bucket", headers=sb_headers(), timeout=60,
                  json={"id": BUCKET, "name": BUCKET, "public": True})  # ok if it exists
    name = f"{int(time.time())}_{os.path.basename(path)}"
    with open(path, "rb") as f:
        r = requests.post(f"{SB_URL}/storage/v1/object/{BUCKET}/{name}", data=f, timeout=600,
                          headers=sb_headers({"Content-Type": "video/mp4", "x-upsert": "true"}))
    if not r.ok:
        raise RuntimeError(f"supabase upload failed: {r.status_code} {r.text[:200]}")
    return f"{SB_URL}/storage/v1/object/public/{BUCKET}/{name}"


def mark_seen(media_id):
    """Tell the Supabase poller this media is our own trial reel (don't treat as a new reel)."""
    if SB_URL and SB_KEY:
        try:
            requests.post(f"{SB_URL}/rest/v1/bot_seen", json=[{"id": media_id}], timeout=30,
                          headers=sb_headers({"Content-Type": "application/json",
                                              "Prefer": "resolution=ignore-duplicates"}))
        except Exception as e:
            log("mark_seen failed", e)


def supabase_delete(link):
    if SB_URL and link.startswith(SB_URL):
        name = link.rsplit("/", 1)[1]
        requests.delete(f"{SB_URL}/storage/v1/object/{BUCKET}", headers=sb_headers(), timeout=60,
                        json={"prefixes": [name]})


def fit_upload_size(path, limit_mb=45):
    """Supabase free plan rejects objects over 50 MB (413 EntityTooLarge, 23 Nov: 5 of 10 trials lost).
    Re-encode with a bitrate cap until the file fits."""
    path = str(path)
    if os.path.getsize(path) <= limit_mb * 1024 * 1024:
        return path
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                               capture_output=True, text=True).stdout.strip() or 60)
    kbps = int(limit_mb * 8 * 1024 * 0.85 / dur) - 160
    out = path.rsplit(".", 1)[0] + "_fit.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", path, "-c:v", "libx264", "-preset", "veryfast",
                    "-b:v", f"{kbps}k", "-maxrate", f"{kbps}k", "-bufsize", f"{2 * kbps}k", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", out], check=True)
    log(f"re-encoded {os.path.basename(path)} {os.path.getsize(path) >> 20}MB -> {os.path.getsize(out) >> 20}MB")
    return out


def public_url(path):
    """Public link so Instagram can fetch the video (video_url). Supabase first, free hosts as fallback."""
    path = fit_upload_size(path)
    if SB_URL and SB_KEY:
        return supabase_upload(path)
    hosts = [
        ("https://litterbox.catbox.moe/resources/internals/api.php",
         {"reqtype": "fileupload", "time": "12h"}, "fileToUpload", lambda r: r.text.strip()),
        ("https://tmpfiles.org/api/v1/upload", {}, "file",
         lambda r: r.json()["data"]["url"].replace("tmpfiles.org/", "tmpfiles.org/dl/", 1)),
        ("https://0x0.st", {}, "file", lambda r: r.text.strip()),
    ]
    for url, data, field, parse in hosts:
        try:
            with open(path, "rb") as f:
                r = requests.post(url, data=data, files={field: (os.path.basename(path), f, "video/mp4")},
                                  headers={"User-Agent": "trial-reels-bot/1.0"}, timeout=300)
            link = parse(r)
            if r.ok and link.startswith("http"):
                return link.replace("http://", "https://", 1)
            log("host failed", url, r.status_code, r.text[:120])
        except Exception as e:
            log("host failed", url, e)
    raise RuntimeError("no free host accepted the upload")


def wait_and_publish(cid):
    for _ in range(60):  # up to ~10 min of processing
        s = api("GET", cid, fields="status_code,status")
        if s.get("status_code") == "FINISHED":
            break
        if s.get("status_code") in ("ERROR", "EXPIRED"):
            s = api("GET", cid, fields="status_code,status") or s
            raise RuntimeError(f"processing failed: {s}")
        time.sleep(10)
    return api("POST", f"{IG_ID}/media_publish", creation_id=cid)["id"]


def publish_trial(path, caption):
    trial = json.dumps({"graduation_strategy": CFG["graduation_strategy"]})
    link = public_url(path)
    log("hosted at", link)
    try:
        c = api("POST", f"{IG_ID}/media", media_type="REELS", video_url=link,
                caption=caption[:2200], trial_params=trial)
        return wait_and_publish(c["id"])
    finally:
        supabase_delete(link)


# ---------------------------------------------------------------- text
def find_font():
    # 1) brand font uploaded to the repo (fonts/ folder, e.g. Thmanyah Bold/Black)
    own = sorted(glob.glob(str(ROOT / "fonts" / "*.[ot]tf")),
                 key=lambda f: (("black" not in f.lower()) and ("bold" not in f.lower()), f))
    if own:
        return own[0]
    if CFG.get("font") and os.path.exists(CFG["font"]):
        return CFG["font"]
    for pat in ["/usr/share/fonts/**/NotoKufiArabic-Bold.ttf", "/usr/share/fonts/**/NotoSansArabic-Bold.ttf",
                "/usr/share/fonts/**/*Arabic*Bold*.ttf", "/usr/share/fonts/**/DejaVuSans-Bold.ttf",
                "/usr/share/fonts/**/*.ttf"]:
        hits = glob.glob(pat, recursive=True)
        if hits:
            return hits[0]
    raise RuntimeError("no font found")


from PIL import features, ImageFilter
RAQM = features.check("raqm")  # Pillow with raqm shapes Arabic itself


def shape(t):
    return t if RAQM else get_display(arabic_reshaper.reshape(t))


def _kw(t):
    return {"direction": "rtl"} if RAQM and any("\u0600" <= c <= "\u06ff" for c in t) else {}


def _wrap(text, font, maxw, d):
    words, lines, cur = text.split(), [], ""
    for w in words:
        test = (cur + " " + w).strip()
        if d.textlength(shape(test), font=font, **_kw(test)) > maxw and cur:
            lines.append(cur); cur = w
        else:
            cur = test
    return lines + [cur]


def hex2rgb(h):
    h = h.lstrip("#"); return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def text_png(text, out, style="strip", width=1000):
    """style 'strip' = cream paper label + burgundy text (like the video titles),
       style 'badge' = burgundy box + cream text."""
    b = CFG.get("brand", {})
    cream, burg = hex2rgb(b.get("cream", "#F4EBDD")), hex2rgb(b.get("burgundy", "#6E1F2B"))
    bg, fg = (cream, burg) if style == "strip" else (burg, cream)
    d0 = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    for size in range(96, 40, -4):  # biggest size that fits in 2 lines
        font = ImageFont.truetype(find_font(), size)
        lines = _wrap(text, font, width - 90, d0)
        if len(lines) <= 2:
            break
    lh = int(size * 1.45)
    pad_y = int(size * 0.45)
    h = lh * len(lines) + 2 * pad_y
    card = Image.new("RGBA", (width, h), bg + (255,))
    d = ImageDraw.Draw(card)
    for i, ln in enumerate(lines):
        tw = d.textlength(shape(ln), font=font, **_kw(ln))
        d.text(((width - tw) / 2, pad_y + i * lh - size * 0.12), shape(ln), font=font, fill=fg, **_kw(ln))
    if style == "badge":
        d.rectangle([0, 0, width - 1, h - 1], outline=hex2rgb(b.get("gold", "#C9A46A")), width=3)
    angle = b.get("tilt", -2) if style == "strip" else 0
    card = card.rotate(angle, expand=True, resample=Image.BICUBIC)
    # soft drop shadow
    m = 30
    canvas = Image.new("RGBA", (card.width + 2 * m, card.height + 2 * m), (0, 0, 0, 0))
    shadow = Image.new("RGBA", card.size, (0, 0, 0, 150))
    shadow.putalpha(card.split()[3].point(lambda a: int(a * 0.55)))
    canvas.paste(shadow, (m + 8, m + 14), shadow)
    canvas = canvas.filter(ImageFilter.GaussianBlur(10))
    canvas.paste(card, (m, m), card)
    canvas.save(out)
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
    "hook":   (f"[0:v]{FIT},setpts=PTS/{{sp}}[b];[b][1:v]overlay=(W-w)/2:H*{{hy}}-30:enable='lt(t,3.5)'[v]", 1.0, "strip"),
    "canvas": (f"[0:v]split[a][b];[a]{FILL},scale=270:480,boxblur=10:1,scale=1080:1920,eq=brightness=-0.08[bg];[b]scale=900:1600:force_original_aspect_ratio=decrease[fg];"
               f"[bg][fg]overlay=(W-w)/2:(H-h)/2+110[c];[c][1:v]overlay=(W-w)/2:40,setpts=PTS/{{sp}}[v]", 1.0, "strip"),
    "speed":  (f"[0:v]{FILL},crop=iw*0.95:ih*0.95,scale=1080:1920,setpts=PTS/{{sp}}[b];"
               f"[b][1:v]overlay=(W-w)/2:H*{{by}}:enable='lt(t,3)'[v]", 1.08, "badge"),
}


def build_variant(src, name, hook, out):
    fc, sp, needs_text = VARIANTS[name]
    fc = (fc.replace("{sp}", str(sp)).replace("{hy}", str(CFG.get("hook_y", 0.145)))
            .replace("{by}", str(CFG.get("badge_y", 0.74))))
    cmd = ["ffmpeg", "-y", "-v", "error", "-i", src]
    if needs_text:
        w = 1040 if needs_text == "strip" else 820
        cmd += ["-loop", "1", "-i", text_png(hook, str(WORK / f"{name}_txt.png"), needs_text, w)]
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



# ================================================================ burst mode
# 10+ min after each new regular reel: build N variants and publish them as Trial Reels.
PROC_F = ROOT / "state" / "processed.json"
STYLES = ["canvas", "zoomstrip", "zoombadge", "canvas", "zoomstrip"]


def load_json(f, default):
    return json.loads(f.read_text()) if f.exists() else default


def make_hooks(caption, n):
    hooks = []
    for k, v in CFG.get("hook_sets", {}).items():   # hand-written hooks for a scheduled series
        if k in (caption or ""):
            return [v[i % len(v)] for i in range(n)]
    if GEMINI:
        try:
            prompt = (f"أنت كاتب محتوى فيروسي لإنستغرام. اكتب {n} جملة افتتاحية (hook) مختلفة تماماً لريل، "
                      "باللهجة الخليجية العُمانية البسيطة، كل جملة أقل من 8 كلمات، تثير الفضول أو الصدمة أو "
                      "الفائدة وتجبر المشاهد يكمل. بدون إيموجي وبدون ترقيم أو علامات تنصيص. "
                      "أعد النتيجة كمصفوفة JSON من النصوص فقط.\n"
                      f"وصف الريل:\n{(caption or '')[:900]}")
            for model in CFG.get("gemini_models", ["gemini-3.8-flash", "gemini-flash-latest"]):
                r = requests.post(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                    params={"key": GEMINI}, timeout=150,
                    json={"contents": [{"parts": [{"text": prompt}]}],
                          "generationConfig": {"responseMimeType": "application/json", "temperature": 1.0}})
                j = r.json()
                if "candidates" not in j:
                    log("gemini", model, "error:", str(j.get("error", j))[:200]); continue
                t = j["candidates"][0]["content"]["parts"][0]["text"]
                hooks = [h.strip().strip('"') for h in json.loads(t) if isinstance(h, str) and 2 < len(h.strip()) < 80]
                if hooks:
                    log("gemini hooks:", len(hooks), "from", model); break
        except Exception as e:
            log("gemini hooks fallback:", e)
    pool = list(CFG["hooks"]); random.shuffle(pool)
    base = hooks + [h for h in pool if h not in hooks]  # Gemini first, then unique backups
    return [base[i % len(base)] for i in range(n)]


def variant_specs(seed, n):
    """Each trial must look and sound different from the original, or Instagram flags it as a
    re-share ("looks like something you shared before") and gives it no reach (28 Nov).
    So every variant: a teaser opening taken from later in the video, a different frame/crop,
    colour grade, grain, speed and a small pitch shift."""
    rnd = random.Random(seed)
    out = []
    for i in range(n):
        out.append({
            "style": STYLES[i % len(STYLES)],
            "speed": rnd.choice([1.06, 1.08, 1.1, 1.12]),
            "pitch": rnd.choice([0.96, 0.97, 1.03, 1.04]),
            "zoom": rnd.choice([1.07, 1.09, 1.11]),
            "panx": round(rnd.uniform(-0.025, 0.025), 3),
            "rot": rnd.choice([-1.5, -1, 1, 1.5]),
            "hue": rnd.choice([-10, -6, 6, 10]),
            "sat": round(rnd.uniform(1.05, 1.2), 2),
            "con": round(rnd.uniform(1.02, 1.08), 2),
            "bri": round(rnd.uniform(-0.04, 0.04), 3),
            "trim": rnd.choice([0.4, 0.7, 1.0]),
            "teaser": round(0.35 + 0.4 * ((i * 0.37) % 1), 3),   # where the opening teaser is cut from
            "teaser_len": rnd.choice([1.6, 2.0, 2.4]),
            "hold": rnd.choice([3.5, 4]),
            "frame": ["#5a1a1a", "#efe4cf", "#2a1a12", "#7a2e22"][i % 4],
        })
    return out


def _dur(src):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", src],
                       capture_output=True, text=True)
    return float(r.stdout.strip() or 30)


def build_spec(src, spec, hook, out):
    st = spec["style"]
    sp, z = spec["speed"], spec["zoom"]
    look = (f"hue=h={spec['hue']},eq=saturation={spec['sat']}:contrast={spec['con']}:brightness={spec['bri']},"
            f"noise=alls=7:allf=t,setsar=1")
    hy, by = CFG.get("hook_y", 0.145), CFG.get("badge_y", 0.74)

    def layout(i, o):
        if st == "canvas":
            return (f"[{i}]split[{o}a][{o}b];[{o}a]{FILL},scale=270:480,boxblur=12:1,scale=1080:1920,"
                    f"eq=brightness=-0.1,drawbox=x=0:y=0:w=iw:h=ih:color={spec['frame']}@0.35:t=fill[{o}bg];"
                    f"[{o}b]scale=880:1564:force_original_aspect_ratio=decrease,rotate={spec['rot']}*PI/180:"
                    f"fillcolor=none:ow=rotw(iw):oh=roth(ih),{look}[{o}fg];"
                    f"[{o}bg][{o}fg]overlay=(W-w)/2:(H-h)/2+120,format=yuv420p,fps=30[{o}]")
        zw, zh = int(1080 * z) // 2 * 2, int(1920 * z) // 2 * 2
        cx = f"(iw-1080)/2+{spec['panx']}*iw"
        return (f"[{i}]{FILL},scale={zw}:{zh},rotate={spec['rot']}*PI/180,"
                f"crop=1080:1920:{cx}:(ih-1920)/2,{look},format=yuv420p,fps=30[{o}]")

    if st != "canvas":
        hy, by = (hy - 0.5) * z + 0.5, (by - 0.5) * z + 0.5
    kind = "badge" if st.endswith("badge") else "strip"
    w = 820 if kind == "badge" else 1040
    y = "H*0.035" if st == "canvas" else (f"H*{by:.3f}" if kind == "badge" else f"H*{hy:.3f}-30")
    png = text_png(hook, str(out) + ".png", kind, w)

    D = _dur(src)
    tl = spec["teaser_len"]
    ts = min(max(1.0, D * spec["teaser"]), max(1.0, D - tl - 0.5))
    audio = has_audio(src)
    p, tempo = spec["pitch"], round(sp / spec["pitch"], 4)
    achain = f"asetrate=44100*{p},aresample=44100,atempo={tempo},highpass=f=70,treble=g=1.5"
    fc = layout("0:v", "tz") + ";" + layout("1:v", "mn") + ";"
    if audio:
        fc += (f"[0:a]aformat=sample_rates=44100:channel_layouts=stereo[ta];"
               f"[1:a]aformat=sample_rates=44100:channel_layouts=stereo[ma];"
               f"[tz][ta][mn][ma]concat=n=2:v=1:a=1[cv][ca];[ca]{achain}[a];")
    else:
        fc += "[tz][mn]concat=n=2:v=1:a=0[cv];"
    fc += (f"[cv]setpts=PTS/{sp}[sv];"
           f"[sv][2:v]overlay=(W-w)/2:{y}:shortest=1:enable='lt(t,{spec['hold'] + tl / sp})'[v]")
    cmd = ["ffmpeg", "-y", "-v", "error",
           "-ss", f"{ts:.2f}", "-t", str(tl), "-i", src,          # 0: teaser from later in the video
           "-ss", str(spec["trim"]), "-i", src,                    # 1: main video, slightly trimmed
           "-loop", "1", "-i", png,                                # 2: hook text
           "-filter_complex", fc, "-map", "[v]"]
    if audio:
        cmd += ["-map", "[a]", "-c:a", "aac", "-b:a", "128k"]
    cmd += ["-t", str(CFG["max_seconds"]), "-shortest", "-r", "30", "-c:v", "libx264", "-preset", "veryfast",
            "-crf", "22", "-maxrate", "9M", "-bufsize", "18M", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
            str(out)]
    subprocess.run(cmd, check=True)
    return str(out)


def quota_left():
    try:
        d = api("GET", f"{IG_ID}/content_publishing_limit", fields="quota_usage,config")["data"][0]
        return d["config"]["quota_total"] - d["quota_usage"] - CFG.get("quota_reserve", 6)
    except Exception as e:
        log("quota check failed:", e)
        return CFG["burst_count"]


PEND_F = ROOT / "state" / "pending.json"


def utcnow():
    return datetime.datetime.now(datetime.timezone.utc)


JOB_DEADLINE = time.time() + 310 * 60  # burst job timeout is 330 min


def trial_slots(state):
    """Instagram allows ~20 trial reels per rolling 24h. Return (free slots, when the next slot frees)."""
    cap = CFG.get("daily_trial_cap", 20)
    recent = sorted(datetime.datetime.fromisoformat(s["at"]).replace(tzinfo=datetime.timezone.utc)
                    for s in state if s.get("at"))
    recent = [t for t in recent if utcnow() - t < datetime.timedelta(hours=24)]
    nxt = (recent[0] + datetime.timedelta(hours=24, minutes=5)) if recent else utcnow()
    return max(0, cap - len(recent)), nxt


def queue_later(reel_id, after):
    pend = [p for p in load_json(PEND_F, []) if p["reel"] != reel_id]
    pend.append({"reel": reel_id, "after": after.isoformat(timespec="seconds")})
    PEND_F.write_text(json.dumps(pend, indent=1))
    log("queued", reel_id, "for", after.isoformat(timespec="minutes"))


def burst(reel_id):
    if not TOKEN or not IG_ID:
        sys.exit("Missing IG_TOKEN / IG_USER_ID")
    state, processed = load_state(), load_json(PROC_F, [])
    m = api("GET", reel_id, fields="id,caption,media_url,permalink,timestamp")
    if reel_id not in processed:
        processed.append(reel_id)
    PROC_F.write_text(json.dumps(processed[-200:], indent=1))
    PEND_F.write_text(json.dumps([p for p in load_json(PEND_F, []) if p["reel"] != reel_id], indent=1))
    # only top up to burst_count: a re-run of a queued/partial burst must not publish extra copies
    n = CFG["burst_count"] - sum(1 for s in state if s.get("source") == reel_id)
    if n <= 0:
        return log("already has", CFG["burst_count"], "trial reels:", reel_id)
    if not DRY:
        free, nxt = trial_slots(state)
        # Don't give up when the rolling-24h trial cap is full: slots free up roughly every
        # 30 min, so build everything now and wait for each slot inside this job (see loop below).
        # Queueing for a later run failed in practice: GitHub drops scheduled runs (23 Nov).
        n = max(0, min(n, quota_left()))
        if n == 0:
            return queue_later(reel_id, nxt)
        if free < n:
            log(f"trial cap: {free} free now, next slot frees {nxt.isoformat(timespec='minutes')}; will wait in-job")
    log(f"burst for {m['permalink']}: {n} trial reels")
    if not n or not m.get("media_url"):
        return log("nothing to do (quota or no media_url)")
    src = download(m["media_url"], str(WORK / f"{reel_id}.mp4"))
    hooks, specs = make_hooks(m.get("caption"), n), variant_specs(reel_id, n)
    # Prebuilt re-designs (different theme/layout/background/captions/music, mirrored art):
    # Instagram flags light overlays of the same video as "looks like something you shared before".
    pre = next((v for k, v in CFG.get("prebuilt", {}).items() if k in (m.get("caption") or "")), [])
    used = {s.get("hook") for s in state if s.get("source") == reel_id}
    pre = [p for p in pre if p["hook"] not in used][:n]
    if pre:
        hooks = [p["hook"] for p in pre]
        specs = [{"style": "redesign", "file": p["file"]} for p in pre]
        log("using", len(pre), "prebuilt redesigned variants")
    trial = json.dumps({"graduation_strategy": CFG["graduation_strategy"]})
    pending = []  # build + upload + create containers; Instagram processes them in parallel
    for i, (hook, spec) in enumerate(zip(hooks, specs), 1):
        try:
            out = (str(ROOT / spec["file"]) if spec.get("file")
                   else build_spec(src, spec, hook, WORK / f"{reel_id}_{i:02d}_{spec['style']}.mp4"))
            if DRY:
                log("DRY RUN built", out, "|", hook); continue
            link = public_url(out)
            caption = f"{hook}\n\n{m.get('caption') or ''}".strip()[:2200]
            c = api("POST", f"{IG_ID}/media", media_type="REELS", video_url=link,
                    caption=caption, trial_params=trial)
            pending.append({"cid": c["id"], "link": link, "hook": hook, "style": spec["style"], "i": i})
        except Exception as e:
            log("FAILED build/upload", i, e)
    # Publish one container at a time, trial_gap_minutes apart. Poll only the next container,
    # once a minute: polling everything every 20 s blew the app's API request limit (22 Nov).
    gap = CFG.get("trial_gap_minutes", 30) * 60
    last_pub = 0.0
    for p in list(pending):
        wait = last_pub + gap - time.time()
        if last_pub and wait > 0:
            time.sleep(wait)
        free, nxt = trial_slots(state)
        if free <= 0 and not DRY:
            secs = (nxt - utcnow()).total_seconds()
            if time.time() + secs > JOB_DEADLINE:
                log("trial cap full past this job's time budget; queueing the rest")
                queue_later(reel_id, nxt)
                break
            log(f"trial cap full; waiting {int(secs // 60)} min for a free slot")
            time.sleep(max(0, secs))
        st, t0 = None, time.time()
        while time.time() - t0 < 15 * 60:
            try:
                st = api("GET", p["cid"], fields="status_code").get("status_code")
            except Exception as e:
                log(f"status check #{p['i']} failed: {e}"); st = None
            if st in ("FINISHED", "ERROR", "EXPIRED"):
                break
            time.sleep(60)
        try:
            if st != "FINISHED":
                log(f"FAILED processing #{p['i']}: {st}")
            else:
                pid = api("POST", f"{IG_ID}/media_publish", creation_id=p["cid"])["id"]
                last_pub = time.time()
                log(f"published trial #{p['i']} {pid} [{p['style']}] {p['hook']}")
                state.append({"source": reel_id, "variant": f"{p['i']}-{p['style']}", "posted_id": pid,
                              "hook": p["hook"],
                              "at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")})
                STATE_F.write_text(json.dumps(state, ensure_ascii=False, indent=1))
                mark_seen(pid)
        except Exception as e:
            log(f"FAILED publish #{p['i']}: {e}")
            if "request limit" in str(e).lower():       # app API limit: wait it out, then one retry
                time.sleep(15 * 60)
                try:
                    pid = api("POST", f"{IG_ID}/media_publish", creation_id=p["cid"])["id"]
                    last_pub = time.time()
                    log(f"published trial #{p['i']} {pid} (after limit wait)")
                    state.append({"source": reel_id, "variant": f"{p['i']}-{p['style']}", "posted_id": pid,
                                  "hook": p["hook"],
                                  "at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")})
                    STATE_F.write_text(json.dumps(state, ensure_ascii=False, indent=1))
                    mark_seen(pid)
                except Exception as e2:
                    log(f"FAILED again #{p['i']}: {e2}; queueing the rest")
                    queue_later(reel_id, utcnow() + datetime.timedelta(hours=1))
                    break
            elif "limit" in str(e).lower():
                log("Instagram trial limit reached, stopping")
                queue_later(reel_id, trial_slots(state)[1])
                break
        supabase_delete(p["link"]); pending.remove(p)
    for p in pending:
        supabase_delete(p["link"])
    log("done:", sum(1 for s in state if s["source"] == reel_id), "published for", m["permalink"])


def drain():
    """Publish queued reels whose wait is over, while trial slots remain."""
    # drop stale queue entries (older than 36h) so they don't eat today's trial slots
    keep = [p for p in load_json(PEND_F, []) if utcnow() - datetime.datetime.fromisoformat(p["after"])
            < datetime.timedelta(hours=36)]
    PEND_F.write_text(json.dumps(keep, indent=1))
    for p in keep:
        free, _ = trial_slots(load_state())
        if free <= 0:
            return log("no trial slots left; queue waits")
        if datetime.datetime.fromisoformat(p["after"]) <= utcnow():
            burst(p["reel"])


if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "--burst":
        burst(sys.argv[2])
        if not DRY:
            drain()
    elif len(sys.argv) > 2 and sys.argv[1] == "--test-variants":
        for i, sp in enumerate(variant_specs("t", 5), 1):
            log("built", build_spec(sys.argv[2], sp, random.choice(CFG["hooks"]), WORK / f"test_{i}_{sp['style']}.mp4"))
    elif len(sys.argv) > 1 and sys.argv[1] == "--refresh-token":
        refresh_token()
    else:
        run()
