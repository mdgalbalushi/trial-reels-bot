"""Lightweight check (stdlib only): is there a new regular reel posted >= delay_minutes ago?"""
import datetime, json, os, pathlib, sys, urllib.request, urllib.parse

ROOT = pathlib.Path(__file__).resolve().parent
CFG = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
host = os.environ.get("IG_GRAPH_HOST", "graph.instagram.com")
q = urllib.parse.urlencode({"fields": "id,media_product_type,timestamp,caption", "limit": 25,
                            "access_token": os.environ["IG_TOKEN"]})
data = json.load(urllib.request.urlopen(f"https://{host}/v23.0/{os.environ['IG_USER_ID']}/media?{q}", timeout=60))["data"]

def load(name, default):
    f = ROOT / "state" / name
    return json.loads(f.read_text()) if f.exists() else default

ours = {s["posted_id"] for s in load("posted.json", [])}
done = set(load("processed.json", []))
force = os.environ.get("FORCE") == "1"
now = datetime.datetime.now(datetime.timezone.utc)
pick = os.environ.get("REEL", "").strip() or None
for m in ([] if pick else sorted(data, key=lambda m: m["timestamp"])):
    if m.get("media_product_type") != "REELS" or m["id"] in ours or m["id"] in done:
        continue
    cap = (m.get("caption") or "").strip()
    if cap and any(n["id"] != m["id"] and (n.get("caption") or "").strip() and len(cap) > len(n["caption"].strip())
                   and cap.endswith(n["caption"].strip()) for n in data):
        continue  # hook + an existing reel's caption: one of our trial reels still being posted by a burst
    age = (now - datetime.datetime.strptime(m["timestamp"][:19], "%Y-%m-%dT%H:%M:%S")
           .replace(tzinfo=datetime.timezone.utc)).total_seconds() / 60
    if force or CFG["delay_minutes"] <= age <= CFG["max_age_hours"] * 60:
        pick = m["id"]; break
if not pick:  # nothing new: run a queued reel whose wait is over
    for p in load("pending.json", []):
        if datetime.datetime.fromisoformat(p["after"]) <= now:
            pick = p["reel"]; break
if pick and os.environ.get("REEL") and (pick in ours or (pick in done and pick not in
        {p["reel"] for p in load("pending.json", [])})):
    pick = None  # one of our own trial reels, or already handled
print("new reel:", pick)
with open(os.environ.get("GITHUB_OUTPUT", "/dev/null"), "a") as f:
    f.write(f"reel={pick or ''}\n")
