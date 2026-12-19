"""Trials-first planner (Dec 2026). For every entry of plan.json:
  1) publish its 3 trial reels (3 different openings) the day before, trial_gap_minutes apart
  2) at the slot, read the trials' skip rate and publish ONE regular reel with the winning opening
One run sleeps until the next action, so dropped GitHub schedules no longer lose a reel.
Usage: python planner.py            publish
       python planner.py --preview KEY   build the files only, no API"""
import datetime, json, os, subprocess, sys, time
import bot
from bot import ROOT, CFG, api, log, IG_ID

MCT = datetime.timezone(datetime.timedelta(hours=4))
PLAN = ROOT / "plan.json"
DONE = ROOT / "state" / "plan_done.json"
END = time.time() + 300 * 60          # job timeout is 350 min
LATE = datetime.timedelta(hours=12)   # a late regular reel is still published up to 12 h after its slot
now = lambda: datetime.datetime.now(MCT)
when = lambda s: datetime.datetime.strptime(s, "%Y-%m-%d %H:%M").replace(tzinfo=MCT)


def save(msg):
    """Commit state right after each publish: the other workflow reads it to avoid duplicates."""
    subprocess.run(["git", "add", "state/"], check=True, cwd=ROOT)
    if subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=ROOT).returncode == 0:
        return
    subprocess.run(["git", "commit", "-qm", msg], check=True, cwd=ROOT)
    for _ in range(4):
        subprocess.run(["git", "pull", "--rebase", "-q"], cwd=ROOT)
        if subprocess.run(["git", "push", "-q"], cwd=ROOT).returncode == 0:
            return
        time.sleep(10)
    raise SystemExit("could not push state; stopping so nothing is published twice")


def build_regular(src, hook, out):
    """The untouched video with the winning opening shown for the first 3 seconds."""
    png = bot.text_png(hook, str(out) + ".png", "strip", 1000)
    cmd = ["ffmpeg", "-y", "-v", "error", "-i", str(src), "-loop", "1", "-i", png, "-filter_complex",
           "[0:v]scale=1080:1920,setsar=1[b];[b][1:v]overlay=(W-w)/2:235:shortest=1:enable='lt(t,3)'[v]",
           "-map", "[v]", "-map", "0:a?", "-c:a", "aac", "-b:a", "160k", "-r", "30", "-c:v", "libx264",
           "-preset", "veryfast", "-crf", "19", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out)]
    subprocess.run(cmd, check=True)
    return str(out)


def caption(e, hook):
    return f"{hook}\n\n{e['caption']}"[:2200]


def metrics(pid):
    j = api("GET", f"{pid}/insights", metric="views,reach,shares,reels_skip_rate")
    return {d["name"]: d.get("values", [{}])[0].get("value") or 0 for d in j["data"]}


def winner(e, st):
    best = None
    for t in st.get("trials", []):
        try:
            m = metrics(t["id"])
        except Exception as x:
            log("no insights", t["id"], x); continue
        t["metrics"] = m
        if m.get("views", 0) < 30 or not m.get("reels_skip_rate"):
            continue
        k = (m["reels_skip_rate"], -m.get("shares", 0) / max(1, m.get("reach", 1)))
        if best is None or k < best[0]:
            best = (k, t["hook"])
    return best[1] if best else e["hooks"][0]


def host(path):
    """Public links for Instagram to fetch. The old Supabase storage project no longer exists (19 Dec 2026),
    so the file goes to a throw-away branch of this public repo; each push replaces the previous file."""
    path = bot.fit_upload_size(path)
    git = lambda *a, **k: subprocess.run(["git", *a], cwd=ROOT, check=True, capture_output=True, text=True, **k).stdout.strip()
    blob = git("hash-object", "-w", str(path))
    tree = git("mktree", input=f"100644 blob {blob}\tv.mp4\n")
    sha = git("commit-tree", tree, "-m", "temporary video")
    git("push", "-q", "-f", "origin", f"{sha}:refs/heads/media-tmp")
    repo = os.environ.get("GITHUB_REPOSITORY", "mdgalbalushi/trial-reels-bot")
    return [f"https://raw.githubusercontent.com/{repo}/{sha}/v.mp4", f"https://cdn.jsdelivr.net/gh/{repo}@{sha}/v.mp4"]


def publish(path, cap, trial):
    err = None
    for link in host(path):
        # realistic cloned voice: Instagram requires the AI info label
        p = {"media_type": "REELS", "video_url": link, "caption": cap, "is_ai_generated": "true"}
        p.update({"trial_params": json.dumps({"graduation_strategy": "MANUAL"})} if trial else {"share_to_feed": "true"})
        try:
            cid = api("POST", f"{IG_ID}/media", **p)["id"]
            for _ in range(60):
                s = api("GET", cid, fields="status_code,status")
                if s.get("status_code") in ("FINISHED", "ERROR", "EXPIRED"):
                    break
                time.sleep(10)
            if s.get("status_code") != "FINISHED":
                raise RuntimeError(f"processing: {s}")
        except Exception as x:
            err = x; log("link refused, trying the next", link.split("/")[2], x); continue
        return api("POST", f"{IG_ID}/media_publish", creation_id=cid)["id"]   # never retried here: no duplicates
    raise RuntimeError(err)


