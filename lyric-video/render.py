#!/usr/bin/env python3
"""Ratusan Bintang — lyric video rendered as code typed in a dark VS Code-style editor.

Usage:  python3 render.py [--preview START END] [--out FILE] [--workers N]
"""
import argparse, math, os, random, re, subprocess, sys
from multiprocessing import Pool
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageChops

HERE = os.path.dirname(os.path.abspath(__file__))
AUDIO = os.path.join(HERE, "ratusan_bintang.mp3")
FPS = 30
DURATION = 174.6
W, H = 1920, 1080          # output
S = 2                      # world supersampling
WW, WH = 2240, 1400        # world size (1x)
EX, EY = 160, 160          # editor window origin in world (1x)
EW, EH = 1920, 1080        # editor window size (1x)

# editor layout (1x, relative to editor window)
TITLE_H, TAB_Y0, TAB_Y1, CRUMB_Y1 = 34, 34, 72, 100
CODE_Y0, CODE_Y1 = 100, 1054
ACT_W, SIDE_X1 = 52, 300
GUT_X0, CODE_X0 = 300, 384
MINI_X0 = 1800
FS, LH = 20, 32            # font size / line height (1x)

FONT_DIR = "/usr/share/fonts/truetype/jetbrains-mono/"
F_REG = ImageFont.truetype(FONT_DIR + "JetBrainsMono-Regular.ttf", FS * S)
F_ITA = ImageFont.truetype(FONT_DIR + "JetBrainsMono-Italic.ttf", FS * S)
F_BOLD = ImageFont.truetype(FONT_DIR + "JetBrainsMono-Bold.ttf", FS * S)
F_UI = ImageFont.truetype(FONT_DIR + "JetBrainsMono-Regular.ttf", 13 * S)
F_UIB = ImageFont.truetype(FONT_DIR + "JetBrainsMono-SemiBold.ttf", 13 * S)
F_ICON = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 13 * S)
F_NUM = ImageFont.truetype(FONT_DIR + "JetBrainsMono-Regular.ttf", 18 * S)
CW = F_REG.getlength("M") / S   # char width (1x)

# ---------------------------------------------------------------- palette
C = dict(
    desk0=(4, 6, 12), desk1=(12, 18, 40),
    editor=(10, 14, 24), chrome=(7, 10, 18), side=(8, 12, 21),
    border=(22, 29, 48), active_line=(19, 26, 44), active_border=(30, 40, 66),
    gutter=(58, 68, 102), gutter_act=(198, 208, 245),
    status=(92, 60, 210), status_txt=(236, 232, 255),
    ui=(120, 132, 170), ui_dim=(70, 80, 112), ui_hi=(210, 218, 240),
    accent=(199, 146, 234),
    # syntax
    kw=(199, 146, 234),        # ungu      : control keywords
    store=(255, 92, 170),      # magenta   : const / function / async / export ...
    op=(255, 121, 198),        # magenta   : operators, arrows, spread
    var=(137, 221, 255),       # biru muda : variables / receivers
    fn=(255, 216, 102),        # kuning    : function & method names
    arg=(247, 140, 108),       # oranye    : arguments / parameters
    str=(195, 232, 141),       # hijau     : strings
    type=(130, 170, 255),      # biru      : Types / Capitalised names
    prop=(238, 242, 255),      # putih     : properties
    punc=(137, 150, 196),      # punctuation
    comment=(84, 98, 138),
)

