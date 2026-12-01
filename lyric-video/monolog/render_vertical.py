#!/usr/bin/env python3
"""Negoro Angin — vertical (9:16) lyric video: code typed on a tilted 3D editor plane
with depth-of-field, glow and a closing terminal shot.

Usage: python3 render_vertical.py [--still T ...] [--workers N]
"""
import argparse, math, os, random, subprocess
from multiprocessing import Pool
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageChops

HERE = os.path.dirname(os.path.abspath(__file__))
AUDIO = os.path.join(HERE, "monolog.mp3")
OUT = os.path.join(HERE, "monolog_lyric.mp4")
FPS, DURATION = 30, 59.06
AUDIO_END = 59.06
W, H = 1080, 1920

FD = "/usr/share/fonts/truetype/jetbrains-mono/JetBrainsMono-"
FS, LH = 92, 150
F_CODE = ImageFont.truetype(FD + "ExtraBold.ttf", FS)
F_KW = ImageFont.truetype(FD + "BoldItalic.ttf", FS)
F_NUM = ImageFont.truetype(FD + "Medium.ttf", 40)
F_TAB = ImageFont.truetype(FD + "SemiBold.ttf", 44)
F_CRUMB = ImageFont.truetype(FD + "Regular.ttf", 36)
F_TERM = ImageFont.truetype(FD + "Medium.ttf", 34)
F_TERM_S = ImageFont.truetype(FD + "SemiBold.ttf", 24)
CW = F_CODE.getlength("M")

PW, X0, TOP = 2900, 260, 560        # plane width, code x, y of line 0 centre
COL = dict(
    kw=(198, 120, 221), fname=(255, 203, 107), root=(214, 140, 255), method=(130, 170, 255),
    paren=(255, 215, 0), punc=(137, 221, 255), brace=(255, 215, 0),
)
ARGS = [(127, 227, 198), (247, 140, 108), (255, 95, 176), (195, 232, 141), (255, 184, 108), (120, 200, 255)]

# ------------------------------------------------------------ document & timing
# Each lyric line: list of (chunk, t_start, t_end) aligned to the sung words.
LINES = [
    ("function monolog() {", None),
    ("  bunga.di(bulanSepi);", [("bunga", 3.70, 4.80), (".di(", 4.96, 5.60), ("bulan", 6.36, 7.60), ("Sepi);", 7.90, 9.40)]),
    ("  jatuh.terdampar(tersasar);", [("jatuh", 10.66, 11.90), (".terdampar(", 12.06, 14.60), ("tersasar);", 14.90, 17.60)]),
    ("", [("", 18.80, 18.80)]),
    ("  const alasan = masih.bersama();", [("const alasan", 21.26, 22.60), (" = masih", 22.66, 23.40), (".bersama();", 23.46, 24.30)]),
    ("  bukan.karena(terlanjurLama);", [("bukan", 24.90, 26.20), (".karena(", 26.30, 27.50), ("terlanjur", 27.60, 28.75), ("Lama);", 28.80, 29.60)]),
    ("  tapi.rasanya(yangMasihSama);", [("tapi", 30.18, 31.40), (".rasanya(", 31.60, 33.60), ("yang", 34.60, 35.40), ("Masih", 35.46, 36.00), ("Sama);", 36.08, 37.00)]),
    ("  seperti.sejak(pertamaJumpa);", [("seperti", 41.28, 42.60), (".sejak(", 42.68, 43.30), ("pertama", 43.32, 44.10), ("Jumpa);", 44.60, 46.40)]),
    ("  dirimu.di(kalaSenja);", [("dirimu", 46.56, 47.50), (".di(", 47.55, 47.95), ("kala", 47.98, 48.55), ("Senja);", 48.60, 50.10)]),
    ("  duduk.berdua(tanpaSuara);", [("duduk", 50.24, 51.50), (".berdua(", 51.58, 53.70), ("tanpa", 55.10, 56.20), ("Suara);", 56.32, 57.95)]),
    ("}", [("}", 58.08, 58.16)]),
]
# per-line framing: close-up (>1) vs several lines (<1)
LINE_S = [0.80, 0.86, 1.10, 0.90, 0.78, 1.02, 1.12, 0.80, 1.06, 0.95, 0.95]
PULL_START, PULL_END = 54.2, 58.5
TERM = [("$ node monolog.ts", 47.2, 48.3), ("> Monolog — Pamungkas", 57.0, 58.1)]
TERM_IN = 46.4


