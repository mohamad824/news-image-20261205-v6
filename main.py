#!/usr/bin/env python3
"""THE WORLD IN ONE DAY — Saturday 5 December 2026 (mid-day edition).

One-page broadsheet rendered with the Python standard library only:
glyph outlines ship in fontdata.py (Liberation, SIL OFL 1.1), all shapes
are rasterised with 3x supersampling for smooth anti-aliased edges, and
the PNG is encoded by hand. Writes entry.png into MAKEFUN_OUTPUT_DIR
(fallback /output). Deterministic: no clock, no randomness, no network.
"""
import base64
import math
import os
import struct
import sys
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fontdata import CHARS_B64, FONT_B64

W = H = 1024
SS = 3  # supersampling factor per axis

# ---------------------------------------------------------------- fonts
def _decode_fonts():
    raw = zlib.decompress(base64.b64decode(FONT_B64))
    chars = base64.b64decode(CHARS_B64).decode("utf-8")
    fonts = {}
    pos = 0
    while pos < len(raw):
        key = raw[pos:pos + 2].decode("ascii"); pos += 2
        upem = struct.unpack_from(">H", raw, pos)[0]; pos += 2
        glyphs = {}
        for ch in chars:
            adv = struct.unpack_from(">H", raw, pos)[0]; pos += 2
            ncont = raw[pos]; pos += 1
            contours = []
            for _ in range(ncont):
                npts = struct.unpack_from(">H", raw, pos)[0]; pos += 2
                x, y = struct.unpack_from(">hh", raw, pos); pos += 4
                pts = [(x, y)]
                for _ in range(npts - 1):
                    dx, dy = struct.unpack_from(">bb", raw, pos); pos += 2
                    x += dx; y += dy; pts.append((x, y))
                contours.append(pts)
            glyphs[ch] = (adv, contours)
        fonts[key] = (upem, glyphs)
    return fonts

FONTS = _decode_fonts()
# font keys: SB serif bold, SR serif, SI serif italic, AB sans bold, AR sans

# ---------------------------------------------------------------- canvas
canvas = bytearray(W * H * 3)

def fill_rect(x, y, w, h, color):
    x, y, w, h = int(round(x)), int(round(y)), int(round(w)), int(round(h))
    x0, y0 = max(0, x), max(0, y)
    x1, y1 = min(W, x + w), min(H, y + h)
    if x1 <= x0 or y1 <= y0:
        return
    row = bytes(color) * (x1 - x0)
    for yy in range(y0, y1):
        i = (yy * W + x0) * 3
        canvas[i:i + len(row)] = row

def _draw_spans(spans, ox, oy, color, clip=None):
    r, g, b = color
    solid = bytes(color)
    for (y, x0, x1, cov) in spans:
        yy = y + oy
        if yy < 0 or yy >= H:
            continue
        xa, xb = x0 + ox, x1 + ox
        if clip is not None:
            if yy < clip[1] or yy >= clip[3]:
                continue
            xa = max(xa, clip[0]); xb = min(xb, clip[2] - 1)
        xa = max(xa, 0); xb = min(xb, W - 1)
        if xb < xa:
            continue
        base = (yy * W + xa) * 3
        n = xb - xa + 1
        if cov >= 9:
            canvas[base:base + n * 3] = solid * n
        else:
            inv = 9 - cov
            sr, sg, sb = r * cov, g * cov, b * cov
            i = base
            for _ in range(n):
                canvas[i] = (canvas[i] * inv + sr) // 9
                canvas[i + 1] = (canvas[i + 1] * inv + sg) // 9
                canvas[i + 2] = (canvas[i + 2] * inv + sb) // 9
                i += 3

# ---------------------------------------------------------------- raster
def rasterize(contours):
    """Non-zero-winding scanline fill at SS x SS point samples.
    contours: list of [(x, y), ...] in pixel coords. Returns merged spans."""
    edges = []
    miny = 1e9; maxy = -1e9
    for c in contours:
        if len(c) < 2:
            continue
        for i in range(len(c)):
            x1, y1 = c[i]; x2, y2 = c[(i + 1) % len(c)]
            if y1 == y2:
                continue
            edges.append((x1, y1, x2, y2))
            if y1 < miny: miny = y1
            if y1 > maxy: maxy = y1
    if not edges:
        return []
    spans = []
    ceil = math.ceil
    for y in range(int(math.floor(miny)), int(ceil(maxy))):
        cov = {}
        for s in range(SS):
            yc = (y * SS + s + 0.5) / SS
            cross = []
            for (x1, y1, x2, y2) in edges:
                if (y1 <= yc < y2) or (y2 <= yc < y1):
                    cross.append((x1 + (yc - y1) * (x2 - x1) / (y2 - y1),
                                  1 if y2 > y1 else -1))
            if not cross:
                continue
            cross.sort()
            wind = 0; start = None
            for (x, d) in cross:
                if wind == 0:
                    start = x
                wind += d
                if wind == 0 and start is not None:
                    sx0 = int(ceil(start * SS - 0.5)); sx1 = int(ceil(x * SS - 0.5)) - 1
                    for sx in range(sx0, sx1 + 1):
                        cov[sx] = cov.get(sx, 0) + 1
                    start = None
        if not cov:
            continue
        pix = {}
        for sx, c in cov.items():
            p = sx // SS
            pix[p] = pix.get(p, 0) + c
        xs = sorted(pix)
        run_x = xs[0]; run_c = pix[xs[0]]; prev = xs[0]
        for x in xs[1:]:
            if x == prev + 1 and pix[x] == run_c:
                prev = x; continue
            spans.append((y, run_x, prev, run_c))
            run_x = x; run_c = pix[x]; prev = x
        spans.append((y, run_x, prev, run_c))
    return spans

def poly(points, color, clip=None):
    _draw_spans(rasterize([points]), 0, 0, color, clip)

def polys(contours, color, clip=None):
    _draw_spans(rasterize(contours), 0, 0, color, clip)

def circle_pts(cx, cy, r, n=28):
    return [(cx + r * math.cos(2 * math.pi * i / n),
             cy + r * math.sin(2 * math.pi * i / n)) for i in range(n)]

def circle(cx, cy, r, color, clip=None):
    poly(circle_pts(cx, cy, r), color, clip)

def ellipse(cx, cy, rx, ry, color, clip=None):
    poly([(cx + rx * math.cos(2 * math.pi * i / 28),
           cy + ry * math.sin(2 * math.pi * i / 28)) for i in range(28)], color, clip)

def line(x1, y1, x2, y2, w, color, clip=None):
    dx, dy = x2 - x1, y2 - y1
    ln = math.hypot(dx, dy) or 1.0
    nx, ny = -dy / ln * w / 2, dx / ln * w / 2
    quad = [(x1 + nx, y1 + ny), (x2 + nx, y2 + ny), (x2 - nx, y2 - ny), (x1 - nx, y1 - ny)]
    polys([quad, circle_pts(x1, y1, w / 2, 12), circle_pts(x2, y2, w / 2, 12)], color, clip)

def polyline(points, w, color, clip=None):
    contours = []
    for i in range(len(points) - 1):
        x1, y1 = points[i]; x2, y2 = points[i + 1]
        dx, dy = x2 - x1, y2 - y1
        ln = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / ln * w / 2, dx / ln * w / 2
        contours.append([(x1 + nx, y1 + ny), (x2 + nx, y2 + ny),
                         (x2 - nx, y2 - ny), (x1 - nx, y1 - ny)])
        contours.append(circle_pts(x1, y1, w / 2, 10))
    contours.append(circle_pts(points[-1][0], points[-1][1], w / 2, 10))
    polys(contours, color, clip)

def arc(cx, cy, r, a0, a1, w, color, clip=None, n=24):
    pts = [(cx + r * math.cos(a0 + (a1 - a0) * i / n),
            cy + r * math.sin(a0 + (a1 - a0) * i / n)) for i in range(n + 1)]
    polyline(pts, w, color, clip)

def iso_box(x, y, w, h, d, top_c, front_c, side_c, clip=None):
    """Extruded box: front face at (x, y, w, h), depth offset (d, -d*0.55)."""
    dy = -d * 0.55
    poly([(x + w, y), (x + w + d, y + dy), (x + w + d, y + h + dy), (x + w, y + h)], side_c, clip)
    poly([(x, y), (x + d, y + dy), (x + w + d, y + dy), (x + w, y)], top_c, clip)
    fill_rect(int(round(x)), int(round(y)), int(round(w)), int(round(h)), front_c) \
        if clip is None else poly([(x, y), (x + w, y), (x + w, y + h), (x, y + h)], front_c, clip)

