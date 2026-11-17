"""Guide follow-up + lead capture for @mohad_darwish (stdlib only, runs hourly on GitHub Actions).

1. 18-23h after someone received the BMC guide (and while Instagram's 24h window is open),
   send ONE follow-up asking for their biggest challenge as a number 1-4.
2. When they answer, send ONE tailored tip + review offer and save them as a lead in Supabase
   (table public.mohad_leads).
Never sends the same message twice in a thread.
"""
import datetime, json, os, re, urllib.parse, urllib.request

HOST = os.environ.get("IG_GRAPH_HOST", "graph.instagram.com")
API = f"https://{HOST}/v23.0"
TOKEN, ME = os.environ["IG_TOKEN"], os.environ["IG_USER_ID"]
SB_URL = os.environ.get("SUPABASE_URL", "").split("/rest/")[0].rstrip("/")
SB_KEY = os.environ.get("SUPABASE_KEY", "")
DRY = os.environ.get("DRY_RUN") == "1"

GUIDE_MARK = "1S-OgP6QcQamLJXrKWANx5NryLAVEl6f8"          # Drive id of the guide (in the delivery DM)
FOLLOW_MARK = "ما أصعب شيء يواجهك الحين في مشروعك"
FOLLOW_DETECT = ("أصعب شيء يواجهك", "اصعب شيء يواجهك", "أصعب شي يواجهك", "اصعب شي يواجهك")  # also matches manual sends
TIP_MARK = "نصيحتي لك:"
FOLLOWUP = ("كيف وجدت الدليل؟ 🙏\n" + FOLLOW_MARK + "؟\n"
            "١) الفكرة\n٢) التمويل\n٣) أول عملاء\n٤) التسعير والربح\n"
            "رد برقم وأرسل لك نصيحة تخصك.")
CHALLENGES = {
    "1": ("الفكرة", "اختبر الفكرة قبل ما تصرف ريال: اكتب في سطر واحد من عميلك بالتحديد وأي مشكلة تحلها له، "
                    "وكلّم ٥ أشخاص منهم هذا الأسبوع واسألهم كيف يحلونها اليوم وكم يدفعون. إذا ما أحد يدفع حالياً لحلها، عدّل الفكرة قبل ما تبدأ."),
    "2": ("التمويل", "ابدأ بأصغر نسخة تقدر تبيعها بدون رأس مال كبير: استأجر بدل ما تشتري، واطلب حجز أو دفعة مقدمة من أول العملاء. "
                     "أول ريال يدفعه عميل هو أقوى دليل تقدّمه لأي ممول بعدين."),
    "3": ("أول عملاء", "لا تبدأ بالإعلانات. اكتب أسماء ١٠ أشخاص يعانون المشكلة وتواصل معهم مباشرة بعرض واضح وسعر خاص لأول ٥ عملاء. "
                       "العملاء الأوائل يجون من العلاقات والتوصيات قبل الإعلان."),
    "4": ("التسعير والربح", "احسب تكلفة الوحدة كاملة (المواد + وقتك + الإيجار + التوصيل)، ثم سعّر حسب قيمة النتيجة عند العميل لا حسب المنافس. "
                            "جرّب ٣ باقات: أساسية ومتوسطة وكاملة، وأغلب الناس يختارون الوسطى."),
}
CTA = "\n\nوإذا تبي أراجع لك مخطط مشروعك، عبّي القالب اللي في الدليل وأرسله لي هنا 👍"
THANKS = "شكراً على ردك 🙏 وصلتني ملاحظتك، وبتساعدني أجهز محتوى يفيدك." + CTA
KEYWORDS = {"1": ["فكر"], "2": ["تمويل", "فلوس", "رأس مال", "راس مال", "ميزانية"],
            "3": ["عملاء", "زباين", "زبائن", "عميل", "تسويق"], "4": ["تسعير", "سعر", "ربح", "أرباح", "تكلف"]}


def api(method, path, body=None, **params):
    params["access_token"] = TOKEN
    url = f"{API}/{path}?{urllib.parse.urlencode(params)}"
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={"Content-Type": "application/json"})
    try:
        return json.load(urllib.request.urlopen(req, timeout=60))
    except urllib.error.HTTPError as e:
        raise RuntimeError(e.read().decode()[:300])


