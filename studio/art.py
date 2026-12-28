"""Small paper-cut SVG library in the brand palette. Every drawing is centred on a 600x420 board."""
B, D, G, I, C, K = "#5C1A27", "#3E0F1A", "#B89B6A", "#FBF7EE", "#EADFCB", "#2A1B18"
W = "#A8604A"
def _r(x, y, w, h, f, r=10, e=""): return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{f}" {e}/>'
def _c(x, y, r, f, e=""): return f'<circle cx="{x}" cy="{y}" r="{r}" fill="{f}" {e}/>'
def _p(d, f="none", e=""): return f'<path d="{d}" fill="{f}" {e}/>'
def _t(x, y, s, size=40, f=B, a="middle"): return f'<text x="{x}" y="{y}" font-size="{size}" fill="{f}" text-anchor="{a}" font-family="Plex" direction="rtl">{s}</text>'
def g(*a): return '<g filter="url(#sh)">' + "".join(a) + "</g>"
def line(d, c=B, w=10): return _p(d, "none", f'stroke="{c}" stroke-width="{w}" stroke-linecap="round" stroke-linejoin="round"')
def coin(x, y, r=38): return g(_c(x, y, r, G), _c(x, y, r * .74, "#CDB48A")) 
def man(x, y, s=1.0, cap=B, robe=I):
    """Omani man: collarless dishdasha, farrokha tassel, kumma."""
    return f'<g transform="translate({x},{y}) scale({s})">' + g(
        _p("M-62 190 Q-66 60 -34 42 L34 42 Q66 60 62 190 Z", robe), ) + g(_c(0, 0, 40, "#B97F5B")) + \
        _p("M-40 4 Q-38 44 0 46 Q38 44 40 4 Q30 26 0 26 Q-30 26 -40 4Z", K) + \
        g(_p("M-42 -8 L-38 -44 Q0 -60 38 -44 L42 -8 Q0 -20 -42 -8Z", cap), line("M-34 -28 Q0 -40 34 -28", G, 4)) + \
        _c(-14, 4, 4, K) + _c(14, 4, 4, K) + line("M10 48 L14 92", G, 5) + _c(14, 98, 6, B) + "</g>"
def shop():
    return g(_r(110, 120, 380, 250, C)) + g(_r(140, 220, 130, 110, B), _r(330, 210, 110, 160, D)) + _c(425, 292, 7, G) + \
        g("".join(_p(f"M{90+i*60} 90 h60 v70 a30 30 0 0 1 -60 0z", B if i % 2 == 0 else I) for i in range(7))) + g(_r(80, 72, 440, 26, G, 6))
def bill():
    return g(_p("M180 40 H420 V380 l-24 -18 -24 18 -24 -18 -24 18 -24 -18 -24 18 -24 -18 -24 18 -24 -18 -24 18Z", I)) + \
        "".join(_r(330 - w, 92 + i * 48, w + 60, 14, G if i % 2 else B, 7) + _r(206, 92 + i * 48, 44, 14, C, 7) for i, w in enumerate([70, 40, 90, 55])) + \
        g(_r(206, 296, 188, 42, B)) 
def split():
    return g(_c(300, 205, 150, B)) + g(_p("M300 205 L300 55 A150 150 0 0 1 430 280 Z", G, 'transform="translate(26,-12)"')) + _c(250, 225, 0, I)
def breakeven():
    return g(_r(90, 50, 420, 320, I)) + line("M130 320 H470 M130 320 V90", K, 6) + line("M130 240 H470", G, 10) + line("M130 320 L460 100", B, 12) + g(_c(250, 240, 24, B), _c(250, 240, 12, I))
def clock():
    return g(_c(300, 210, 160, B)) + g(_c(300, 210, 130, I)) + "".join(_r(296, 94, 8, 24, G, 4, f'transform="rotate({a} 300 210)"') for a in range(0, 360, 30)) + line("M300 210 V130 M300 210 L360 240", B, 12) + _c(300, 210, 12, K)