# ---------------------------------------------------------------- document
# (text, lyric_index or None). Lyric lines keep the original word order.
DOC = [
    ("/**", None),
    (" * Ratusan Bintang", None),
    (" * @file lirik.ts", None),
    (" */", None),
    ('import { panggung, cahaya, suara } from "./mimpi";', None),
    ("", None),
    ("// (Verse 1)", None),
    ("function kamar(): void {", None),
    ('  hanya.di(kamar), pintu.terkunci("rapat");', 0),
    ('  menyimpan(nada).yang.tak.pernah("sempat");', 1),
    ("}", None),
    ("", None),
    ("// (Pre-Chorus)", None),
    ("async function diPanggung(): Promise<void> {", None),
    ('  kini.di(panggung), kaki.terasa("berat");', 2),
    ('  mikrofon.ini(), terasa.sangat("hebat");', 3),
    ("  Febri.menyentuh(gitar), Stefan.menekan(bass);", 4),
    ('  jantungku.berdebar(), napas.terasa("lepas");', 5),
    ("}", None),
    ("", None),
    ("// (Chorus)", None),
    ("const chorus = (): void => {", None),
    ("  lalu.cahaya(itu), menyala.di(depanku);", 6),
    ('  ratusan.bintang(), di.tengah(malam, "syahdu");', 7),
    ("  bukan.lagi(takut), ku.temukan(suaraku);", 8),
    ("  bernyanyi.bersama(), kalian.di(sampingku);", 9),
    ("};", None),
    ("", None),
    ("// (Verse 3)", None),
    ("function suaraPertama(): void {", None),
    ("  suara.pertama(), pecah.di(tengah, napas);", 10),
    ('  tawa.di(belakang), membuatku.ingin("lepas");', 11),
    ("}", None),
    ("", None),
    ("// (Chorus)", None),
    ("for (const bintang of ratusan) {", None),
    ("  lalu.cahaya(itu), menyala.di(depanku);", 12),
    ('  ratusan.bintang(), di.tengah(malam, "syahdu");', 13),
    ("  bukan.lagi(takut), ku.temukan(suaraku);", 14),
    ("  bernyanyi.bersama(), kalian.di(sampingku);", 15),
    ("}", None),
    ("", None),
    ("// (Bridge)", None),
    ("while (!ragu) {", None),
    ("  tak.ada(lagi, ragu), di.balik(rasa, takut);", 16),
    ('  tetaplah.bernyanyi(), meski(nyawa).terasa("surut");', 17),
    ("}", None),
    ("", None),
    ("// (Chorus)", None),
    ("export default async (): Promise<void> => {", None),
    ("  lalu.cahaya(itu), menyala.di(depanku);", 18),
    ('  ratusan.bintang(), di.tengah(malam, "syahdu");', 19),
    ("  bukan.lagi(takut), ku.temukan(suaraku);", 20),
    ("  bernyanyi.bersama(), kalian.di(sampingku);", 21),
    ("};", None),
    ("", None),
    ("// (Outro)", None),
    ("tepuk.tangan.ini(), untuk(kita.semua);", 22),
    ('lagu.sudah("usai"), tapi.mimpi.baru.saja(...);', 23),
    ("baru.saja(...).terbuka();", 24),
]

# Lyric timing aligned to the vocals (seconds): start, end of typing.
# Lines may be split in parts: list of (chars_upto, start, end).
LYRIC_T = {
    0: (7.9, 12.3), 1: (12.8, 16.3),
    2: (17.3, 20.9), 3: (21.9, 25.1), 4: (25.4, 30.0), 5: (30.4, 34.0),
    6: (35.5, 39.2), 7: (40.0, 43.4), 8: (44.4, 48.0), 9: (48.7, 52.2),
    10: (73.2, 77.6), 11: (78.3, 83.4),
    12: (87.2, 91.3), 13: (91.8, 95.6), 14: (96.3, 100.2), 15: (100.8, 104.6),
    16: (108.3, 112.8), 17: (113.4, 118.2),
    18: (119.6, 124.2), 19: (124.8, 128.6), 20: (129.6, 133.1), 21: (133.8, 137.3),
    22: (138.2, 144.6), 23: (146.8, 153.0),
    24: [(len("baru.saja(...)"), 155.9, 158.0), (None, 161.2, 162.4)],
}

# Camera sections: (start_time, zoom, angle_deg, breadcrumb)
SECTIONS = [
    (0.0, 0.84, 0.0, "lirik.ts"),
    (3.2, 1.55, -0.6, "lirik.ts"),
    (7.0, 1.85, -1.3, "kamar()"),
    (16.6, 1.62, 1.1, "diPanggung()"),
    (34.6, 1.36, -0.7, "chorus"),
    (53.2, 0.93, 0.4, "chorus"),
    (63.0, 1.05, -0.3, "chorus"),
    (71.0, 1.92, 1.4, "suaraPertama()"),
    (85.6, 1.42, -1.0, "for…of ratusan"),
    (105.8, 2.05, 0.2, "while (!ragu)"),
    (118.8, 1.32, 1.2, "default"),
    (137.6, 1.72, -0.8, "outro"),
    (163.0, 1.10, 0.0, "outro"),
    (166.5, 0.84, 0.0, "lirik.ts"),
]

