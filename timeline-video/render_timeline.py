#!/usr/bin/env python3
"""Animated location-timeline video (vertical 1080x1920) from a Google Maps Timeline export.

Everything is rendered locally: no map tiles or geocoding requests are made, so the
location data never leaves this machine.

Usage: python3 render_timeline.py TIMELINE.json OUT.mp4 [--still T ...] [--workers N]
"""
import argparse, bisect, collections, datetime as dt, json, math, os, subprocess
from multiprocessing import Pool
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageChops

W, H, FPS = 1080, 1920, 30
SS = 2                                  # supersampling for the trail layer
INTRO, MAIN, OUTRO = 3.5, 100.0, 10.0
DURATION = INTRO + MAIN + OUTRO

FONT = "/usr/share/fonts/opentype/inter/"
def F(name, size):
    return ImageFont.truetype(FONT + name, size)
F_TITLE = F("InterDisplay-Bold.otf", 96)
F_DATE = F("InterDisplay-Bold.otf", 64)
F_CLOCK = F("InterDisplay-Medium.otf", 44)
F_SMALL = F("Inter-SemiBold.otf", 26)
F_LABEL = F("Inter-SemiBold.otf", 28)
F_STAT = F("InterDisplay-Bold.otf", 58)
F_STAT_L = F("Inter-Medium.otf", 24)
F_BIG = F("InterDisplay-Bold.otf", 120)

BG0, BG1 = (5, 8, 16), (10, 16, 34)
MODE_COL = {
    "MOTORCYCLING": (64, 220, 255),
    "IN_PASSENGER_VEHICLE": (255, 110, 199),
    "RUNNING": (255, 214, 102),
    "WALKING": (255, 214, 102),
    "CYCLING": (160, 255, 140),
    None: (150, 160, 200),
}
MODE_NAME = {"MOTORCYCLING": "Bermotor", "IN_PASSENGER_VEHICLE": "Naik mobil", "RUNNING": "Berlari",
             "WALKING": "Berjalan", "CYCLING": "Bersepeda"}
HOME_C, WORK_C, OTHER_C = (120, 240, 160), (255, 170, 90), (215, 220, 240)
HARI = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"]
BULAN = ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus", "September",
         "Oktober", "November", "Desember"]


# ------------------------------------------------------------------ data
def ts(s):
    return dt.datetime.fromisoformat(s).timestamp()


def ll(s):
    a, b = s.replace("°", "").split(",")
    return float(a), float(b)


