"""Builds every artwork of the profile README: one day in the desert.

    pip install fonttools brotli pillow numpy scipy
    python dunes.py     only when the sand itself changes
    python build.py     writes docs/readme/*.svg
"""
import base64
import io
import math
import random
import re
from functools import lru_cache
from pathlib import Path

from fontTools import subset
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer

HERE = Path(__file__).parent
SRC = HERE / "src"
OUT = HERE.parent.parent / "docs" / "readme"

ORANGE, RED, CREAM, INK, NIGHT = "#ff6b35", "#c4161c", "#f3eee6", "#17120f", "#0b0b10"
DEEP = "#7d0c12"

FACES = {
    "X": ("sofia-sans-extra-condensed-latin.woff2", 900),   # giant letters, drawn as outlines
    "S": ("sofia-sans-extra-condensed-latin.woff2", 750),   # names and stacks
    "F": ("figtree-latin.woff2", 550),                      # sentences
}


# ---------------------------------------------------------------- type

@lru_cache(None)
def face(key):
    file, weight = FACES[key]
    font = TTFont(SRC / "fonts" / file)
    font.flavor = None
    return instancer.instantiateVariableFont(font, {"wght": weight})


def width(text, size, key="S"):
    f = face(key)
    cmap, hmtx = f.getBestCmap(), f["hmtx"]
    return sum(hmtx[cmap[ord(c)]][0] for c in text) * size / f["head"].unitsPerEm


def glyphs(text, size, key="X", track=0.0):
    """Letter outlines, each one at its own x, so they can move alone."""
    f = face(key)
    gs, cmap, k = f.getGlyphSet(), f.getBestCmap(), size / f["head"].unitsPerEm
    x, out = 0, []
    for c in text:
        g = cmap[ord(c)]
        pen = SVGPathPen(gs, ntos=lambda v: f"{v:.1f}".rstrip("0").rstrip("."))
        gs[g].draw(TransformPen(pen, (k, 0, 0, -k, x, 0)))
        out.append(pen.getCommands())
        x += f["hmtx"][g][0] * k + track
    return out, x - track


def font_face(key, chars):
    buf = io.BytesIO()
    face(key).save(buf)
    buf.seek(0)
    f = TTFont(buf)
    opt = subset.Options(flavor="woff2", layout_features=["kern"], name_IDs=[0, 13, 14])
    s = subset.Subsetter(opt)
    s.populate(text="".join(sorted(chars)))
    s.subset(f)
    f.flavor = "woff2"
    out = io.BytesIO()
    f.save(out)
    b = base64.b64encode(out.getvalue()).decode()
    return (f"@font-face{{font-family:{key};src:url(data:font/woff2;base64,{b}) "
            f"format('woff2');font-display:swap}}")


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;")


def data(path):
    return "data:image/webp;base64," + base64.b64encode((SRC / path).read_bytes()).decode()


# ---------------------------------------------------------------- canvas

class Art:
    def __init__(self, name, w, h, label):
        self.name, self.w, self.h, self.label = name, w, h, label
        self.top = 0
        self.defs, self.css, self.body, self.used = [], [], [], {}

    def add(self, *parts):
        self.body += parts

    def text(self, x, y, s, size, key="S", fill=INK, anchor="start", extra=""):
        self.used.setdefault(key, set()).update(s)
        return (f'<text x="{x:g}" y="{y:g}" font-family="{key},sans-serif" font-size="{size}" '
                f'fill="{fill}" text-anchor="{anchor}" {extra}>{esc(s)}</text>')

    def para(self, x, y, s, size, w, lead=1.24, key="F", fill=INK, anchor="start"):
        lines, cur = [], ""
        for word in s.split():
            t = (cur + " " + word).strip()
            if cur and width(t, size, key) > w:
                lines.append(cur)
                cur = word
            else:
                cur = t
        lines.append(cur)
        return "".join(self.text(x, y + i * size * lead, l, size, key, fill, anchor)
                       for i, l in enumerate(lines)), len(lines)

    def flow(self, x, y, items, size, w, fill, slash, lead=1.26, anchor="start"):
        """A stack as running text, with the site's coloured slashes between names."""
        rows, cur, cw = [], [], 0
        gap = width("  /  ", size)
        for it in items:
            iw = width(it, size)
            if cur and cw + gap + iw > w:
                rows.append(cur)
                cur, cw = [], 0
            cw += iw + (gap if cur else 0)
            cur.append(it)
        rows.append(cur)
        self.used.setdefault("S", set()).update("/ \u00a0" + "".join(items))
        sep = f'<tspan fill="{slash}">\u00a0\u00a0/\u00a0\u00a0</tspan>'
        return "".join(
            f'<text x="{x:g}" y="{y + i * size * lead:g}" font-family="S,sans-serif" font-size="{size}" '
            f'fill="{fill}" text-anchor="{anchor}">{sep.join(esc(t) for t in r)}</text>'
            for i, r in enumerate(rows)), len(rows)

    def save(self):
        fonts = "".join(font_face(k, v) for k, v in self.used.items())
        css = fonts + "".join(self.css) + "@media (prefers-reduced-motion:reduce){*{animation:none!important}}"
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
               f'viewBox="0 {self.top} {self.w} {self.h - self.top}" width="{self.w}" height="{self.h - self.top}" role="img" '
               f'aria-label="{esc(self.label)}"><title>{esc(self.label)}</title>'
               f'<style>{css}</style><defs>{"".join(self.defs)}</defs>{"".join(self.body)}</svg>')
        f = OUT / f"{self.name}.svg"
        f.write_text(svg, encoding="utf8")
        print(f"{f.name:16}{f.stat().st_size / 1024:6.0f} KB")