# ---------------------------------------------------------------- tokenizer
KW = {"if", "for", "of", "while", "return", "await", "import", "from", "new", "void", "default"}
STORE = {"const", "let", "function", "async", "export"}
TOKEN_RE = re.compile(r'(//.*$|/\*\*|\*/|^\s\*.*$|"[^"]*"|\.\.\.|=>|[A-Za-z_][A-Za-z0-9_]*|\s+|.)')


def tokenize(line):
    toks = [m.group(0) for m in TOKEN_RE.finditer(line)]
    out, depth = [], 0
    for i, t in enumerate(toks):
        nxt = next((x for x in toks[i + 1:] if not x.isspace()), "")
        prv = next((x for x in reversed(toks[:i]) if not x.isspace()), "")
        if t.startswith("//") or t in ("/**", "*/") or t.startswith(" *"):
            col = "comment"
        elif t.startswith('"'):
            col = "str"
        elif t.isspace():
            col = "punc"
        elif re.match(r"[A-Za-z_]", t):
            if t in STORE:
                col = "store"
            elif t in KW:
                col = "kw"
            elif nxt == "(":
                col = "fn"
            elif t[0].isupper():
                col = "type"
            elif prv == ".":
                col = "prop"
            elif depth > 0 and nxt != ".":
                col = "arg"
            else:
                col = "var"
        elif t in ("...", "=>", "=", "!", "<", ">"):
            col = "op"
        else:
            col = "punc"
        if t == "(":
            depth += 1
        elif t == ")":
            depth = max(0, depth - 1)
        out.append((t, col))
    return out


TOKENS = [tokenize(t) for t, _ in DOC]
TOK_COLS = []  # per line: list of (start_col, text, colorkey)
for toks in TOKENS:
    c, arr = 0, []
    for t, k in toks:
        arr.append((c, t, k))
        c += len(t)
    TOK_COLS.append(arr)

# ---------------------------------------------------------------- schedule
def build_schedule():
    """Returns per line: dict(start, chars=[reveal time per char], indent)."""
    rng = random.Random(7)
    n = len(DOC)
    sched = [None] * n

    def typing_times(text, t0, t1, c0=0, c1=None):
        c1 = len(text) if c1 is None else c1
        idx = list(range(c0, c1))
        if not idx:
            return {}
        w = []
        for i in idx:
            ch = text[i]
            base = 1.0 if ch.isalnum() else 0.6
            if ch == " ":
                base = 1.6
            if i > 0 and text[i - 1] in ",;":
                base = 2.2
            w.append(base * rng.uniform(0.55, 1.45))
        tot = sum(w)
        acc, res = 0.0, {}
        for i, wi in zip(idx, w):
            acc += wi
            res[i] = t0 + (t1 - t0) * (acc / tot)
        return res

    # lyric lines
    for li, (text, ly) in enumerate(DOC):
        if ly is None:
            continue
        ind = len(text) - len(text.lstrip(" "))
        spec = LYRIC_T[ly]
        times = {i: -1 for i in range(ind)}
        if isinstance(spec, list):
            c0 = ind
            for upto, a, b in spec:
                times.update(typing_times(text, a, b, c0, upto))
                c0 = upto if upto else len(text)
            start = spec[0][1] - 0.25
        else:
            times.update(typing_times(text, spec[0], spec[1], ind))
            start = spec[0] - 0.25
        sched[li] = dict(start=start, times=[times[i] for i in range(len(text))], lyric=ly,
                         end=max(times.values()))

    # structural runs between lyric lines
    li = 0
    prev_end = 0.6
    while li < n:
        if sched[li] is not None:
            prev_end = sched[li]["end"]
            li += 1
            continue
        run = []
        while li < n and sched[li] is None:
            run.append(li)
            li += 1
        nxt = sched[li]["start"] if li < n else DURATION - 6
        gap_lo, gap_hi = prev_end + 0.35, nxt - 0.15

        # split run into "closing" (up to first blank) and "opening" parts on long gaps
        split = 0
        if gap_hi - gap_lo > 6 and prev_end > 1:
            for k, l in enumerate(run):
                if DOC[l][0] == "":
                    split = k + 1
                    break
        parts = [(run[:split], gap_lo, None), (run[split:], None, gap_hi)] if split else [(run, None, gap_hi)]
        if prev_end <= 1:  # intro: spread across the whole intro
            parts = [(run, 1.3, gap_hi)]
        for lines, lo, hi in parts:
            if not lines:
                continue
            cps = 15.0
            need = sum(len(DOC[l][0]) / cps + 0.22 for l in lines)
            if lo is None:
                lo = max(gap_lo, hi - need)
            if hi is None:
                hi = min(gap_hi, lo + need)
            scale = (hi - lo) / need if need > 0 else 1
            t = lo
            for l in lines:
                text = DOC[l][0]
                d = (len(text) / cps + 0.22) * scale
                ind = len(text) - len(text.lstrip(" "))
                tt = typing_times(text, t + 0.1 * scale, t + d, ind) if text else {}
                times = [tt.get(i, -1) for i in range(len(text))]
                sched[l] = dict(start=t, times=times, lyric=None, end=t + d)
                t += d
    return sched


