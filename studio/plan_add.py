"""Adds finished reels to plan.json.  python studio/plan_add.py R23 [--trials "2026-12-22 17:30"]"""
import datetime, json, pathlib, sys
R = pathlib.Path(__file__).resolve().parent.parent
FOOT = "\n\n💬 اكتب «{k}» وأرسل لك دليل مخطط العمل مجاناً (لازم تكون متابع عشان توصلك الرسالة).\n📩 أرسله لصاحبك اللي يفكر يفتح مشروع.\n\n@devbankofficial @riyadaom @batinahn_invest\n\n"
a = sys.argv[1:]; at = a[a.index("--trials") + 1] if "--trials" in a else None
plan = json.loads((R/"plan.json").read_text())
for k in [x for x in a if x[0] == "R"]:
    s = json.loads((R/f"studio/reels/{k}.json").read_text()); f = f"media/plan/{k}.mp4"
    assert (R/f).exists(), f + " is not built yet"; assert len(s["tags"].split()) <= 5
    day = datetime.datetime.strptime(s["slot"], "%Y-%m-%d %H:%M") - datetime.timedelta(days=1)
    plan = [e for e in plan if e["key"] != k] + [dict(key=k, slot=s["slot"], trials_from=at or day.strftime("%Y-%m-%d 12:30"), file=f, hooks=s["hooks"], caption=s["caption"] + FOOT.format(k=s["keyword"]) + s["tags"])]
plan.sort(key=lambda e: e["slot"])
(R/"plan.json").write_text(json.dumps(plan, ensure_ascii=False, indent=1)); print([e["key"] for e in plan])