# ---------------------------------------------------------------- the desert

def lin(id, stops, x2=0, y2=1):
    s = "".join(f'<stop offset="{o}" stop-color="{c}"' + (f' stop-opacity="{a[0]}"' if a else "") + "/>"
                for o, c, *a in stops)
    return f'<linearGradient id="{id}" x1="0" y1="0" x2="{x2}" y2="{y2}">{s}</linearGradient>'


def rad(id, stops):
    s = "".join(f'<stop offset="{o}" stop-color="{c}" stop-opacity="{a}"/>' for o, c, a in stops)
    return f'<radialGradient id="{id}">{s}</radialGradient>'


def sky(a, stops, sun=None, sun_cols=("#ff4a2b", "#e3231b"), glow="#ff8a4a", cls=""):
    a.defs += [lin("sky", stops), f'<clipPath id="fr"><rect y="{a.top}" width="{a.w}" height="{a.h - a.top}" rx="14"/></clipPath>']
    a.add('<g clip-path="url(#fr)">', f'<rect width="{a.w}" height="{a.h}" fill="url(#sky)"/>')
    if sun:
        x, y, r = sun
        a.defs += [lin("sun", [(0, sun_cols[0]), (1, sun_cols[1])]),
                   rad("glow", [(0, glow, .75), (.45, glow, .28), (1, glow, 0)])]
        a.add(f'<g class="{cls}"><circle cx="{x}" cy="{y}" r="{r * 2.3:g}" fill="url(#glow)"/>'
              f'<circle cx="{x}" cy="{y}" r="{r}" fill="url(#sun)"/></g>')


def dunes(name, y, h):
    return f'<image href="{data(f"dunes/{name}.webp")}" x="0" y="{y}" width="1000" height="{h}"/>'


def birds(a, spots, color, dur=26):
    a.css.append(
        "@keyframes fly{from{transform:translate(-160px,30px)}to{transform:translate(1160px,-50px)}}"
        "@keyframes f1{0%,49%{opacity:1}50%,100%{opacity:0}}@keyframes f2{0%,49%{opacity:0}50%,100%{opacity:1}}"
        f".fly{{animation:fly {dur}s linear -9s infinite}}.f1{{animation:f1 .7s linear infinite}}"
        ".f2{opacity:0;animation:f2 .7s linear infinite}")
    up, down = "M-17-6Q-9-12 0 0Q9-12 17-6Q8-7 0 5Q-8-7-17-6Z", "M-17 5Q-9-4 0 0Q9-4 17 5Q8 0 0 5Q-8 0-17 5Z"
    g = "".join(
        f'<g transform="translate({x},{y}) scale({s})" fill="{color}">'
        f'<path class="f1" style="animation-delay:-{i * .23:.2f}s" d="{up}"/>'
        f'<path class="f2" style="animation-delay:-{i * .23:.2f}s" d="{down}"/></g>'
        for i, (x, y, s) in enumerate(spots))
    return f'<g class="fly">{g}</g>'


def wind(a, rows, color="#ffe0c2"):
    """Loose sand carried low over the ground."""
    a.css.append("@keyframes blow{from{transform:translateX(-420px)}to{transform:translateX(1100px)}}"
                 ".blow{animation:blow 9s linear infinite}")
    a.defs.append(lin("wd", [(0, color, 0), (.6, color, .55), (1, color, 0)], 1, 0))
    return "".join(
        f'<rect class="blow" style="animation-duration:{d}s;animation-delay:-{d * p:.1f}s" x="0" y="{y}" '
        f'width="{w}" height="{t}" rx="{t / 2}" fill="url(#wd)" opacity=".7"/>'
        for y, w, t, d, p in rows)


def post(a, x, top, foot, w=26, shadow=(150, 46), dark=.42):
    """A red post with a lit side, its shadow on the sand and the sand piled at its foot."""
    if "pst" not in "".join(a.defs):
        a.defs += [lin("pst", [(0, "#e0342a"), (.62, RED), (.63, DEEP), (1, DEEP)], 1, 0),
                   '<filter id="soft" x="-30%" y="-60%" width="160%" height="220%"><feGaussianBlur stdDeviation="5"/></filter>']
    sx, sy = shadow
    return (f'<path d="M{x - w / 2} {foot}L{x + w / 2} {foot}L{x + w / 2 + sx} {foot + sy}L{x - w / 2 + sx - 8} {foot + sy + 6}Z" '
            f'fill="#4a0d0c" opacity="{dark}" filter="url(#soft)"/>'
            f'<rect x="{x - w / 2}" y="{top}" width="{w}" height="{foot - top}" fill="url(#pst)"/>')


def mound(x, y, w, color):
    return (f'<path d="M{x - w} {y + 10}C{x - w * .5} {y + 8} {x - w * .35} {y - 16} {x} {y - 15}'
            f'C{x + w * .4} {y - 14} {x + w * .5} {y + 7} {x + w} {y + 10}Z" fill="{color}"/>')


def board(x, y, w, h, face_fill, b=16, depth=14, r=10, edge=RED, side=DEEP, dirx=1):
    """A thick plate: red frame, visible side, coloured face."""
    d = depth * dirx
    return (f'<path d="M{x} {y + r}L{x + d} {y + r - depth}H{x + w + d - (r if dirx > 0 else 0)}'
            f'Q{x + w + d} {y - depth} {x + w + d} {y + r - depth}V{y + h - depth - r}L{x + w} {y + h - r}Z" fill="{side}"/>'
            f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{edge}"/>'
            f'<rect x="{x + 3}" y="{y + 3}" width="{w - 6}" height="{h - 6}" rx="{r - 2}" fill="none" stroke="#ff7a5c" stroke-opacity=".55" stroke-width="2"/>'
            f'<rect x="{x + b}" y="{y + b}" width="{w - 2 * b}" height="{h - 2 * b}" rx="{max(r - 6, 2)}" fill="{face_fill}"/>')