class Data:
    def __init__(self, path):
        d = json.load(open(path))
        S = d["semanticSegments"]
        pts = []
        for s in S:
            for p in s.get("timelinePath", []):
                pts.append((ts(p["time"]),) + ll(p["point"]))
        self.acts = []
        self.visits = []
        for s in S:
            if "activity" in s:
                a = s["activity"]
                t0, t1 = ts(s["startTime"]), ts(s["endTime"])
                mode = a.get("topCandidate", {}).get("type")
                self.acts.append((t0, t1, mode, a.get("distanceMeters", 0.0)))
                if "start" in a:
                    pts.append((t0,) + ll(a["start"]["latLng"]))
                if "end" in a:
                    pts.append((t1,) + ll(a["end"]["latLng"]))
            if "visit" in s:
                v = s["visit"]["topCandidate"]
                self.visits.append((ts(s["startTime"]), ts(s["endTime"]), ll(v["placeLocation"]["latLng"]),
                                    v.get("semanticType", "UNKNOWN")))
        for r in d.get("rawSignals", []):
            p = r.get("position")
            if p and p.get("accuracyMeters", 999) <= 150 and p.get("source") != "CELL":
                pts.append((ts(p["timestamp"]),) + ll(p["LatLng"]))
        pts.sort()
        self.acts.sort(); self.visits.sort()
        self.t0 = ts(S[0]["startTime"])
        self.t1 = max(pts[-1][0], ts(S[-1]["endTime"]))
        lat = np.array([p[1] for p in pts]); lng = np.array([p[2] for p in pts])
        self.lat0, self.lng0 = float(np.median(lat)), float(np.median(lng))
        self.kx = math.cos(math.radians(self.lat0)) * 111320.0
        self.ky = 110540.0
        self.T = np.array([p[0] for p in pts])
        self.X = (lng - self.lng0) * self.kx
        self.Y = -(lat - self.lat0) * self.ky
        # activity lookup
        self.act_starts = [a[0] for a in self.acts]
        # segments between consecutive points
        segs = []
        for i in range(1, len(self.T)):
            dtt = self.T[i] - self.T[i - 1]
            if dtt <= 0 or dtt > 3 * 3600:
                continue
            dist = math.hypot(self.X[i] - self.X[i - 1], self.Y[i] - self.Y[i - 1])
            if dist < 40 or dist / dtt > 45:
                continue
            mode = self.mode_at((self.T[i] + self.T[i - 1]) / 2)
            if mode is None and (dist < 400 or dtt > 40 * 60):
                continue
            segs.append((self.T[i], self.X[i - 1], self.Y[i - 1], self.X[i], self.Y[i], mode))
        self.segs = segs
        self.seg_t = [s[0] for s in segs]
        # frequent places
        cnt = collections.Counter()
        kind = {}
        for v in self.visits:
            cnt[v[2]] += 1
            kind[v[2]] = v[3]
        self.places = []
        for loc, n in cnt.most_common():
            if n < 3 and kind[loc] not in ("INFERRED_HOME", "INFERRED_WORK"):
                continue
            x, y = self.xy(*loc)
            k = kind[loc]
            label = {"INFERRED_HOME": "Rumah", "INFERRED_WORK": "Tempat kerja"}.get(k)
            self.places.append(dict(loc=loc, x=x, y=y, kind=k, label=label, n=n))
        others = [p for p in self.places if p["label"] is None]
        for i, p in enumerate(others):
            p["label"] = f"Tempat favorit {i + 1}"
        # robust full extent
        sx = [v for sg in segs for v in (sg[1], sg[3])] + [p["x"] for p in self.places]
        sy = [v for sg in segs for v in (sg[2], sg[4])] + [p["y"] for p in self.places]
        self.full = (min(sx), max(sx), min(sy), max(sy))
        self.total_km = sum(a[3] for a in self.acts) / 1000

    def xy(self, lat, lng):
        return (lng - self.lng0) * self.kx, -(lat - self.lat0) * self.ky

    def mode_at(self, t):
        i = bisect.bisect_right(self.act_starts, t) - 1
        if i >= 0 and self.acts[i][0] <= t <= self.acts[i][1]:
            return self.acts[i][2]
        return None

    def pos_at(self, t):
        i = int(np.searchsorted(self.T, t))
        if i <= 0:
            return self.X[0], self.Y[0]
        if i >= len(self.T):
            return self.X[-1], self.Y[-1]
        a, b = self.T[i - 1], self.T[i]
        if b - a > 3 * 3600:
            return (self.X[i - 1], self.Y[i - 1]) if t - a < b - t else (self.X[i], self.Y[i])
        u = (t - a) / (b - a)
        return self.X[i - 1] + (self.X[i] - self.X[i - 1]) * u, self.Y[i - 1] + (self.Y[i] - self.Y[i - 1]) * u

    def status_at(self, t):
        m = self.mode_at(t)
        if m:
            return MODE_NAME.get(m, "Dalam perjalanan"), MODE_COL.get(m, MODE_COL[None])
        for v in self.visits:
            if v[0] <= t <= v[1]:
                if v[3] == "INFERRED_HOME":
                    return "Di rumah", HOME_C
                if v[3] == "INFERRED_WORK":
                    return "Di tempat kerja", WORK_C
                return "Singgah", OTHER_C
            if v[0] > t:
                break
        return "", OTHER_C

    def stats_at(self, t):
        km, trips, days = 0.0, 0, set()
        for a0, a1, m, dist in self.acts:
            if a0 > t:
                break
            trips += 1
            days.add(dt.datetime.fromtimestamp(a0).date())
            km += dist * (1 if a1 <= t else (t - a0) / max(1, a1 - a0))
        return km / 1000, trips, len(days)


