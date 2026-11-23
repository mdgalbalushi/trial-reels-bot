import os
"""Publish the scheduled «كيف يربح؟» reels (stdlib only, no Claude needed).
Publishes at most one due reel per run: slot passed (or within 5 min) and not older than 6 hours."""
import datetime, json, os, pathlib, time, urllib.parse, urllib.request

ROOT = pathlib.Path(__file__).resolve().parent
DONE_F = ROOT / "state" / "reels_done.json"
MCT = datetime.timezone(datetime.timedelta(hours=4))  # Asia/Muscat
HOST = os.environ.get("IG_GRAPH_HOST", "graph.instagram.com")
API = f"https://{HOST}/v23.0"
TOKEN, IG = os.environ["IG_TOKEN"], os.environ["IG_USER_ID"]
CAPTION = ("{line1}\n\n{line2} والدرس اللي تقدر تطبقه على مشروعك اليوم.\n\n"
           "💬 اكتب «{keyword}» في التعليقات، وأرسل لك دليل «نموذج العمل» PDF مجاناً (لازم تكون متابع عشان توصلك الرسالة).\n"
           "📩 أرسل الريل لصاحبك اللي يحتاجه.\n\n#كيف_يربح #نموذج_العمل #ريادة_الأعمال #مشاريع_صغيرة #عمان")


def call(method, path, **p):
    p["access_token"] = TOKEN
    data = urllib.parse.urlencode(p).encode()
    url = f"{API}/{path}" + ("?" + data.decode() if method == "GET" else "")
    req = urllib.request.Request(url, data=None if method == "GET" else data, method=method)
    try:
        return json.load(urllib.request.urlopen(req, timeout=120))
    except urllib.error.HTTPError as e:
        raise RuntimeError(e.read().decode()[:300])


def supabase_url(path):
    """Upload a repo video to the public Supabase bucket the bot already uses; return its public link."""
    u = urllib.parse.urlparse(os.environ["SUPABASE_URL"]); base = f"{u.scheme}://{u.netloc}"
    key = os.environ["SUPABASE_KEY"]; bucket = "reels"
    h = {"apikey": key}
    if not key.startswith("sb_"):
        h["Authorization"] = f"Bearer {key}"
    try:
        urllib.request.urlopen(urllib.request.Request(f"{base}/storage/v1/bucket", method="POST",
            data=json.dumps({"id": bucket, "name": bucket, "public": True}).encode(),
            headers={**h, "Content-Type": "application/json"}), timeout=60)
    except urllib.error.HTTPError:
        pass  # bucket already exists
    name = f"{int(time.time())}_{path.name}"
    urllib.request.urlopen(urllib.request.Request(f"{base}/storage/v1/object/{bucket}/{name}", method="POST",
        data=path.read_bytes(), headers={**h, "Content-Type": "video/mp4", "x-upsert": "true"}), timeout=600)
    return f"{base}/storage/v1/object/public/{bucket}/{name}"


done = json.loads(DONE_F.read_text()) if DONE_F.exists() else []
now = datetime.datetime.now(MCT)
due = None
for r in json.loads((ROOT / "reels_schedule.json").read_text(encoding="utf-8")):
    slot = datetime.datetime.strptime(r["slot"], "%Y-%m-%d %H:%M").replace(tzinfo=MCT)
    if r["key"] not in done and slot - datetime.timedelta(minutes=5) <= now <= slot + datetime.timedelta(hours=6):
        due = r; break
if not due:
    raise SystemExit(print("no reel due"))

# duplicate guard: never publish the same video twice as a regular reel
recent = call("GET", f"{IG}/media", fields="id,caption,media_product_type,permalink", limit=50).get("data", [])
match = due.get("match") or due["line2"]
dup = next((m for m in recent if m.get("media_product_type") == "REELS"
            and match in (m.get("caption") or "")), None)
if dup:
    done.append(due["key"])
    DONE_F.write_text(json.dumps(done, indent=1))
    raise SystemExit(print("already on account, skipped", due["key"], dup.get("permalink")))

print("publishing", due["key"])
if due.get("file"):                          # video kept in this repo: host it on Supabase storage
    urls = [supabase_url(ROOT / due["file"])]
else:
    urls = [f"https://drive.usercontent.google.com/download?id={due['drive_id']}&export=download&confirm=t",
            f"https://drive.google.com/uc?export=download&id={due['drive_id']}&confirm=t"]
caption = due["caption"] if due.get("caption") else CAPTION.format(**due)
c = None
for attempt in range(4):                     # Instagram sometimes fails to fetch from Drive: retry
    video = urls[attempt % len(urls)]
    c = call("POST", f"{IG}/media", media_type="REELS", video_url=video, share_to_feed="true",
             caption=caption[:2200])
    st = None
    for _ in range(60):
        st = call("GET", c["id"], fields="status_code").get("status_code")
        if st in ("FINISHED", "ERROR", "EXPIRED"):
            break
        time.sleep(10)
    if st == "FINISHED":
        break
    print(f"processing failed ({st}) on attempt {attempt + 1}, retrying")
    time.sleep(30)
else:
    raise SystemExit("processing failed after 4 attempts")
pid = call("POST", f"{IG}/media_publish", creation_id=c["id"])["id"]
done.append(due["key"])
DONE_F.write_text(json.dumps(done, indent=1))
print("published", due["key"], pid)
if os.environ.get("GITHUB_OUTPUT"):        # hand the new reel straight to the burst job
    with open(os.environ["GITHUB_OUTPUT"], "a") as f:
        f.write(f"reel={pid}\n")