def build_times():
    rng = random.Random(11)
    out = []
    for text, chunks in LINES:
        if chunks is None:
            out.append(dict(start=-1, times=[-1] * len(text)))
            continue
        ind = len(text) - len(text.lstrip(" "))
        assert "".join(c for c, _, _ in chunks) == text[ind:], text
        times = [-1] * ind
        for c, a, b in chunks:
            w = [rng.uniform(0.6, 1.4) * (0.5 if ch in ".(),;" else 1) for ch in c]
            acc, tot = 0, sum(w)
            for wi in w:
                times.append(a + (b - a) * acc / tot)
                acc += wi
        out.append(dict(start=chunks[0][1] - 0.18, times=times))
    return out


TIMES = build_times()


def tokens(text, li):
    """[(col, text, color, font)]"""
    res, col, argn, depth = [], 0, 0, 0
    import re
    parts = re.findall(r"[A-Za-z_]+|\s+|.", text)
    for i, p in enumerate(parts):
        nxt = parts[i + 1] if i + 1 < len(parts) else ""
        prv = parts[i - 1] if i else ""
        font = F_CODE
        if p.isspace():
            c = COL["punc"]
        elif p in ("export", "function", "const"):
            c, font = COL["kw"], F_KW
        elif p[0].isalpha() or p[0] == "_":
            if depth > 0:
                c = ARGS[(li * 2 + argn) % len(ARGS)]; argn += 1
            elif nxt == "(" and prv == ".":
                c = COL["method"]
            elif nxt == "(":
                c = COL["fname"]
            else:
                c = COL["root"]
        elif p in "()":
            c = COL["paren"]
        elif p in "{}":
            c = COL["brace"]
        else:
            c = COL["punc"]
        if p == "(":
            depth += 1
        elif p == ")":
            depth -= 1
        res.append((col, p, c, font))
        col += len(p)
    return res


TOKS = [tokens(t, i) for i, (t, _) in enumerate(LINES)]
NL = len(LINES)
PH = TOP + NL * LH + 500


def line_y(i):
    return TOP + i * LH


def state(t):
    active, rev, last = 0, [], -9
    for i, s in enumerate(TIMES):
        k = sum(1 for x in s["times"] if x <= t)
        if s["start"] >= 0 and t >= s["start"]:
            active = i
        rev.append(k if (s["start"] < 0 or t >= s["start"]) else 0)
        for x in s["times"]:
            if last < x <= t:
                last = x
    if t < TIMES[1]["start"]:
        active = 0
    return active, rev, last


# ------------------------------------------------------------ camera
def spring(xs, w, dt=1 / FPS):
    out, x, v = [], xs[0], 0.0
    for tgt in xs:
        for _ in range(4):
            h = dt / 4
            v += (w * w * (tgt - x) - 2 * w * v) * h
            x += v * h
        out.append(x)
    return out


def smoothstep(a, b, x):
    u = min(1.0, max(0.0, (x - a) / (b - a)))
    return u * u * (3 - 2 * u)


def camera_path(n):
    raw = {k: [] for k in ("cu", "cv", "s", "focus", "roll", "pitch", "yaw")}
    ccu, ccv = X0 + 13.5 * CW, TOP + 5.2 * LH          # centre of the whole file
    for f in range(n):
        t = f / FPS
        act, rev, _ = state(t)
        ind = len(LINES[act][0]) - len(LINES[act][0].lstrip(" "))
        cx = X0 + rev[act] * CW
        lx = X0 + ind * CW
        s = LINE_S[act] if t > 2.0 else 0.62
        pull = smoothstep(PULL_START, PULL_END, t)
        s = s * (1 - pull) + 0.395 * pull
        vw = W / s
        cu = max(lx + 0.24 * vw, cx - 0.06 * vw)
        cv = line_y(act)
        w = smoothstep(56.6, 58.6, t)
        raw["cu"].append(cu * (1 - w) + ccu * w); raw["cv"].append(cv * (1 - w) + ccv * w)
        raw["s"].append(s); raw["focus"].append(act)
        k = act % 3
        ang = ([-7.5, -6.0, -8.5][k], [-20, -16, -23][k], [14, 10, 17][k])
        fin = (-5.0, -9.0, 9.0)
        raw["roll"].append(ang[0] * (1 - w) + fin[0] * w); raw["pitch"].append(ang[1] * (1 - w) + fin[1] * w)
        raw["yaw"].append(ang[2] * (1 - w) + fin[2] * w)
    sm = {k: spring(v, 3.6 if k in ("cu", "cv") else (5.0 if k == "focus" else 1.5)) for k, v in raw.items()}
    cams = []
    for f in range(n):
        t = f / FPS
        calm = 1 - smoothstep(56.0, 58.0, t)
        hx = (6 * math.sin(t * 0.8) + 3 * math.sin(t * 2.1)) * calm
        hy = (5 * math.sin(t * 0.6 + 1) + 2 * math.sin(t * 1.7)) * calm
        push = 1 + 0.03 * math.sin(t * 0.35) * calm
        cams.append(dict(cu=sm["cu"][f] + hx, cv=sm["cv"][f] + hy, s=sm["s"][f] * push, focus=sm["focus"][f],
                         roll=sm["roll"][f] + 0.4 * math.sin(t * 0.5) * calm, pitch=sm["pitch"][f], yaw=sm["yaw"][f],
                         wide=False, dof=1 - smoothstep(57.3, 58.6, t)))
    return cams