SCHED = build_schedule()


def state_at(t):
    """lines visible, chars revealed per line, cursor (line, col), last keystroke time."""
    nlines, revealed, last_key = 0, [], -10.0
    for l, s in enumerate(SCHED):
        if t < s["start"]:
            break
        nlines = l + 1
        k = 0
        for ct in s["times"]:
            if ct <= t:
                k += 1
                if ct > last_key:
                    last_key = ct
            else:
                break
        revealed.append(k)
    cur_line = max(0, nlines - 1)
    cur_col = revealed[cur_line] if revealed else 0
    return nlines, revealed, (cur_line, cur_col), last_key


def section_at(t):
    cur = SECTIONS[0]
    for s in SECTIONS:
        if t >= s[0]:
            cur = s
    return cur


# ---------------------------------------------------------------- camera
VISIBLE = (CODE_Y1 - CODE_Y0) / LH


def precompute_camera(nframes):
    cams = []
    scroll, scroll_v = 0.0, 0.0
    cx = EX + EW / 2; cy = EY + EH / 2; z = 0.84; ang = 0.0
    vx = vy = vz = va = 0.0
    dt = 1.0 / FPS
    for f in range(nframes):
        t = f / FPS
        nlines, rev, (cl, cc), _ = state_at(t)
        sec = section_at(t)
        # editor scroll keeps cursor ~45% down
        s_target = max(0.0, cl - VISIBLE * 0.45)
        for _ in range(4):
            a = 36 * (s_target - scroll) - 12 * scroll_v
            scroll_v += a * dt / 4; scroll += scroll_v * dt / 4
        curx = EX + CODE_X0 + cc * CW
        cury = EY + CODE_Y0 + (cl - scroll) * LH + LH / 2
        zt, at = sec[1], sec[2]
        if zt < 1.2:   # wide shots: frame the window
            tx, ty = EX + EW / 2 + 60 * (zt - 0.84), EY + EH / 2 + (cury - (EY + EH / 2)) * 0.25 * (zt - 0.8)
        else:
            vw = W / zt
            base = EX + CODE_X0 + 290
            tx = base + 0.25 * max(0.0, curx - (EX + CODE_X0 + 560))
            ty = cury - 0.14 * (H / zt)
        wpos, wz = 2.6, 1.5
        for _ in range(4):
            h = dt / 4
            vx += (wpos * wpos * (tx - cx) - 2 * wpos * vx) * h; cx += vx * h
            vy += (wpos * wpos * (ty - cy) - 2 * wpos * vy) * h; cy += vy * h
            vz += (wz * wz * (zt - z) - 2 * wz * vz) * h; z += vz * h
            va += (wz * wz * (at - ang) - 2 * wz * va) * h; ang += va * h
        # handheld drift
        hx = 3.0 * math.sin(t * 0.71) + 1.6 * math.sin(t * 1.93 + 1.0)
        hy = 2.4 * math.sin(t * 0.53 + 2.0) + 1.2 * math.sin(t * 1.37)
        ha = 0.18 * math.sin(t * 0.41 + 0.5)
        hz = 0.012 * math.sin(t * 0.37)
        cams.append((cx + hx, cy + hy, z * (1 + hz), ang + ha, scroll))
    return cams


# ---------------------------------------------------------------- static chrome
def rr(d, box, r, fill, outline=None, width=1):
    d.rounded_rectangle([v * S for v in box], radius=r * S, fill=fill, outline=outline, width=width * S)


