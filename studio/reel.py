"""Voice + spec -> finished reel.  python studio/reel.py R23 [--still]
studio/reels/KEY.json: {series, script, scenes:[{at, title, art|img, n:[from,to], unit, sub}]}   "at" = words of the script that start the scene
studio/voice/KEY.mp3 : cloned voice. Without it, a silent draft with estimated timing is built (work/KEY_draft.mp4).
Word timing is free: an open CTC model (sherpa-onnx, omnilingual 300M) hears the voice and the known script is laid over it."""
import base64, difflib, json, pathlib, re, subprocess, sys, tempfile
R = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(R/"studio")); import art
from playwright.sync_api import sync_playwright
ASR = pathlib.Path("/home/claude/asr/m")     # sherpa-onnx-omnilingual-asr-1600-languages-300M-ctc-int8 (k2-fsa/sherpa-onnx, release asr-models)
FPS, TAIL = 30, .7
norm = lambda s: re.sub(r"[^\u0621-\u064A]", "", s).translate(str.maketrans("أإآةى", "اااهي"))

def words_est(ws):
    t, out = .15, []
    for w in ws:
        d = .07 * len(norm(w)) + .12; out.append([w, t, t + d]); t += d + (.45 if re.search("[.؟!…]$", w) else .18 if re.search("[،:]$", w) else .03)
    return out, t

def words_heard(ws, mp3):
    import sherpa_onnx, numpy as np
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(mp3), "-f", "f32le", "-ac", "1", "-ar", "16000", "-"], capture_output=True, check=True).stdout
    x = np.frombuffer(raw, np.float32); dur = len(x) / 16000
    d = next(ASR.glob("*")); r = sherpa_onnx.OfflineRecognizer.from_omnilingual_asr_ctc(model=str(d/"model.int8.onnx"), tokens=str(d/"tokens.txt"), num_threads=2)
    s = r.create_stream(); s.accept_waveform(16000, x); r.decode_stream(s)
    heard = [(norm(c), t) for c, t in zip(s.result.tokens, s.result.timestamps) if norm(c)]
    chars = [(c, i) for i, w in enumerate(ws) for c in norm(w)]
    sm = difflib.SequenceMatcher(None, [c for c, _ in chars], [c for c, _ in heard], autojunk=False)
    at = {}
    for b in sm.get_matching_blocks():
        for k in range(b.size): at[b.a + k] = heard[b.b + k][1]
    print(f"aligned {len(at)}/{len(chars)} letters of the script")
    xs = sorted(at); ts = np.interp(range(len(chars) + 1), xs + [len(chars)], [at[i] for i in xs] + [dur - .1])
    out, p = [], 0
    for w in ws:
        n = len(norm(w)); out.append([w, float(ts[p]), float(ts[min(p + n, len(chars))])]); p += n
    return out, dur