# ------------------------------------------------------------------ time warp
def build_timewarp(D, nframes):
    """Frame -> real time. Moving periods get more screen time than idle ones."""
    step = 600
    bins = np.arange(D.t0, D.t1 + step, step)
    w = np.ones(len(bins))
    for a0, a1, _, _ in D.acts:
        w[(bins >= a0 - 900) & (bins <= a1 + 900)] = 22.0
    k = np.ones(7) / 7
    w = np.convolve(w, k, mode="same")
    cum = np.concatenate([[0], np.cumsum(w[:-1])])
    cum /= cum[-1]
    u = np.linspace(0, 1, nframes)
    return np.interp(u, cum, bins)


def smoothstep(a, b, x):
    u = min(1.0, max(0.0, (x - a) / (b - a)))
    return u * u * (3 - 2 * u)


def camera_path(D, times):
    """times: real time for each video frame. Returns (cx, cy, width_m) per frame."""
    fx0, fx1, fy0, fy1 = D.full
    full_c = ((fx0 + fx1) / 2, (fy0 + fy1) / 2)
    full_w = max(fx1 - fx0, (fy1 - fy0) * W / (H * 0.52)) * 1.12
    cams = []
    cx, cy, cw = full_c[0], full_c[1], full_w
    vx = vy = vw = 0.0
    dt_ = 1 / FPS
    for f, t in enumerate(times):
        vt = f / FPS
        lo = np.searchsorted(D.T, t - 30 * 3600)
        hi = np.searchsorted(D.T, t)
        if hi - lo > 2:
            xs, ys = D.X[lo:hi], D.Y[lo:hi]
            ext = max(np.ptp(xs), np.ptp(ys) * W / H)
        else:
            ext = 0
        hx, hy = D.pos_at(t)
        tw = min(full_w, max(4500.0, ext * 1.5))
        tx, ty = hx, hy
        # intro and outro show everything
        k = 1 - smoothstep(INTRO - 0.6, INTRO + 1.6, vt) + smoothstep(INTRO + MAIN - 0.5, INTRO + MAIN + 2.0, vt)
        k = min(1.0, k)
        tx, ty, tw = tx * (1 - k) + full_c[0] * k, ty * (1 - k) + full_c[1] * k, tw * (1 - k) + full_w * k
        for _ in range(4):
            h = dt_ / 4
            wp, wz = 2.2, 1.3
            vx += (wp * wp * (tx - cx) - 2 * wp * vx) * h; cx += vx * h
            vy += (wp * wp * (ty - cy) - 2 * wp * vy) * h; cy += vy * h
            vw += (wz * wz * (tw - cw) - 2 * wz * vw) * h; cw += vw * h
        cams.append((cx, cy, cw))
    return cams