def letters(a, text, size, x, y, face_fill, side_fill, depth=16, dx=1.0, dy=-.55, cls="", stagger=0.0, delay=0.0, pid="l"):
    """Solid letters standing in the sand. Returns markup and width."""
    paths, w = glyphs(text, size, track=size * .012)
    out = []
    for i, d in enumerate(paths):
        a.defs.append(f'<path id="{pid}{i}" d="{d}"/>')
        side = "".join(f'<use href="#{pid}{i}" x="{k * dx:g}" y="{k * dy:g}"/>' for k in range(depth, 0, -1))
        st = f' style="animation-delay:{delay + i * stagger:.2f}s"' if cls else ""
        out.append(f'<g class="{cls}"{st}><g fill="{side_fill}">{side}</g><use href="#{pid}{i}" fill="{face_fill}"/></g>')
    return f'<g transform="translate({x},{y})">{"".join(out)}</g>', w


def word(text, size, x, y, fill):
    paths, w = glyphs(text, size)
    return f'<path transform="translate({x},{y})" d="{"".join(paths)}" fill="{fill}"/>', w


def fit(text, w):
    """Font size that makes a word exactly w wide."""
    return w / glyphs(text, 1000, track=12)[1] * 1000


def cap(size):
    f = face("X")
    return f["OS/2"].sCapHeight / f["head"].unitsPerEm * size


# ---------------------------------------------------------------- 1. sunrise

def hero():
    a = Art("hero", 1000, 700, "Sunrise over orange dunes. MATHEUS BEIRUTH rises from the sand in giant red letters, "
            "with his 3D character in front. Python, Java, TypeScript, React.")
    a.top = 64
    sky(a, [(0.08, "#f3eee6"), (.35, "#ffdcbc"), (.56, "#ffae7e")], (806, 274, 178), cls="rise")
    a.add(birds(a, [(0, 144, 1.1), (50, 122, .8), (84, 160, .7)], "#5b1512"))
    a.add(dunes("dawn", 280, 420))
    a.defs += [lin("fc", [(0, "#e2332a"), (1, "#b01218")]), lin("sd", [(0, "#ff8a4f"), (1, "#8f1014")])]
    w = 606
    s1, s2 = fit("MATHEUS", w), fit("BEIRUTH", w)
    y2 = 526
    y1 = y2 - cap(s2) - 26
    l1, _ = letters(a, "MATHEUS", s1, 36, y1, "url(#fc)", "url(#sd)", 16, cls="up", stagger=.07, delay=.5, pid="m")
    l2, _ = letters(a, "BEIRUTH", s2, 36, y2, "url(#fc)", "url(#sd)", 16, cls="up", stagger=.07, delay=.15, pid="b")
    a.add(l1, l2)
    # the long shadow of the last line, thrown toward the viewer
    a.defs += [lin("shm", [(0, "#fff", 0), (.45, "#fff", .9), (1, "#fff", 1)]),
               f'<mask id="sh"><rect x="-500" y="-{cap(s2):.0f}" width="1600" height="{cap(s2):.0f}" fill="url(#shm)"/></mask>',
               '<filter id="bl"><feGaussianBlur stdDeviation="3"/></filter>']
    use = "".join(f'<use href="#b{i}"/>' for i in range(7))
    a.add(dunes("dawn-front", 280, 420))
    a.add(f'<g class="shade" transform="translate(36,{y2 - 4}) skewX(24) scale(1,-.62)" opacity=".34" fill="#5a0f10" '
          f'filter="url(#bl)"><g mask="url(#sh)">{use}</g></g>')
    a.add(wind(a, [(548, 260, 3, 8, .2), (600, 380, 4, 11, .7), (652, 300, 3, 7, .5)]))
    # the line of languages on a cream plate
    a.add(f'<g class="plate">{post(a, 110, 640, 712, 20, (40, 10), 0)}{post(a, 530, 640, 712, 20, (40, 10), 0)}'
          + board(36, 566, 560, 92, CREAM, 10, 9))
    a.add(a.flow(316, 628, ["Python", "Java", "TypeScript", "React"], 48, 560, INK, ORANGE, anchor="middle")[0], "</g>")
    a.add(f'<g class="me"><ellipse cx="800" cy="702" rx="200" ry="26" fill="#4a0d0c" opacity=".35"/>'
          f'<image href="{data("chibi.webp")}" x="536" y="222" width="520" height="482"/></g>')
    a.add('<rect class="dawn" width="1000" height="700" fill="#4a0f16" opacity="0"/></g>')
    a.css.append(
        "@keyframes rise{from{transform:translateY(330px)}}@keyframes up{from{transform:translateY(430px)}}"
        "@keyframes dawn{from{opacity:.72}to{opacity:0}}@keyframes me{from{transform:translateY(500px)}}"
        "@keyframes in{from{opacity:0}}@keyframes pl{from{transform:translateY(160px)}}"
        ".rise{animation:rise 3.4s cubic-bezier(.16,.8,.3,1) both}"
        ".up{animation:up 1.9s cubic-bezier(.2,.85,.25,1) both}"
        ".dawn{animation:dawn 3s ease-out both}.shade{animation:in 1.4s ease-out 1.9s both}"
        ".me{animation:me 1.5s cubic-bezier(.2,.9,.25,1) .9s both}"
        ".plate{animation:pl 1.1s cubic-bezier(.2,.9,.25,1) 1.7s both}")
    a.save()


