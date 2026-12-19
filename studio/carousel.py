"""Renders studio/carousels.json to media/carousel/KEY_n.jpg (1080x1350). python studio/carousel.py [KEY]"""
import json, pathlib, sys
from playwright.sync_api import sync_playwright
sys.path.insert(0, str(pathlib.Path(__file__).parent)); import art
R = pathlib.Path(__file__).resolve().parent.parent
import base64; F = base64.b64encode((R/"fonts/IBMPlexSansArabic-Bold.ttf").read_bytes()).decode()
CSS = """@font-face{font-family:Plex;src:url(data:font/ttf;base64,%s)}*{box-sizing:border-box;margin:0}
body{width:1080px;height:1350px;direction:rtl;font-family:Plex;color:#2A1B18;background:#F0EBE0;position:relative;overflow:hidden}
body.dark{background:#5C1A27;color:#FBF7EE}.hd{position:absolute;top:64px;right:72px;left:72px;display:flex;align-items:center;gap:20px;font-size:32px}
.hd b{background:#5C1A27;color:#CDB48A;font:500 36px Georgia,serif;width:84px;height:84px;display:grid;place-items:center}.dark .hd b{background:#FBF7EE;color:#5C1A27}
.hd i{flex:1;height:2px;background:#B89B6A;opacity:.6}.m{position:absolute;top:186px;bottom:120px;right:72px;left:72px;display:flex;flex-direction:column;justify-content:center;gap:40px}
svg{width:100%%;height:470px;display:block}h1{font-size:100px;line-height:1.32;text-wrap:balance}h2{font-size:82px;line-height:1.32;color:#5C1A27;text-wrap:balance}.dark h2{color:#FBF7EE}
p{font-size:46px;line-height:1.6;text-wrap:pretty}.ex{background:#FBF7EE;border-right:12px solid #5C1A27;padding:26px 34px;font-size:43px;line-height:1.55}.dark .ex{background:#3E0F1A;border-color:#B89B6A}
em{font-style:normal;color:#A07A3C}.dark em{color:#CDB48A}.ft{position:absolute;bottom:56px;right:72px;left:72px;display:flex;justify-content:space-between;font-size:30px;color:#8A7358}.dark .ft{color:#CDB48A}""" % F
def page(s):
    a = getattr(art, s["art"])() if s.get("art") else ""
    if s.get("cover") or s.get("end"):      # burgundy shapes would vanish on the burgundy page
        a = a.replace(art.B, "#A8485A")
        if s["art"] == "ladder": a = a.replace(art.K, art.I)
    t = "h1" if s.get("cover") else "h2"
    return f"""<html><style>{CSS}</style><body class="{'dark' if s.get('cover') or s.get('end') else ''}"><div class=hd><b>MD</b><span>محمد درويش</span><i></i></div>
<div class=m><svg viewBox="0 0 600 420"><defs><filter id=sh x=-20% y=-20% width=140% height=150%><feDropShadow dx=0 dy=7 stdDeviation=6 flood-color=#1b0a08 flood-opacity=.3 /></filter></defs>{a}</svg>
<{t}>{s['t']}</{t}>{f"<p>{s['b']}</p>" if s.get('b') else ''}{f"<div class=ex>{s['x']}</div>" if s.get('x') else ''}</div>
<div class=ft><span dir=ltr>@mohad_darwish</span><span>{'اسحب ←' if s.get('cover') else ''}</span></div></body></html>"""
def main():
    data = json.loads((R/"studio/carousels.json").read_text()); only = sys.argv[1:]
    out = R/"media/carousel"; out.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1080, "height": 1350})
        for k, slides in data.items():
            if only and k not in only: continue
            for i, s in enumerate(slides, 1):
                pg.set_content(page(s)); pg.evaluate("document.fonts.ready")
                h = pg.evaluate("(()=>{const m=document.querySelector('.m');return m.scrollHeight-m.clientHeight})()")
                if h > 0: print("OVERFLOW", k, i, h)
                pg.screenshot(path=str(out/f"{k}_{i}.jpg"), type="jpeg", quality=93)
        b.close()
main()
