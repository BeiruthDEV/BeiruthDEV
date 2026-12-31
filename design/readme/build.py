"""Builds every artwork of the profile README: the portfolio's book, open on a desk.

    pip install fonttools brotli pillow numpy scipy
    python desk.py      only when the wood itself changes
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

ORANGE, EMBER, CREAM, INK, NIGHT = "#ff6b35", "#b93c10", "#f3eee6", "#17120f", "#0b0b10"
PAPER = "#fbf9f5"

FACES = {
    "X": ("sofia-sans-extra-condensed-latin.woff2", 900),   # giant letters, drawn as outlines
    "S": ("sofia-sans-extra-condensed-latin.woff2", 750),   # names and stacks
    "F": ("figtree-latin.woff2", 500),                      # sentences
    "L": ("figtree-latin.woff2", 300),                      # light headlines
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


# ---------------------------------------------------------------- paper, book and desk

def lin(id, stops, x2=0, y2=1):
    s = "".join(f'<stop offset="{o}" stop-color="{c}"' + (f' stop-opacity="{a[0]}"' if a else "") + "/>"
                for o, c, *a in stops)
    return f'<linearGradient id="{id}" x1="0" y1="0" x2="{x2}" y2="{y2}">{s}</linearGradient>'


def rad(id, stops):
    s = "".join(f'<stop offset="{o}" stop-color="{c}" stop-opacity="{a}"/>' for o, c, a in stops)
    return f'<radialGradient id="{id}">{s}</radialGradient>'


def frame(a, fill):
    a.defs.append(f'<clipPath id="fr"><rect width="{a.w}" height="{a.h}" rx="14"/></clipPath>')
    a.add('<g clip-path="url(#fr)">', f'<rect width="{a.w}" height="{a.h}" fill="{fill}"/>')


def desk(a, flip=False):
    """Wood, and the soft shadow every object shares."""
    frame(a, "#5b3420")
    turn = f' transform="translate(1000 {a.h}) scale(-1 -1)"' if flip else ""
    a.add(f'<image href="{data("desk/wood.webp")}" width="1000" height="{a.h}" preserveAspectRatio="none"{turn}/>')
    a.defs += ['<filter id="soft" x="-30%" y="-30%" width="160%" height="160%"><feGaussianBlur stdDeviation="9"/></filter>']


def mug(a, x, y, r=92, handle=-40):
    a.css.append("@keyframes steam{0%{opacity:0;transform:translateY(16px)}35%{opacity:.28}100%{opacity:0;transform:translateY(-46px)}}"
                 ".steam{opacity:0;animation:steam 5s ease-in-out infinite}")
    a.defs += [lin("cup", [(0, "#ffffff"), (1, "#cfc6ba")], 1, 1), lin("cof", [(0, "#2a1512"), (1, "#4c2a21")], 1, 1)]
    a.add(f'<ellipse cx="{x + 16}" cy="{y + 22}" rx="{r + 6}" ry="{r + 2}" fill="#1c0d06" opacity=".5" filter="url(#soft)"/>'
          f'<g transform="rotate({handle} {x} {y})"><rect x="{x - r - 44}" y="{y - 17}" width="70" height="34" rx="17" fill="#ded6ca"/></g>'
          f'<circle cx="{x}" cy="{y}" r="{r}" fill="url(#cup)"/><circle cx="{x}" cy="{y}" r="{r - 13}" fill="#b5a99b"/>'
          f'<circle cx="{x}" cy="{y + 3}" r="{r - 17}" fill="url(#cof)"/>'
          + "".join(f'<path class="steam" style="animation-delay:-{i * 1.7}s" d="M{x - 26 + i * 26} {y + 18}q-14-18 0-34t0-34" '
                    f'fill="none" stroke="#fff" stroke-width="7" stroke-linecap="round" filter="url(#soft)"/>' for i in range(3)))


def pencil(a, x, y, length, rot):
    a.add(f'<g transform="translate({x},{y}) rotate({rot})"><rect x="8" y="10" width="17" height="{length}" fill="#1c0d06" opacity=".5" filter="url(#soft)"/>'
          f'<path d="M0 34L9 0L18 34Z" fill="#e8c08c"/><path d="M6 11L9 0L12 11Z" fill="{INK}"/>'
          f'<rect y="34" width="18" height="{length - 62}" fill="#241d19"/><rect x="4" y="34" width="4" height="{length - 62}" fill="#5a4c43"/>'
          f'<rect y="{length - 28}" width="18" height="12" fill="#b8b0a6"/><rect y="{length - 16}" width="18" height="18" rx="4" fill="{ORANGE}"/></g>')


def plant(a, x, y, rots, s=1.0):
    a.css.append("@keyframes sway{0%,100%{transform:rotate(-1.6deg)}50%{transform:rotate(1.8deg)}}.sway{animation:sway 7s ease-in-out infinite}")
    a.defs.append(lin("lf", [(0, "#6fae5d"), (.5, "#4c8a45"), (.51, "#3f783b"), (1, "#2f6230")], 0, 1))
    leaf = "M0 0C40-44 150-52 236-6C150 40 44 40 0 0Z"
    a.add(f'<g transform="translate({x},{y}) scale({s})">' + "".join(
        f'<g transform="rotate({r})"><path d="{leaf}" transform="translate(10,20)" fill="#1c0d06" opacity=".42" filter="url(#soft)"/>'
        f'<g class="sway" style="animation-delay:-{i * 2.1}s"><path d="{leaf}" fill="url(#lf)"/>'
        f'<path d="M6 0Q120-10 226-6" fill="none" stroke="#9ccb86" stroke-width="2.5"/></g></g>' for i, r in enumerate(rots)) + "</g>")


def snapshot(a, x, y, w, rot, img, iw, ih):
    """A loose photo of another project, half under the book."""
    h = w * .68
    a.add(f'<g transform="translate({x},{y}) rotate({rot})"><rect x="8" y="12" width="{w}" height="{h + 34}" fill="#1c0d06" opacity=".5" filter="url(#soft)"/>'
          f'<rect width="{w}" height="{h + 34}" fill="{PAPER}"/><svg x="14" y="14" width="{w - 28}" height="{h - 14}" viewBox="0 0 {iw} {ih}" preserveAspectRatio="xMidYMid slice">'
          f'<image href="{data(img)}" width="{iw}" height="{ih}"/></svg></g>')


class Book:
    """An open book. Pages are drawn in place; the left one arrives as the leaf turns."""

    def __init__(self, a, x, y, w, h, left=PAPER, right=PAPER):
        self.a, self.x, self.y, self.w, self.h = a, x, y, w, h
        self.p = p = w / 2 - 12                       # page width
        self.g = g = x + w / 2                        # gutter
        top, bot = y + 12, y + h - 12
        self.top, self.bot = top, bot
        # paper rises a little on its way to the gutter
        self.shape = {
            -1: f"M{g} {top + 5}C{g - 40} {top - 7} {g - 120} {top - 1} {g - p} {top}V{bot}C{g - 120} {bot - 1} {g - 40} {bot - 7} {g} {bot + 5}Z",
            1: f"M{g} {top + 5}C{g + 40} {top - 7} {g + 120} {top - 1} {g + p} {top}V{bot}C{g + 120} {bot - 1} {g + 40} {bot - 7} {g} {bot + 5}Z"}
        self.fill = {-1: left, 1: right}
        a.defs += [f'<clipPath id="pl"><path d="{self.shape[-1]}"/></clipPath>', f'<clipPath id="pr"><path d="{self.shape[1]}"/></clipPath>',
                   lin("gl", [(0, "#2a160c", 0), (.72, "#2a160c", 0), (.93, "#2a160c", .16), (1, "#2a160c", .46)], 1, 0),
                   lin("gr", [(0, "#2a160c", .4), (.05, "#2a160c", .14), (.2, "#2a160c", 0), (1, "#2a160c", .04)], 1, 0),
                   lin("leaf", [(0, "#cfc3b3"), (.25, "#fffdf9"), (1, "#e9e1d6")], 1, 0)]
        a.css.append(
            f".lf,.pg{{transform-box:view-box;transform-origin:{g:g}px {y + h / 2:g}px}}"
            "@keyframes lf{0%{transform:none}100%{transform:scaleX(0) skewY(-9deg)}}"
            "@keyframes pg{0%{transform:scaleX(0) skewY(9deg)}100%{transform:none}}"
            ".lf{transform:scaleX(0);animation:lf .75s cubic-bezier(.55,0,.9,.5) .35s both}"
            ".pg{animation:pg .85s cubic-bezier(.1,.5,.3,1) 1.1s both}")
        a.add(f'<rect x="{x + 12}" y="{y + 18}" width="{w}" height="{h}" rx="8" fill="#1c0d06" opacity=".62" filter="url(#soft)"/>'
              f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="7" fill="#1b1512"/>'
              f'<rect x="{x + 1.5}" y="{y + 1.5}" width="{w - 3}" height="{h - 3}" rx="6" fill="none" stroke="#5a4a40" stroke-width="1.5"/>')
        # the pages underneath, seen as thin lines at the edges
        for i in (6, 3):
            a.add(f'<rect x="{g - p - i}" y="{top + i * .5}" width="{2 * p + 2 * i}" height="{bot - top - i * .2}" rx="2" fill="{"#d8cdbd" if i == 6 else "#eee6da"}"/>')
        a.add(f'<path d="{self.shape[-1]}" fill="#f1eadf"/><path d="{self.shape[-1]}" fill="url(#gl)"/>')

    def page(self, side, *marks):
        a, k = self.a, ("pl", "gl") if side < 0 else ("pr", "gr")
        cls = ' class="pg"' if side < 0 else ""
        a.add(f'<g{cls}><path d="{self.shape[side]}" fill="{self.fill[side]}"/><g clip-path="url(#{k[0]})">', *marks,
              f'</g><path d="{self.shape[side]}" fill="url(#{k[1]})"/></g>')
        if side > 0:
            a.add(f'<path class="lf" d="{self.shape[1]}" fill="url(#leaf)"/>')

    def left(self, pad=32):
        return self.g - self.p + pad

    def right(self, pad=40):
        return self.g + pad


def built_with(a, x, y, items, w, ink=INK, slash=ORANGE, size=40, lead=1.24, rule="#17120f"):
    """The page that lists the stack."""
    m, n = a.flow(x, y + 58, items, size, w, ink, slash, lead)
    return (a.text(x, y, "Built with", 30, "F", slash if ink != INK else EMBER)
            + f'<rect x="{x}" y="{y + 14}" width="{w}" height="2" fill="{rule}" opacity=".3"/>' + m)


def word(text, size, x, y, fill):
    paths, w = glyphs(text, size)
    return f'<path transform="translate({x},{y})" d="{"".join(paths)}" fill="{fill}"/>', w


def fit(text, w):
    """Font size that makes a word exactly w wide."""
    return w / glyphs(text, 1000, track=12)[1] * 1000


def cap(size):
    f = face("X")
    return f["OS/2"].sCapHeight / f["head"].unitsPerEm * size


# ---------------------------------------------------------------- 1. opening

def hero():
    a = Art("hero", 1000, 640, "MATHEUS in orange and BEIRUTH in black, in giant letters on cream paper, with his 3D character in front. "
            "From the interface to the data layer. Python, Java, TypeScript, React.")
    frame(a, CREAM)
    s1, s2 = fit("MATHEUS", 640), fit("BEIRUTH", 690)
    y1 = 40 + cap(s1)
    y2 = y1 + 20 + cap(s2)
    n = 0
    for text, size, x, y, col in (("MATHEUS", s1, 36, y1, ORANGE), ("BEIRUTH", s2, 964 - 690, y2, INK)):
        for i, d in enumerate(glyphs(text, size, track=size * .012)[0]):
            a.add(f'<path class="ln" style="animation-delay:{n * .07:.2f}s,{1.1 + n * .05:.2f}s" transform="translate({x},{y:g})" d="{d}" fill="{col}" '
                  f'stroke="{col}" stroke-width="2.5" pathLength="1" stroke-dasharray="1"/>')
            n += 1
    m, k = a.para(38, 430, "From the interface to the data layer.", 46, 250, 1.14, "L")
    a.add('<g class="in">', m, f'<rect x="38" y="610" width="70" height="4" fill="{ORANGE}"/></g>')
    # the letter
    a.defs.append('<filter id="soft" x="-30%" y="-30%" width="160%" height="160%"><feGaussianBlur stdDeviation="9"/></filter>')
    a.add('<g class="card"><g transform="rotate(-2 820 520)">'
          '<rect x="690" y="412" width="276" height="260" fill="#6b4a33" opacity=".28" filter="url(#soft)"/>'
          f'<rect x="684" y="398" width="276" height="280" fill="{PAPER}"/>')
    for i, t in enumerate(("Python", "Java", "TypeScript", "React")):
        a.add(a.text(712, 448 + i * 53, t, 49, "S"), f'<rect x="712" y="{461 + i * 53}" width="222" height="2" fill="{INK}" opacity=".16"/>'
              f'<circle cx="926" cy="{434 + i * 53}" r="7" fill="{ORANGE}"/>')
    a.add('</g></g>')
    a.add(f'<g class="me"><image href="{data("chibi.webp")}" x="296" y="276" width="404" height="375"/></g></g>')
    a.css.append(
        "@keyframes ln{from{stroke-dashoffset:1}to{stroke-dashoffset:0}}@keyframes fl{from{fill-opacity:0}to{fill-opacity:1}}"
        "@keyframes in{from{opacity:0;transform:translateY(24px)}}@keyframes me{from{transform:translateY(400px)}}"
        "@keyframes card{from{transform:translateY(300px) rotate(8deg)}}"
        ".ln{animation:ln 1.1s ease-in-out both,fl .5s ease-out both}"
        ".me{animation:me 1.1s cubic-bezier(.2,.9,.25,1) 1.5s both}.in{animation:in .8s ease-out 2.1s both}"
        ".card{transform-origin:820px 640px;animation:card .9s cubic-bezier(.2,.9,.25,1) 2.2s both}")
    a.save()


# ---------------------------------------------------------------- 2. buttons

def buttons():
    for name, dark in (("Portfolio", 1), ("LinkedIn", 0), ("CV", 0), ("Projects", 0)):
        a = Art(f"btn-{name.lower()}", 240, 88, name)
        bg, fg, dot, arrow = (ORANGE, INK, INK, CREAM) if dark else (INK, CREAM, ORANGE, INK)
        a.add(f'<rect x="2" y="4" width="236" height="80" rx="40" fill="{bg}"/><rect x="2.5" y="4.5" width="235" height="79" rx="39.5" fill="none" stroke="#f3eee6" stroke-opacity=".28"/>',
              a.text(30, 60, name, 47, "S", fg),
              f'<circle cx="198" cy="44" r="30" fill="{dot}"/><path d="M188 54L208 34M192 34H208V50" fill="none" stroke="{arrow}" stroke-width="5"/>')
        a.save()


# ---------------------------------------------------------------- 3. five spreads of the same book

def trackio():
    a = Art("trackio", 1000, 780, TEXT["trackio"])
    desk(a)
    mug(a, 962, 44, 88, 200)
    b = Book(a, 34, 58, 880, 650)
    L, R = b.left(), b.right()
    b.page(1, built_with(a, R, 122, STACK["trackio"], 354))
    p, w = glyphs("TRACKIO", 1000)
    size = 362 / w * 1000
    b.page(-1, f'<rect x="{b.g - b.p}" y="60" width="{b.p}" height="290" fill="#02110f"/>'
           f'<image href="{data("screens/book-trackio.webp")}" x="{b.g - b.p - 4}" y="66" width="{b.p + 6}" height="{(b.p + 6) * 558 / 900:.0f}"/>',
           word("TRACKIO", size, L - 4, 350 + 24 + cap(size), INK)[0],
           a.para(L, 524, "A task API with a Kanban board, a dashboard and 55 automated tests.", 33, 364)[0])
    pencil(a, 946, 250, 420, 7)
    a.add("</g>")
    a.save()


def transflow():
    a = Art("transflow", 1000, 800, TEXT["transflow"])
    desk(a, True)
    plant(a, -40, 690, (-34, -4, 24), .8)
    b = Book(a, 86, 52, 880, 682, left="#0f172a")
    L, R = b.left(), b.right(0)
    a.defs.append(f'<clipPath id="sc"><rect x="{R}" y="50" width="{b.p}" height="236"/></clipPath>')
    b.page(1, f'<g clip-path="url(#sc)"><image class="pan" href="{data("screens/transflow.webp")}" x="{R - 132}" y="50" width="870" height="313"/></g>',
           built_with(a, R + 40, 336, STACK["transflow"], 356, slash="#4f46e5"))
    size = 364 / glyphs("TRANSFLOW", 1000)[1] * 1000
    # a ride: from the request to the settled balance
    road = f"M{L + 22} 300C{L + 90} 100 {L + 150} 110 {L + 190} 210S{L + 290} 350 {L + 344} 132"
    b.page(-1, f'<path d="{road}" fill="none" stroke="#33406b" stroke-width="16" stroke-linecap="round"/>'
           f'<path class="route" d="{road}" fill="none" stroke="#818cf8" stroke-width="5" stroke-dasharray="14 12" stroke-linecap="round"/>'
           f'<circle cx="{L + 22}" cy="300" r="15" fill="#818cf8"/><circle cx="{L + 344}" cy="132" r="15" fill="#34d399"/>'
           f'<circle class="ride" r="13" fill="#fff" stroke="#34d399" stroke-width="6" style="offset-path:path(\'{road}\')"/>',
           word("TRANSFLOW", size, L - 2, 410 + cap(size), "#ffffff")[0],
           a.para(L, 410 + cap(size) + 62, "Rides become events, and a worker settles the driver's balance.", 36, 360, fill="#dbe2f5")[0])
    a.add("</g>")
    a.css.append("@keyframes route{to{stroke-dashoffset:-104}}.route{animation:route 3s linear infinite}"
                 "@keyframes ride{0%{offset-distance:0%}80%,100%{offset-distance:100%}}.ride{offset-distance:52%;animation:ride 6s ease-in-out infinite}"
                 "@keyframes pan{0%,14%{transform:none}48%,62%{transform:translateX(-310px)}96%,100%{transform:none}}"
                 ".pan{animation:pan 18s ease-in-out 3s infinite}")
    a.save()


def gestao():
    a = Art("gestao-ativa", 1000, 850, TEXT["gestao-ativa"])
    green = "#22c55e"
    desk(a)
    snapshot(a, 640, -70, 300, 9, "screens/trackio.webp", 1000, 631)
    b = Book(a, 34, 70, 880, 710, right="#040806")
    L, R = b.left(), b.right(34)
    big = 356 / glyphs("GESTÃO", 1000)[1] * 1000
    b.page(1, f'<image href="{data("screens/book-gestao.webp")}" x="{b.g}" y="78" width="{b.p + 40}" height="{(b.p + 40) * 480 / 1000:.0f}"/>',
           word("GESTÃO", big, R - 2, 316 + cap(big) + 34, green)[0], word("ATIVA", big, R - 2, 316 + 2 * cap(big) + 50, green)[0],
           a.para(R + 2, 316 + 2 * cap(big) + 104, "Bank statements in, categorized spending and recurring charges out.", 34, 372, fill="#e7f5ec")[0])
    b.page(-1, built_with(a, L, 134, STACK["gestao-ativa"], 360, slash="#15803d", size=42, lead=1.28),
           f'<svg x="{L}" y="558" width="364" height="184" viewBox="0 0 680 344" preserveAspectRatio="xMinYMin slice"><image href="{data("screens/gestao.webp")}" width="800" height="344"/></svg>')
    plant(a, 1074, 800, (190, 218, 246), .8)
    a.add("</g>")
    a.save()


def stayon():
    a = Art("stayon", 1000, 900, TEXT["stayon"])
    desk(a, True)
    pencil(a, 38, 170, 440, -5)
    b = Book(a, 86, 54, 880, 780, left="#000000")
    R = b.right()
    size = 354 / glyphs("STAYON", 1000)[1] * 1000
    y = 96 + cap(size)
    b.page(1, word("STAYON", size, R - 3, y, INK)[0],
           a.para(R, y + 52, "Blocks distracting apps until your focus session ends.", 34, 356)[0],
           built_with(a, R, y + 186, STACK["stayon"], 356, slash="#b45f06", size=39, lead=1.18))
    b.page(-1, f'<image class="ph" href="{data("screens/book-stayon.webp")}" x="{b.g - b.p - 34}" y="110" width="{b.p * .55 / .49:.0f}" '
           f'height="{b.p * .55 / .49 * 1228 / 900:.0f}"/>')
    a.add("</g>")
    a.css.append("@keyframes ph{0%,100%{transform:none}50%{transform:translateY(-14px)}}.ph{animation:ph 7s ease-in-out infinite}")
    a.save()


def orbia():
    a = Art("orbia", 1000, 1010, TEXT["orbia"])
    desk(a)
    mug(a, 30, 960, 90, 60)
    b = Book(a, 34, 50, 900, 890)
    L, R = b.left(), b.right()
    x0, mw = b.g - b.p, 2 * b.p
    mh = mw * 425 / 900
    img = f'<image href="{data("screens/orbia-mapa.webp")}" x="{x0}" y="-36" width="{mw}" height="{mh:.0f}"/>'
    a.defs.append(f'<g id="mp"><clipPath id="mc"><rect x="{x0}" y="50" width="{mw}" height="236"/></clipPath><g clip-path="url(#mc)">{img}</g></g>')
    pin = "M0 0C-5-15-17-21-17-35A17 17 0 1 1 17-35C17-21 5-15 0 0Z"
    pins = lambda ps: "".join(
        f'<g transform="translate({x},{y})"><g class="pin" style="animation-delay:{1.8 + i * .3:.1f}s"><path d="{pin}" fill="{ORANGE}" stroke="{PAPER}" stroke-width="3"/>'
        f'<circle cy="-35" r="6" fill="{PAPER}"/></g></g>' for i, (x, y) in enumerate(ps))
    b.page(1, '<use href="#mp"/>', pins(((548, 182), (640, 136), (738, 154))),
           built_with(a, R, 332, STACK["orbia"], 372, slash="#a9740f", size=39, lead=1.19))
    size = 366 / glyphs("ORBIA", 1000)[1] * 1000
    b.page(-1, '<use href="#mp"/>', pins(((226, 192), (420, 214))),
           word("ORBIA", size, L - 4, 326 + cap(size), INK)[0],
           a.para(L, 326 + cap(size) + 64, "Companies, their projects and yearly surveys in one panel.", 36, 368)[0],
           a.para(L, 326 + cap(size) + 206, "Portfolio version of a team project.", 30, 368, fill=EMBER)[0],
           f'<svg x="{L}" y="728" width="364" height="176" viewBox="0 10 800 387" preserveAspectRatio="xMidYMin slice"><image href="{data("screens/book-orbia.webp")}" width="800" height="493"/></svg>')
    pencil(a, 962, 330, 430, 3)
    a.add("</g>")
    a.css.append("@keyframes pin{0%{transform:translateY(-300px)}70%{transform:none}84%{transform:translateY(-12px)}100%{transform:none}}"
                 ".pin{animation:pin .8s ease-in both}")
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
    a = Art("tech-stack", 1000, 1040, f"Night sky with four constellations. {names}.")
    frame(a, NIGHT)
    rnd = random.Random(20)
    dots = []
    for i in range(170):
        x, y, r = rnd.uniform(8, 992), rnd.uniform(8, 1032), rnd.choice((1, 1.3, 1.6, 2.3))
        tw = f' class="tw" style="animation-delay:-{rnd.uniform(0, 5):.1f}s"' if i % 5 == 0 else ""
        dots.append(f'<circle cx="{x:.0f}" cy="{y:.0f}" r="{r}"{tw}/>')
    a.add(f'<g fill="{CREAM}" opacity=".62">{"".join(dots)}</g>')
    a.defs += [rad("halo", [(0, "#ffb27d", .55), (.5, ORANGE, .2), (1, ORANGE, 0)]),
               lin("tail", [(0, CREAM, 0), (1, CREAM, 1)], 1, 0)]
    a.add('<g transform="rotate(24 200 60)"><rect class="shoot" x="0" y="60" width="150" height="3" rx="1.5" fill="url(#tail)"/></g>')
    # the jump through the stars that opens this section on the site
    rays = "".join(f'<rect x="{rnd.uniform(60, 420):.0f}" y="-1.5" width="{rnd.uniform(60, 240):.0f}" height="{rnd.choice((2, 3, 4))}" rx="2" '
                   f'transform="rotate({i * 7.5 + rnd.uniform(-3, 3):.1f})"/>' for i in range(48))
    a.add(f'<g transform="translate(500,520)"><g class="warp" fill="#ffc9a8" opacity="0">{rays}</g></g>')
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
    a.add("</g>")
    a.css.append("@keyframes warp{0%{transform:scale(.1);opacity:0}30%{opacity:.9}100%{transform:scale(3.4);opacity:0}}.warp{animation:warp 1.5s ease-in both}"
                 "@keyframes tw{50%{opacity:.15}}.tw{animation:tw 4s ease-in-out infinite}"
                 "@keyframes halo{50%{opacity:.45}}.halo{animation:halo 5s ease-in-out infinite}"
                 "@keyframes ln{from{stroke-dashoffset:1}to{stroke-dashoffset:0}}.ln{animation:ln 1.2s ease-out both}"
                 "@keyframes shoot{0%,86%{transform:translateX(-300px);opacity:0}88%{opacity:1}96%,100%{transform:translateX(1200px);opacity:0}}"
                 ".shoot{opacity:0;animation:shoot 11s linear infinite}")
    a.save()


# ---------------------------------------------------------------- 5. back cover

def footer():
    a = Art("footer", 1000, 560, "Let's get the next project off the page. Matheus Beiruth's 3D character stands in front of a line of technology icons.")
    frame(a, ORANGE)
    a.defs.append('<clipPath id="pn"><path transform="translate(16,18) scale(.688,.702)" d="M25 36H540C565 36 570 0 600 0H807C837 0 842 36 867 36H1382Q1407 36 1407 61V697Q1407 722 1382 722'
                  'H1240C1220 722 1215 747 1195 747H212C192 747 187 722 167 722H25Q0 722 0 697V61Q0 36 25 36Z"/></clipPath>')
    a.add(f'<g clip-path="url(#pn)"><rect width="1000" height="560" fill="{INK}"/>'
          f'<g class="topo" transform="translate(-20,0) scale(.75)">{(SRC / "topo.svg").read_text(encoding="utf8")}</g>')
    big = lambda t, x, y: word(t, 104, x, y, CREAM)[0]
    w1, w2 = glyphs("LET'S GET", 104)[1], width("the next", 84, "L")
    x = 500 - (w1 + 20 + w2) / 2
    a.add(big("LET'S GET", x, 136), a.text(x + w1 + 20, 136, "the next", 84, "L", "#ffa27c"))
    w1, w2 = width("project", 84, "L"), glyphs("OFF THE PAGE", 104)[1]
    x = 500 - (w1 + 20 + w2) / 2
    a.add(a.text(x, 230, "project", 84, "L", "#ffa27c"), big("OFF THE PAGE", x + w1 + 20, 230))
    names = ["python", "fastapi", "django", "java", "spring", "typescript", "react", "nextjs", "kotlin", "postgresql", "docker"]
    step = 118
    a.defs.append('<g id="row">' + "".join(f'<circle cx="{59 + i * step}" cy="400" r="44" fill="{CREAM}"/>' + icon(n, 59 + i * step, 400, 52)
                                           for i, n in enumerate(names)) + "</g>")
    run = step * len(names)
    a.add(f'<g class="run"><use href="#row"/><use href="#row" x="{run}"/></g>')
    a.add(f'<image class="me" href="{data("chibi.webp")}" x="330" y="248" width="340" height="316"/></g></g>')
    a.css.append(f"@keyframes run{{to{{transform:translateX(-{run}px)}}}}.run{{animation:run 34s linear infinite}}"
                 "@keyframes me{0%,100%{transform:translateY(6px)}50%{transform:none}}.me{animation:me 5s ease-in-out infinite}")
    a.save()


# ---------------------------------------------------------------- facts, each one read in the project's own README

STACK = {
    "trackio": ["Java 17", "Spring Boot 3.3", "Spring Web", "Spring Data JPA", "PostgreSQL", "H2", "Bean Validation",
                "Swagger / OpenAPI", "Maven", "JUnit 5", "AssertJ", "Mockito", "Cucumber", "Docker Compose", "HTML", "CSS", "JavaScript"],
    "transflow": ["Python 3.11", "FastAPI", "Pydantic", "RabbitMQ", "FastStream", "MongoDB", "Motor", "Redis", "pytest",
                  "Docker Compose", "Nginx", "HTML5", "Tailwind CSS", "JavaScript"],
    "gestao-ativa": ["Next.js 16", "React 19", "TypeScript 5", "Recharts", "Framer Motion", "Python", "FastAPI", "Uvicorn",
                     "slowapi", "pdfplumber", "pandas", "thefuzz", "SQLite", "Stripe", "Vercel", "Render"],
    "stayon": ["React Native 0.81", "Expo SDK 54", "TypeScript", "Expo Router", "Kotlin native module", "AsyncStorage",
               "SecureStore", "IndexedDB", "XChaCha20-Poly1305", "node --test", "tsx", "ESLint", "GitHub Actions"],
    "orbia": ["Python 3.11+", "Django 5.2", "Gunicorn", "WhiteNoise", "Pillow", "django-allauth", "SimpleJWT", "crispy-forms",
              "python-dotenv", "PostgreSQL", "SQLite", "psycopg", "dj-database-url", "xhtml2pdf", "Bootstrap 5.3", "Leaflet 1.9",
              "Chart.js 4", "Font Awesome 6", "geopy", "Nominatim / OpenStreetMap", "Inter"],
}
TEXT = {
    "trackio": "A book open on a desk at the Trackio spread, with its task list on screen.",
    "transflow": "The TransFlow spread: a ride travels a road on the left page, its control panel is on the right.",
    "gestao-ativa": "The Gestão Ativa spread, with its dashboard on two monitors.",
    "stayon": "The StayOn spread, with two phones showing a focus session and the weekly routine.",
    "orbia": "The Orbia spread, with its company map printed across both pages.",
}

if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for make in (hero, buttons, trackio, transflow, gestao, stayon, orbia, night, footer):
        make()