# ---------------------------------------------------------------- 2. buttons

def buttons():
    for name, dark in (("Portfolio", 1), ("LinkedIn", 0), ("CV", 1), ("Projects", 0)):
        a = Art(f"btn-{name.lower()}", 240, 112, name)
        a.add(f'<rect x="52" y="80" width="14" height="32" fill="{DEEP}"/><rect x="174" y="80" width="14" height="32" fill="{DEEP}"/>',
              '<g class="b">', board(4, 12, 222, 80, RED if dark else CREAM, 8, 9, 8))
        a.add(a.text(115, 71, name, 58, "S", CREAM if dark else INK, "middle"), "</g>")
        a.save()


# ---------------------------------------------------------------- 3. the five signs

def trackio():
    a = Art("trackio", 1000, 900, "")
    a.label = TEXT["trackio"]
    sky(a, [(0, "#f6efe4"), (.5, "#ffe0c0")], (118, 150, 92), cls="s")
    a.add(birds(a, [(0, 50, .9), (52, 34, .7)], "#7a2a1c", 30))
    a.add(dunes("morning", 470, 430))
    a.add(post(a, 240, 640, 838, 30, (210, 44)), post(a, 760, 640, 838, 30, (210, 44)))
    a.add(mound(246, 838, 80, "#f58e55"), mound(766, 838, 80, "#f3904f"))
    a.add(board(44, 60, 896, 690, "#ffffff", 18, 18))
    a.defs += [lin("tk", [(0, "#a33bf5"), (.55, "#3b63ff"), (1, "#0fa5e9")], 1, 0),
               '<clipPath id="sc"><rect x="420" y="104" width="476" height="336" rx="10"/></clipPath>']
    a.add(f'<rect x="62" y="78" width="860" height="10" fill="url(#tk)"/>')
    w, tw = word("TRACKIO", 108, 92, 200, "url(#tk)")
    a.add(w)
    a.add(a.para(92, 266, "A task API with a Kanban board, a dashboard and 55 automated tests.", 35, 318, fill="#1f2937")[0])
    a.add(f'<g clip-path="url(#sc)"><image class="pan" href="{data("screens/trackio.webp")}" x="420" y="104" width="640" height="404"/></g>'
          '<rect x="420" y="104" width="476" height="336" rx="10" fill="none" stroke="#c7d2fe" stroke-width="3"/>')
    a.add('<rect x="92" y="482" width="804" height="3" fill="url(#tk)" opacity=".5"/>')
    a.add(a.flow(92, 536, STACK["trackio"], 41, 812, "#111827", "#7c3aed")[0])
    a.add(wind(a, [(800, 300, 3, 9, .3), (862, 380, 4, 12, .8)]), "</g>")
    a.css.append("@keyframes pan{0%,12%{transform:none}46%,58%{transform:translate(-164px,-68px)}92%,100%{transform:none}}"
                 ".pan{animation:pan 16s ease-in-out infinite}")
    a.save()


def transflow():
    a = Art("transflow", 1000, 960, TEXT["transflow"])
    navy, indigo = "#0f172a", "#818cf8"
    sky(a, [(0, "#fbf3e6"), (.5, "#ffe9d0")], (850, 96, 64), ("#ff5a38", "#ee2f20"))
    a.add(dunes("noon", 530, 430))
    a.add(post(a, 210, 330, 878, 30, (36, 40), .5), post(a, 710, 330, 878, 30, (36, 40), .5))
    a.add(mound(214, 878, 76, "#f79a66"), mound(714, 878, 76, "#ef8f5d"))
    # the arrow
    a.add(f'<path d="M46 60H812Q820 60 826 66L938 188Q944 195 938 202L826 324Q820 330 812 330H46Q36 330 36 320V70Q36 60 46 60Z" fill="{DEEP}" transform="translate(14,-12)"/>'
          f'<path d="M46 60H812Q820 60 826 66L938 188Q944 195 938 202L826 324Q820 330 812 330H46Q36 330 36 320V70Q36 60 46 60Z" fill="{RED}"/>'
          f'<path d="M54 78H808L916 195L808 312H54Z" fill="{navy}"/>')
    w, tw = word("TRANSFLOW", 118, 82, 186, "#ffffff")
    a.add(w)
    a.add(a.para(84, 236, "Rides become events, and a worker settles the driver's balance.", 35, 690, fill="#dbe2f5")[0])
    x0 = 82 + tw + 34
    a.add("".join(f'<path class="chev" style="animation-delay:{i * .22:.2f}s" d="M{x0 + i * 52} 108l34 40l-34 40h20l34-40l-34-40z" '
                  f'fill="{c}"/>' for i, c in enumerate(("#6366f1", "#818cf8", "#34d399"))))
    # the plate under it
    a.add(board(66, 372, 868, 440, "#f8fafc", 16, 14))
    a.defs.append('<clipPath id="sc"><rect x="96" y="404" width="410" height="376" rx="8"/></clipPath>')
    a.add(f'<g clip-path="url(#sc)"><image class="pan" href="{data("screens/transflow.webp")}" x="96" y="404" width="1044" height="376"/></g>'
          '<rect x="96" y="404" width="410" height="376" rx="8" fill="none" stroke="#c7d2fe" stroke-width="3"/>')
    a.add(a.flow(532, 450, STACK["transflow"], 42, 376, navy, "#4f46e5")[0])
    # a ride crossing the scene
    a.add('<g class="ride"><ellipse cx="46" cy="926" rx="52" ry="7" fill="#4a0d0c" opacity=".4"/>'
          f'<path d="M2 916V898Q2 890 12 889L26 887L38 872Q41 868 47 868H64Q69 868 72 872L82 888Q92 890 92 900V916Z" fill="{RED}"/>'
          f'<path d="M34 887L43 875H53V887ZM58 875H64L72 887H58Z" fill="{CREAM}"/><rect x="2" y="900" width="90" height="5" fill="{CREAM}"/>'
          f'<g fill="{INK}"><circle cx="22" cy="917" r="10"/><circle cx="73" cy="917" r="10"/></g>'
          f'<g fill="{CREAM}"><circle cx="22" cy="917" r="4"/><circle cx="73" cy="917" r="4"/></g></g>')
    a.add(wind(a, [(900, 300, 3, 9, .3), (944, 420, 4, 12, .8)]), "</g>")
    a.css.append("@keyframes chev{0%,60%,100%{opacity:.28}20%{opacity:1}}.chev{animation:chev 1.6s linear infinite}"
                 "@keyframes ride{from{transform:translateX(-120px)}to{transform:translateX(1020px)}}"
                 ".ride{transform:translateX(420px);animation:ride 11s linear -3s infinite}"
                 "@keyframes pan{0%,14%{transform:none}48%,62%{transform:translateX(-632px)}96%,100%{transform:none}}"
                 ".pan{animation:pan 18s ease-in-out infinite}")
    a.save()