def ts(s):
    return datetime.datetime.strptime(s[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=datetime.timezone.utc)


def choice_of(text):
    t = (text or "").translate(str.maketrans("١٢٣٤۱۲۳۴", "12341234"))
    m = re.search(r"[1-4]", t)
    if m:
        return m.group(0)
    for k, words in KEYWORDS.items():
        if any(w in t for w in words):
            return k
    return None


def save_lead(row):
    if not (SB_URL and SB_KEY) or DRY:
        return print("lead:", row)
    h = {"apikey": SB_KEY, "Content-Type": "application/json", "Prefer": "resolution=merge-duplicates"}
    if not SB_KEY.startswith("sb_"):
        h["Authorization"] = f"Bearer {SB_KEY}"
    row["updated_at"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
    req = urllib.request.Request(f"{SB_URL}/rest/v1/mohad_leads", data=json.dumps([row]).encode(),
                                 headers=h, method="POST")
    try:
        urllib.request.urlopen(req, timeout=60)
    except urllib.error.HTTPError as e:
        print("supabase error", e.code, e.read().decode()[:200])


def send(uid, text):
    if DRY:
        return print("DRY send to", uid, "|", text[:60])
    api("POST", f"{ME}/messages", body={"recipient": {"id": uid}, "message": {"text": text}})


now = datetime.datetime.now(datetime.timezone.utc)
convs = api("GET", f"{ME}/conversations", platform="instagram", limit=40,
            fields="updated_time,participants").get("data", [])
sent = 0
for c in convs:
    if now - ts(c["updated_time"]) > datetime.timedelta(hours=24):
        continue  # outside Instagram's 24h window: nothing can be sent
    people = [p for p in c.get("participants", {}).get("data", []) if p["id"] != ME and p.get("username") != "mohad_darwish"]
    if len(people) != 1:
        continue  # skip groups
    other = people[0]
    try:
        msgs = api("GET", f"{c['id']}/messages", fields="message,from,created_time", limit=25).get("data", [])
    except Exception as e:
        print("FAILED reading", other.get("username"), e); continue
    msgs = sorted(msgs, key=lambda m: m["created_time"])
    mine = lambda m: m["from"]["id"] != other["id"]
    theirs = [m for m in msgs if not mine(m)]
    if not theirs:
        continue
    last_theirs = ts(theirs[-1]["created_time"])
    if now - last_theirs > datetime.timedelta(hours=23, minutes=30):
        continue
    guide = next((m for m in msgs if mine(m) and GUIDE_MARK in (m.get("message") or "")), None)
    follow = next((m for m in reversed(msgs) if mine(m) and any(d in (m.get("message") or "") for d in FOLLOW_DETECT)), None)
    tip = next((m for m in msgs if mine(m) and TIP_MARK in (m.get("message") or "") or
                (mine(m) and "وصلتني ملاحظتك" in (m.get("message") or ""))), None)
    try:
        if guide and not follow:
            age = now - ts(guide["created_time"])
            if datetime.timedelta(hours=18) <= age <= datetime.timedelta(hours=26):
                send(other["id"], FOLLOWUP); sent += 1
                save_lead({"ig_user_id": other["id"], "username": other.get("username"),
                           "guide_at": guide["created_time"], "followup_at": now.isoformat()})
                print("follow-up →", other.get("username"))
        elif follow and not tip:
            answers = [m for m in theirs if m["created_time"] > follow["created_time"] and (m.get("message") or "").strip()]
            if answers:
                text = " ".join(m["message"] for m in answers)
                k = choice_of(text)
                reply = (f"{TIP_MARK} {CHALLENGES[k][1]}" + CTA) if k else THANKS
                send(other["id"], reply); sent += 1
                save_lead({"ig_user_id": other["id"], "username": other.get("username"),
                           "followup_at": follow["created_time"], "challenge": CHALLENGES[k][0] if k else None,
                           "answer": text[:1000], "answered_at": answers[-1]["created_time"],
                           "wants_review": "مخطط" in text})
                print("lead →", other.get("username"), k)
    except Exception as e:
        print("FAILED", other.get("username"), e)
    if sent >= 30:
        break
print("done, messages sent:", sent)