def publish_carousel(files, cap):
    """Images are already in this repo, so Instagram fetches them straight from main."""
    repo = os.environ.get("GITHUB_REPOSITORY", "mdgalbalushi/trial-reels-bot")
    kids = [api("POST", f"{IG_ID}/media", image_url=f"https://raw.githubusercontent.com/{repo}/main/{f}",
                is_carousel_item="true")["id"] for f in files]
    cid = api("POST", f"{IG_ID}/media", media_type="CAROUSEL", children=",".join(kids), caption=cap)["id"]
    for _ in range(30):
        s = api("GET", cid, fields="status_code,status")
        if s.get("status_code") in ("FINISHED", "ERROR", "EXPIRED"):
            break
        time.sleep(5)
    if s.get("status_code") != "FINISHED":
        raise RuntimeError(f"carousel processing: {s}")
    return api("POST", f"{IG_ID}/media_publish", creation_id=cid)["id"]


def already(cap, known):
    """Guard against publishing the same thing twice if an earlier run died after publishing."""
    key = " ".join(cap.split())[:400]
    for m in api("GET", f"{IG_ID}/media", fields="id,caption", limit=30).get("data", []):
        if m["id"] not in known and " ".join((m.get("caption") or "").split())[:400] == key:
            return m["id"]


def next_action(plan, done):
    acts = []
    gap = datetime.timedelta(minutes=CFG.get("trial_gap_minutes", 30))
    for e in plan:
        st, slot = done.get(e["key"], {}), when(e["slot"])
        if st.get("regular") or now() > slot + LATE or st.get("fails", 0) >= 5:
            continue
        n, hooks = len(st.get("trials", [])), e.get("hooks", [])
        t0 = when(e.get("trials_from", e["slot"]))
        if n < len(hooks) and now() < slot - datetime.timedelta(hours=2):
            last = st["trials"][-1]["at"] if n else None
            due = max(t0 + gap * n, datetime.datetime.fromisoformat(last) + gap if last else t0)
            if due < slot - datetime.timedelta(hours=2):
                acts.append((due, 1, "trial", e))
        acts.append((slot, 0, "regular", e))
    return min(acts, key=lambda a: a[:2]) if acts else None


def step(kind, e, done):
    st = done.setdefault(e["key"], {"trials": []})
    known = {t["id"] for t in st["trials"]}
    if e.get("files"):                     # carousel: no trials, one post at the slot
        pid = already(e["caption"], known) or publish_carousel(e["files"], e["caption"])
        st["regular"] = {"id": pid, "at": now().isoformat(timespec="seconds")}
        return log("published carousel", e["key"], pid)
    src = ROOT / e["file"]
    if kind == "trial":
        i = len(st["trials"]); hook = e["hooks"][i]; cap = caption(e, hook)
        pid = already(cap, known)
        if not pid:
            out = bot.build_spec(str(src), bot.variant_specs(e["key"], len(e["hooks"]))[i], hook,
                                 bot.WORK / f"{e['key']}_t{i + 1}.mp4")
            pid = publish(out, cap, True)
        st["trials"].append({"id": pid, "hook": hook, "at": now().isoformat(timespec="seconds")})
        posted = bot.load_state()
        posted.append({"source": e["key"], "variant": f"plan-{i + 1}", "posted_id": pid, "hook": hook,
                       "at": bot.utcnow().replace(tzinfo=None).isoformat(timespec="seconds")})
        bot.STATE_F.write_text(json.dumps(posted, ensure_ascii=False, indent=1))
    else:
        hook = winner(e, st); cap = caption(e, hook)
        pid = already(cap, known)
        if not pid:
            pid = publish(build_regular(src, hook, bot.WORK / f"{e['key']}_main.mp4"), cap, False)
        st["regular"] = {"id": pid, "hook": hook, "at": now().isoformat(timespec="seconds")}
        proc = bot.load_json(bot.PROC_F, []) + [pid]      # the old burst must not copy this reel
        bot.PROC_F.write_text(json.dumps(proc[-200:], indent=1))
    log("published", kind, e["key"], pid, "|", hook)


def main():
    while True:
        plan = json.loads(PLAN.read_text(encoding="utf-8"))
        done = bot.load_json(DONE, {})
        a = next_action(plan, done)
        if not a:
            return log("nothing planned")
        wait = (a[0] - now()).total_seconds()
        if time.time() + wait > END:
            return log("next:", a[2], a[3]["key"], a[0].isoformat(timespec="minutes"), "- a later run takes it")
        if wait > 0:
            log("sleeping", int(wait // 60), "min until", a[2], a[3]["key"]); time.sleep(wait)
        try:
            step(a[2], a[3], done)
        except Exception as x:
            log("FAILED", a[2], a[3]["key"], x)
            st = done.setdefault(a[3]["key"], {"trials": []}); st["fails"] = st.get("fails", 0) + 1
            time.sleep(120)
        DONE.write_text(json.dumps(done, ensure_ascii=False, indent=1))
        save(f"plan: {a[2]} {a[3]['key']}")


if __name__ == "__main__":
    if "--preview" in sys.argv:
        e = next(x for x in json.loads(PLAN.read_text(encoding="utf-8")) if x["key"] == sys.argv[-1])
        for i, s in enumerate(bot.variant_specs(e["key"], len(e["hooks"]))):
            bot.build_spec(str(ROOT / e["file"]), s, e["hooks"][i], bot.WORK / f"{e['key']}_t{i + 1}.mp4")
        build_regular(ROOT / e["file"], e["hooks"][0], bot.WORK / f"{e['key']}_main.mp4")
    else:
        main()