F = base64.b64encode((R/"fonts/IBMPlexSansArabic-Bold.ttf").read_bytes()).decode()
CSS = """@font-face{font-family:Plex;src:url(data:font/ttf;base64,%s)}*{box-sizing:border-box;margin:0}
body{width:1080px;height:1920px;direction:rtl;font-family:Plex;color:#2A1B18;background:#F0EBE0;position:relative;overflow:hidden}
.hd{position:absolute;top:136px;right:72px;left:72px;display:flex;gap:20px;align-items:center;font-size:38px;line-height:1.2}.hd b{background:#5C1A27;color:#CDB48A;font:500 40px Georgia,serif;width:94px;height:94px;display:grid;place-items:center}.hd small{display:block;font-size:27px;color:#8A7358}
.ti{position:absolute;top:268px;left:0;right:0;text-align:center}.ti span{display:inline-block;background:#5C1A27;color:#FBF7EE;font-size:62px;line-height:1.3;padding:14px 40px;border-bottom:7px solid #B89B6A}
.st{position:absolute;top:430px;left:60px;right:60px;height:900px;background:#DACBAF;border:3px solid #CDB48A;overflow:hidden}
.st .bg{position:absolute;border-radius:50%%;background:#F0EBE0;opacity:.32}.sc{position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:6px}
.sc svg{width:860px;height:560px;overflow:visible}.sc.solo svg{width:930px;height:700px}.sc img{position:absolute;inset:0;width:100%%;height:100%%;object-fit:cover}
.n{font-size:170px;line-height:1.15;color:#5C1A27;display:flex;gap:22px;align-items:baseline}.n i{font-style:normal;font-size:66px;color:#7E5A22}.sub{font-size:50px;line-height:1.35;text-align:center;color:#2A1B18;padding:0 50px}
.ex{position:absolute;bottom:16px;left:24px;font-size:27px;color:#5E4A34}
.cap{position:absolute;top:1362px;left:60px;right:60px;min-height:150px;background:#FBF7EE;border-block:3px solid #CDB48A;display:flex;flex-wrap:wrap;gap:4px 18px;align-items:center;justify-content:center;padding:18px;font-size:60px;line-height:1.4}
.cap span{padding:0 10px;border-bottom:6px solid transparent}.cap .on{background:#E6DBC4;color:#5C1A27;border-color:#B89B6A}""" % F
JS = """const ease=x=>{x=Math.min(1,Math.max(0,x));return 1-Math.pow(1-x,3)},back=x=>{x=Math.min(1,Math.max(0,x));const c=1.5;return 1+(c+1)*Math.pow(x-1,3)+c*Math.pow(x-1,2)};
const ar=n=>n.toLocaleString('ar-EG',{maximumFractionDigits:0});let cur=-1,cl=-1;
function seek(t){let i=S.length-1;while(i>0&&t<S[i].t)i--;const s=S[i],u=t-s.t;
 document.querySelectorAll('.sc').forEach((e,k)=>{const p=k==i?1:(k==i-1?1-ease(u/.22):0);e.style.opacity=k==i?ease((u-(i?.06:-1))/.22):p;e.style.visibility=p?'visible':'hidden'});
 const e=document.querySelectorAll('.sc')[i],v=e.querySelector('svg,img'),q=i?back(u/.5):1;v.style.transform=v.tagName=='IMG'?`scale(${1.02+u*.012})`:`translateY(${(1-q)*90+Math.sin(t*1.7)*6}px) scale(${(.82+.18*q)*(1+u*.006)})`;
 e.querySelectorAll('.steam').forEach(x=>{x.style.opacity=.6+.4*Math.sin(t*3);x.style.transform=`translateY(${-8*Math.sin(t*2)}px)`});
 e.querySelectorAll('.swing').forEach(x=>{x.style.transformOrigin='394px 60px';x.style.transform=`rotate(${9*Math.sin(u*4)*Math.exp(-u*.6)}deg)`});
 e.querySelectorAll('.fly').forEach(x=>{const k=+x.style.getPropertyValue('--i');x.style.transform=`translate(${(k-2)*70*ease(u/1.2)}px,${Math.sin(t*2+k)*16}px)`});
 const n=e.querySelector('.n b');if(n)n.textContent=ar(Math.round(s.n[0]+(s.n[1]-s.n[0])*ease((u-.1)/.9)));
 if(cur!=i){document.querySelector('.ti span').textContent=s.title;cur=i}document.querySelector('.ti').style.transform=`scale(${i?.9+.1*back(u/.35):1})`;
 document.querySelectorAll('.bg').forEach((b,k)=>b.style.transform=`translate(${Math.sin(t*.4+k*2)*40}px,${Math.cos(t*.3+k)*40}px)`);
 let l=L.length-1;while(l>0&&t<L[l][0][1]-.06)l--;const c=document.querySelector('.cap');if(cl!=l){c.innerHTML=L[l].map(w=>`<span>${w[0]}</span>`).join('');cl=l}
 [...c.children].forEach((x,k)=>x.className=t>=L[l][k][1]&&(k==L[l].length-1||t<L[l][k+1][1])?'on':'')}"""