def gestao():
    a = Art("gestao-ativa", 1000, 1000, TEXT["gestao-ativa"])
    green = "#22c55e"
    sky(a, [(0, "#ffe9cf"), (.5, "#ffc592")], (884, 190, 78), ("#ff5230", "#e8281c"))
    a.add(birds(a, [(0, 40, .8), (44, 26, .6)], "#6b1d14", 34))
    a.add(dunes("afternoon", 570, 430))
    for x in (52, 948):
        a.add(post(a, x, 40, 936, 34, (-190, 44)))
    a.add(mound(52, 938, 86, "#ff8a4c"), mound(948, 938, 86, "#8a3d22"))
    a.add(f'<path d="M14 44L28 30H996L986 44Z" fill="#ff7a5c"/><rect x="14" y="44" width="972" height="38" rx="5" fill="{RED}"/>'
          f'<rect x="14" y="72" width="972" height="10" fill="{DEEP}"/>')
    a.add('<g class="swing">')
    for x in (190, 810):
        a.add("".join(f'<ellipse cx="{x}" cy="{90 + i * 17}" rx="{7 if i % 2 else 4}" ry="11" fill="none" stroke="{INK}" stroke-width="5"/>'
                      for i in range(3)))
    a.add(board(92, 134, 816, 768, "#050a07", 16, 14))
    a.defs.append('<clipPath id="sc"><rect x="122" y="164" width="756" height="236" rx="8"/></clipPath>')
    a.add(f'<g clip-path="url(#sc)"><image class="pan" href="{data("screens/gestao.webp")}" x="122" y="164" width="860" height="355"/></g>'
          '<rect x="122" y="164" width="756" height="236" rx="8" fill="none" stroke="#14532d" stroke-width="3"/>')
    w, tw = word("GESTÃO ATIVA", 104, 122, 512, green)
    a.add(w)
    a.add(a.para(124, 556, "Bank statements in, categorized spending and recurring charges out.", 34, 752, 1.18, fill="#e7f5ec")[0])
    a.add(f'<rect x="124" y="618" width="752" height="3" fill="{green}" opacity=".5"/>')
    a.add(a.flow(124, 667, STACK["gestao-ativa"], 40, 760, "#f1f5f2", green, 1.22)[0])
    a.add("</g>", wind(a, [(930, 300, 3, 9, .3), (976, 380, 4, 12, .8)]), "</g>")
    a.css.append("@keyframes sw{0%,100%{transform:rotate(-.7deg)}50%{transform:rotate(.7deg)}}"
                 ".swing{transform-origin:500px 70px;animation:sw 7s ease-in-out infinite}"
                 "@keyframes pan{0%,14%{transform:none}48%,62%{transform:translate(-104px,-119px)}96%,100%{transform:none}}"
                 ".pan{animation:pan 18s ease-in-out infinite}")
    a.save()