def rot(roll, pitch, yaw):
    r, p, y = map(math.radians, (roll, pitch, yaw))
    Rz = np.array([[math.cos(r), -math.sin(r), 0], [math.sin(r), math.cos(r), 0], [0, 0, 1]])
    Rx = np.array([[1, 0, 0], [0, math.cos(p), -math.sin(p)], [0, math.sin(p), math.cos(p)]])
    Ry = np.array([[math.cos(y), 0, math.sin(y)], [0, 1, 0], [-math.sin(y), 0, math.cos(y)]])
    return Ry @ Rx @ Rz


def homography(cam, plane_scale=1.0, anchor=(W * 0.5, H * 0.47), fl=1700):
    R = rot(cam["roll"], cam["pitch"], cam["yaw"])
    src, dst = [], []
    for du, dv in ((-700, -500), (700, -500), (700, 500), (-700, 500)):
        P = R @ np.array([du * cam["s"], dv * cam["s"], 0.0]) + np.array([0, 0, fl])
        x, y = anchor[0] + fl * P[0] / P[2], anchor[1] + fl * P[1] / P[2]
        dst.append((x, y))
        src.append(((cam["cu"] + du) * plane_scale, (cam["cv"] + dv) * plane_scale))
    A, b = [], []
    for (x, y), (u, v) in zip(dst, src):
        A.append([x, y, 1, 0, 0, 0, -u * x, -u * y]); b.append(u)
        A.append([0, 0, 0, x, y, 1, -v * x, -v * y]); b.append(v)
    return tuple(np.linalg.solve(np.array(A, float), np.array(b, float)))


# ------------------------------------------------------------ assets
def soft_circle(r, color, alpha):
    s = r * 4
    im = Image.new("L", (s, s), 0)
    ImageDraw.Draw(im).ellipse([r, r, 3 * r, 3 * r], fill=int(255 * alpha))
    im = im.filter(ImageFilter.GaussianBlur(r * 0.55))
    out = Image.new("RGBA", (s, s), color + (0,))
    out.putalpha(im)
    return out