def build(key, still=False):
    sp = json.loads((R/f"studio/reels/{key}.json").read_text()); ws = sp["script"].split(); mp3 = R/f"studio/voice/{key}.mp3"
    wj = R/f"studio/voice/{key}.words.json"          # ElevenLabs word times, when the voice came with them
    if mp3.exists() and wj.exists():
        ev = [w for w in json.loads(wj.read_text()) if not w["text"].startswith("[") and not w["text"].endswith("]")]
        assert len(ev) == len(ws), f"{key}: {len(ev)} voice words vs {len(ws)} script words"
        words = [[w, e["start"], e["end"]] for w, e in zip(ws, ev)]
        dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(mp3)], capture_output=True, text=True).stdout)
    else:
        words, dur = words_heard(ws, mp3) if mp3.exists() else words_est(ws)
    total = dur + TAIL; lines, buf = [], []
    for w in words:
        buf.append(w)
        if len(buf) == 4 or re.search("[.؟!…،:]$", w[0]): lines.append(buf); buf = []
    if buf: lines.append(buf)
    flat = [norm(w) for w in ws]; pos = 0
    for i, s in enumerate(sp["scenes"]):
        q = [norm(x) for x in s["at"].split()]
        k = next((j for j in range(pos, len(flat)) if flat[j:j + len(q)] == q), None)
        assert k is not None, f"{key}: scene words not in the script: {s['at']}"
        s["t"] = 0 if i == 0 else max(0, words[k][1] - .08); pos = k + 1
    h = ""
    for s in sp["scenes"]:
        pic = f'<img src="data:image/png;base64,{base64.b64encode((R/s["img"]).read_bytes()).decode()}">' if s.get("img") else \
              f'<svg viewBox="0 0 600 420">{getattr(art, s["art"])()}</svg>'
        h += f'<div class="sc {"" if s.get("n") or s.get("sub") else "solo"}">{pic}' + (f'<div class=n><b></b><i>{s.get("unit","")}</i></div>' if s.get("n") else "") + (f'<div class=sub>{s["sub"]}</div>' if s.get("sub") else "") + "</div>"
    doc = f"""<html><style>{CSS}</style><body><svg width=0 height=0 style="position:absolute"><filter id=sh x=-20% y=-20% width=140% height=150%><feDropShadow dx=0 dy=6 stdDeviation=5 flood-color=#1b0a08 flood-opacity=.28 /></filter></svg>
<div class=hd><b>MD</b><div>{sp['series']}<small>مع محمد درويش</small></div></div><div class=ti><span></span></div><div class=st><div class=bg style="width:620px;height:620px;top:-160px;right:-180px"></div><div class=bg style="width:520px;height:520px;bottom:-140px;left:-120px"></div>{h}{'<div class=ex>مثال توضيحي</div>' if sp.get('example') else ''}</div><div class=cap></div>
<script>const S={json.dumps(sp['scenes'], ensure_ascii=False)},L={json.dumps(lines, ensure_ascii=False)};{JS}</script></body></html>"""
    (R/"work").mkdir(exist_ok=True)
    with sync_playwright() as p:
        b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1080, "height": 1920}); pg.set_content(doc); pg.evaluate("document.fonts.ready")
        if still:
            for i, s in enumerate(sp["scenes"]):
                e = sp["scenes"][i + 1]["t"] if i + 1 < len(sp["scenes"]) else total
                pg.evaluate(f"seek({max(s['t'], e - .15)})"); pg.screenshot(path=str(R/f"work/{key}_s{i}.jpg"), type="jpeg", quality=80)
            print(key, "seconds", round(total, 1), "scenes", [round(s["t"], 1) for s in sp["scenes"]]); b.close(); return
        out = R/(f"media/plan/{key}.mp4" if mp3.exists() else f"work/{key}_draft.mp4"); out.parent.mkdir(exist_ok=True)
        snd = ["-i", str(mp3), "-af", f"highpass=f=70,loudnorm=I=-15:TP=-1.5:LRA=9,apad=pad_dur={TAIL}", "-c:a", "aac", "-b:a", "192k"] if mp3.exists() else []
        ff = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "image2pipe", "-c:v", "mjpeg", "-r", str(FPS), "-i", "-", *snd, "-t", f"{total:.2f}", "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out)], stdin=subprocess.PIPE)
        for f in range(int(total * FPS)):
            pg.evaluate(f"seek({f / FPS})"); ff.stdin.write(pg.screenshot(type="jpeg", quality=92))
        ff.stdin.close(); ff.wait(); b.close(); print("built", out, round(total, 1), "s")

if __name__ == "__main__":
    for k in [a for a in sys.argv[1:] if not a.startswith("--")]: build(k, "--still" in sys.argv)