def stayon():
    a = Art("stayon", 1000, 960, TEXT["stayon"])
    amber = "#ff9f1a"
    sky(a, [(0, "#ffd3a1"), (.5, "#ff9a5c")], (792, 176, 122), ("#ff4a28", "#dc1f1a"))
    a.add(dunes("golden", 530, 430))
    # three phones planted like monoliths
    ph = [("bloqueio", 738, 196, 4), ("foco", 624, 182, 0), ("sessao", 508, 200, -4)]
    a.add('<g opacity=".4" filter="url(#soft)" fill="#4a0d0c"><path d="M560 650L960 650L820 740L380 740Z"/></g>')
    for i, (n, x, y, rot) in enumerate(ph):
        a.add(f'<g class="ph" style="animation-delay:-{i * 1.3}s"><image href="{data(f"screens/stayon-{n}.webp")}" x="{x}" y="{y}" '
              f'width="214" height="{214 * 851 / 400:.0f}" transform="rotate({rot} {x + 107} 640)"/></g>')
    # the stop sign
    cx, cy, R = 262, 306, 246
    pts = lambda r, ox=0, oy=0: " ".join(
        f"{cx + ox + r * math.cos(math.radians(22.5 + 45 * k)):.1f},{cy + oy + r * math.sin(math.radians(22.5 + 45 * k)):.1f}" for k in range(8))
    a.add(post(a, cx, 520, 700, 34, (-150, 50)))
    a.add(f'<polygon points="{pts(R, 14, -10)}" fill="{DEEP}"/><polygon points="{pts(R)}" fill="{RED}"/>'
          f'<polygon points="{pts(R - 20)}" fill="#080808"/>'
          f'<polygon points="{pts(R - 32)}" fill="none" stroke="#3a2a12" stroke-width="7"/>'
          f'<polygon class="ring" points="{pts(R - 32)}" fill="none" stroke="{amber}" stroke-width="7" pathLength="100" stroke-dasharray="100"/>')
    p, tw = glyphs("STAYON", 124)
    a.add(f'<path transform="translate({cx - tw / 2:.0f},276)" d="{"".join(p)}" fill="#fff"/>')
    a.add(a.para(cx, 340, "Blocks distracting apps until your focus session ends.", 36, 350, fill="#f5f5f5", anchor="middle")[0])
    # the stack
    a.add(post(a, 150, 860, 936, 28, (-70, 20)), post(a, 850, 860, 936, 28, (-70, 20)),
          mound(150, 934, 76, "#f0622b"), mound(850, 934, 76, "#ee5c28"))
    a.add(board(40, 634, 906, 250, "#080808", 16, 14))
    a.add(a.flow(74, 699, STACK["stayon"], 41, 850, "#f5f5f5", amber, 1.24)[0])
    a.add(wind(a, [(912, 300, 3, 9, .3), (946, 420, 4, 12, .8)], "#ffc89a"), "</g>")
    a.css.append("@keyframes ring{0%{stroke-dashoffset:0}80%,92%{stroke-dashoffset:100}100%{stroke-dashoffset:0}}"
                 ".ring{animation:ring 15s linear infinite}"
                 "@keyframes ph{0%,100%{transform:none}50%{transform:translateY(-9px)}}.ph{animation:ph 6s ease-in-out infinite}")
    a.save()


def orbia():
    a = Art("orbia", 1000, 1010, TEXT["orbia"])
    gold, blue = "#f5c77e", "#5b8def"
    sky(a, [(0, "#4a1220"), (.3, "#b8201e"), (.62, "#ff6b35")], (170, 610, 150), ("#ff4a2b", "#d81a1a"), "#ff7a3c")
    a.add(dunes("dusk", 580, 430))
    a.add(post(a, 500, 40, 966, 36, (-180, 30), .6), mound(500, 966, 92, "#8c1b14"))
    a.add(board(46, 44, 896, 372, "#0a0c12", 16, 14))
    a.defs.append('<clipPath id="sc"><rect x="430" y="76" width="482" height="308" rx="8"/></clipPath>')
    a.add(f'<g clip-path="url(#sc)"><image href="{data("screens/orbia-mapa.webp")}" x="260" y="76" width="652" height="308"/></g>'
          f'<rect x="430" y="76" width="482" height="308" rx="8" fill="none" stroke="#3b3526" stroke-width="3"/>')
    pin = "M0 0C-5-15-17-21-17-35A17 17 0 1 1 17-35C17-21 5-15 0 0Z"
    for i, (x, y) in enumerate(((520, 296), (610, 258), (716, 216), (640, 168))):
        a.add(f'<g transform="translate({x},{y})"><g class="pin" style="animation-delay:{i * .35:.2f}s"><path d="{pin}" fill="{RED}" '
              f'stroke="{CREAM}" stroke-width="3"/><circle cy="-35" r="6" fill="{CREAM}"/></g></g>')
    a.add(f'<image class="orb" href="{data("screens/orbia-icon.webp")}" x="78" y="78" width="92" height="92"/>')
    a.add(word("ORBIA", 112, 184, 164, "#ffffff")[0])
    a.add(a.para(80, 218, "Companies, their projects and yearly surveys in one panel. Portfolio version of a team project.", 33, 334, 1.2,
                 fill="#ece6d8")[0])
    # direction boards
    y = 440
    for i, row in enumerate(ORBIA_ROWS):
        w = 0
        size = 41
        gap = width("  /  ", size)
        w = sum(width(t, size) for t in row) + gap * (len(row) - 1) + 104
        x = 500 - w / 2 + (26 if i % 2 else -26)
        x = min(max(x, 24), 976 - w)
        h = 82
        if i % 2:
            shp = lambda k, ox=0, oy=0: (f"M{x + k + ox} {y + k + oy}H{x + w - 34 - k * .4 + ox}L{x + w - k * 1.4 + ox} {y + h / 2 + oy}"
                                         f"L{x + w - 34 - k * .4 + ox} {y + h - k + oy}H{x + k + ox}Z")
        else:
            shp = lambda k, ox=0, oy=0: (f"M{x + w - k + ox} {y + k + oy}H{x + 34 + k * .4 + ox}L{x + k * 1.4 + ox} {y + h / 2 + oy}"
                                         f"L{x + 34 + k * .4 + ox} {y + h - k + oy}H{x + w - k + ox}Z")
        dark = i % 2 == 0
        a.add(f'<path d="{shp(0, 9, -8)}" fill="{DEEP}"/><path d="{shp(0)}" fill="{RED}"/>'
              f'<path d="{shp(9)}" fill="{"#0a0c12" if dark else CREAM}"/>')
        a.add(a.flow(x + w / 2 + (-9 if i % 2 else 9), y + 55, row, size, 2000, CREAM if dark else INK, gold if dark else RED, anchor="middle")[0])
        y += 98
    a.add(wind(a, [(960, 300, 3, 9, .3), (992, 420, 4, 12, .8)], "#ff9a6a"), "</g>")
    a.css.append("@keyframes pin{0%{transform:translateY(-300px)}7%{transform:none}10%{transform:translateY(-14px)}13%,100%{transform:none}}"
                 ".pin{animation:pin 9s ease-in infinite both}"
                 "@keyframes orb{to{transform:rotate(360deg)}}.orb{transform-origin:124px 124px;animation:orb 24s linear infinite}")
    a.save()