# ------------------------------------------------------------------ drawing
def background():
    bg = Image.new("RGB", (W, H), BG0)
    g = Image.new("RGB", (W // 8, H // 8), (0, 0, 0))
    d = ImageDraw.Draw(g)
    d.ellipse([-40, 40, W / 8 + 40, H / 8 * 0.75], fill=(16, 26, 58))
    d.ellipse([W / 16 - 70, H / 8 * 0.55, W / 16 + 90, H / 8 + 30], fill=(30, 14, 52))
    g = g.filter(ImageFilter.GaussianBlur(28)).resize((W, H), Image.BICUBIC)
    return ImageChops.add(bg, g)


def to_screen(cam, x, y, s=1):
    cx, cy, cw = cam
    k = W / cw
    return ((x - cx) * k + W / 2) * s, ((y - cy) * k + H * 0.50) * s


def draw_grid(d, cam, alpha):
    cx, cy, cw = cam
    k = W / cw
    step = 1000.0 if cw < 9000 else (2000.0 if cw < 22000 else 5000.0)
    x0 = math.floor((cx - cw / 2) / step) * step
    y0 = math.floor((cy - cw * H / W / 2) / step) * step
    col = tuple(int(c * alpha) for c in (22, 32, 58))
    x = x0
    while x < cx + cw / 2 + step:
        sx = (x - cx) * k + W / 2
        d.line([(sx, 0), (sx, H)], fill=col, width=1)
        x += step
    y = y0
    while y < cy + cw * H / W / 2 + step:
        sy = (y - cy) * k + H * 0.5
        d.line([(0, sy), (W, sy)], fill=col, width=1)
        y += step
    return step


def render_trails(D, t, cam, reveal=1.0):
    lay = Image.new("RGB", (W * SS, H * SS), (0, 0, 0))
    d = ImageDraw.Draw(lay)
    n = bisect.bisect_right(D.seg_t, t)
    k = W / cam[2]
    lw_old = max(2, int(2.2 * SS * min(1.6, max(0.8, k * 6))))
    lw_new = int(lw_old * 1.9)
    # old trails (dim), then last 20 h bright
    runs = collections.defaultdict(list)
    for i in range(n):
        st, x1, y1, x2, y2, m = D.segs[i]
        age = t - st
        bucket = 0 if age > 20 * 3600 else 1
        runs[(bucket, m)].append((to_screen(cam, x1, y1, SS), to_screen(cam, x2, y2, SS)))
    for (bucket, m), lines in sorted(runs.items(), key=lambda kv: kv[0][0]):
        c = MODE_COL.get(m, MODE_COL[None])
        if bucket == 0:
            c = tuple(int(v * (0.42 if m else 0.25) * reveal) for v in c)
            lw = lw_old
        else:
            c = tuple(int(v * reveal) for v in c)
            lw = lw_new
        for a, b in lines:
            d.line([a, b], fill=c, width=lw)
    return lay.resize((W, H), Image.LANCZOS)


def label(d, x, y, text, col, placed, font=F_LABEL, alpha=1.0):
    c = tuple(int(v * alpha) for v in col)
    tw = font.getlength(text)
    opts = [(x + 20, y - 22), (x - 44 - tw, y - 22), (x - tw / 2 - 12, y - 70), (x - tw / 2 - 12, y + 26)]
    def hit(r):
        return any(not (r[2] < q[0] or r[0] > q[2] or r[3] < q[1] or r[1] > q[3]) for q in placed)
    for ox, oy in opts:
        ox = min(max(16, ox), W - 16 - tw - 24)
        rect = (ox, oy, ox + tw + 24, oy + 44)
        if not hit(rect):
            break
    placed.append(rect)
    d.rounded_rectangle(rect, 12, fill=tuple(int(v * alpha * 0.22) for v in col))
    d.text((rect[0] + 12, rect[1] + 22), text, font=font, fill=c, anchor="lm")


def fmt_date(t):
    x = dt.datetime.fromtimestamp(t)
    return f"{HARI[x.weekday()]}, {x.day} {BULAN[x.month - 1]} {x.year}", x.strftime("%H:%M")


class Renderer:
    def __init__(self, D, times, cams):
        self.D, self.times, self.cams = D, times, cams
        self.bg = background()
        m = Image.new("L", (W // 4, H // 4), 0)
        ImageDraw.Draw(m).ellipse([-W / 10, -H / 14, W / 4 + W / 10, H / 4 + H / 14], fill=255)
        self.vig = Image.merge("RGB", [m.filter(ImageFilter.GaussianBlur(50)).resize((W, H), Image.BICUBIC)] * 3)
        self.final_stats = D.stats_at(D.t1)
        modes = collections.Counter()
        for a in D.acts:
            modes[a[2]] += a[3]
        tot = sum(modes.values()) or 1
        self.mode_share = [(MODE_NAME.get(m, m), v / tot, MODE_COL.get(m, MODE_COL[None])) for m, v in modes.most_common(3) if v / tot >= 0.01]

    def frame(self, f):
        D, t, cam = self.D, self.times[f], self.cams[f]
        vt = f / FPS
        img = self.bg.copy()
        d = ImageDraw.Draw(img)
        intro_k = smoothstep(0.3, 1.6, vt)
        step = draw_grid(d, cam, 0.5 + 0.5 * intro_k)
        reveal = smoothstep(INTRO - 0.8, INTRO + 0.6, vt)
        if vt >= INTRO + MAIN:
            t = D.t1
        trails = render_trails(D, t, cam, 1.0) if reveal > 0 else None
        if trails is not None:
            if reveal < 1:
                trails = Image.eval(trails, lambda v, r=reveal: int(v * r))
            glow = trails.resize((W // 4, H // 4), Image.BILINEAR).filter(ImageFilter.GaussianBlur(5))
            glow = glow.point(lambda v: min(255, v * 2)).resize((W, H), Image.BILINEAR)
            img = ImageChops.add(img, glow)
            img = ImageChops.add(img, trails)
            d = ImageDraw.Draw(img)
        # places (markers first, labels after so they avoid each other and the markers)
        placed, pending = [], []
        for p in D.places:
            sx, sy = to_screen(cam, p["x"], p["y"])
            if not (-200 < sx < W + 200 and -200 < sy < H + 200):
                continue
            col = HOME_C if p["kind"] == "INFERRED_HOME" else WORK_C if p["kind"] == "INFERRED_WORK" else OTHER_C
            a = intro_k
            first = next((v[0] for v in D.visits if v[2] == p["loc"]), D.t0)
            if vt > INTRO and t < first:
                a *= 0.35
            r = 11
            d.ellipse([sx - r - 7, sy - r - 7, sx + r + 7, sy + r + 7], outline=tuple(int(c * a * 0.6) for c in col), width=3)
            d.ellipse([sx - r, sy - r, sx + r, sy + r], fill=tuple(int(c * a) for c in col))
            # pulse when a visit starts
            for v in D.visits:
                if v[2] == p["loc"] and 0 <= t - v[0] < 5400 and vt < INTRO + MAIN:
                    u = (t - v[0]) / 5400
                    rr = 14 + 70 * u
                    d.ellipse([sx - rr, sy - rr, sx + rr, sy + rr], outline=tuple(int(c * (1 - u)) for c in col), width=3)
            placed.append((sx - 18, sy - 18, sx + 18, sy + 18))
            pending.append((sx, sy, p["label"], col, a))
        lab_a = smoothstep(INTRO - 0.2, INTRO + 0.6, vt)
        for (sx, sy, text, col, a), p in zip(pending, [p for p in D.places if -200 < to_screen(cam, p["x"], p["y"])[0] < W + 200
                                                     and -200 < to_screen(cam, p["x"], p["y"])[1] < H + 200]):
            if cam[2] > 15000 and p["kind"] not in ("INFERRED_HOME", "INFERRED_WORK"):
                continue
            if lab_a > 0:
                label(d, sx, sy, text, col, placed, alpha=a * lab_a)
        # head
        if INTRO - 0.3 < vt < INTRO + MAIN + 0.5:
            hx, hy = D.pos_at(t)
            sx, sy = to_screen(cam, hx, hy)
            status, scol = D.status_at(t)
            pulse = 0.5 + 0.5 * math.sin(vt * 6)
            for rr, al in ((34, 0.10), (22, 0.22), (12, 0.6)):
                c = tuple(int(v * al) for v in scol)
                d.ellipse([sx - rr - pulse * 4, sy - rr - pulse * 4, sx + rr + pulse * 4, sy + rr + pulse * 4], fill=c)
            d.ellipse([sx - 8, sy - 8, sx + 8, sy + 8], fill=(255, 255, 255))
        img = ImageChops.multiply(img, self.vig)
        d = ImageDraw.Draw(img)
        self.hud(d, vt, t, cam, step)
        fade = min(1.0, vt / 0.6, max(0.0, (DURATION - vt) / 0.9))
        if fade < 1:
            img = Image.eval(img, lambda v, k=fade: int(v * k))
        return img

    def hud(self, d, vt, t, cam, step):
        D = self.D
        # intro title
        a = smoothstep(0.2, 1.0, vt) * (1 - smoothstep(INTRO - 0.7, INTRO + 0.1, vt))
        if a > 0:
            c = tuple(int(255 * a) for _ in range(3))
            d.text((W / 2, H * 0.62), "Timeline", font=F_TITLE, fill=c, anchor="mm")
            s0, _ = fmt_date(D.t0); s1, _ = fmt_date(D.t1 - 60)
            sub = f"{s0.split(', ')[1]}  —  {s1.split(', ')[1]}"
            d.text((W / 2, H * 0.62 + 92), sub, font=F_LABEL, fill=tuple(int(v * a) for v in (170, 185, 220)), anchor="mm")
        # running HUD
        a = smoothstep(INTRO - 0.4, INTRO + 0.4, vt) * (1 - smoothstep(INTRO + MAIN - 0.3, INTRO + MAIN + 0.6, vt))
        if a > 0:
            A = lambda col, k=1.0: tuple(int(v * a * k) for v in col)
            date, clock = fmt_date(t)
            d.text((72, 150), "TIMELINE", font=F_SMALL, fill=A((120, 140, 190)), anchor="ls")
            d.text((72, 236), date, font=F_DATE, fill=A((245, 247, 255)), anchor="ls")
            d.text((72, 306), clock, font=F_CLOCK, fill=A((180, 192, 225)), anchor="ls")
            status, scol = D.status_at(t)
            if status:
                x0 = 72 + F_CLOCK.getlength(clock) + 26
                tw = F_LABEL.getlength(status)
                d.rounded_rectangle([x0, 268, x0 + tw + 44, 312], 22, fill=A(scol, 0.18))
                d.ellipse([x0 + 16, 284, x0 + 28, 296], fill=A(scol))
                d.text((x0 + 36, 290), status, font=F_LABEL, fill=A(scol), anchor="lm")
            # progress bar with month ticks
            y = 360
            u = (t - D.t0) / (D.t1 - D.t0)
            d.rounded_rectangle([72, y, W - 72, y + 6], 3, fill=A((40, 50, 80)))
            d.rounded_rectangle([72, y, 72 + (W - 144) * u, y + 6], 3, fill=A((140, 200, 255)))
            m = dt.datetime.fromtimestamp(D.t0).replace(day=1, hour=0, minute=0)
            while m.timestamp() < D.t1:
                mt = m.timestamp()
                if mt > D.t0:
                    xx = 72 + (W - 144) * (mt - D.t0) / (D.t1 - D.t0)
                    d.line([(xx, y - 6), (xx, y + 12)], fill=A((90, 104, 140)), width=2)
                    d.text((xx + 8, y + 34), BULAN[m.month - 1][:3], font=F_STAT_L, fill=A((110, 124, 160)), anchor="lm")
                m = (m + dt.timedelta(days=32)).replace(day=1)
            # stats tiles
            km, trips, days = D.stats_at(t)
            tiles = [(f"{km:,.0f}".replace(",", "."), "km ditempuh"), (str(trips), "perjalanan"), (str(days), "hari bepergian")]
            tw = (W - 144 - 2 * 24) / 3
            for i, (v, l) in enumerate(tiles):
                x0 = 72 + i * (tw + 24)
                d.rounded_rectangle([x0, H - 300, x0 + tw, H - 150], 22, fill=A((14, 20, 38)), outline=A((34, 44, 74)), width=2)
                d.text((x0 + 28, H - 226), v, font=F_STAT, fill=A((245, 247, 255)), anchor="ls")
                d.text((x0 + 28, H - 184), l, font=F_STAT_L, fill=A((140, 152, 190)), anchor="ls")
            # scale bar + legend
            k = W / cam[2]
            bar = step * k
            d.line([(72, H - 360), (72 + bar, H - 360)], fill=A((150, 162, 200)), width=3)
            d.text((72 + bar + 14, H - 360), f"{int(step / 1000)} km", font=F_STAT_L, fill=A((150, 162, 200)), anchor="lm")
            lx = W - 72
            for name, col in reversed([("Motor", MODE_COL["MOTORCYCLING"]), ("Mobil", MODE_COL["IN_PASSENGER_VEHICLE"])]):
                tw2 = F_STAT_L.getlength(name)
                d.text((lx, H - 360), name, font=F_STAT_L, fill=A((170, 180, 215)), anchor="rm")
                d.line([(lx - tw2 - 44, H - 360), (lx - tw2 - 14, H - 360)], fill=A(col), width=5)
                lx -= tw2 + 74
        # outro summary
        a = smoothstep(INTRO + MAIN + 1.0, INTRO + MAIN + 2.0, vt)
        if a > 0:
            A = lambda col, k=1.0: tuple(int(v * a * k) for v in col)
            km, trips, days = self.final_stats
            d.text((72, 190), "3 bulan dalam satu peta", font=F_LABEL, fill=A((140, 160, 210)), anchor="ls")
            d.text((72, 330), f"{km:,.0f} km".replace(",", "."), font=F_BIG, fill=A((245, 247, 255)), anchor="ls")
            d.text((72, 392), f"{trips} perjalanan  ·  {days} hari bepergian", font=F_LABEL, fill=A((190, 200, 230)), anchor="ls")
            y = H - 330
            d.text((72, y), "Moda perjalanan", font=F_STAT_L, fill=A((140, 152, 190)), anchor="ls")
            x = 72
            total_w = W - 144
            for name, share, col in self.mode_share:
                w_ = total_w * share
                d.rounded_rectangle([x, y + 24, x + max(8, w_ - 6), y + 44], 10, fill=A(col))
                x += w_
            ty = y + 96
            for name, share, col in self.mode_share:
                d.ellipse([72, ty - 9, 90, ty + 9], fill=A(col))
                d.text((104, ty), f"{name}  {share * 100:.0f}%", font=F_LABEL, fill=A((220, 226, 245)), anchor="lm")
                ty += 46


# ------------------------------------------------------------------ main
_R = None


def _init(path):
    global _R
    D = Data(path)
    n = int(DURATION * FPS)
    times = list(build_timewarp(D, int(MAIN * FPS)))
    times = [D.t0] * int(INTRO * FPS) + times
    times += [D.t1] * (n - len(times))
    _R = Renderer(D, times, camera_path(D, times))


def _work(args):
    f0, f1, out = args
    cmd = ["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
           "-i", "-", "-c:v", "libx264", "-preset", "medium", "-crf", "17", "-pix_fmt", "yuv420p", out]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for f in range(f0, f1):
        p.stdin.write(_R.frame(f).tobytes())
    p.stdin.close(); p.wait()
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("timeline"); ap.add_argument("out")
    ap.add_argument("--still", type=float, nargs="*")
    ap.add_argument("--workers", type=int, default=os.cpu_count())
    a = ap.parse_args()
    if a.still:
        _init(a.timeline)
        for t in a.still:
            _R.frame(int(t * FPS)).save(os.path.join(os.path.dirname(a.out), f"still_{t:05.2f}.png"))
        return
    n = int(DURATION * FPS)
    tmp = os.path.join(os.path.dirname(os.path.abspath(a.out)), ".segments"); os.makedirs(tmp, exist_ok=True)
    b = [n * i // a.workers for i in range(a.workers + 1)]
    with Pool(a.workers, initializer=_init, initargs=(a.timeline,)) as pool:
        segs = pool.map(_work, [(b[i], b[i + 1], os.path.join(tmp, f"seg{i:02d}.mp4")) for i in range(a.workers)])
    lst = os.path.join(tmp, "list.txt")
    open(lst, "w").write("".join(f"file '{s}'\n" for s in segs))
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy",
                    "-movflags", "+faststart", a.out], check=True)
    print("wrote", a.out)


if __name__ == "__main__":
    main()