# ---------------------------------------------------------------- text
_glyph_cache = {}

def _glyph(font, size, ch, frac):
    key = (font, size, ch, frac)
    hit = _glyph_cache.get(key)
    if hit is not None:
        return hit
    upem, glyphs = FONTS[font]
    adv, contours = glyphs.get(ch, glyphs["?"])
    scale = size * 4.0 / upem
    ox = frac / SS
    px = [[(x * scale + ox, -y * scale) for (x, y) in c] for c in contours]
    spans = rasterize(px) if px else []
    out = (spans, adv * scale)
    _glyph_cache[key] = out
    return out

def text_width(s, font, size, tracking=0.0):
    upem, glyphs = FONTS[font]
    scale = size * 4.0 / upem
    w = 0.0
    for ch in s:
        w += glyphs.get(ch, glyphs["?"])[0] * scale + tracking
    return w - (tracking if s else 0.0)

def draw_text(x, baseline, s, font, size, color, clip=None, tracking=0.0, align="left"):
    if align == "center":
        x -= text_width(s, font, size, tracking) / 2
    elif align == "right":
        x -= text_width(s, font, size, tracking)
    by = int(round(baseline))
    for ch in s:
        sub = int(round(x * SS))
        frac = sub % SS
        spans, adv = _glyph(font, size, ch, frac)
        if spans:
            _draw_spans(spans, sub // SS, by, color, clip)
        x += adv + tracking
    return x

def wrap(s, font, size, maxw, tracking=0.0):
    lines = []
    cur = ""
    for word in s.split(" "):
        trial = word if not cur else cur + " " + word
        if cur and text_width(trial, font, size, tracking) > maxw:
            lines.append(cur); cur = word
        else:
            cur = trial
    if cur:
        lines.append(cur)
    return lines

def draw_para(x, ytop, s, font, size, color, maxw, leading, clip=None, align="left"):
    lines = wrap(s, font, size, maxw)
    base = ytop + size * 0.82
    for ln in lines:
        if align == "center":
            draw_text(x + maxw / 2, base, ln, font, size, color, clip, align="center")
        else:
            draw_text(x, base, ln, font, size, color, clip)
        base += leading
    return len(lines) * leading

def draw_rich(x, ytop, segments, maxw, leading, clip=None):
    """segments: [(text, font, size, color)]; word-wraps across segments."""
    words = []
    for (text, font, size, color) in segments:
        for w in text.split(" "):
            if w:
                words.append((w, font, size, color))
    lines = []
    cur = []; curw = 0.0
    for wd in words:
        ww = text_width(wd[0], wd[1], wd[2])
        sp = text_width(" ", wd[1], wd[2]) if cur else 0.0
        if cur and curw + sp + ww > maxw:
            lines.append(cur); cur = [wd]; curw = ww
        else:
            cur.append(wd); curw += sp + ww
    if cur:
        lines.append(cur)
    base = ytop + (segments[0][2] * 0.82 if segments else 0)
    for ln in lines:
        xx = x
        for (w, font, size, color) in ln:
            xx = draw_text(xx, base, w, font, size, color, clip)
            xx += text_width(" ", font, size)
        base += leading
    return len(lines) * leading

def rich_lines(segments, maxw):
    words = []
    for (text, font, size, color) in segments:
        for w in text.split(" "):
            if w:
                words.append((w, font, size, color))
    n = 1; curw = 0.0; first = True
    for wd in words:
        ww = text_width(wd[0], wd[1], wd[2])
        sp = 0.0 if first else text_width(" ", wd[1], wd[2])
        if not first and curw + sp + ww > maxw:
            n += 1; curw = ww
        else:
            curw += sp + ww
        first = False
    return n

# ---------------------------------------------------------------- palette
PAPER = (247, 241, 227)
INK = (26, 24, 22)
RED = (185, 31, 36)
DRED = (120, 16, 20)
NAVY = (20, 38, 74)
DNAVY = (12, 24, 48)
AMBER = (232, 163, 61)
GRAY = (92, 86, 76)
LGRAY = (150, 143, 130)
RULE = (60, 56, 50)
SKY = (205, 224, 236)
SEA = (110, 168, 196)
DSEA = (62, 120, 152)
SAND = (216, 190, 132)
DSAND = (176, 148, 92)
GREEN = (78, 122, 58)
DGREEN = (52, 88, 40)
GOLD = (201, 151, 43)
SAFFRON = (224, 123, 36)
WHITE = (255, 253, 248)
STEEL = (110, 118, 128)
DSTEEL = (66, 72, 82)
CREAM2 = (240, 232, 212)

MX = 28            # side margin
CW = W - 2 * MX    # content width = 968

def hrule(y, color=RULE, w=2, x0=MX, x1=W - MX):
    fill_rect(x0, y, x1 - x0, w, color)

def chip(x, y, text, bg, fg=WHITE, size=11, font="AB", pad=5):
    tw = text_width(text, font, size)
    fill_rect(int(x), int(y), int(tw + pad * 2), int(size + 7), bg)
    draw_text(x + pad, y + size * 0.82 + 3, text, font, size, fg)
    return tw + pad * 2

def num_disc(cx, cy, r, n, color=RED, size=12):
    circle(cx + 1.5, cy + 2.0, r, (90, 70, 60))
    circle(cx, cy, r, color)
    draw_text(cx, cy + size * 0.36, str(n), "AB", size, WHITE, align="center")

# ---------------------------------------------------------------- content
# (n, dateline, headline, body, source-line, lat, lon, legend-name)
LEADS = [
    (1, "MUSANDAM / STRAIT OF HORMUZ — MIDDLE EAST",
     "F-16 DOWN IN HORMUZ, PILOT PLUCKED FROM SEA BY DRONE BOAT",
     "A U.S. F-16 went down near the Strait of Hormuz on Friday; its pilot was "
     "rescued first by an unmanned surface vessel, then by Air Force rescuers, "
     "CENTCOM said. Trump said the pilot was in \u201cgreat shape\u201d and the cause "
     "unknown. Tankers were attacked Mon, Wed and Fri.",
     "CNN \u00b7 CENTCOM \u2014 SHOOTDOWN UNCONFIRMED", 26.56, 56.25, "Hormuz"),
    (2, "WASHINGTON / NEW YORK — GLOBAL MARKETS",
     "AMERICA LOSES JOBS, AI CRACKS, BITCOIN PLUNGES TO $44,000",
     "America lost 6,000 jobs in November against forecasts for a 90,000 gain; "
     "unemployment fell to 4.0% as 178,000 left the labour force, the BLS "
     "said. The Nasdaq fell 2.37%, Nvidia 7.81%. Bitcoin plunged to $44,077 by "
     "04:10 UTC Saturday, down 15.2%.",
     "REUTERS / BLS \u00b7 WSJ \u00b7 COINGECKO", 38.89, -77.03, "Washington"),
    (3, "WAMENA, HIGHLAND PAPUA — ASIA-PACIFIC",
     "PAPUA UNREST LEAVES 62 DEAD, 11,111 DRIVEN FROM HOMES",
     "At least 62 people died in unrest across Indonesia\u2019s Papua region, 39 in "
     "Wamena, police said Friday, with 69 injured and 11,111 displaced. The violence "
     "followed the 1 December anniversary of Papua\u2019s 1961 independence declaration. "
     "No higher toll verified by Saturday.",
     "AP \u00b7 INDONESIA NATIONAL POLICE", -4.10, 138.95, "Wamena"),
]

GRID = [
    (4, "KYIV — EUROPE", "BALLISTIC MISSILES HIT KYIV: TWO DEAD, TWELVE WOUNDED",
     "Missiles hit Kyiv Friday, killing two and wounding 11\u201312.",
     50.45, 30.52, "Kyiv"),
    (5, "REKO DIQ — ASIA-PACIFIC", "MILITANTS SEIZE HOSTAGES AT PAKISTAN COPPER GIANT",
     "Foreign hostages seized at Reko Diq camp; rescue under way.",
     29.00, 61.80, "Reko Diq"),
    (6, "SAROV — EUROPE", "BLAST KILLS FIVE AT RUSSIA\u2019S SECRET NUCLEAR CITY",
     "Five died in a gunpowder blast at Sarov; radiation normal.",
     54.92, 43.32, "Sarov"),
    (7, "MAHDIA COAST — AFRICA", "23 MIGRANTS DROWN OFF TUNISIA, FOUR OF THEM CHILDREN",
     "23 migrants, four children, drowned off Mahdia; 14\u201315 rescued.",
     35.50, 11.06, "Mahdia"),
    (8, "HAVANA — AMERICAS", "MYSTERY PLANE RAINS \u201cFREE ELECTIONS\u201d LEAFLETS ON HAVANA",
     "A plane rained \u201cfree elections\u201d leaflets on Havana Friday.",
     23.11, -82.36, "Havana"),
    (9, "JERUSALEM — MIDDLE EAST", "EISENKOT RACES SUNDAY DEADLINE TO REPLACE NETANYAHU",
     "Eisenkot holds 48 seats, needs 61; UTJ\u2019s seven hold balance.",
     31.77, 35.21, "Jerusalem"),
    (10, "MAIQUET\u00cdA — AMERICAS", "GONZ\u00c1LEZ COMES HOME; OPPOSITION DEMANDS 2027 VOTE",
     "Home after 27 months\u2019 exile; Machado demands 2027 election.",
     10.60, -66.99, "Maiquet\u00eda"),
    (11, "WAIRARAPA — ASIA-PACIFIC", "RECOUNT HOLDS LABOUR SEAT, BLOCKING LUXON MAJORITY",
     "McAnulty confirmed with 19,863 votes; Luxon denied majority.",
     -40.95, 175.65, "Wairarapa"),
    (12, "GENEVA — EUROPE", "SINDAROV SURVIVES GUKESH GAMBLE, LEADS 5\u00bd\u20133\u00bd",
     "Game 9 drawn in 41 moves; Sindarov keeps 5\u00bd\u20133\u00bd lead.",
     46.20, 6.14, "Geneva"),
    (13, "YANGON — ASIA-PACIFIC", "MONKS LEAD MARCHES AGAINST GENOCIDE VERDICT",
     "Monk-led marches reject ICJ genocide ruling against Myanmar.",
     16.80, 96.16, "Yangon"),
]

# (n, headline, body, lat, lon, legend-name)
WIRES = [
    (14, "ASIA FUTURES STEADY AFTER FRIDAY ROUT", "Nikkei 60,150, Hang Seng +89.", 35.68, 139.69, "Tokyo"),
    (15, "GOLD HOLDS NEAR $3,800, BRENT AT $91.63", "Brent settled $91.63.", 51.51, -0.13, "London"),
    (16, "TRADERS STILL PRICE 25BP FED HIKE WEDNESDAY", "94.6% odds; 4.00\u20134.25%.", 40.71, -74.00, "New York"),
    (17, "SUPREME COURT CLEARS FIRING-SQUAD EXECUTION", "Hasan, Sat 13:00 CT.", 31.13, -97.73, "Fort Hood"),
    (18, "BOLTON JAILED SIX MONTHS OVER CLASSIFIED NOTES", "$2.25m fine.", 38.99, -76.88, "Greenbelt"),
    (19, "SEOUL COURT CUTS YOON DRONE SENTENCE TO 23 YEARS", "Down from 30 years.", 37.56, 126.97, "Seoul"),
    (20, "ISRAEL SAYS SIX GUNMEN KILLED IN SOUTHERN SYRIA", "Near Daraa security zone.", 32.62, 36.10, "Daraa"),
    (21, "LAGARDE PICKED TO CHAIR WORLD ECONOMIC FORUM", "Unanimous vote Friday.", 46.20, 6.14, "Geneva"),
    (22, "OECD LIFTS WORLD GROWTH TO 3.2% FOR 2026", "Raised from 2.9%.", 48.85, 2.35, "Paris"),
    (23, "SPAIN LEANS RIGHTEST SINCE DEMOCRACY RETURNED", "PP\u2013Vox 184 seats; Vox 52.", 40.41, -3.70, "Madrid"),
    (24, "MADAGASCAR COURT ORDERS ARREST OF EX-PRESIDENT", "For Rajoelina and Ntsay.", -18.91, 47.52, "Antananarivo"),
    (25, "UAE QUITS SUDAN PEACE QUAD, KHARTOUM WELCOMES EXIT", "Three members remain.", 15.50, 32.56, "Khartoum"),
    (26, "STUBBS 136 POWERS SOUTH AFRICA PAST BANGLADESH", "Won by 123 runs.", -33.96, 25.60, "Gqeberha"),
    (27, "CHANG WHITEWASHES WILLIAMS 6-0 IN YORK", "Three Chinese in semis.", 53.96, -1.08, "York"),
    (28, "NVIDIA MISSES 10-Q DEADLINE, CITES CONTROL WEAKNESS", "Confirmed late Friday.", 37.35, -121.95, "Santa Clara"),
    (29, "OPENAI STUCK AT $50BN, MISSING Q4 TARGET", "WSJ: ~20% below target.", 37.77, -122.41, "San Francisco"),
    (30, "KOSPI PLUNGED 5% FRIDAY AS AI FEARS SPREAD", "KOSPI 5,241.55 Friday.", 37.56, 126.97, "Seoul"),
    (31, "$3.7BN LIQUIDATED AS FEAR GAUGE HITS 9", "24h liquidations, gauge 9.", 1.35, 103.82, "Singapore"),
    (32, "IRAN SAYS THREE TANKERS HIT MINES, BURNED", "IRGC claim; CENTCOM disputes.", 26.16, 56.24, "Khasab"),
    (33, "U.S. DESTROYS SECOND IRANIAN MINE DRONE", "CENTCOM: struck Thursday.", 26.56, 56.25, "Hormuz"),
    (34, "TROOPS DUE IN PAPUA SATURDAY AS SERVICES RESTORED", "Restoring power and fuel.", -2.53, 140.70, "Jayapura"),
    (35, "GAME 10 SUNDAY: GUKESH WHITE, MUST WIN", "14:00 GMT, Geneva.", 46.20, 6.14, "Geneva"),
    (36, "HAVANA PILOT FLEW WITH DOG, LANDED IN KEYS", "Pilot Mylrea, 37, and dog.", 24.66, -81.45, "Summerland Key"),
]

STATS = [
    ("\u22126,000", "JOBS LOST IN NOVEMBER"),
    ("$44,077", "BITCOIN, 04:10 UTC SAT"),
    ("62", "DEAD IN PAPUA UNREST"),
    ("\u22127.81%", "NVIDIA FRIDAY CLOSE"),
    ("5\u00bd\u20133\u00bd", "SINDAROV LEADS GUKESH"),
    ("3.2%", "OECD 2026 GROWTH"),
]

TIMELINE = [
    ("13:30", "Payrolls \u22126,000 released"),
    ("15:55", "Cuban jet over Havana"),
    ("17:44", "Madagascar warrant issued"),
    ("19:30", "Tunisia: 23 migrants dead"),
    ("21:00", "Wall St: Nasdaq \u22122.37%"),
    ("21:28", "Reko Diq attack reported"),
    ("23:05", "Bitcoin low $41,541"),
    ("04:38", "NZ recount: Labour holds"),
]

DATECHECK = [
    ("NEW IN THIS EDITION",
     "BTC plunge to $44,077 (low $41,541); Reko Diq hostages; NZ recount; Nvidia 10-Q miss."),
    ("HAPPENED 5 DEC",
     "BTC $44,077 by 04:10 UTC; recount 04:38 UTC; Reko Diq rescue under way; chess rest day."),
    ("EARLIER, REPORTED 5 DEC",
     "Payrolls, Wall St close, Kyiv, F-16, Papua toll, Tunisia, Havana, Game 9 \u2014 Fri 4 Dec; Sarov Thu."),
    ("BACKGROUND ONLY",
     "Papua 1961 anniversary (1 Dec); ICJ ruling 19 Nov; Spain vote 29 Nov; war since 28 Feb."),
    ("STILL TO COME",
     "Game 10 Sun 14:00 GMT; Eisenkot deadline Sun; Hasan execution Sat 19:00 UTC; Fed Wed 9 Dec."),
    ("UNVERIFIED \u2014 FLAGGED",
     "Shootdown unconfirmed; mines disputed; Reko Diq counts conflict; Papua toll police-only."),
]

# ---------------------------------------------------------------- header
def draw_header():
    fill_rect(0, 0, W, H, PAPER)
    hrule(7, RULE, 3)
    draw_text(MX, 22, "THE WORLD IN ONE DAY \u2014 MID-DAY EDITION", "AB", 11, INK, tracking=0.6)
    draw_text(W - MX, 22, "36 STORIES \u00b7 6 REGIONS \u00b7 CUT-OFF 05:30 UTC", "AB", 11, INK,
              tracking=0.6, align="right")
    draw_text(W / 2, 60, "Saturday 5 December 2026", "SB", 42, INK, align="center")
    draw_text(W / 2, 79, "F-16 down in Hormuz \u2014 America loses jobs as Bitcoin plunges "
                         "\u2014 Papua unrest leaves 62 dead",
              "SI", 16.5, RED, align="center")
    hrule(84, RULE, 2)

def draw_stats(y=88):
    colw = CW / 6
    for i, (num, cap) in enumerate(STATS):
        x = MX + i * colw
        if i:
            fill_rect(int(x - 1), y + 2, 1, 30, LGRAY)
        draw_text(x + 8, y + 22, num, "SB", 25, RED)
        draw_text(x + 8, y + 35, cap, "AB", 11, INK, tracking=0.1)
    hrule(y + 40, RULE, 2)
    return y + 42

def draw_timeline(y):
    fill_rect(MX, y, CW, 40, NAVY)
    draw_text(MX + 8, y + 16, "THE DAY", "AB", 11, AMBER, tracking=0.6)
    draw_text(MX + 8, y + 31, "IN UTC", "AB", 11, AMBER, tracking=0.6)
    colw = (CW - 72) / 4
    for i, (t, txt) in enumerate(TIMELINE):
        cx = MX + 64 + (i % 4) * colw
        base = y + 16 + (i // 4) * 15
        draw_text(cx, base, t, "AB", 11.5, AMBER)
        tw = text_width(t + " ", "AB", 11.5)
        draw_text(cx + tw, base, txt, "AR", 11, WHITE)
    return y + 40

# ---------------------------------------------------------------- lead art
def _tanker(x, y, s, hull, clip):
    # extruded tanker: hull + superstructure + containers, bow to the right
    poly([(x, y), (x + 54 * s, y), (x + 64 * s, y + 7 * s), (x + 56 * s, y + 13 * s),
          (x + 4 * s, y + 13 * s)], hull, clip)
    poly([(x, y), (x + 4 * s, y - 3 * s), (x + 58 * s, y - 3 * s), (x + 54 * s, y)], DSTEEL, clip)
    fill_rect(int(x + 6 * s), int(y - 11 * s), int(9 * s), int(8 * s), WHITE) if clip is None else \
        poly([(x + 6 * s, y - 11 * s), (x + 15 * s, y - 11 * s), (x + 15 * s, y - 3 * s),
              (x + 6 * s, y - 3 * s)], WHITE, clip)
    for i, c in enumerate((RED, AMBER, TEAL if False else GREEN)):
        cx = x + (19 + i * 11) * s
        poly([(cx, y - 3 * s), (cx + 9 * s, y - 3 * s), (cx + 9 * s, y - 8 * s),
              (cx, y - 8 * s)], c, clip)

TEAL = (46, 110, 106)

def lead_art_1(x, y, w, h):
    clip = (int(x), int(y), int(x + w), int(y + h))
    fill_rect(int(x), int(y), int(w), int(h), SEA)
    for i in range(4):  # sea banding
        fill_rect(int(x), int(y + h * 0.30 + i * 6), int(w), 2, DSEA)
    # Iran (top) and Oman (bottom) landmasses with extruded edges
    poly([(x, y), (x + w * 0.62, y), (x + w * 0.70, y + h * 0.20), (x + w * 0.52, y + h * 0.34),
          (x + w * 0.30, y + h * 0.30), (x, y + h * 0.22)], DSAND, clip)
    poly([(x, y), (x + w * 0.62, y), (x + w * 0.70, y + h * 0.20), (x + w * 0.52, y + h * 0.34),
          (x + w * 0.30, y + h * 0.30), (x, y + h * 0.22)], SAND, clip)
    poly([(x, y + h), (x, y + h * 0.74), (x + w * 0.34, y + h * 0.68), (x + w * 0.55, y + h * 0.82),
          (x + w * 0.80, y + h * 0.78), (x + w, y + h * 0.86), (x + w, y + h)], SAND, clip)
    draw_text(x + w * 0.30, y + 12, "IRAN", "AB", 11, DSTEEL, clip)
    draw_text(x + w - 40, y + h - 5, "OMAN", "AB", 11, DSTEEL, clip)
    _tanker(x + w * 0.60, y + h * 0.52, 0.95, DNAVY, clip)
    _tanker(x + w * 0.06, y + h * 0.56, 0.62, (40, 52, 84), clip)
    # mines in the channel
    for (mx, my) in ((0.44, 0.50), (0.52, 0.60), (0.38, 0.62)):
        cx, cy = x + w * mx, y + h * my
        for a in range(6):
            ang = a * math.pi / 3
            line(cx, cy, cx + 6 * math.cos(ang), cy + 6 * math.sin(ang), 2.2, INK, clip)
        circle(cx, cy, 3.4, INK, clip)
    # F-16 top-left, angled down
    jx, jy = x + w * 0.16, y + h * 0.36
    poly([(jx, jy), (jx + 34, jy + 7), (jx + 40, jy + 10), (jx + 22, jy + 12),
          (jx + 16, jy + 20), (jx + 10, jy + 12), (jx - 2, jy + 9)], STEEL, clip)
    poly([(jx + 12, jy + 3), (jx + 24, jy + 6), (jx + 18, jy + 10), (jx + 10, jy + 8)], DSTEEL, clip)
    chip(jx - 4, jy - 13, "F-16", DNAVY, size=11)
    # parachuting pilot centre
    px, py = x + w * 0.42, y + h * 0.30
    poly([(px - 13, py), (px + 13, py), (px + 8, py - 8), (px - 8, py - 8)], SAFFRON, clip)
    line(px - 12, py, px, py + 12, 1.6, INK, clip)
    line(px + 12, py, px, py + 12, 1.6, INK, clip)
    circle(px, py + 14, 3.2, INK, clip)
    line(px, py + 17, px, py + 24, 3, INK, clip)
    # drone boat racing in with wake
    bx, by = x + w * 0.52, y + h * 0.64
    poly([(bx, by), (bx + 30, by), (bx + 36, by + 5), (bx + 6, by + 7)], WHITE, clip)
    poly([(bx + 12, by - 5), (bx + 22, by - 5), (bx + 24, by), (bx + 10, by)], DNAVY, clip)
    polyline([(bx - 4, by + 6), (bx - 16, by + 9), (bx - 26, by + 8)], 2, WHITE, clip)
    polyline([(bx - 4, by + 3), (bx - 18, by + 3), (bx - 30, by + 1)], 2, WHITE, clip)
    chip(x + 76, y + h - 19, "DRONE BOAT", DNAVY, size=11)
    chip(x + 6, y + h - 19, "MINES?", RED, size=11)

def lead_art_2(x, y, w, h):
    clip = (int(x), int(y), int(x + w), int(y + h))
    fill_rect(int(x), int(y), int(w), int(h), (238, 231, 214))
    axis_y = y + h * 0.56
    for i in range(3):
        fill_rect(int(x), int(y + 8 + i * 11), int(w), 1, (214, 204, 178))
    # forecast bar +90K (extruded)
    iso_box(x + 26, axis_y - 13, 34, 13, 7, (120, 170, 96), GREEN, DGREEN, clip)
    draw_text(x + 43, axis_y - 15, "+90K", "AB", 13, DGREEN, clip, align="center")
    draw_text(x + 43, y + h - 3, "FORECAST", "AB", 11, GRAY, clip, align="center")
    # actual bar -6,000 below axis
    iso_box(x + 84, axis_y, 34, 7, 7, (220, 110, 110), RED, DRED, clip)
    draw_text(x + 101, y + h - 3, "\u22126,000", "AB", 13, RED, clip, align="center")
    draw_text(x + 101, axis_y - 4, "ACTUAL", "AB", 11, GRAY, clip, align="center")
    fill_rect(int(x + 8), int(axis_y), int(w - 16), 2, INK)
    # cracked AI chip centre
    cx, cy = x + w * 0.52, y + h * 0.60
    for i in range(4):
        fill_rect(int(cx - 29), int(cy - 16 + i * 11), 6, 4, STEEL)
        fill_rect(int(cx + 23), int(cy - 16 + i * 11), 6, 4, STEEL)
    iso_box(cx - 21, cy - 18, 42, 36, 6, (52, 70, 110), NAVY, DNAVY, clip)
    polyline([(cx - 17, cy - 13), (cx - 5, cy - 3), (cx - 10, cy + 5), (cx + 2, cy + 13),
              (cx + 10, cy + 6), (cx + 17, cy + 13)], 3, AMBER, clip)
    draw_text(cx, cy + 4, "AI", "AB", 15, WHITE, clip, align="center")
    draw_text(cx, y + 9, "NVIDIA \u22127.81%", "AB", 12, RED, clip, align="center")
    # bitcoin falling chart right
    bx, by = x + w * 0.72, y + 5
    circle(bx + 14, by + 9, 12, GOLD, clip)
    draw_text(bx + 14, by + 15, "B", "AB", 16, (90, 62, 8), clip, align="center")
    pts = [(bx, by + 20), (bx + 18, by + 15), (bx + 34, by + 23), (bx + 50, by + 19),
           (bx + 66, by + 29), (bx + 80, by + 36)]
    polyline(pts, 3.5, RED, clip)
    poly([(bx + 80, by + 36), (bx + 70, by + 34), (bx + 76, by + 27)], RED, clip)
    draw_text(bx + 40, y + h - 3, "$44,077", "AB", 14, RED, clip, align="center")

def lead_art_3(x, y, w, h):
    clip = (int(x), int(y), int(x + w), int(y + h))
    fill_rect(int(x), int(y), int(w), int(h), SKY)
    # layered highland ridges (extruded offsets)
    poly([(x, y + h * 0.55), (x + w * 0.18, y + h * 0.22), (x + w * 0.38, y + h * 0.42),
          (x + w * 0.58, y + h * 0.16), (x + w * 0.80, y + h * 0.38), (x + w, y + h * 0.26),
          (x + w, y + h), (x, y + h)], (96, 128, 84), clip)
    poly([(x, y + h * 0.70), (x + w * 0.22, y + h * 0.44), (x + w * 0.45, y + h * 0.62),
          (x + w * 0.66, y + h * 0.40), (x + w * 0.86, y + h * 0.60), (x + w, y + h * 0.50),
          (x + w, y + h), (x, y + h)], (64, 100, 56), clip)
    poly([(x, y + h), (x, y + h * 0.82), (x + w * 0.30, y + h * 0.72), (x + w * 0.62, y + h * 0.84),
          (x + w, y + h * 0.76), (x + w, y + h)], (44, 76, 42), clip)
    # Wamena pin
    px, py = x + w * 0.46, y + h * 0.34
    circle(px + 1, py + 2, 7, (30, 40, 28), clip)
    circle(px, py, 7, RED, clip)
    poly([(px - 4, py + 5), (px + 4, py + 5), (px, py + 14)], RED, clip)
    chip(px - 60, y + 26, "WAMENA", DNAVY, size=11)
    # town houses bottom
    for i, hx in enumerate((0.06, 0.16, 0.62, 0.74, 0.86)):
        bx, by = x + w * hx, y + h * 0.80
        iso_box(bx, by, 20, 12, 4, (150, 90, 60), (196, 168, 128), (140, 112, 80), clip)
        poly([(bx - 2, by), (bx + 10, by - 8), (bx + 22, by)], (120, 62, 40), clip)
    # toll counters
    chip(x + 30, y + 5, "62 DEAD", RED, size=12)
    chip(x + 106, y + 5, "69 HURT", (176, 110, 20), size=12)
    chip(x + 182, y + 5, "11,111 DISPLACED", NAVY, size=12)

LEAD_ART = [lead_art_1, lead_art_2, lead_art_3]

# ---------------------------------------------------------------- grid art
def _mini_bg(x, y, w, h, sky, ground, gy=0.68):
    clip = (int(x), int(y), int(x + w), int(y + h))
    fill_rect(int(x), int(y), int(w), int(h), sky)
    fill_rect(int(x), int(y + h * gy), int(w), int(h * (1 - gy)) + 1, ground)
    return clip

def grid_art_4(x, y, w, h):  # Kyiv missiles / Dnipro
    clip = _mini_bg(x, y, w, h, (168, 192, 214), TEAL, 0.78)
    for i, bx in enumerate((0.08, 0.30, 0.52, 0.74)):
        iso_box(x + w * bx, y + h * 0.34, w * 0.16, h * 0.44, 4,
                (150, 156, 164), (104, 112, 122), (76, 84, 94), clip)
    for (sx, tx) in ((0.05, 0.38), (0.30, 0.60), (0.62, 0.82)):
        pts = [(x + w * sx, y + 2), (x + w * (sx + tx) / 2, y + h * 0.30), (x + w * tx, y + h * 0.40)]
        polyline(pts, 3, RED, clip)
    cx, cy = x + w * 0.60, y + h * 0.40
    poly([(cx - 12, cy), (cx - 3, cy - 4), (cx, cy - 12), (cx + 3, cy - 4), (cx + 12, cy),
          (cx + 4, cy + 3), (cx + 6, cy + 10), (cx, cy + 5), (cx - 6, cy + 10), (cx - 4, cy + 3)],
         SAFFRON, clip)
    chip(x + w - 62, y + 3, "2 DEAD", RED, size=11)

def grid_art_5(x, y, w, h):  # Reko Diq mine + helicopter
    clip = _mini_bg(x, y, w, h, (232, 214, 170), SAND, 0.55)
    for i in range(3):  # terraced pit
        inset = i * w * 0.07
        poly([(x + w * 0.08 + inset, y + h * (0.58 + i * 0.13)),
              (x + w * 0.62 - inset, y + h * (0.58 + i * 0.13)),
              (x + w * 0.56 - inset, y + h * (0.71 + i * 0.13)),
              (x + w * 0.14 + inset, y + h * (0.71 + i * 0.13))],
             (168 - i * 24, 124 - i * 18, 76 - i * 10), clip)
    # ore truck
    tx, ty = x + w * 0.66, y + h * 0.44
    iso_box(tx, ty, 34, 12, 4, (196, 140, 70), (150, 100, 50), (110, 74, 38), clip)
    iso_box(tx + 36, ty + 2, 12, 10, 3, STEEL, DSTEEL, (40, 44, 52), clip)
    circle(tx + 9, ty + 14, 4.5, INK, clip); circle(tx + 40, ty + 14, 4.5, INK, clip)
    # helicopter
    hx, hy = x + w * 0.72, y + h * 0.24
    ellipse(hx, hy, 13, 6, DSTEEL, clip)
    poly([(hx + 10, hy - 2), (hx + 26, hy - 5), (hx + 26, hy), (hx + 10, hy + 2)], DSTEEL, clip)
    line(hx - 16, hy - 8, hx + 16, hy - 8, 2.5, INK, clip)
    line(hx, hy - 8, hx, hy - 4, 2.5, INK, clip)

def grid_art_6(x, y, w, h):  # Sarov dome blast
    clip = _mini_bg(x, y, w, h, (222, 232, 240), (240, 244, 248), 0.74)
    bx, by = x + w * 0.16, y + h * 0.74
    poly([(bx, by), (bx + 56, by), (bx + 56, by - 10), (bx, by - 10)], STEEL, clip)
    arc_pts = [(bx + 28 + 26 * math.cos(math.pi * i / 12), by - 10 - 13 * math.sin(math.pi * i / 12))
               for i in range(13)]
    poly(arc_pts + [(bx + 54, by - 10), (bx + 2, by - 10)], (86, 100, 118), clip)
    line(bx + 28, by - 23, bx + 28, by - 27, 3, DSTEEL, clip)
    cx, cy = x + w * 0.68, y + h * 0.42
    poly([(cx - 16, cy), (cx - 4, cy - 5), (cx, cy - 16), (cx + 4, cy - 5), (cx + 16, cy),
          (cx + 5, cy + 4), (cx + 8, cy + 13), (cx, cy + 6), (cx - 8, cy + 13), (cx - 5, cy + 4)],
         SAFFRON, clip)
    circle(cx, cy, 5, RED, clip)
    chip(x + w - 118, y + h - 21, "RADIATION NORMAL", GREEN, size=11)

def grid_art_7(x, y, w, h):  # Tunisia boat
    clip = _mini_bg(x, y, w, h, (190, 214, 228), SEA, 0.42)
    for r in range(3):
        pts = [(x + i * w / 12, y + h * (0.55 + r * 0.15) + 3 * math.sin(i * 1.7 + r))
               for i in range(13)]
        polyline(pts, 2.5, WHITE, clip)
    bx, by = x + w * 0.30, y + h * 0.48
    poly([(bx, by), (bx + 62, by - 10), (bx + 70, by - 2), (bx + 14, by + 10)], (120, 44, 36), clip)
    poly([(bx + 18, by - 4), (bx + 34, by - 11), (bx + 44, by - 6)], (90, 34, 28), clip)
    circle(x + w * 0.78, y + h * 0.40, 9, SAFFRON, clip)
    circle(x + w * 0.78, y + h * 0.40, 4.5, WHITE, clip)
    chip(x + 26, y + 3, "23 DEAD", RED, size=11)

def grid_art_8(x, y, w, h):  # Havana leaflet plane
    clip = _mini_bg(x, y, w, h, (196, 220, 238), (214, 202, 176), 0.80)
    bx, by = x + w * 0.30, y + h * 0.80
    poly([(bx, by), (bx + 74, by), (bx + 74, by - 8), (bx, by - 8)], (178, 164, 138), clip)
    arc_pts = [(bx + 37 + 20 * math.cos(math.pi * i / 12), by - 8 - 16 * math.sin(math.pi * i / 12))
               for i in range(13)]
    poly(arc_pts + [(bx + 57, by - 8), (bx + 17, by - 8)], (150, 134, 104), clip)
    px, py = x + w * 0.14, y + h * 0.22
    poly([(px, py), (px + 30, py + 3), (px + 34, py + 6), (px + 16, py + 8), (px + 12, py + 14),
          (px + 7, py + 8), (px - 3, py + 5)], STEEL, clip)
    for i in range(6):
        lx, ly = px + 26 + i * 13, py + 10 + i * 2.0
        poly([(lx, ly), (lx + 8, ly + 2), (lx + 7, ly + 7), (lx - 1, ly + 5)], WHITE, clip)

def grid_art_9(x, y, w, h):  # Knesset seat bars
    clip = (int(x), int(y), int(x + w), int(y + h))
    fill_rect(int(x), int(y), int(w), int(h), (240, 234, 218))
    base = y + h - 7
    line61 = base - 61 * 0.24
    iso_box(x + 22, base - 48 * 0.24, 30, 48 * 0.24, 5, (80, 110, 170), NAVY, DNAVY, clip)
    iso_box(x + 74, base - 46 * 0.24, 30, 46 * 0.24, 5, (170, 174, 180), STEEL, DSTEEL, clip)
    iso_box(x + 126, base - 4, 30, 4, 5, (226, 182, 90), GOLD, (150, 110, 30), clip)
    for i in range(12):
        fill_rect(int(x + 8 + i * 15), int(line61), 8, 2, RED)
    draw_text(x + 37, base - 3, "48", "AB", 12, WHITE, clip, align="center")
    draw_text(x + 89, base - 3, "46", "AB", 12, WHITE, clip, align="center")
    draw_text(x + 141, base - 7, "7 UTJ", "AB", 11, (120, 88, 20), clip, align="center")
    draw_text(x + w - 14, line61 + 10, "61", "AB", 12, RED, clip, align="center")

def grid_art_10(x, y, w, h):  # Gonzalez airport + flag
    clip = _mini_bg(x, y, w, h, (200, 222, 240), (170, 176, 182), 0.76)
    px, py = x + w * 0.08, y + h * 0.42
    poly([(px, py), (px + 66, py - 4), (px + 76, py + 2), (px + 62, py + 8), (px + 6, py + 8)],
         WHITE, clip)
    poly([(px + 4, py), (px + 14, py - 14), (px + 22, py - 14), (px + 18, py)], NAVY, clip)
    poly([(px + 30, py + 6), (px + 44, py + 16), (px + 50, py + 16), (px + 40, py + 6)], STEEL, clip)
    fx, fy = x + w * 0.62, y + h * 0.20
    line(fx, fy + 26, fx, fy - 2, 3, DSTEEL, clip)
    fill_rect(int(fx + 2), int(fy), 40, 6, (244, 196, 48))
    fill_rect(int(fx + 2), int(fy + 6), 40, 6, (40, 70, 160))
    fill_rect(int(fx + 2), int(fy + 12), 40, 6, RED)
    for i in range(4):
        circle(fx + 10 + i * 8, fy + 9, 1.6, WHITE, clip)
    chip(x + w - 52, y + h - 21, "2027", NAVY, size=12)

def grid_art_11(x, y, w, h):  # NZ recount
    clip = (int(x), int(y), int(x + w), int(y + h))
    fill_rect(int(x), int(y), int(w), int(h), (238, 232, 216))
    for i in range(3):
        bx, by = x + 14 + i * 5, y + 8 + i * 4
        poly([(bx, by), (bx + 44, by), (bx + 44, by + 26), (bx, by + 26)], WHITE, clip)
        poly([(bx, by), (bx + 44, by), (bx + 44, by + 3), (bx, by + 3)], (200, 192, 170), clip)
    polyline([(x + 24, y + 20), (x + 32, y + 27), (x + 46, y + 12)], 3.5, RED, clip)
    draw_text(x + w * 0.62, y + 17, "19,863", "AB", 18, NAVY, clip, align="center")
    fill_rect(int(x + w * 0.44), int(y + h - 5), int(w * 0.40), 5, RED)
    fill_rect(int(x + w * 0.86), int(y + h - 5), int(w * 0.08), 5, (210, 204, 188))

def grid_art_12(x, y, w, h):  # chess
    clip = (int(x), int(y), int(x + w), int(y + h))
    fill_rect(int(x), int(y), int(w), int(h), (52, 44, 38))
    # perspective board
    bx0, bx1 = x + 12, x + w * 0.62
    by0, by1 = y + h * 0.30, y + h - 6
    for r in range(4):
        for c in range(8):
            t0, t1 = r / 4, (r + 1) / 4
            def px(c_, t_):
                top = bx0 + (bx1 - bx0) * c_ / 8
                bot = (x + 2) + (x + w * 0.72 - x - 2) * c_ / 8
                return top + (bot - top) * t_
            quad = [(px(c, t0), by0 + (by1 - by0) * t0), (px(c + 1, t0), by0 + (by1 - by0) * t0),
                    (px(c + 1, t1), by0 + (by1 - by0) * t1), (px(c, t1), by0 + (by1 - by0) * t1)]
            poly(quad, (232, 220, 192) if (r + c) % 2 == 0 else (110, 82, 56), clip)
    # pawns
    for (pxx, pyy, c) in ((0.30, 0.52, WHITE), (0.44, 0.44, (30, 28, 26))):
        cx, cy = x + w * pxx, y + h * pyy
        circle(cx, cy, 5, c, clip)
        poly([(cx - 6, cy + 12), (cx + 6, cy + 12), (cx + 3, cy + 4), (cx - 3, cy + 4)], c, clip)
    chip(x + w - 66, y + 2, "5\u00bd\u20133\u00bd", RED, size=13)

def grid_art_13(x, y, w, h):  # Myanmar pagoda + monks
    clip = _mini_bg(x, y, w, h, (216, 226, 238), (120, 110, 88), 0.80)
    px = x + w * 0.16
    for i in range(4):
        tw = 44 - i * 9
        poly([(px - tw / 2, y + h * 0.80 - i * 7), (px + tw / 2, y + h * 0.80 - i * 7),
              (px + tw / 2 - 4, y + h * 0.80 - (i + 1) * 7), (px - tw / 2 + 4, y + h * 0.80 - (i + 1) * 7)],
             GOLD, clip)
    poly([(px - 3, y + h * 0.80 - 28), (px + 3, y + h * 0.80 - 28), (px, y + 4)], (170, 126, 32), clip)
    for i, mx in enumerate((0.48, 0.62, 0.76)):
        cx, cy = x + w * mx, y + h * 0.46
        circle(cx, cy, 4.5, (150, 104, 70), clip)
        poly([(cx - 7, cy + 12), (cx + 7, cy + 12), (cx + 4, cy + 5), (cx - 4, cy + 5)], SAFFRON, clip)
    chip(x + w - 76, y + 3, "ICJ: GENOCIDE", DRED, size=11)

GRID_ART = [grid_art_4, grid_art_5, grid_art_6, grid_art_7, grid_art_8,
            grid_art_9, grid_art_10, grid_art_11, grid_art_12, grid_art_13]

# ---------------------------------------------------------------- sections
def draw_leads(y):
    colw = (CW - 2 * 14) / 3
    max_end = 0
    for i, (n, dateline, headline, body, src, lat, lon, place) in enumerate(LEADS):
        x = MX + i * (colw + 14)
        LEAD_ART[i](x, y, colw, 46)
        fill_rect(int(x), y + 46, int(colw), 2, RULE)
        num_disc(x + 13, y + 13, 11, n, size=12)
        draw_text(x, y + 58, dateline, "AB", 11, RED, tracking=0.3)
        hh = draw_para(x, y + 60, headline, "SB", 15.5, INK, colw, 19)
        bh = draw_para(x, y + 62 + hh, body, "SR", 12.5, INK, colw, 13.4)
        draw_text(x, y + 70 + hh + bh, src, "AB", 11, GRAY, tracking=0.3)
        max_end = max(max_end, 74 + hh + bh)
        if i:
            fill_rect(int(x - 8), y, 1, 204, LGRAY)
    return y + int(max_end + 0.5)

def draw_grid(y):
    draw_text(MX, y + 12, "MORE TOP STORIES", "AB", 13, RED, tracking=0.8)
    hrule(y + 16, RULE, 2)
    colw = (CW - 4 * 8) / 5
    for i, (n, dateline, headline, body, lat, lon, place) in enumerate(GRID):
        x = MX + (i % 5) * (colw + 8)
        cy = y + 20 + (i // 5) * 98
        GRID_ART[i](x, cy, colw, 24)
        fill_rect(int(x), cy + 24, int(colw), 2, RULE)
        num_disc(x + 11, cy + 11, 10, n, size=11)
        draw_text(x, cy + 34, dateline, "AB", 11, RED, tracking=0.2)
        hh = draw_para(x, cy + 35, headline, "SB", 12.5, INK, colw, 12)
        draw_para(x, cy + 37 + hh, body, "SR", 12, INK, colw, 12.6)
    return y + 20 + 2 * 98

def draw_wires(x, y, w):
    draw_text(x, y + 12, "ALSO IN SATURDAY\u2019S WIRES \u2014 23 MORE STORIES", "AB", 12.5, RED,
              tracking=0.6)
    hrule(y + 16, RULE, 2, x0=int(x), x1=int(x + w))
    colw = (w - 16) / 2
    cols = [WIRES[:12], WIRES[12:]]
    for ci, col in enumerate(cols):
        cx = x + ci * (colw + 16)
        cy = y + 20
        for (n, headline, body, lat, lon, place) in col:
            segs = [(f"{n}.", "AB", 12, RED), (headline + " \u2014", "SB", 12, INK),
                    (body, "SR", 12, INK)]
            cy += draw_rich(cx, cy, segs, colw, 12.1) + 1.0
    return y + 20

# ---------------------------------------------------------------- map
LAND = [
    [(-168,66),(-158,71),(-140,70),(-125,70),(-115,68),(-105,68),(-95,69),(-85,66),(-80,62),
     (-78,58),(-72,58),(-65,60),(-60,55),(-65,50),(-70,44),(-74,40),(-76,35),(-80,32),(-81,26),
     (-84,30),(-89,29),(-94,29),(-97,26),(-97,22),(-94,18),(-90,21),(-87,21),(-88,16),(-83,9),
     (-79,9),(-77,7),(-80,10),(-84,15),(-90,14),(-95,16),(-102,18),(-105,20),(-110,23),
     (-114,29),(-117,33),(-122,37),(-124,42),(-124,47),(-130,54),(-140,60),(-152,58),(-162,58),(-168,66)],
    [(-45,60),(-30,68),(-22,70),(-20,76),(-30,82),(-45,80),(-55,76),(-53,70),(-50,64),(-45,60)],
    [(-77,7),(-72,12),(-64,10),(-55,6),(-50,0),(-44,-3),(-35,-8),(-39,-13),(-40,-20),(-48,-26),
     (-52,-33),(-58,-39),(-65,-41),(-67,-46),(-69,-50),(-68,-54),(-71,-54),(-73,-46),(-73,-37),
     (-71,-30),(-70,-20),(-75,-15),(-79,-8),(-80,-4),(-77,3),(-77,7)],
    [(-6,35),(0,36),(10,37),(11,34),(20,32),(30,31),(33,27),(35,24),(38,20),(40,15),(43,12),
     (48,11),(51,12),(51,10),(46,5),(41,-2),(40,-8),(39,-14),(37,-20),(35,-24),(33,-27),(29,-31),
     (26,-34),(20,-35),(17,-32),(15,-27),(13,-18),(12,-10),(9,-1),(9,4),(4,6),(-2,5),(-8,5),
     (-13,8),(-17,15),(-16,21),(-15,27),(-10,31),(-6,35)],
    [(44,-16),(47,-14),(50,-16),(49,-20),(47,-24),(45,-25),(44,-22),(43,-18),(44,-16)],
    [(-9,43),(-2,44),(0,46),(-2,49),(2,51),(5,53),(8,55),(8,57),(10,59),(5,60),(5,62),(10,64),
     (14,67),(18,69),(25,71),(32,70),(40,67),(48,68),(55,68),(62,69),(70,72),(78,72),(85,73),
     (95,76),(105,77),(113,73),(120,73),(128,72),(140,72),(150,70),(158,69),(166,66),(173,65),
     (178,65),(178,62),(170,60),(162,58),(158,52),(156,50),(150,59),(142,59),(140,52),(142,48),
     (140,42),(135,35),(129,33),(126,38),(122,38),(120,34),(122,30),(118,25),(110,20),(108,16),
     (106,9),(103,7),(100,8),(98,13),(94,17),(91,22),(88,22),(86,20),(80,13),(77,8),(72,19),
     (66,25),(61,25),(57,26),(52,25),(50,29),(48,30),(50,24),(55,24),(58,23),(59,22),(55,17),
     (52,15),(45,12),(43,12),(40,15),(38,20),(35,28),(34,28),(36,36),(30,36),(27,37),(27,40),
     (23,36),(19,40),(18,40),(15,38),(16,40),(12,44),(8,44),(3,43),(0,39),(-2,37),(-6,36),
     (-9,37),(-9,43)],
    [(-5,50),(-3,53),(-5,56),(-3,58),(-1,57),(0,53),(1,51),(-5,50)],
    [(-10,52),(-6,52),(-6,55),(-10,54),(-10,52)],
    [(130,31),(133,34),(137,35),(140,36),(141,40),(142,44),(140,44),(139,39),(136,35),(132,33),(130,31)],
    [(140,42),(143,42),(145,44),(142,45),(140,44),(140,42)],
    [(95,5),(100,0),(104,-3),(106,-6),(102,-4),(98,1),(95,5)],
    [(109,1),(113,4),(117,6),(119,1),(116,-3),(111,-2),(109,1)],
    [(106,-6),(110,-7),(114,-8),(114,-9),(107,-8),(106,-6)],
    [(119,-1),(123,-1),(120,-5),(119,-3),(119,-1)],
    [(131,-1),(136,-2),(141,-3),(146,-6),(150,-9),(147,-9),(142,-8),(137,-7),(132,-4),(131,-1)],
    [(120,18),(122,16),(121,13),(123,10),(122,7),(120,10),(120,14),(120,18)],
    [(113,-22),(114,-28),(115,-34),(118,-35),(124,-33),(130,-32),(133,-32),(136,-35),(138,-35),
     (140,-38),(145,-38),(150,-37),(153,-32),(153,-27),(151,-24),(149,-20),(146,-19),(143,-15),
     (142,-11),(142,-14),(141,-17),(136,-15),(135,-12),(132,-11),(130,-13),(126,-14),(122,-17),
     (118,-20),(114,-21),(113,-22)],
    [(173,-35),(176,-38),(178,-38),(175,-41),(174,-41),(173,-39),(173,-35)],
    [(167,-46),(170,-44),(172,-42),(174,-42),(172,-40),(169,-43),(167,-46)],
]
LAND_BOX = [(min(p[0] for p in poly_), min(p[1] for p in poly_),
             max(p[0] for p in poly_), max(p[1] for p in poly_)) for poly_ in LAND]

def _in_land(lon, lat):
    for poly_, (x0, y0, x1, y1) in zip(LAND, LAND_BOX):
        if lon < x0 or lon > x1 or lat < y0 or lat > y1:
            continue
        inside = False
        n = len(poly_)
        for i in range(n):
            xa, ya = poly_[i]; xb, yb = poly_[(i + 1) % n]
            if (ya > lat) != (yb > lat):
                if lon < (xb - xa) * (lat - ya) / (yb - ya) + xa:
                    inside = not inside
        if inside:
            return True
    return False

PINS = {}
for (n, dl, hl, bd, src, lat, lon, place) in LEADS:
    PINS[n] = (lat, lon, place)
for (n, dl, hl, bd, lat, lon, place) in GRID:
    PINS[n] = (lat, lon, place)
for (n, hl, bd, lat, lon, place) in WIRES:
    PINS[n] = (lat, lon, place)

EUROPE_BOX = [4, 6, 12, 15, 21, 22, 23, 27, 35]
ASIA_BOX = [3, 13, 14, 19, 30, 31, 34]
# on-map disc positions (offsets in px from map origin), hand-spaced so no
# two discs overlap; each keeps a leader line to its true lat/lon dot
DISC_POS = {
    28: (27, 56), 29: (40, 44), 17: (56, 55), 18: (76, 45), 2: (93, 51),
    16: (112, 47), 8: (52, 72), 36: (80, 65), 10: (102, 73),
    7: (151, 53), 9: (169, 51), 20: (187, 49), 5: (205, 44), 1: (204, 64),
    33: (220, 75), 32: (185, 71), 25: (165, 73), 24: (204, 87), 26: (178, 100),
    11: (291, 104),
}

def draw_map(x, y, w):
    draw_text(x, y + 12, "WHERE IT HAPPENED", "AB", 12.5, RED, tracking=0.6)
    hrule(y + 16, RULE, 2, x0=int(x), x1=int(x + w))
    my = y + 20
    s = w / 360.0
    mh = int(150 * s)
    fill_rect(int(x), my, int(w), mh, (214, 228, 234))
    def px(lon): return x + (lon + 180) * s
    def py(lat): return my + (84 - lat) * s
    for lon in range(-150, 181, 30):
        fill_rect(int(px(lon)), my, 1, mh, (192, 208, 216))
    for lat in range(-60, 81, 30):
        fill_rect(int(x), int(py(lat)), int(w), 1, (192, 208, 216))
    # dotted land with relief shading
    step = 4.4
    gy = my + 2.2
    row = 0
    while gy < my + mh - 1:
        lat = 84 - (gy - my) / s
        gx = x + 2.2 + (2.2 if row % 2 else 0.0)
        while gx < x + w - 1:
            lon = (gx - x) / s - 180
            if _in_land(lon, lat):
                elev = math.sin(lon * 0.31) + math.cos(lat * 0.47) + math.sin((lon + lat) * 0.11)
                r = 1.45 + 0.28 * elev
                shade = int(18 * elev)
                circle(gx, gy, r, (132 + shade, 146 + shade, 98 + shade))
            gx += step
        gy += step
        row += 1
    clip = (int(x), my, int(x + w), my + mh)
    # true-location dots for every story
    for n in sorted(PINS):
        lat, lon, _ = PINS[n]
        circle(px(lon), py(lat), 2.4, RED, clip)
    # callout boxes (Europe strip across the Arctic, Asia box in the Pacific)
    def callout(bx, by, title, ns, cols, pitch, r):
        rows = (len(ns) + cols - 1) // cols
        bw = cols * pitch + 10
        bh = 15 + rows * pitch + 3
        fill_rect(int(bx), int(by), bw, bh, (250, 246, 236))
        fill_rect(int(bx), int(by), bw, 1, DRED)
        fill_rect(int(bx), int(by + bh - 1), bw, 1, DRED)
        fill_rect(int(bx), int(by), 1, bh, DRED)
        fill_rect(int(bx + bw - 1), int(by), 1, bh, DRED)
        draw_text(bx + 5, by + 11, title, "AB", 11, DRED, clip)
        for i, n in enumerate(ns):
            num_disc(bx + 5 + pitch / 2 + (i % cols) * pitch,
                     by + 15 + pitch / 2 + (i // cols) * pitch, r, n, size=12)
        return bw, bh
    callout(x + 24, my + 1, "EUROPE", EUROPE_BOX, 9, 19.5, 9.5)
    callout(x + 210, my + 2, "E / SE ASIA", ASIA_BOX, 4, 20, 9.5)
    # leaders from boxes to their clusters
    line(x + 160, my + 39, x + 160, my + 44, 1.8, DRED, clip)
    circle(x + 160, my + 45, 2.6, RED, clip)
    line(x + 252, my + 61, x + 252, my + 65, 1.8, DRED, clip)
    circle(x + 252, my + 66, 2.6, RED, clip)
    # on-map discs with leaders to true dots
    for n in sorted(DISC_POS):
        lat, lon, _ = PINS[n]
        cx, cy = x + DISC_POS[n][0], my + DISC_POS[n][1]
        tx, ty = px(lon), py(lat)
        if math.hypot(cx - tx, cy - ty) > 10:
            line(cx, cy, tx, ty, 1.6, DRED, clip)
        num_disc(cx, cy, 8.5, n, size=12)
    # flowing numbered legend
    ly = my + mh + 9
    lx = x
    base = ly + 9
    for n in range(1, 37):
        name = PINS[n][2]
        ew = text_width(f"{n} ", "AB", 11) + text_width(name, "AR", 11)
        sep = text_width(" \u00b7 ", "AR", 11) if n < 36 else 0
        if lx + ew > x + w and lx > x:
            lx = x; base += 12.2
        lx = draw_text(lx, base, f"{n} ", "AB", 11, RED)
        lx = draw_text(lx, base, name, "AR", 11, INK)
        if n < 36:
            lx = draw_text(lx, base, " \u00b7 ", "AR", 11, LGRAY)
    return base

# ---------------------------------------------------------------- bottom
def draw_datecheck(y):
    fill_rect(MX, y, CW, 84, (252, 244, 232))
    fill_rect(MX, y, CW, 2, RED)
    fill_rect(MX, y + 82, CW, 2, RED)
    fill_rect(MX, y, 2, 84, RED)
    fill_rect(W - MX - 2, y, 2, 84, RED)
    draw_text(MX + 10, y + 14, "DATE CHECK \u2014 MID-DAY EDITION \u00b7 CUT-OFF 05:30 UTC, SAT 5 DEC 2026",
              "AB", 12, RED, tracking=0.4)
    colw = (CW - 32) / 3
    for ci in range(3):
        cx = MX + 10 + ci * (colw + 6)
        cy = y + 18
        for gi in range(2):
            label, text = DATECHECK[ci * 2 + gi]
            draw_text(cx, cy + 8, label, "AB", 11, DRED, tracking=0.3)
            cy += 9
            cy += draw_para(cx, cy, text, "SR", 11, INK, colw, 10.6)
            cy += 2
    draw_text(MX, y + 93, "Sources: Reuters, AP, AFP, CNN, WSJ, BLS, CENTCOM, OECD, CME FedWatch, "
                           "CoinGecko, FIDE/Chess.com, NZ Electoral Commission. Cut-off 05:30 UTC Sat 5 Dec.",
              "AR", 11, GRAY)
    fill_rect(0, y + 98, W, 18, NAVY)
    draw_text(MX, y + 111, "THE WORLD IN ONE DAY", "AB", 11, WHITE, tracking=0.8)
    draw_text(W - MX, y + 111, "SATURDAY 5 DECEMBER 2026 \u00b7 ONE PAGE", "AB", 11, WHITE,
              tracking=0.8, align="right")

# ---------------------------------------------------------------- png
def write_png(path):
    raw = bytearray()
    stride = W * 3
    for yy in range(H):
        raw.append(0)
        raw += canvas[yy * stride:(yy + 1) * stride]
    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(bytes(raw), 9))
    png += chunk(b"IEND", b"")
    with open(path, "wb") as fh:
        fh.write(png)
    return len(png)

def main():
    draw_header()
    y = draw_stats()
    y = draw_timeline(y + 2)
    y = draw_leads(y + 4)
    y = draw_grid(y + 2)
    draw_wires(MX, y + 4, 636)
    draw_map(MX + 652, y + 4, 300)
    draw_datecheck(906)
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    os.makedirs(out_dir, exist_ok=True)
    write_png(os.path.join(out_dir, "entry.png"))

if __name__ == "__main__":
    main()