# ---------------------------------------------------------------- 4. the night sky

CONSTELLATIONS = [
    ("Backend", [("Python", "python"), ("FastAPI", "fastapi"), ("Django", "django"), ("Java", "java"), ("Spring Boot", "spring")],
     [(84, 150), (212, 96), (336, 150), (166, 300), (338, 336)], [(0, 1), (1, 2), (2, 4), (4, 3), (3, 0)]),
    ("Frontend & mobile", [("TypeScript", "typescript"), ("JavaScript", "javascript"), ("React / React Native", "react"),
                           ("Next.js", "nextjs"), ("Kotlin", "kotlin")],
     [(88, 112), (236, 158), (134, 304), (376, 96), (340, 306)], [(0, 1), (1, 3), (1, 2), (2, 4)]),
    ("Data & messaging", [("PostgreSQL", "postgresql"), ("MySQL", "mysql"), ("MongoDB", "mongodb"), ("Redis", "redis"),
                          ("RabbitMQ", "rabbitmq"), ("Pandas", "pandas")],
     [(84, 104), (222, 156), (362, 100), (90, 306), (228, 336), (368, 290)], [(0, 1), (1, 2), (2, 5), (5, 4), (4, 3)]),
    ("Tools", [("Docker", "docker"), ("Linux", "linux"), ("Git", "git"), ("GitHub Actions", "githubactions")],
     [(90, 112), (250, 164), (128, 318), (346, 316)], [(0, 1), (1, 3), (3, 2), (2, 0)]),
]


def icon(name, cx, cy, size):
    x, y = cx - size / 2, cy - size / 2
    if (SRC / "icons" / f"{name}.webp").exists():
        return f'<image href="{data(f"icons/{name}.webp")}" x="{x:g}" y="{y:g}" width="{size}" height="{size}"/>'
    s = (SRC / "icons" / f"{name}.svg").read_text(encoding="utf8")
    s = s[s.index("<svg"):]
    s = re.sub(r'id="([^"]+)"', rf'id="{name}-\1"', s)
    s = re.sub(r"url\(#([^)]+)\)", rf"url(#{name}-\1)", s)
    s = re.sub(r'href="#([^"]+)"', rf'href="#{name}-\1"', s)
    s = re.sub(r'(<svg[^>]*?) (?:width|height)="[^"]*"', r"\1", s)
    return s.replace("<svg", f'<svg x="{x:g}" y="{y:g}" width="{size}" height="{size}"', 1)