def build_base():
    img = Image.new("RGB", (WW * S, WH * S), C["desk0"])
    # desk radial glow
    g = Image.new("L", (WW // 8, WH // 8), 0)
    gd = ImageDraw.Draw(g)
    for r in range(70, 0, -1):
        gd.ellipse([WW / 16 - r * 3, WH / 16 - r * 2, WW / 16 + r * 3, WH / 16 + r * 2], fill=int(255 * (1 - r / 70) ** 1.6))
    g = g.resize((WW * S, WH * S), Image.BILINEAR).filter(ImageFilter.GaussianBlur(40))
    img = Image.composite(Image.new("RGB", img.size, C["desk1"]), img, g)
    # shadow
    sh = Image.new("L", img.size, 0)
    ImageDraw.Draw(sh).rounded_rectangle([(EX + 10) * S, (EY + 30) * S, (EX + EW - 10) * S, (EY + EH + 30) * S], 30 * S, fill=200)
    sh = sh.resize((WW // 4, WH // 4)).filter(ImageFilter.GaussianBlur(14)).resize(img.size, Image.BILINEAR)
    img = Image.composite(Image.new("RGB", img.size, (0, 0, 0)), img, sh)
    d = ImageDraw.Draw(img)

    def R(x0, y0, x1, y1, fill):
        d.rectangle([(EX + x0) * S, (EY + y0) * S, (EX + x1) * S - 1, (EY + y1) * S - 1], fill=fill)

    def T(x, y, s, fill, font=F_UI, anchor="lm"):
        d.text(((EX + x) * S, (EY + y) * S), s, fill=fill, font=font, anchor=anchor)

    rr(d, (EX, EY, EX + EW, EY + EH), 12, C["editor"], outline=C["border"])
    # title bar
    d.rounded_rectangle([EX * S, EY * S, (EX + EW) * S, (EY + TITLE_H + 12) * S], radius=12 * S, fill=C["chrome"])
    R(0, 12, EW, TITLE_H, C["chrome"])
    for i, col in enumerate([(255, 95, 87), (254, 188, 46), (40, 200, 64)]):
        d.ellipse([(EX + 20 + i * 22 - 6) * S, (EY + 17 - 6) * S, (EX + 20 + i * 22 + 6) * S, (EY + 17 + 6) * S], fill=col)
    T(EW / 2, 17, "lirik.ts — ratusan-bintang", C["ui"], anchor="mm")
    R(0, TITLE_H, EW, TITLE_H + 1, C["border"])
    # activity bar
    R(0, TITLE_H + 1, ACT_W, CODE_Y1, C["chrome"])
    for i in range(5):
        y = 70 + i * 52
        col = C["ui_hi"] if i == 0 else C["ui_dim"]
        if i == 0:
            R(0, y - 18, 2, y + 18, C["accent"])
        d.rounded_rectangle([(EX + 15) * S, (EY + y - 11) * S, (EX + 37) * S, (EY + y + 11) * S], radius=4 * S, outline=col, width=2 * S)
    # sidebar explorer
    R(ACT_W, TITLE_H + 1, SIDE_X1, CODE_Y1, C["side"])
    R(SIDE_X1 - 1, TITLE_H + 1, SIDE_X1, CODE_Y1, C["border"])
    T(ACT_W + 18, 56, "EXPLORER", C["ui"], F_UIB)
    T(ACT_W + 14, 90, "v RATUSAN-BINTANG", C["ui_hi"], F_UIB)
    files = [("v src", None, 0), ("lirik.ts", "TS", 1), ("mimpi.ts", "TS", 1), ("panggung.ts", "TS", 1),
             ("cahaya.ts", "TS", 1), ("> assets", None, 0), ("package.json", "{}", 0), ("README.md", "M", 0)]
    for i, (name, badge, lvl) in enumerate(files):
        y = 116 + i * 26
        x = ACT_W + 26 + lvl * 16
        if name == "lirik.ts":
            R(ACT_W, y - 13, SIDE_X1 - 1, y + 13, (22, 30, 52))
        if badge:
            bc = {"TS": (130, 170, 255), "{}": (255, 216, 102), "M": (137, 221, 255)}[badge]
            T(x, y, badge, bc, F_UIB)
            x += 30
        T(x, y, name, C["ui_hi"] if name == "lirik.ts" else C["ui"])
    T(ACT_W + 14, CODE_Y1 - 50, "> OUTLINE", C["ui_dim"], F_UIB)
    T(ACT_W + 14, CODE_Y1 - 24, "> TIMELINE", C["ui_dim"], F_UIB)
    # tabs
    R(SIDE_X1, TAB_Y0 + 1, EW, TAB_Y1, C["chrome"])
    R(SIDE_X1, TAB_Y0 + 1, SIDE_X1 + 190, TAB_Y1, C["editor"])
    R(SIDE_X1, TAB_Y0 + 1, SIDE_X1 + 190, TAB_Y0 + 3, C["accent"])
    T(SIDE_X1 + 18, (TAB_Y0 + TAB_Y1) / 2, "TS", C["type"], F_UIB)
    T(SIDE_X1 + 46, (TAB_Y0 + TAB_Y1) / 2, "lirik.ts", C["ui_hi"])
    T(SIDE_X1 + 168, (TAB_Y0 + TAB_Y1) / 2, "x", C["ui"], anchor="mm")
    T(SIDE_X1 + 212, (TAB_Y0 + TAB_Y1) / 2, "TS", C["ui_dim"], F_UIB)
    T(SIDE_X1 + 240, (TAB_Y0 + TAB_Y1) / 2, "mimpi.ts", C["ui_dim"])
    R(SIDE_X1 + 380, TAB_Y0 + 1, SIDE_X1 + 381, TAB_Y1, C["border"])
    R(SIDE_X1, TAB_Y1, EW, CRUMB_Y1, C["editor"])
    # status bar
    d.rounded_rectangle([EX * S, (EY + CODE_Y1 - 12) * S, (EX + EW) * S, (EY + EH) * S], radius=12 * S, fill=C["status"])
    R(0, CODE_Y1, EW, CODE_Y1 + 12, C["status"])
    # minimap separator
    R(MINI_X0 - 6, CODE_Y0, MINI_X0 - 5, CODE_Y1, (16, 22, 38))
    return img


# ---------------------------------------------------------------- per-frame
def render_world_crop(base, t, cam, box):
    """box: integer crop box in S-space. Returns the cropped world with dynamic content drawn."""
    bx0, by0, bx1, by1 = box
    img = base.crop(box)
    d = ImageDraw.Draw(img)
    ox, oy = -bx0, -by0
    scroll = cam[4]
    nlines, rev, (cl, cc), last_key = state_at(t)

    def P(x, y):  # editor 1x coords -> crop pixel coords
        return ((EX + x) * S + ox, (EY + y) * S + oy)

    def rect(x0, y0, x1, y1, fill):
        a, b = P(x0, y0); c, e = P(x1, y1)
        d.rectangle([a, b, c - 1, e - 1], fill=fill)

    first = max(0, int(scroll) - 1)
    last = min(nlines, int(scroll + VISIBLE) + 2)

    # active line highlight
    ay = CODE_Y0 + (cl - scroll) * LH
    rect(GUT_X0, ay, MINI_X0 - 6, ay + LH, C["active_line"])
    # flash on finished lyric lines
    for l in range(first, last):
        s = SCHED[l]
        if s["lyric"] is None:
            continue
        age = t - s["end"]
        if 0 <= age < 1.4:
            k = (1 - age / 1.4) ** 2
            y = CODE_Y0 + (l - scroll) * LH
            col = tuple(int(C["active_line"][i] * (1 - k) + (52, 40, 96)[i] * k) for i in range(3))
            rect(CODE_X0 - 8, y, MINI_X0 - 6, y + LH, col)
            rect(CODE_X0 - 12, y + 3, CODE_X0 - 9, y + LH - 3, C["accent"])

    # line numbers and code
    for l in range(first, last):
        y = CODE_Y0 + (l - scroll) * LH + LH / 2
        if y < CODE_Y0 - LH or y > CODE_Y1 + LH:
            continue
        num_col = C["gutter_act"] if l == cl else C["gutter"]
        d.text(P(CODE_X0 - 28, y), str(l + 1), fill=num_col, font=F_NUM, anchor="rm")
        k = rev[l]
        # indent guides
        ind = len(DOC[l][0]) - len(DOC[l][0].lstrip(" "))
        if ind and k:
            rect(CODE_X0 + 1, y - LH / 2, CODE_X0 + 2, y + LH / 2, (28, 36, 60))
        for c0, txt, key in TOK_COLS[l]:
            if c0 >= k:
                break
            part = txt[: k - c0]
            if part.isspace():
                continue
            font = F_ITA if key == "comment" else F_REG
            d.text(P(CODE_X0 + c0 * CW, y), part, fill=C[key], font=font, anchor="lm")

    # cursor
    since = t - last_key
    on = since < 0.55 or (math.fmod(since - 0.55, 1.06) < 0.53)
    if on and t > 0.4:
        cyy = CODE_Y0 + (cl - scroll) * LH
        rect(CODE_X0 + cc * CW - 1, cyy + 4, CODE_X0 + cc * CW + 2, cyy + LH - 4, (255, 255, 255))

    # mask header & footer bands (clip code area), then dynamic chrome
    for y0, y1 in ((TAB_Y1, CODE_Y0), (CODE_Y1, EH)):
        a, b = (EX + SIDE_X1) * S, (EY + y0) * S
        c, e = (EX + EW) * S, (EY + y1) * S
        a2, b2, c2, e2 = max(a, bx0), max(b, by0), min(c, bx1), min(e, by1)
        if a2 < c2 and b2 < e2:
            img.paste(base.crop((a2, b2, c2, e2)), (a2 - bx0, b2 - by0))
    # breadcrumbs
    crumb = section_at(t)[3]
    x = SIDE_X1 + 18
    for i, (s_, col) in enumerate([("src", C["ui"]), (" › ", C["ui_dim"]), ("lirik.ts", C["ui"]), (" › ", C["ui_dim"]), (crumb, C["fn"])]):
        d.text(P(x, (TAB_Y1 + CODE_Y0) / 2), s_, fill=col, font=F_UI, anchor="lm")
        x += F_UI.getlength(s_) / S
    # minimap
    for l in range(nlines):
        my = CODE_Y0 + 8 + l * 4
        for c0, txt, key in TOK_COLS[l]:
            if c0 >= rev[l] or txt.isspace():
                continue
            n = min(len(txt), rev[l] - c0)
            col = tuple(int(v * 0.75) for v in C[key])
            rect(MINI_X0 + c0 * 1.6, my, MINI_X0 + (c0 + n) * 1.6, my + 2.5, col)
    vy0 = CODE_Y0 + 8 + scroll * 4
    a, b = P(MINI_X0 - 4, vy0); c, e = P(EW - 6, vy0 + VISIBLE * 4)
    d.rectangle([a, b, c, e], outline=(48, 58, 92), width=S)
    # status bar text
    sy = (CODE_Y1 + EH) / 2
    d.text(P(14, sy), "⎇", fill=C["status_txt"], font=F_ICON, anchor="lm")
    d.text(P(30, sy), "main*    0 errors   0 warnings", fill=C["status_txt"], font=F_UI, anchor="lm")
    d.text(P(330, sy), "♪", fill=C["status_txt"], font=F_ICON, anchor="lm")
    d.text(P(346, sy), "Ratusan Bintang", fill=C["status_txt"], font=F_UI, anchor="lm")
    mm, ss = divmod(int(t), 60)
    right = f"{mm}:{ss:02d}    Ln {cl + 1}, Col {cc + 1}    Spaces: 2    UTF-8    LF    {{}} TypeScript"
    d.text(P(EW - 18, sy), right, fill=C["status_txt"], font=F_UI, anchor="rm")
    return img


VIGNETTE = None


def vignette():
    global VIGNETTE
    if VIGNETTE is None:
        m = Image.new("L", (W // 4, H // 4), 0)
        md = ImageDraw.Draw(m)
        for i in range(60):
            k = i / 60
            md.ellipse([-W / 8 * 0.4 + k * W / 8 * 0.5, -H / 8 * 0.4 + k * H / 8 * 0.5,
                        W / 4 + W / 8 * 0.4 - k * W / 8 * 0.5, H / 4 + H / 8 * 0.4 - k * H / 8 * 0.5], fill=int(255 * (0.55 + 0.45 * k)))
        VIGNETTE = Image.merge("RGB", [m.resize((W, H), Image.BILINEAR).filter(ImageFilter.GaussianBlur(30))] * 3)
    return VIGNETTE


def render_frame(base, t, cam):
    cx, cy, z, ang, _ = cam
    a = math.radians(ang)
    pad = int(0.5 * (W * abs(math.sin(a)) + H * abs(math.sin(a)))) + 8
    ow, oh = W + 2 * pad, H + 2 * pad
    k = S / z
    fx0, fy0 = cx * S - ow / 2 * k, cy * S - oh / 2 * k
    fx1, fy1 = cx * S + ow / 2 * k, cy * S + oh / 2 * k
    bx0, by0 = max(0, int(math.floor(fx0)) - 2), max(0, int(math.floor(fy0)) - 2)
    bx1, by1 = min(WW * S, int(math.ceil(fx1)) + 2), min(WH * S, int(math.ceil(fy1)) + 2)
    crop = render_world_crop(base, t, cam, (bx0, by0, bx1, by1))
    # place into a canvas covering the requested region (handles world edges)
    gx0, gy0 = int(math.floor(fx0)) - 2, int(math.floor(fy0)) - 2
    gx1, gy1 = int(math.ceil(fx1)) + 2, int(math.ceil(fy1)) + 2
    if (gx0, gy0, gx1, gy1) != (bx0, by0, bx1, by1):
        canvas = Image.new("RGB", (gx1 - gx0, gy1 - gy0), C["desk0"])
        canvas.paste(crop, (bx0 - gx0, by0 - gy0))
        crop, bx0, by0 = canvas, gx0, gy0
    view = crop.resize((ow, oh), Image.LANCZOS, box=(fx0 - bx0, fy0 - by0, fx1 - bx0, fy1 - by0))
    if abs(ang) > 0.01:
        view = view.rotate(ang, resample=Image.BICUBIC, fillcolor=C["desk0"])
    frame = view.crop((pad, pad, pad + W, pad + H))
    # bloom
    small = frame.resize((W // 4, H // 4), Image.BILINEAR).filter(ImageFilter.GaussianBlur(7))
    small = small.point(lambda v: max(0, v - 40) * 1.6)
    frame = ImageChops.add(frame, small.resize((W, H), Image.BILINEAR), scale=1.0)
    frame = ImageChops.multiply(frame, vignette())
    # fades
    fade = min(1.0, t / 1.2, max(0.0, (DURATION - 0.2 - t) / 2.4))
    if fade < 1:
        frame = Image.eval(frame, lambda v, f=fade: int(v * f))
    return frame


# ---------------------------------------------------------------- driver
def worker(args):
    seg_id, f0, f1, cams, out = args
    base = build_base()
    cmd = ["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
           "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "medium", "-crf", "16",
           "-pix_fmt", "yuv420p", out]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for f in range(f0, f1):
        p.stdin.write(render_frame(base, f / FPS, cams[f]).tobytes())
    p.stdin.close(); p.wait()
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--preview", nargs=2, type=float)
    ap.add_argument("--still", type=float, nargs="*")
    ap.add_argument("--out", default=os.path.join(HERE, "ratusan_bintang_lyric.mp4"))
    ap.add_argument("--workers", type=int, default=os.cpu_count())
    a = ap.parse_args()
    nframes = int(DURATION * FPS)
    cams = precompute_camera(nframes)
    if a.still:
        base = build_base()
        for t in a.still:
            render_frame(base, t, cams[int(t * FPS)]).save(os.path.join(HERE, f"still_{t:06.2f}.png"))
        return
    f0, f1 = (int(a.preview[0] * FPS), int(a.preview[1] * FPS)) if a.preview else (0, nframes)
    tmp = os.path.join(HERE, ".segments"); os.makedirs(tmp, exist_ok=True)
    n = a.workers
    bounds = [f0 + (f1 - f0) * i // n for i in range(n + 1)]
    jobs = [(i, bounds[i], bounds[i + 1], cams, os.path.join(tmp, f"seg{i:02d}.mp4")) for i in range(n)]
    with Pool(n) as pool:
        segs = pool.map(worker, jobs)
    lst = os.path.join(tmp, "list.txt")
    open(lst, "w").write("".join(f"file '{s}'\n" for s in segs))
    t0, t1 = f0 / FPS, f1 / FPS
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst,
                    "-ss", str(t0), "-t", str(t1 - t0), "-i", AUDIO, "-map", "0:v", "-map", "1:a",
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "256k", "-shortest", "-movflags", "+faststart", a.out], check=True)
    print("wrote", a.out)


if __name__ == "__main__":
    main()