def calendar(marks=(3, 9, 10)):
    s = g(_r(130, 70, 340, 310, I, 16)) + g(_r(130, 70, 340, 74, B, 16)) + _r(200, 44, 16, 50, G, 8) + _r(384, 44, 16, 50, G, 8)
    for i in range(15): s += _r(158 + i % 5 * 60, 166 + i // 5 * 68, 44, 50, G if i in marks else C, 8)
    return s
def pencil():
    s = g(_r(160, 40, 280, 340, I, 14))
    for i in range(5): s += g(_r(370, 80 + i * 56, 34, 34, B if i < 3 else C, 8)) + _r(200, 90 + i * 56, 150, 14, G if i < 3 else C, 7) + (line(f"M378 {98+i*56} l8 9 14 -18", I, 6) if i < 3 else "")
    return s + g(_p("M110 330 L230 210 L262 242 L142 362 L100 372Z", B), _p("M110 330 L142 362 L100 372Z", C))
def talk():
    return man(170, 190, .95) + man(440, 190, .95, G) + g(_p("M230 60 h150 a24 24 0 0 1 24 24 v40 a24 24 0 0 1 -24 24 h-90 l-34 34 v-34 h-26 a24 24 0 0 1 -24 -24 v-40 a24 24 0 0 1 24 -24z", B)) + _t(305, 124, "؟", 70, I)
def week():
    return g(_r(60, 150, 480, 130, I, 18)) + "".join(_c(490 - i * 64, 215, 24, B if i == 5 else C) for i in range(7)) + line("M480 110 H190 M214 84 l-28 26 28 26", G, 10) + g(_c(170, 215, 34, B), _c(170, 215, 14, G))
def tool():
    return man(300, 180, 1.05) + g(_r(400, 250, 120, 90, B), _r(440, 232, 40, 22, G, 8)) + g(_r(80, 250, 120, 90, G), line("M110 295 h60", I, 10))
def cash():
    return g(_r(150, 130, 320, 170, G, 14, 'transform="rotate(6 310 215)"')) + g(_r(130, 130, 320, 170, B, 14, 'transform="rotate(-5 290 215)"')) + g(_c(290, 215, 52, I)) + _t(290, 231, "ريال", 44) 
def mad():
    return g(_p("M330 40 L180 230 H280 L240 380 L420 170 H312 Z", B)) + line("M120 120 l40 30 M110 250 h50 M480 100 l-34 34 M500 290 l-50 -16", G, 10)
def group():
    return man(150, 200, .85, G) + man(450, 200, .85, G) + man(300, 170, 1.05)
def seat():
    return g(_r(120, 120, 360, 180, B, 18)) + _c(120, 210, 24, C) + _c(480, 210, 24, C) + line("M380 136 V284", I, 5) + _t(252, 205, "مكانك محجوز", 36, I) + _t(252, 258, "٥ ريال", 40, G)
def magnify():
    return g(_r(130, 70, 300, 70, I, 35)) + _r(170, 98, 170, 14, C, 7) + g(_r(130, 170, 60, 170, C), _r(210, 230, 60, 110, G), _r(290, 190, 60, 150, B)) + g(_p("M446 290 l72 72 -24 24 -72 -72z", K)) + g(_c(410, 260, 74, G), _c(410, 260, 54, I))
def price():
    return g(_r(190, 30, 220, 360, K, 30)) + g(_r(206, 56, 188, 308, I, 14)) + g(_r(222, 74, 156, 140, C, 12)) + g(_p("M270 110 h60 l14 80 h-88z", B), _r(262, 98, 76, 16, G, 6)) + _r(262, 232, 116, 14, G, 7) + g(_r(222, 290, 156, 50, B, 25)) + _t(300, 326, "اطلب", 30, I)
def ladder():
    return "".join(g(_r(400 - i * 100, 280 - i * 70, 90, 100 + i * 70, [C, G, B][i], 10)) for i in range(3)) + _t(445, 264, "كلام", 34, K) + _t(345, 194, "فعل", 34, K) + _t(245, 124, "دفع", 38, B)
def moon():
    return g(_p("M360 50 A160 160 0 1 0 450 300 A130 130 0 0 1 360 50Z", G)) + g(_p("M440 90 l12 30 32 2 -25 20 8 31 -27 -17 -27 17 8 -31 -25 -20 32 -2z", B))
def box(n=1):
    s = g(_p("M170 170 L300 110 L430 170 V320 L300 384 L170 320Z", C)) + _p("M300 232 V384 L430 320 V170Z", G) + line("M170 170 L300 232 L430 170", B, 8)
    return s + g(_p("M232 140 L364 200 V250 L340 240 V212 L210 152Z", B))
def stack():
    e = lambda y: g(f'<ellipse cx="300" cy="{y}" rx="100" ry="34" fill="{G}"/>', f'<ellipse cx="300" cy="{y-8}" rx="100" ry="34" fill="#CDB48A"/>')
    return "".join(e(350 - i * 34) for i in range(5)) + g(_r(130, 50, 340, 80, B, 16)) + _t(300, 106, "ربح القطعة", 46, I)
def limit():
    return g(_r(130, 80, 340, 220, I, 18)) + g(_r(110, 60, 380, 60, B, 12)) + _t(300, 104, "اكتمل الحجز", 40, I) + "".join(g(_r(170 + i * 92, 160, 76, 76, G if i < 3 else C, 12)) for i in range(3)) + line("M190 300 V380 M410 300 V380", G, 14)
def truck():
    return g(_r(90, 130, 260, 170, B, 14)) + g(_p("M360 180 h80 l60 70 v50 h-140z", G)) + _p("M385 202 h44 l34 44 h-78z", I) + g(_c(170, 310, 38, K), _c(170, 310, 16, C), _c(420, 310, 38, K), _c(420, 310, 16, C))
def two():
    return box_at(160, .62) + box_at(440, .62) + line("M250 210 h90 M318 184 l28 26 -28 26", G, 12)
def box_at(x, s): return f'<g transform="translate({x-300*s},{215-245*s}) scale({s})">{box()}</g>'
def save():
    return g(_p("M200 50 H400 V380 L300 300 L200 380Z", B)) + g(_c(300, 170, 50, G)) + line("M278 170 l16 18 30 -36", I, 12)
# ---- reels
def steam(x, y): return f'<g class="steam">' + line(f"M{x-34} {y} q-18 -26 0 -50 q16 -24 0 -46 M{x+34} {y} q-18 -26 0 -50 q16 -24 0 -46", G, 8) + "</g>"
def karak(): return steam(300, 140) + g(_p("M196 160 H404 L374 372 Q300 392 226 372Z", "#B5713F"), _p("M196 160 H404 L399 196 H201Z", I)) + g(_p("M206 232 H394 L383 312 H217Z", B)) + _t(300, 290, "كرك", 50, I)
def karak_bread(): return f'<g transform="translate(-110,20) scale(.92)">{karak()}</g>' + g(_p("M350 300 a100 100 0 0 1 200 0 z", "#D9A860")) + g(_r(338, 300, 224, 26, B, 13)) + line("M400 250 l24 18 M450 232 l20 24 M500 252 l14 20", "#B5713F", 7)
def karak_stall(): return shop() + '<g transform="translate(108,176) scale(.32)">' + karak() + "</g>"
def table(x, y, s=1): return f'<g transform="translate({x},{y}) scale({s})">' + g(_r(-70, 0, 140, 18, B, 8), _r(-8, 18, 16, 70, D, 4)) + g(_r(-120, 30, 34, 60, G, 8), _r(86, 30, 34, 60, G, 8)) + "</g>"
def empty_hall(): return g(_r(60, 40, 480, 340, C, 16)) + g(_r(90, 70, 120, 90, I, 8)) + "".join(_c(330 + i * 80, 92, 18, G) + line(f"M{330+i*80} 40 v34", K, 4) for i in range(3)) + table(190, 250) + table(420, 230, .9)
def back_door(): return g(_r(60, 40, 300, 340, C, 16)) + g(_r(150, 130, 130, 250, B, 8)) + _c(256, 260, 9, G) + f'<g transform="translate(270,150) scale(.56)">{truck()}</g>'
def lunch(): return "".join(g(_r(120 + (i % 3) * 125, 250 - (i // 3) * 85, 112, 76, [B, G, B][i % 3], 10)) + _r(140 + (i % 3) * 125, 270 - (i // 3) * 85, 72, 12, I, 6) for i in range(6)) + g(_r(90, 336, 420, 26, K, 8))
def tray(): return steam(300, 170) + g(_p("M140 290 Q300 130 460 290Z", "#E6C98F")) + "".join(_c(230 + i * 34, 258 - (i % 2) * 22, 13, W) for i in range(5)) + g('<ellipse cx="300" cy="296" rx="230" ry="36" fill="#B89B6A"/>')
def rider(): return g(_c(180, 320, 48, K), _c(180, 320, 20, C), _c(440, 320, 48, K), _c(440, 320, 20, C)) + g(_p("M170 290 H330 L370 220 H420 L452 310 H360 L336 330 H190Z", B)) + g(_r(120, 170, 120, 110, G, 12)) + '<g transform="translate(300,130) scale(.8)">' + man(0, 0) + "</g>" + line("M40 240 h60 M20 290 h70", G, 10)
def canvas(*on):
    """BMC in RTL: customer segments on the right, key partners on the left."""
    cells = dict(partners=(60, 50, 92, 220), activities=(158, 50, 92, 107), resources=(158, 163, 92, 107), value=(256, 50, 92, 220), relations=(354, 50, 92, 107), channels=(354, 163, 92, 107), segments=(452, 50, 92, 220), cost=(60, 276, 239, 84), revenue=(305, 276, 239, 84))
    names = dict(channels="القنوات", revenue="مصادر الإيرادات", cost="التكاليف", value="القيمة", segments="العملاء", partners="الشركاء", activities="الأنشطة", resources="الموارد", relations="العلاقات")
    return g(_r(44, 34, 516, 342, I, 14)) + "".join((g(_r(*c, B, 8)) if k in on else _r(*c, C, 8)) + _t(c[0] + c[2] / 2, c[1] + c[3] / 2 + 8, names[k], 30 if c[2] > 100 else 22, I if k in on else "#B7A888") for k, c in cells.items())
def canvas_channels(): return canvas("channels", "revenue")
def canvas_revenue(): return canvas("revenue")
def copier(tag="٢٩٬٥٠٠$"): return g(_r(130, 130, 340, 240, C, 16)) + g(_r(110, 90, 380, 60, B, 14)) + g(_r(160, 180, 120, 60, K, 8)) + _r(176, 196, 88, 10, G, 5) + _r(176, 216, 50, 10, G, 5) + g(_r(300, 210, 200, 26, I, 4)) + _r(160, 290, 280, 12, G, 6) + _r(160, 320, 280, 12, G, 6) + '<g class="swing">' + g(_p("M400 20 h150 a14 14 0 0 1 14 14 v52 a14 14 0 0 1 -14 14 h-150 l-34 -40z", G)) + _c(394, 60, 8, I) + _t(480, 74, tag, 34, K) + "</g>"
def copier_lease(): return copier("٩٥$ بالشهر").replace('font-size="34"', 'font-size="27"')
def papers(): return "".join(f'<g class="fly" style="--i:{i}">' + g(_r(210, 120, 150, 190, I, 8, f'transform="rotate({i*13-26} 285 215)"')) + "</g>" for i in range(5)) + "".join(_r(235, 160 + i * 30, 100, 10, G, 5, 'transform="rotate(26 285 215)"') for i in range(4))
def rent_gear(): return g(_r(70, 180, 190, 130, K, 18), _r(120, 154, 80, 34, K, 8)) + g(_c(165, 246, 46, G), _c(165, 246, 28, B)) + g(_p("M420 110 L560 320 H280Z", B)) + g(_p("M420 170 L470 320 H370Z", I)) + g(_r(170, 30, 260, 66, G, 12)) + _t(300, 78, "للإيجار", 44, K)
def perfume(): return g(_r(262, 40, 76, 60, G, 8)) + g(_r(278, 96, 44, 30, K, 4)) + g(_r(190, 122, 220, 250, B, 26)) + g(_r(220, 200, 160, 100, I, 8)) + _t(300, 264, "عطر", 48)
def two_perfumes(): return f'<g transform="translate(-75,30) scale(.85)">{perfume()}</g><g transform="translate(165,30) scale(.85)">{perfume()}</g>'
def bar(cost, profit, cut=0):
    u = 30; s = g(_r(160, 370 - cost * u, 130, cost * u, C, 10)) + _t(225, 360 - cost * u, f"تكلفة {ar(cost)}", 34, K)
    s += (_r(320, 370 - (profit + cut) * u, 130, cut * u, "none", 10, f'stroke="{W}" stroke-width="5" stroke-dasharray="12 10"') if cut else "")
    return s + g(_r(320, 370 - profit * u, 130, profit * u, B, 10)) + _t(385, 360 - (profit + cut) * u, f"ربح {ar(profit)}", 34, B) + line("M120 372 H490", K, 6)
def ar(n): return str(n).translate(str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩"))
def bar_before(): return bar(6, 4)
def bar_after(): return bar(6, 2, 2)
def gift(): return g(_r(150, 190, 300, 180, B, 10)) + g(_r(130, 140, 340, 64, D, 10)) + _r(280, 140, 40, 230, G, 0) + g(_p("M300 140 C240 40 170 80 210 130Z M300 140 C360 40 430 80 390 130Z", G))
def follow(): return man(300, 150, 1.25) + g(_r(170, 300, 260, 80, B, 40)) + _t(300, 356, "متابعة", 46, I)
# ---- week 2
def chair(empty=False):
    s = g(_r(380, 40, 150, 210, "#CDB48A", 10)) + _r(396, 56, 118, 178, "#F4EEE2", 8)
    s += g(_r(230, 330, 140, 22, K, 8), _r(290, 260, 20, 74, K, 4)) + g(_r(220, 210, 160, 56, B, 18), _r(236, 110, 128, 110, B, 18)) + g(_r(196, 196, 40, 16, K, 6), _r(364, 196, 40, 16, K, 6))
    return s + ("" if empty else '<g transform="translate(300,104) scale(.62)">' + man(0, 0) + "</g>")
def queue(n=6, gone=0): return "".join(f'<g opacity="{.25 if i < gone else 1}">' + f'<g transform="translate({90+i*84},170) scale(.5)">{man(0, 0, 1, B if i % 2 else G)}</g></g>' for i in range(n)) + chair_small()
def chair_small(): return f'<g transform="translate(430,220) scale(.45)">{chair(True)}</g>'
def queue_full(): return queue(5, 0)
def queue_less(): return queue(5, 3)
def chair_noon(): return chair(True) + g(_c(120, 110, 70, I), _c(120, 110, 56, "#F6F0E2")) + line("M120 110 V70 M120 110 H150", B, 8) + _t(120, 222, "الظهر", 34, K)
def note100(): return g(_r(120, 110, 360, 200, "#6E8F6A", 14)) + g(_r(140, 130, 320, 160, "#8EAD86", 10)) + _t(300, 236, "١٠٠", 90, I)
def split100():
    p = [(40, B, "منتج"), (30, G, "تغليف"), (30, "#6E8F6A", "إعلان")]; x, s = 80, ""
    for v, c, n in p:
        w = v * 4.4; s += g(_r(x, 150, w - 10, 130, c, 12)) + _t(x + w / 2 - 5, 210, ar(v), 54, I) + _t(x + w / 2 - 5, 262, n, 30, I); x += w
    return s
def ten():
    return "".join(g(_r(110 + (i % 5) * 80, 120 + (i // 5) * 110, 60, 80, [B, G][i % 2], 10)) + _r(122 + (i % 5) * 80, 134 + (i // 5) * 110, 36, 10, I, 5) for i in range(10)) + g(_r(80, 340, 440, 22, K, 8))
def light(): return g(_r(230, 30, 140, 360, K, 30)) + "".join(_c(300, 95 + i * 115, 44, c) + _t(300, 112 + i * 115, t, 46, K if i < 2 else I) for i, (c, t) in enumerate([("#7FA36B", "٧"), ("#E2B04A", "٣"), (W, "٠")]))
def grill():
    s = steam(300, 120) + g(_r(110, 250, 380, 60, K, 10), _r(150, 310, 20, 70, K, 4), _r(430, 310, 20, 70, K, 4)) + _r(130, 238, 340, 18, "#E0763A", 8)
    for i in range(5): s += line(f"M{140+i*70} 236 L{180+i*70} 150", "#CDB48A", 6) + g(*[_r(150 + i * 70 + k * 8, 196 - k * 18, 26, 20, "#8A3B22", 6) for k in range(3)])
    return s
def grill_drink(): return f'<g transform="translate(-60,20) scale(.85)">{grill()}</g>' + g(_r(440, 170, 80, 170, "#3E6B8A", 16)) + _r(450, 210, 60, 50, I, 6) + g(_r(456, 150, 48, 26, K, 6))
def funnel(vals=("١٠٠٠", "١٠٠", "١٠", "٣")):
    s = ""
    for i, v in enumerate(vals):
        w = 440 - i * 100; s += g(_r(300 - w / 2, 40 + i * 92, w, 78, [C, G, B, D][i], 12)) + _t(300, 92 + i * 92, v, 46, K if i < 2 else I)
    return s
def chat_wait(): return g(_r(140, 40, 320, 340, I, 26)) + g(_r(170, 80, 200, 60, C, 18)) + _t(270, 122, "بكم؟", 36, K) + g(_r(230, 170, 200, 60, B, 18)) + _t(330, 212, "السعر في الخاص", 26, I) + '<g transform="translate(220,240) scale(.42)">' + clock() + "</g>"
def price_tag_photo(): return price().replace("اطلب", "٣ ريال")
def three_six(): return g(_r(140, 230, 140, 120, C, 12)) + _t(210, 310, "٣", 70, K) + line("M300 290 h50 M330 266 l26 24 -26 24", G, 10) + g(_r(370, 110, 140, 240, B, 12)) + _t(440, 250, "٦", 90, I)