def night():
    names = "; ".join(f"{t}: {', '.join(n for n, _ in items)}" for t, items, _, _ in CONSTELLATIONS)
    a = Art("tech-stack", 1000, 1150, f"Night sky with four constellations. {names}.")
    sky(a, [(0, NIGHT), (.55, "#12101a"), (.86, "#2b1420"), (1, "#3a1620")])
    rnd = random.Random(20)
    dots = []
    for i in range(170):
        x, y, r = rnd.uniform(8, 992), rnd.uniform(8, 990), rnd.choice((1, 1.3, 1.6, 2.3))
        tw = f' class="tw" style="animation-delay:-{rnd.uniform(0, 5):.1f}s"' if i % 5 == 0 else ""
        dots.append(f'<circle cx="{x:.0f}" cy="{y:.0f}" r="{r}"{tw}/>')
    a.add(f'<g fill="{CREAM}" opacity=".62">{"".join(dots)}</g>')
    a.defs += [rad("halo", [(0, "#ffb27d", .55), (.5, ORANGE, .2), (1, ORANGE, 0)]),
               lin("tail", [(0, CREAM, 0), (1, CREAM, 1)], 1, 0)]
    a.add('<g transform="rotate(24 200 60)"><rect class="shoot" x="0" y="60" width="150" height="3" rx="1.5" fill="url(#tail)"/></g>')
    R = 52
    for q, (title, items, pos, edges) in enumerate(CONSTELLATIONS):
        ox, oy = 24 + (q % 2) * 498, 36 + (q // 2) * 492
        a.add(f'<g transform="translate({ox},{oy})">')
        w, _ = word(title.upper(), 58, 14, 42, ORANGE)
        a.add(w)
        off = lambda p: (p[0], p[1] + 24)
        for k, (i, j) in enumerate(edges):
            (x1, y1), (x2, y2) = off(pos[i]), off(pos[j])
            a.add(f'<line class="ln" style="animation-delay:{q * .5 + k * .25:.2f}s" x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" '
                  f'stroke="{ORANGE}" stroke-width="3" pathLength="1" stroke-dasharray="1" opacity=".75"/>')
        for k, ((label, ic), p) in enumerate(zip(items, pos)):
            x, y = off(p)
            a.add(f'<circle class="halo" style="animation-delay:-{(q * 5 + k) * .7:.1f}s" cx="{x}" cy="{y}" r="{R * 1.75:g}" fill="url(#halo)"/>'
                  f'<circle cx="{x}" cy="{y}" r="{R}" fill="{CREAM}"/>', icon(ic, x, y, 62))
        for (label, _), p in zip(items, pos):
            x, y = off(p)
            # a dark outline keeps the name clear of the constellation lines
            a.add(a.text(x, y + R + 38, label, 42, "S", CREAM, "middle",
                         'stroke="#0e0c14" stroke-width="9" stroke-linejoin="round" paint-order="stroke"'))
        a.add("</g>")
    a.add(dunes("night", 935, 260), "</g>")
    a.css.append("@keyframes tw{50%{opacity:.15}}.tw{animation:tw 4s ease-in-out infinite}"
                 "@keyframes halo{50%{opacity:.45}}.halo{animation:halo 5s ease-in-out infinite}"
                 "@keyframes ln{from{stroke-dashoffset:1}to{stroke-dashoffset:0}}.ln{animation:ln 1.2s ease-out both}"
                 "@keyframes shoot{0%,86%{transform:translateX(-300px);opacity:0}88%{opacity:1}96%,100%{transform:translateX(1200px);opacity:0}}"
                 ".shoot{opacity:0;animation:shoot 11s linear infinite}")
    a.save()


# ---------------------------------------------------------------- 5. sunset

def footer():
    a = Art("footer", 1000, 480, "The red sun sets behind the word BEIRUTH, standing in the dunes as the first stars come out.")
    sky(a, [(0, "#1c0d16"), (.3, "#7a1420"), (.62, "#ff6b35")], (500, 210, 158), ("#ff5230", "#d81a1a"), "#ff7a3c", "set")
    a.add('<rect class="nt" width="1000" height="480" fill="#0b0b10" opacity=".12"/>')
    rnd = random.Random(4)
    a.add(f'<g class="st" fill="{CREAM}" opacity=".35">' + "".join(
        f'<circle cx="{rnd.uniform(10, 990):.0f}" cy="{rnd.uniform(8, 200):.0f}" r="{rnd.choice((1.2, 1.6, 2.2))}"/>' for _ in range(60)) + "</g>")
    a.add(dunes("sunset", 140, 340))
    a.defs += [lin("fc", [(0, "#fffaf2"), (1, "#f0d9c4")]), lin("sd", [(0, "#ff6b35"), (1, "#7d0c12")])]
    s = fit("BEIRUTH", 860)
    l, w = letters(a, "BEIRUTH", s, 62, 384, "url(#fc)", "url(#sd)", 18, pid="b")
    a.add(l, dunes("sunset-front", 140, 340))
    a.add('<rect class="dk" y="0" width="1000" height="480" fill="#0b0b10" opacity="0"/></g>')
    a.css.append("@keyframes set{0%,8%{transform:translateY(-40px)}62%,100%{transform:translateY(330px)}}"
                 "@keyframes nt{0%,12%{opacity:0}70%,100%{opacity:.86}}@keyframes st{0%,30%{opacity:0}75%,100%{opacity:1}}"
                 "@keyframes dk{0%,20%{opacity:0}75%,100%{opacity:.2}}"
                 ".set{animation:set 15s ease-in-out infinite alternate}.nt{animation:nt 15s ease-in-out infinite alternate}"
                 ".st{animation:st 15s ease-in-out infinite alternate}.dk{animation:dk 15s ease-in-out infinite alternate}")
    a.save()


# ---------------------------------------------------------------- facts, each one read in the project's own README

STACK = {
    "trackio": ["Java 17", "Spring Boot 3.3", "Spring Web", "Spring Data JPA", "PostgreSQL", "H2", "Bean Validation",
                "Swagger / OpenAPI", "Maven", "JUnit 5", "AssertJ", "Mockito", "Cucumber", "Docker Compose", "HTML", "CSS", "JavaScript"],
    "transflow": ["Python 3.11", "FastAPI", "Pydantic", "RabbitMQ", "FastStream", "MongoDB", "Motor", "Redis", "pytest",
                  "Docker Compose", "Nginx", "HTML5", "Tailwind CSS", "JavaScript"],
    "gestao-ativa": ["Next.js 16", "React 19", "TypeScript 5", "Recharts", "Framer Motion", "Lucide React", "React Dropzone",
                     "Python 3.11 / 3.12", "FastAPI", "Uvicorn", "SQLite", "pandas", "pdfplumber", "thefuzz", "slowapi",
                     "Stripe", "PostHog", "Vercel Analytics", "Vercel", "Render"],
    "stayon": ["React Native 0.81", "Expo SDK 54", "TypeScript", "Expo Router", "Kotlin native module", "AsyncStorage",
               "SecureStore", "IndexedDB", "XChaCha20-Poly1305", "node --test", "tsx", "ESLint", "GitHub Actions"],
}
ORBIA_ROWS = [
    ["Python 3.11+", "Django 5.2", "Gunicorn", "WhiteNoise", "Pillow"],
    ["django-allauth", "SimpleJWT", "crispy-forms", "python-dotenv"],
    ["PostgreSQL", "SQLite", "psycopg", "dj-database-url", "xhtml2pdf"],
    ["Bootstrap 5.3", "Leaflet 1.9", "Chart.js 4", "Font Awesome 6"],
    ["geopy", "Nominatim / OpenStreetMap", "Inter"],
]
STACK["orbia"] = [t for r in ORBIA_ROWS for t in r]
TEXT = {
    "trackio": "Morning. Trackio billboard with its task list on screen.",
    "transflow": "Noon. TransFlow road arrow with its control panel on screen.",
    "gestao-ativa": "Afternoon. Gestão Ativa sign hanging from chains, with its financial overview on screen.",
    "stayon": "Golden hour. StayOn stop sign beside three phones showing the app.",
    "orbia": "Dusk. Orbia signpost with its company map.",
}

if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for make in (hero, buttons, trackio, transflow, gestao, stayon, orbia, night, footer):
        make()