def build_background():
    bg = Image.new("RGB", (W, H), (4, 5, 9))
    g = Image.new("RGB", (W // 4, H // 4), (0, 0, 0))
    d = ImageDraw.Draw(g)
    d.ellipse([W / 8 - 150, H / 4 * 0.33 - 120, W / 8 + 150, H / 4 * 0.33 + 120], fill=(24, 12, 46))
    d.ellipse([W / 8 - 170, H / 4 * 0.72 - 130, W / 8 + 170, H / 4 * 0.72 + 130], fill=(6, 14, 36))
    g = g.filter(ImageFilter.GaussianBlur(55)).resize((W, H), Image.BICUBIC)
    bg = ImageChops.add(bg, g)
    # faint far-away code texture
    tex = Image.new("RGBA", (W + 400, 1100), (0, 0, 0, 0))
    td = ImageDraw.Draw(tex)
    f = ImageFont.truetype(FD + "Bold.ttf", 38)
    rng = random.Random(3)
    words = [w for t, _ in LINES for w in t.replace("(", " ").replace(")", " ").replace(".", " ").split()]
    for row in range(22):
        x = rng.randint(0, 120)
        for _ in range(rng.randint(2, 5)):
            wd = rng.choice(words) + rng.choice([".", "(", ", ", ");", " "])
            td.text((x, row * 50), wd, font=f, fill=rng.choice(ARGS + [COL["root"], COL["method"]]) + (34,))
            x += f.getlength(wd) + 14
    tex = tex.filter(ImageFilter.GaussianBlur(4))
    return bg, tex


# ------------------------------------------------------------ plane rendering
_strip_cache = {}


def line_strip(i, k, blur, active):
    key = (i, k, round(blur * 2) / 2, active)
    if key in _strip_cache:
        return _strip_cache[key]
    sh = LH * 2
    im = Image.new("RGBA", (PW, sh), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.text((X0 - 70, sh / 2), str(i + 1), font=F_NUM, anchor="rm",
           fill=(200, 205, 225, 230) if active else (90, 96, 120, 200))
    for col, txt, c, font in TOKS[i]:
        if col >= k:
            break
        part = txt[: k - col]
        if part.strip():
            d.text((X0 + col * CW, sh / 2), part, font=font, fill=c + (255,), anchor="lm")
    b = round(blur * 2) / 2
    if b >= 0.5:
        if b > 3:
            sm = im.resize((PW // 2, sh // 2), Image.BILINEAR).filter(ImageFilter.GaussianBlur(b / 2))
            im = sm.resize((PW, sh), Image.BILINEAR)
        else:
            im = im.filter(ImageFilter.GaussianBlur(b))
    if len(_strip_cache) > 400:
        _strip_cache.clear()
    _strip_cache[key] = im
    return im


def header_strip(blur):
    key = ("hdr", round(blur))
    if key in _strip_cache:
        return _strip_cache[key]
    im = Image.new("RGBA", (PW, 260), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([X0 - 130, 20, X0 + 440, 110], 10, fill=(26, 28, 40, 255))
    d.rectangle([X0 - 130, 104, X0 + 440, 110], fill=(255, 95, 176, 255))
    d.rounded_rectangle([X0 - 108, 46, X0 - 56, 86], 6, fill=(60, 110, 220, 255))
    d.text((X0 - 82, 66), "TS", font=ImageFont.truetype(FD + "Bold.ttf", 24), fill=(255, 255, 255), anchor="mm")
    d.text((X0 - 36, 65), "monolog.ts", font=F_TAB, fill=(230, 232, 245, 255), anchor="lm")
    d.ellipse([X0 + 318, 55, X0 + 340, 77], fill=(255, 203, 107, 255))
    d.text((X0 + 480, 65), "README.md", font=F_TAB, fill=(110, 114, 140, 255), anchor="lm")
    d.text((X0 - 120, 175), "src  ›  monolog.ts  ›  ƒ monolog", font=F_CRUMB, fill=(120, 126, 156, 255), anchor="lm")
    if blur >= 1:
        im = im.filter(ImageFilter.GaussianBlur(blur))
    _strip_cache[key] = im
    return im


def particles(t, plane, cam_focus_line):
    """sparks from freshly typed characters (plane space)."""
    d = ImageDraw.Draw(plane)
    for i, s in enumerate(TIMES):
        if s["start"] < 0:
            continue
        for ci, tc in enumerate(s["times"]):
            if tc < 0 or not (0 <= t - tc < 1.1):
                continue
            rng = random.Random(i * 1000 + ci)
            for p in range(2):
                age = t - tc
                vx, vy = rng.uniform(-90, 140), rng.uniform(-190, -40)
                x = X0 + (ci + 0.5) * CW + vx * age
                y = line_y(i) + rng.uniform(-30, 30) + vy * age + 60 * age * age
                a = int(230 * (1 - age / 1.1) ** 1.5)
                r = rng.uniform(2, 4.5)
                col = rng.choice([(255, 255, 255), (255, 190, 235), (190, 210, 255)])
                d.ellipse([x - r, y - r, x + r, y + r], fill=col + (a,))


def render_plane(t, cam):
    plane = Image.new("RGBA", (PW, PH), (0, 0, 0, 0))
    act, rev, last = state(t)
    focus = cam["focus"]
    wide = cam["wide"]
    gblur = 0.0
    dof = cam.get("dof", 1.0)
    hb = min(14, 3 + abs(-1.4 - focus) * 4) * dof
    plane.alpha_composite(header_strip(hb), (0, int(line_y(0) - 300)))
    # active-line band
    if not wide:
        bd = ImageDraw.Draw(plane)
        by = line_y(focus)
        bd.rectangle([X0 - 150, by - LH * 0.48, PW, by + LH * 0.48], fill=(150, 155, 185, int(22 * dof)))
        bd.rectangle([X0 - 150, by - LH * 0.48, PW, by - LH * 0.48 + 2], fill=(190, 195, 225, int(45 * dof)))
        bd.rectangle([X0 - 150, by + LH * 0.48 - 2, PW, by + LH * 0.48], fill=(190, 195, 225, int(35 * dof)))
    for i in range(NL):
        if rev[i] == 0 and i != act:
            continue
        if wide:
            blur, dim = gblur, 1.0
        else:
            dist = abs(i - focus)
            blur = min(16, (dist ** 1.25) * 4.2) * dof
            dim = 1 - (1 - max(0.42, 1 - dist * 0.17)) * dof
        strip = line_strip(i, rev[i], blur, (i == act) and not wide)
        if dim < 0.99:
            strip = strip.copy()
            strip.putalpha(strip.getchannel("A").point(lambda v, k=dim: int(v * k)))
        plane.alpha_composite(strip, (0, int(line_y(i) - LH)))
    # cursor
    since = t - last
    if (since < 0.5 or math.fmod(since, 1.0) < 0.5):
        k = rev[act]
        x = X0 + k * CW + 3
        y = line_y(act)
        cd = ImageDraw.Draw(plane)
        cd.rectangle([x, y - LH * 0.36, x + 7, y + LH * 0.36], fill=(255, 255, 255, 255))
    if dof > 0.5:
        particles(t, plane, focus)
    return plane


# ------------------------------------------------------------ frame
_assets = {}


def assets():
    if not _assets:
        bg, tex = build_background()
        _assets["bg"], _assets["tex"] = bg, tex
        _assets["bokeh"] = [soft_circle(r, c, a) for r, c, a in
                            ((60, (255, 150, 220), 0.13), (45, (200, 150, 255), 0.11), (80, (120, 150, 255), 0.08), (35, (255, 200, 240), 0.15))]
        m = Image.new("L", (W // 4, H // 4), 0)
        ImageDraw.Draw(m).ellipse([-W / 16, -H / 20, W / 4 + W / 16, H / 4 + H / 20], fill=255)
        _assets["vig"] = Image.merge("RGB", [m.filter(ImageFilter.GaussianBlur(40)).resize((W, H), Image.BICUBIC)] * 3)
    return _assets


def terminal_layer(t):
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    a0 = min(1.0, max(0.0, (t - TERM_IN) / 0.5))
    if a0 <= 0:
        return None
    d = ImageDraw.Draw(lay)
    y0 = 1380 + int(30 * (1 - a0))
    A = lambda c, k=1.0: c + (int(255 * a0 * k),)
    d.rounded_rectangle([60, y0, W - 60, y0 + 290], 16, fill=A((12, 14, 22), 0.95), outline=A((44, 48, 66)), width=2)
    x = 96
    for i, tab in enumerate(["PROBLEMS", "OUTPUT", "TERMINAL"]):
        d.text((x, y0 + 40), tab, font=F_TERM_S, fill=A((230, 232, 245) if i == 2 else (100, 104, 130)), anchor="lm")
        if i == 2:
            d.rectangle([x, y0 + 58, x + F_TERM_S.getlength(tab), y0 + 60], fill=A((230, 232, 245)))
        x += F_TERM_S.getlength(tab) + 44
    cur = None
    for li, (txt, ta, tb) in enumerate(TERM):
        if t < ta:
            if cur is None:
                cur = (li, 0)
            break
        n = int(len(txt) * min(1, (t - ta) / (tb - ta)) + 0.0001)
        y = y0 + 125 + li * 62
        if txt.startswith("$"):
            d.text((100, y), "$", font=F_TERM, fill=A((127, 227, 198)), anchor="lm")
            d.text((100 + F_TERM.getlength("$ "), y), txt[2:n] if n > 2 else "", font=F_TERM, fill=A((220, 224, 240)), anchor="lm")
        else:
            d.text((100, y), txt[:n], font=F_TERM, fill=A((220, 224, 240)), anchor="lm")
        cur = (li, n)
    if cur and math.fmod(t, 1.0) < 0.55:
        li, n = cur
        txt = TERM[li][0]
        x = 100 + F_TERM.getlength(txt[:n])
        y = y0 + 125 + li * 62
        d.rectangle([x + 2, y - 20, x + 16, y + 20], fill=A((240, 240, 255)))
    return lay


def render_frame(t, cam):
    A = assets()
    frame = A["bg"].copy()
    # drifting background code texture
    tex = A["tex"]
    ox = int(-200 + 60 * math.sin(t * 0.07) - t * 3)
    frame.paste(tex, (ox, 1150), tex)
    plane = render_plane(t, cam)
    ps = 1.0
    if cam["s"] < 0.8:  # wide shot: pre-shrink to avoid aliasing
        ps = min(1.0, cam["s"] * 1.4)
        plane = plane.resize((int(PW * ps), int(PH * ps)), Image.LANCZOS)
    coeffs = homography(cam, ps)
    warped = plane.transform((W, H), Image.PERSPECTIVE, coeffs, Image.BICUBIC)
    frame.paste(warped, (0, 0), warped)
    # bokeh
    for j, b in enumerate(A["bokeh"]):
        bx = int(W * (0.15 + 0.7 * ((j * 0.37 + t * 0.013 * (j + 1)) % 1)) - b.width / 2)
        by = int(H * (0.25 + 0.12 * j) + 40 * math.sin(t * 0.3 + j) - b.height / 2)
        frame.paste(b, (bx, by), b)
    term = terminal_layer(t)
    if term is not None:
        frame.paste(term, (0, 0), term)
    # bloom
    small = frame.resize((W // 4, H // 4), Image.BILINEAR).filter(ImageFilter.GaussianBlur(6))
    small = small.point(lambda v: max(0, v - 90) * 1.3)
    frame = ImageChops.add(frame, small.resize((W, H), Image.BILINEAR))
    frame = ImageChops.multiply(frame, A["vig"])
    fade = min(1.0, t / 0.35, max(0.0, (DURATION - t) / 0.45))
    if fade < 1:
        frame = Image.eval(frame, lambda v, f=fade: int(v * f))
    return frame


def worker(args):
    f0, f1, cams, out = args
    cmd = ["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
           "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "medium", "-crf", "16", "-pix_fmt", "yuv420p", out]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for f in range(f0, f1):
        fr = render_frame(f / FPS, cams[f])
        if f > 0:
            a, b = cams[f - 1], cams[f]
            speed = math.hypot(b["cu"] - a["cu"], b["cv"] - a["cv"]) * b["s"] + abs(b["s"] - a["s"]) * 900
            if speed > 7:
                mid = {k: (a[k] + b[k]) / 2 if isinstance(a[k], float) else b[k] for k in b}
                k = min(0.5, (speed - 7) / 20)
                fr = Image.blend(fr, render_frame((f - 0.5) / FPS, mid), k)
        p.stdin.write(fr.tobytes())
    p.stdin.close(); p.wait()
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--still", type=float, nargs="*")
    ap.add_argument("--workers", type=int, default=os.cpu_count())
    a = ap.parse_args()
    n = int(DURATION * FPS)
    cams = camera_path(n)
    if a.still:
        for t in a.still:
            render_frame(t, cams[int(t * FPS)]).save(os.path.join(HERE, f"still_{t:05.2f}.png"))
        return
    tmp = os.path.join(HERE, ".segments"); os.makedirs(tmp, exist_ok=True)
    b = [n * i // a.workers for i in range(a.workers + 1)]
    jobs = [(b[i], b[i + 1], cams, os.path.join(tmp, f"seg{i:02d}.mp4")) for i in range(a.workers)]
    with Pool(a.workers) as pool:
        segs = pool.map(worker, jobs)
    lst = os.path.join(tmp, "list.txt")
    open(lst, "w").write("".join(f"file '{s}'\n" for s in segs))
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst, "-i", AUDIO,
                    "-map", "0:v", "-map", "1:a", "-af", f"afade=t=out:st={AUDIO_END - 0.45}:d=0.45,apad", "-t", str(DURATION),
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "256k",
                    "-movflags", "+faststart", OUT], check=True)
    print("wrote", OUT)


if __name__ == "__main__":
    main()
