#!/usr/bin/env python3
"""One Image: The Cat Who Definitely Didn't Touch the Sofa.

Pure standard library renderer. Draws a 1024x1024 PNG to /output/entry.png
(or $ENTRY_OUT when set, for local preview).
"""
import math
import os
import struct
import zlib

W = H = 1024
SS = 2  # supersampling factor, box-downsampled for anti-aliasing


def C(hexstr):
    h = hexstr.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


class Canvas:
    def __init__(self, w, h):
        self.w, self.h = w, h
        self.buf = bytearray(w * h * 3)
        self.scale = 1.0
        self.pivot = (0.0, 0.0)

    def set_transform(self, scale, px, py):
        """Scale subsequent drawing about a pivot (subject enlargement)."""
        self.scale = scale
        self.pivot = (px, py)

    def _t(self, x, y):
        s = self.scale
        if s == 1.0:
            return x, y
        px, py = self.pivot
        return px + (x - px) * s, py + (y - py) * s

    def _s(self, v):
        return v * self.scale

    def _px(self, x, y, rgb, alpha):
        if 0 <= x < self.w and 0 <= y < self.h:
            i = (y * self.w + x) * 3
            if alpha >= 1.0:
                self.buf[i], self.buf[i + 1], self.buf[i + 2] = rgb
            else:
                a = alpha
                b = 1.0 - a
                self.buf[i] = int(self.buf[i] * b + rgb[0] * a)
                self.buf[i + 1] = int(self.buf[i + 1] * b + rgb[1] * a)
                self.buf[i + 2] = int(self.buf[i + 2] * b + rgb[2] * a)

    def rect(self, x0, y0, x1, y1, rgb, alpha=1.0):
        x0, y0 = self._t(x0, y0)
        x1, y1 = self._t(x1, y1)
        x0, y0, x1, y1 = int(x0 * SS), int(y0 * SS), int(x1 * SS), int(y1 * SS)
        for y in range(max(0, y0), min(self.h, y1)):
            for x in range(max(0, x0), min(self.w, x1)):
                self._px(x, y, rgb, alpha)

    def ellipse(self, cx, cy, rx, ry, rgb, alpha=1.0):
        cx, cy = self._t(cx, cy)
        rx, ry = self._s(rx), self._s(ry)
        cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
        x0, x1 = int(cx - rx), int(cx + rx) + 1
        y0, y1 = int(cy - ry), int(cy + ry) + 1
        for y in range(max(0, y0), min(self.h, y1)):
            dy = (y - cy) / ry
            if dy * dy > 1:
                continue
            span = rx * math.sqrt(1 - dy * dy)
            for x in range(max(0, int(cx - span)), min(self.w, int(cx + span) + 1)):
                self._px(x, y, rgb, alpha)

    def ellipse_ring(self, cx, cy, rx, ry, width, rgb, alpha=1.0):
        self.ellipse(cx, cy, rx, ry, rgb, alpha)
        # punch inner hole by redrawing is not possible; instead ring via band test
        # (this method is only used where inner redraw follows)

    def ring(self, cx, cy, rx, ry, width, rgb, alpha=1.0):
        cx, cy = self._t(cx, cy)
        rx, ry, width = self._s(rx), self._s(ry), self._s(width)
        cx, cy, rx, ry, width = cx * SS, cy * SS, rx * SS, ry * SS, width * SS
        x0, x1 = int(cx - rx - width), int(cx + rx + width) + 1
        y0, y1 = int(cy - ry - width), int(cy + ry + width) + 1
        for y in range(max(0, y0), min(self.h, y1)):
            for x in range(max(0, x0), min(self.w, x1)):
                d = math.sqrt(((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2)
                if abs(d - 1.0) * min(rx, ry) <= width / 2:
                    self._px(x, y, rgb, alpha)

    def rrect(self, x0, y0, x1, y1, r, rgb, alpha=1.0):
        x0, y0 = self._t(x0, y0)
        x1, y1 = self._t(x1, y1)
        r = self._s(r)
        x0, y0, x1, y1, r = x0 * SS, y0 * SS, x1 * SS, y1 * SS, r * SS
        for y in range(max(0, int(y0)), min(self.h, int(y1) + 1)):
            for x in range(max(0, int(x0)), min(self.w, int(x1) + 1)):
                qx = max(x0 + r - x, 0, x - (x1 - r))
                qy = max(y0 + r - y, 0, y - (y1 - r))
                if qx * qx + qy * qy <= r * r:
                    self._px(x, y, rgb, alpha)

    def poly(self, pts, rgb, alpha=1.0):
        pts = [(x * SS, y * SS) for x, y in (self._t(px, py) for px, py in pts)]
        ys = [p[1] for p in pts]
        y0, y1 = int(min(ys)), int(max(ys)) + 1
        n = len(pts)
        for y in range(max(0, y0), min(self.h, y1)):
            nodes = []
            for i in range(n):
                x_a, y_a = pts[i]
                x_b, y_b = pts[(i + 1) % n]
                if (y_a <= y < y_b) or (y_b <= y < y_a):
                    nodes.append(x_a + (y - y_a) / (y_b - y_a) * (x_b - x_a))
            nodes.sort()
            for k in range(0, len(nodes) - 1, 2):
                for x in range(max(0, int(nodes[k])), min(self.w, int(nodes[k + 1]) + 1)):
                    self._px(x, y, rgb, alpha)

    def line(self, x0, y0, x1, y1, width, rgb, alpha=1.0):
        x0, y0 = self._t(x0, y0)
        x1, y1 = self._t(x1, y1)
        width = self._s(width)
        x0, y0, x1, y1, width = x0 * SS, y0 * SS, x1 * SS, y1 * SS, width * SS
        pad = width
        bx0, bx1 = int(min(x0, x1) - pad), int(max(x0, x1) + pad) + 1
        by0, by1 = int(min(y0, y1) - pad), int(max(y0, y1) + pad) + 1
        dx, dy = x1 - x0, y1 - y0
        length2 = dx * dx + dy * dy or 1.0
        for y in range(max(0, by0), min(self.h, by1)):
            for x in range(max(0, bx0), min(self.w, bx1)):
                t = max(0.0, min(1.0, ((x - x0) * dx + (y - y0) * dy) / length2))
                px, py = x0 + t * dx, y0 + t * dy
                if (x - px) ** 2 + (y - py) ** 2 <= (width / 2) ** 2:
                    self._px(x, y, rgb, alpha)

    def curve(self, pts, width, rgb, alpha=1.0):
        for i in range(len(pts) - 1):
            self.line(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], width, rgb, alpha)


def blob(cv, cx, cy, r, rgb, alpha=1.0):
    """Fluffy clump: cluster of overlapping circles."""
    for dx, dy, rr in ((0, 0, 1.0), (-0.7, 0.25, 0.65), (0.7, 0.2, 0.7),
                       (-0.35, -0.45, 0.6), (0.4, -0.4, 0.62), (0, 0.45, 0.7)):
        cv.ellipse(cx + dx * r, cy + dy * r, rr * r, rr * r * 0.85, rgb, alpha)


def fur_clump(cv, cx, cy, r, rot, base, light, dark):
    """Soft irregular shed-fur clump: rotated overlapping puffs + hair wisps.

    Deliberately blobby (no spikes) so it never reads as a crown or flame.
    """
    ca, sa = math.cos(rot), math.sin(rot)
    # small, flattened, feathered edge: shed fur lying flat, not a fruit slice
    puffs = ((0.0, 0.0, 0.8), (-0.66, 0.2, 0.52), (0.68, 0.16, 0.55),
             (-0.36, -0.3, 0.45), (0.38, -0.28, 0.47), (0.04, 0.36, 0.5),
             (-1.0, -0.06, 0.3), (1.02, -0.16, 0.28), (-0.85, 0.42, 0.26),
             (0.9, 0.38, 0.24), (-0.15, -0.52, 0.3), (0.55, -0.5, 0.26))
    for i, (dx, dy, rr) in enumerate(puffs):
        px = cx + (dx * ca - dy * sa) * r
        py = cy + (dx * sa + dy * ca) * r * 0.62
        cv.ellipse(px, py, rr * r, rr * r * 0.58,
                   base if i % 3 == 0 else light, alpha=0.92)
    # a few pale hair wisps lying across the clump (no dark striping)
    for k in (-1, 0, 1):
        off = k * r * 0.34
        pts = []
        for t in (-1.0, -0.45, 0.15, 0.75, 1.15):
            lx = t * r * 0.95
            ly = off + math.sin(t * 2.1 + k) * r * 0.14
            pts.append((cx + lx * ca - ly * sa, cy + (lx * sa + ly * ca) * 0.78))
        cv.curve(pts, 3, base, alpha=0.5)


def fur_strands(cv, cx, cy, scale, rot, tones, seed=0):
    """One shed-fur lock bundle: 4-5 thick bright-orange curved bands.

    Each band gets a pale highlight edge offset above it, so the bundle
    reads as a clump of shed fur at thumbnail size, not thin scribble.
    """
    ca, sa = math.cos(rot), math.sin(rot)
    for i in range(4):
        a = ((i * 47 + seed * 29) % 100) / 100.0        # deterministic scatter
        b = ((i * 71 + seed * 17) % 100) / 100.0
        ox = (a - 0.5) * scale * 0.9
        oy = (b - 0.5) * scale * 0.55
        ln = scale * (0.62 + ((i * 31 + seed) % 4) * 0.1)
        bend = ((i * 43 + seed * 11) % 7 - 3) * scale * 0.06
        pts = []
        for t in (-0.5, -0.18, 0.16, 0.5):
            lx = ox + t * ln
            ly = oy + bend * (1 - (2 * t) ** 2) + t * scale * 0.2
            pts.append((cx + lx * ca - ly * sa, cy + lx * sa + ly * ca))
        cv.curve(pts, 5, tones[i % len(tones)])
        hi = [(x - 1.5, y - 2.5) for x, y in pts]
        cv.curve(hi, 2.2, C("#ffd9a8"), alpha=0.9)
    # one thin stray hair escaping the bundle, so it reads as shed fur
    stray = []
    for t in (-0.5, -0.1, 0.35, 0.8):
        lx = t * scale * 0.95
        ly = scale * 0.34 + math.sin(t * 3.1 + seed) * scale * 0.1
        stray.append((cx + lx * ca - ly * sa, cy + lx * sa + ly * ca))
    cv.curve(stray, 2.5, tones[0], alpha=0.95)


def jagged_tear(cv, cx, cy, w, h, edge_rgb, inner_rgb, seed=0, lean=None):
    """Narrow diagonal claw rip: dark jagged interior, pointed ends.

    The cream lining wraps only ~270 degrees of the outline: the
    lower-right side is broken open into a dark gap, so a row of rips
    can never read as a grinning mouth full of teeth. Each rip takes
    its own lean so neighbouring tears fan at different angles.
    """
    steps = 14
    if lean is None:
        lean = h * 0.44        # top shifted right: diagonal claw swipe
    left, right = [], []
    for i in range(steps + 1):
        t = i / steps
        y = cy - h / 2 + t * h
        cx_t = cx + lean * (0.5 - t) + math.sin(t * math.pi) * 4
        bulge = math.sin(t * math.pi) ** 0.75   # pointed tips, slim waist
        half = max(0.8, w / 2 * bulge)
        # gentle irregular edge, never an alternating zigzag (lightning bolt)
        tooth_l = math.sin(i * 1.35 + seed * 2.1) * 1.6
        tooth_r = math.sin(i * 1.12 + seed * 3.7) * 1.6
        left.append((cx_t - half + tooth_l, y))
        right.append((cx_t + half + tooth_r, y))
    # cream lining border 5-6px all around, then the dark torn interior
    # inside it, so the rip reads even against the dark dent behind it
    outer_l = [(x - 5.5 * math.sin((i / steps) * math.pi), y)
               for i, (x, y) in enumerate(left)]
    outer_r = [(x + 5.5 * math.sin((i / steps) * math.pi), y)
               for i, (x, y) in enumerate(right)]
    cv.poly(outer_l + outer_r[::-1], edge_rgb)
    cv.poly(left + right[::-1], C("#04181c"))
    # break the cream outline open on the lower-right: a dark wedge
    # bites through the lining so the border stops short (~270 deg)
    gx0, gy0 = right[8]
    gx1, gy1 = right[11]
    gx2, gy2 = right[-1]
    cv.poly([(gx0 - 2, gy0), (gx0 + 11, gy0 + 7), (gx1 + 10, gy1 + 9),
             (gx2 + 4, gy2 + 6), (gx2 - 3, gy2 - 2)], C("#04181c"))
    # one or two frayed thread ends dangling from the lower tip
    bx, by = left[-2]
    for k in (0, 1):
        cv.curve([(bx + 2 + k * 4, by - 4), (bx + 5 + k * 5, by + h * 0.07),
                  (bx + 2 + k * 7, by + h * 0.14)],
                 2.4, inner_rgb, alpha=0.9)


def paw_print(cv, cx, cy, r, rot, rgb):
    """One cat paw print, sized so it reads as a print, not a bean cluster.

    A single rounded-triangular main pad ~24px wide (r=15) with exactly
    four small toe ellipses (~9-10px) in a shallow arc ~14px ahead of
    the pad, toe side pointing along the direction of travel (local -y,
    rotated by rot). A 3px warm-brown offset shadow underneath lifts
    the warm-cream print off the pink rug; the pad colour is warmer
    than the pure-white cotton so prints and stuffing never merge.
    """
    ca, sa = math.cos(rot), math.sin(rot)

    def place(dx, dy):
        return cx + dx * ca - dy * sa, cy + dx * sa + dy * ca

    toes = ((-16, -9), (-5.5, -14), (5.5, -14), (16, -9))
    for ox, oy, col, grow in ((2, 2, C("#a06a3c"), 1.12), (0, 0, rgb, 1.0)):
        # rounded-triangle pad: wide base ellipse + narrower top lobe
        px, py = place(0, 4)
        cv.ellipse(px + ox, py + oy, 12 * grow, 8.5 * grow, col)
        px, py = place(0, -2)
        cv.ellipse(px + ox, py + oy, 8 * grow, 6.5 * grow, col)
        for dx, dy in toes:
            px, py = place(dx, dy)
            cv.ellipse(px + ox, py + oy, 4.8 * grow, 5.5 * grow, col)


def soft_pillow(cv, cx, cy, w, h, ang, base, light, piping):
    """Squashy pillow: pinched corners, piped seam, inner panel, wrinkles."""
    ca, sa = math.cos(ang), math.sin(ang)

    def shape(scale_w, scale_h, pinch):
        pts = []
        for i in range(40):
            t = i / 40 * 2 * math.pi
            # superellipse-ish outline, corners pulled in by the pinch
            x = math.copysign(abs(math.cos(t)) ** 0.55, math.cos(t)) * w / 2
            y = math.copysign(abs(math.sin(t)) ** 0.55, math.sin(t)) * h / 2
            corner = abs(math.cos(t) * math.sin(t)) * 2  # 1 at corners
            x *= scale_w * (1 - pinch * corner * 0.05)
            y *= scale_h * (1 - pinch * corner * 0.08)
            pts.append((cx + x * ca - y * sa, cy + x * sa + y * ca))
        return pts

    cv.poly(shape(1.0, 1.0, 1.0), base)
    seam = shape(0.93, 0.9, 1.0)
    cv.curve(seam + [seam[0]], 6, piping)
    cv.poly(shape(0.84, 0.78, 0.7), light)
    # squeeze wrinkles fanning from two corners
    for sx, sy in ((-0.42, -0.4), (0.42, 0.4)):
        for spread in (-0.22, 0.0, 0.22):
            x0, y0 = sx * w, sy * h
            x1, y1 = (sx * 0.35 + spread) * w, (sy * 0.3 - spread * 0.6) * h
            cv.curve([(cx + x0 * ca - y0 * sa, cy + x0 * sa + y0 * ca),
                      (cx + ((x0 + x1) / 2) * ca - ((y0 + y1) / 2 + 6) * sa,
                       cy + ((x0 + x1) / 2) * sa + ((y0 + y1) / 2 + 6) * ca),
                      (cx + x1 * ca - y1 * sa, cy + x1 * sa + y1 * ca)],
                     4, piping, alpha=0.35)


def draw():
    cv = Canvas(W * SS, H * SS)

    wall = C("#f6e3c2")
    wall_dark = C("#ecd3a8")
    floor = C("#b97f4e")
    floor_dark = C("#a06a3c")
    rug = C("#e8b4a0")
    rug_edge = C("#d18a72")
    teal = C("#14555a")
    teal_dark = C("#0d3d42")
    teal_light = C("#1d6b70")
    teal_seat = C("#186065")
    wood = C("#7a4a28")
    cream = C("#fff4e0")
    mustard = C("#e9a13b")
    orange = C("#f08c2e")
    orange_dark = C("#cf6f1a")
    orange_light = C("#ffb35c")
    white = C("#ffffff")
    ink = C("#2b2118")
    pink = C("#f49bb4")
    green = C("#3e8e4f")
    green_dark = C("#2c6b3a")

    # ---- room: wall, floor, rug ----
    cv.rect(0, 0, W, 700, wall)
    cv.rect(0, 640, W, 700, wall_dark)
    cv.rect(0, 700, W, H, floor)
    for i, y in enumerate(range(730, H, 52)):
        cv.rect(0, y, W, y + 5, floor_dark)
    for x in range(60, W, 210):
        cv.line(x, 700, x - 90, H, 5, floor_dark)
    # window light wash from upper right
    cv.poly([(620, 0), (1024, 0), (1024, 620), (430, 700)], C("#fff3cf"), alpha=0.45)
    # rug
    cv.ellipse(500, 880, 500, 150, rug_edge)
    cv.ellipse(500, 878, 468, 132, rug)
    cv.ring(500, 878, 400, 105, 7, rug_edge, alpha=0.8)

    # ---- window (upper right) ----
    cv.rrect(806, 56, 990, 330, 14, C("#a07a52"))
    cv.rrect(822, 72, 974, 314, 8, C("#d7e8ec"))
    cv.ellipse(925, 130, 30, 30, C("#f2df9e"))
    cv.ellipse(872, 252, 70, 32, C("#c2d6b4"))
    cv.ellipse(950, 270, 62, 28, C("#aec9a2"))
    cv.rect(892, 72, 904, 314, C("#a07a52"))
    cv.rect(822, 186, 974, 198, C("#a07a52"))
    cv.poly([(806, 56), (852, 56), (840, 340), (806, 340)], C("#dfa184"))
    cv.poly([(990, 56), (950, 56), (960, 340), (990, 340)], C("#dfa184"))

    # ---- picture frames (no text) ----
    cv.rrect(96, 84, 330, 268, 10, C("#a07a52"))
    cv.rrect(112, 100, 314, 252, 6, C("#e2ece0"))
    cv.ellipse(268, 142, 24, 24, C("#f2df9e"))
    cv.poly([(112, 252), (190, 156), (258, 252)], C("#9db894"))
    cv.poly([(200, 252), (268, 174), (314, 252)], C("#b3c8a6"))
    # (cat portrait removed: it stole the joke's pixels; clock sits here now)

    # ---- floor lamp (left) ----
    cv.line(52, 330, 52, 790, 10, C("#5a4632"))
    cv.ellipse(52, 800, 42, 12, C("#5a4632"))
    cv.poly([(8, 330), (96, 330), (78, 226), (26, 226)], C("#ffd98a"))
    cv.poly([(8, 330), (96, 330), (90, 292), (14, 292)], C("#f4bc55"))
    cv.ellipse(52, 330, 95, 60, C("#ffe9a8"), alpha=0.35)

    # ---- hanging plant (top centre) + wall clock, no numerals ----
    cv.line(596, 0, 596, 92, 6, C("#8a5a33"))
    cv.poly([(548, 92), (644, 92), (624, 150), (568, 150)], C("#c65b39"))
    cv.rrect(542, 82, 650, 104, 8, C("#a84a2d"))
    for ang, ln in ((-62, 96), (-36, 122), (-10, 132), (16, 124), (42, 108), (66, 84)):
        ex = 596 + ln * math.sin(math.radians(ang))
        ey = 96 - ln * math.cos(math.radians(ang)) * 0.55
        cv.line(596, 96, ex, ey, 8, green_dark)
        cv.ellipse(ex, ey, 28, 14, green)
    for vx in (562, 596, 630):
        cv.curve([(vx, 140), (vx - 10, 190), (vx + 4, 236)], 5, green_dark)
        for vy in (168, 198, 228):
            cv.ellipse(vx - 14, vy, 15, 8, green)
            cv.ellipse(vx + 12, vy + 12, 14, 8, green_dark)
    # wall clock moved left, clear of the hanging plant (no numerals)
    cv.ellipse(442, 176, 50, 50, C("#a07a52"))
    cv.ellipse(442, 176, 41, 41, cream)
    cv.line(442, 176, 442, 146, 8, ink)
    cv.line(442, 176, 466, 188, 8, ink)
    cv.ellipse(442, 176, 7, 7, C("#d94f4f"))

    # (side table + mug removed: half-hidden behind the cat, pure noise)

    # ================= SOFA (subject scaled up ~8% for evidence pixels) ====
    cv.set_transform(1.08, 395, 655)
    # shadow
    cv.ellipse(410, 806, 360, 42, C("#8a5a33"), alpha=0.45)
    # legs
    for lx in (128, 668):
        cv.poly([(lx, 742), (lx + 26, 742), (lx + 20, 812), (lx + 4, 812)], wood)
    # backrest
    cv.rrect(92, 318, 724, 620, 46, teal_dark)
    cv.rrect(108, 334, 708, 604, 40, teal)
    # back cushions
    cv.rrect(150, 362, 392, 580, 34, teal_light)
    cv.rrect(412, 362, 654, 580, 34, teal_light)
    cv.rrect(166, 378, 376, 470, 28, C("#22757b"))
    cv.rrect(428, 378, 638, 470, 28, C("#22757b"))
    # tuft buttons
    for bx in (216, 271, 326, 478, 533, 588):
        for by in (430, 510):
            cv.ellipse(bx, by, 7, 7, teal_dark)
    # arms
    cv.rrect(66, 470, 178, 756, 40, teal_dark)
    cv.rrect(82, 486, 164, 740, 34, teal)
    cv.ellipse(123, 492, 44, 30, teal_light)
    cv.rrect(636, 470, 748, 756, 40, teal_dark)
    cv.rrect(652, 486, 734, 740, 34, teal)
    cv.ellipse(693, 492, 44, 30, teal_light)
    # seat base + cushions
    cv.rrect(150, 640, 668, 762, 26, teal_dark)
    cv.rrect(158, 578, 402, 682, 30, teal_seat)
    cv.rrect(414, 578, 660, 682, 30, teal_seat)
    cv.rrect(172, 590, 388, 626, 20, C("#1f6f74"))
    cv.rrect(428, 590, 646, 626, 20, C("#1f6f74"))
    cv.line(408, 584, 408, 676, 7, teal_dark)
    # throw blanket over left arm: desaturated cream with teal stripes
    # and a fringed hem so it reads as a blanket, not a mustard slab
    cv.poly([(84, 520), (168, 500), (176, 700), (150, 726), (128, 694), (106, 724), (88, 688)],
            C("#f0dfc0"))
    cv.line(92, 580, 172, 562, 10, C("#1d6b70"))
    cv.line(94, 640, 174, 622, 10, C("#1d6b70"))
    for fx, fy in ((96, 700), (116, 716), (138, 706), (158, 716)):
        cv.line(fx, fy, fx - 2, fy + 22, 5, C("#e3cda3"))
    # remaining pillow on sofa (soft, squashed into the left seat corner):
    # no polka dots, just seam creases and one centre button
    soft_pillow(cv, 282, 542, 152, 118, -0.14, C("#e2725b"), C("#ec8a70"),
                C("#c65b45"))
    cv.curve([(240, 510), (272, 532), (282, 542)], 4, C("#c65b45"), alpha=0.6)
    cv.curve([(326, 572), (296, 552), (282, 542)], 4, C("#c65b45"), alpha=0.6)
    cv.ellipse(282, 542, 9, 9, C("#c65b45"))
    cv.ellipse(282, 542, 4, 4, cream)

    # ===== EVIDENCE 1: cat-shaped dent pressed into right seat cushion =====
    dent = C("#082a30")            # deep navy-teal hollow
    # cushion top edge sags under the remembered weight (3-D hollow, not a hole)
    cv.ellipse(530, 592, 118, 30, C("#0d3d42"))
    cv.curve([(424, 600), (478, 618), (582, 618), (636, 600)], 7, C("#2b8a91"))
    cv.ellipse(530, 640, 104, 42, dent)                      # body imprint
    cv.ellipse(530, 600, 54, 38, dent)                       # head imprint
    # ear hollows: two pointed peaks rising ~34px above the head imprint
    # (tips at y=528) so the cat silhouette reads at 160px; a 5px mid-teal
    # fabric edge where the cushion is pushed up around each hollow.
    ear_dent = C("#062228")
    for sgn in (-1, 1):
        bx = 530 + sgn * 74          # ear base, outer side
        tx = 530 + sgn * 46          # pointed tip centre
        ix = 530 + sgn * 8           # inner base near head centre
        pts = [(bx, 596), (bx - sgn * 6, 556), (tx + sgn * 14, 538),
               (tx, 528), (tx - sgn * 16, 540), (ix + sgn * 20, 568),
               (ix, 590)]
        cv.poly(pts, ear_dent)
        cv.curve([(bx, 594), (bx - sgn * 6, 556), (tx + sgn * 14, 538),
                  (tx, 529), (tx - sgn * 16, 540)], 5, C("#2b8a91"))
    # tail groove curling up the right side and wrapping out past the
    # dent's edge toward the lower right (~25px longer), its fabric
    # rim thickened to 8.5px so the tail sweep survives at thumbnail
    cv.curve([(630, 694), (664, 668), (660, 622), (632, 594)], 24, dent)
    cv.curve([(648, 702), (680, 670), (674, 620), (644, 596)], 8.5,
             C("#2b8a91"), alpha=0.9)
    cv.ellipse(530, 654, 82, 28, C("#0d3d42"))               # soft inner shading
    cv.ellipse(530, 662, 58, 18, C("#11484e"))               # deepest part catches light
    # rim of compressed fabric squeezed up around the hollow, mid-teal
    cv.ring(530, 642, 110, 45, 5, C("#2b8a91"))
    cv.curve([(458, 624), (494, 610), (530, 606), (566, 610), (602, 624)],
             6, C("#35a3ab"))  # top rim light

    # ===== EVIDENCE 2: claw rips torn open, bright lining + cotton bursting =====
    # three diagonal claw rips (upper-right to lower-left) across the
    # front edge of the right seat cushion, right beside the dent;
    # cotton anchored at both ends of every rip, never floating
    # three rips, all different: lengths ~55/80/70, widths 30/36/26,
    # fanning at three different angles, never parallel or equidistant
    jagged_tear(cv, 458, 648, 30, 55, C("#ffe9bd"), C("#fff7e2"),
                seed=1, lean=10)
    jagged_tear(cv, 506, 654, 36, 80, C("#ffe9bd"), C("#fff7e2"),
                seed=2, lean=38)
    jagged_tear(cv, 554, 646, 26, 70, C("#ffe9bd"), C("#fff7e2"),
                seed=3, lean=20)
    # upper ends: just two small asymmetric cream nubs (8-10px), at
    # different heights, so no row of white "teeth" can form
    cv.ellipse(476, 622, 5, 4, C("#fff4e0"))
    cv.ellipse(560, 610, 4.5, 3.5, C("#fff4e0"))
    # lower ends: bursting cotton at two spots only, different sizes
    for cx_, cy_, r_ in ((486, 694, 14), (542, 684, 10)):
        blob(cv, cx_, cy_, r_, white)
        blob(cv, cx_ - 3, cy_ - 4, r_ * 0.55, C("#f2ede2"))

    # ===== EVIDENCE 3: shed fur, four bright lock bundles only =====
    # two at the dent's edge, one on the seat seam, one on the floor
    fur_strands(cv, 446, 594, 34, 0.4, (orange_light, orange), seed=1)
    fur_strands(cv, 616, 590, 34, -0.6, (orange, orange_light), seed=2)
    fur_strands(cv, 408, 666, 28, 0.25, (orange_light, orange), seed=3)
    # fourth bundle on the seat cushion's front edge, not the floor:
    # the rug carries the paw-print trail alone
    fur_strands(cv, 440, 720, 28, 0.15, (orange, orange_light), seed=5)

    # ===== EVIDENCE 4: the one cushion flipped onto the floor, corner torn =====
    cv.ellipse(324, 918, 140, 24, C("#8a5a33"), alpha=0.4)
    soft_pillow(cv, 324, 852, 232, 146, -0.1, C("#d9a441"), C("#e9b95c"),
                C("#b97f2e"))
    # one centred button, matching the pink pillow on the sofa
    cv.ellipse(324, 852, 9, 9, C("#b97f2e"))
    cv.ellipse(324, 852, 4, 4, cream)
    # torn corner (right edge): narrow dark split, white stuffing bursting out
    jagged_tear(cv, 428, 842, 21, 58, C("#ffe9bd"), C("#fff7e2"), seed=9)
    # small cream lining flap peeking out below the bursting cotton
    cv.poly([(408, 862), (442, 870), (430, 890), (404, 882)], C("#fff4e0"))
    # 3px torn V notch bitten into the right edge above the split
    cv.curve([(430, 804), (418, 816), (432, 828)], 3, C("#8a5a14"))
    blob(cv, 436, 838, 22, white)
    blob(cv, 431, 831, 12, C("#f2ede2"))
    blob(cv, 456, 866, 14, white)
    cv.set_transform(1.0, 0, 0)

    # ===== EVIDENCE 5: exactly three warm-cream paw prints stepping
    # along the thread's arc from the flipped cushion's tear toward
    # the cat's raised paw, ~85px apart, each rotated a little more
    # upright so the trail visibly bends in toward the paw =====
    for px_, py_, prot in ((468, 920, 1.3), (550, 930, 1.08),
                           (622, 894, 0.82)):
        paw_print(cv, px_, py_, 15, prot, C("#ffdfae"))
    # a single stray cotton tuft left loose on the rug, clear of the trail
    blob(cv, 452, 966, 8, white)

    # cat bowl, lower left: teal body, cream rim, a few kibble pieces
    cv.ellipse(122, 962, 66, 14, C("#8a5a33"), alpha=0.4)
    cv.poly([(60, 902), (184, 902), (162, 954), (82, 954)], C("#1d6b70"))
    cv.curve([(72, 928), (122, 940), (172, 928)], 7, cream)
    cv.ellipse(122, 902, 62, 17, cream)
    cv.ellipse(122, 902, 50, 12, C("#14555a"))
    for kx, ky in ((92, 898), (112, 894), (132, 896), (150, 900),
                   (102, 906), (124, 905)):
        cv.ellipse(kx, ky, 8, 6, C("#a06a3c"))

    # ================= THE CAT (foreground right, innocent) =================
    cat_x = 838
    cv.set_transform(1.05, cat_x, 815)
    # shadow
    cv.ellipse(cat_x, 962, 150, 30, C("#8a5a33"), alpha=0.45)
    # tail base disappearing behind the haunch (front curl drawn later)
    cv.curve([(748, 884), (720, 928), (744, 962)], 42, orange_dark)
    cv.curve([(748, 884), (720, 928), (744, 962)], 32, orange)
    # haunches
    cv.ellipse(cat_x - 92, 856, 74, 104, orange)
    cv.ellipse(cat_x + 92, 856, 74, 104, orange)
    cv.ellipse(cat_x - 92, 856, 74, 104, orange_dark, alpha=0.0)
    # body
    cv.ellipse(cat_x, 800, 118, 152, orange)
    cv.ellipse(cat_x, 840, 68, 106, C("#ffd9a8"))            # cream chest/belly
    # body stripes
    for sx, sy, ex, ey in ((742, 744, 776, 756), (738, 802, 772, 812),
                           (934, 744, 900, 756), (938, 802, 904, 812)):
        cv.line(sx, sy, ex, ey, 12, orange_dark)
    # right front leg tucked in neatly against the chest
    cv.poly([(cat_x + 2, 796), (cat_x + 50, 796), (cat_x + 40, 950),
             (cat_x + 10, 950)], orange)
    # left front leg: one continuous forearm running from the shoulder,
    # down along the left edge of the cream belly (never across it), to
    # the raised paw reaching toward the sofa, as if it has only just
    # jumped down and not yet remembered to put the paw away. A dark
    # under-stroke separates the arm from the haunch behind it so the
    # whole limb reads as a single raised foreleg at thumbnail size.
    arm_pts = [(cat_x - 50, 708), (cat_x - 102, 772), (cat_x - 148, 826),
               (cat_x - 160, 844)]
    cv.curve(arm_pts, 62, orange_dark)
    # paler than the flank behind it (same tone as the paw) so the limb
    # stays distinct from the haunch even at thumbnail size
    cv.curve(arm_pts, 52, orange_light)
    cv.ellipse(cat_x - 58, 716, 46, 54, orange)   # shoulder blends into chest
    cv.line(cat_x - 142, 788, cat_x - 110, 812, 10, orange_dark)  # forearm stripe
    cv.ellipse(cat_x + 10, 812, 42, 32, C("#ffd9a8"))  # chest fluff, ~20% smaller
    cv.line(cat_x + 24, 842, cat_x + 24, 940, 6, orange_dark)
    # raised paw rebuilt as a paw, not petals: three separate orange
    # toe bumps (~18px) fanned toward the sofa with orange gaps left
    # between them, one pink pad (~14px) below, and three cream claw
    # triangles (~12px) pointing left at the thread. No ticks or beans
    # inside the pad.
    paw_x, paw_y = cat_x - 164, 848
    cv.ellipse(paw_x - 3, paw_y + 3, 37, 33, orange_dark)
    cv.ellipse(paw_x, paw_y, 34, 30, orange_light)
    toe_bumps = ((-24, -21), (-33, 0), (-24, 21))
    for tx, ty in toe_bumps:
        cv.ellipse(paw_x + tx, paw_y + ty, 9, 9, orange)
    # orange gaps wedged between the toe bumps keep them separate
    for gx, gy in ((-31, -11), (-31, 11)):
        cv.poly([(paw_x + gx - 7, paw_y + gy), (paw_x + gx + 12, paw_y + gy - 5),
                 (paw_x + gx + 12, paw_y + gy + 5)], orange_light)
    # one pink pad below the toes
    cv.ellipse(paw_x - 6, paw_y + 13, 7, 6, pink)
    # three cream claw triangles, tips toward the thread
    for tx, ty in toe_bumps:
        cv.poly([(paw_x + tx - 7, paw_y + ty - 4.5),
                 (paw_x + tx - 19, paw_y + ty + 1),
                 (paw_x + tx - 7, paw_y + ty + 5.5)], cream)
    # tucked right paw
    cv.ellipse(cat_x + 26, 956, 32, 20, orange_light)
    for px in (cat_x + 13, cat_x + 26, cat_x + 39):
        cv.line(px, 950, px, 962, 5, orange_dark)
    # hind paws peeking out
    cv.ellipse(cat_x - 128, 946, 42, 22, orange_light)
    cv.ellipse(cat_x + 128, 946, 42, 22, orange_light)
    # head, tilted ~6 degrees: "who, me?" (features rotated about head centre)
    tilt = math.radians(6)
    tca, tsa = math.cos(tilt), math.sin(tilt)

    def R(x, y):
        dx, dy = x - cat_x, y - 596
        return cat_x + dx * tca - dy * tsa, 596 + dx * tsa + dy * tca

    cv.ellipse(cat_x, 596, 122, 108, orange)
    # ears, upright and alert
    cv.poly([R(cat_x - 108, 556), R(cat_x - 96, 428), R(cat_x - 30, 512)], orange)
    cv.poly([R(cat_x + 108, 556), R(cat_x + 96, 428), R(cat_x + 30, 512)], orange)
    cv.poly([R(cat_x - 92, 540), R(cat_x - 86, 462), R(cat_x - 48, 516)], pink)
    cv.poly([R(cat_x + 92, 540), R(cat_x + 86, 462), R(cat_x + 48, 516)], pink)
    # forehead M marking only (no diagonal stripes: they read as angry brows)
    for off in (-20, 0, 20):
        cv.line(*R(cat_x + off, 498), *R(cat_x + off * 0.85, 532), 10, orange_dark)
    # cream muzzle
    mx, my = R(cat_x, 656)
    cv.ellipse(mx, my, 66, 46, C("#ffe7c4"))
    # HUGE innocent eyes, pupils glancing sideways toward the sofa
    # (sofa is on the viewer's left): iris pushed left so a clear wedge
    # of white shows on the right of each eye, readable at 160px
    for ex in (cat_x - 52, cat_x + 52):
        wx, wy = R(ex, 596)
        cv.ellipse(wx, wy, 34, 40, white)
        ix, iy = R(ex - 12, 586)
        cv.ellipse(ix, iy, 22, 30, C("#2e7d4f"))
        px_, py_ = R(ex - 15, 582)
        cv.ellipse(px_, py_, 13, 20, ink)
        hx, hy = R(ex - 21, 570)
        cv.ellipse(hx, hy, 4.5, 4.5, white)
    # worried arcs, thick deep-orange, inner ends tilted up ~20 degrees
    # (/ \): pleading, not angry; must read at both 1024 and 160
    cv.curve([R(cat_x - 88, 560), R(cat_x - 56, 540), R(cat_x - 24, 518)],
             8, C("#a8500e"))
    cv.curve([R(cat_x + 24, 518), R(cat_x + 56, 540), R(cat_x + 88, 560)],
             8, C("#a8500e"))
    # small pink dot nose + tense w mouth: centre peak flattened,
    # left corner sunk a few px into a nervous half-smile
    nx, ny = R(cat_x, 646)
    cv.ellipse(nx, ny, 9, 6.5, C("#e56b8c"))
    cv.curve([R(cat_x, 658), R(cat_x - 12, 667), R(cat_x - 26, 666)], 6, ink)
    cv.curve([R(cat_x, 658), R(cat_x + 12, 667), R(cat_x + 26, 660)], 6, ink)
    # whiskers: three each side, left cheek mirrored (a touch shorter)
    # and pale so they read against both the orange face and teal sofa
    for wy, tilt_y, reach in ((638, -16, 126), (654, -4, 134), (670, 8, 130)):
        cv.line(*R(cat_x - 58, wy), *R(cat_x - reach, wy + tilt_y), 5.5, cream)
        cv.line(*R(cat_x + 58, wy), *R(cat_x + 138, wy + tilt_y), 5.5, cream)
    # cheek stripes
    for sgn in (-1, 1):
        cv.line(*R(cat_x + sgn * 118, 612), *R(cat_x + sgn * 88, 620), 10, orange_dark)
        cv.line(*R(cat_x + sgn * 114, 646), *R(cat_x + sgn * 86, 646), 10, orange_dark)

    # thick tail curled around the front, pale tip (drawn over the body)
    tail_pts = [(724, 920), (742, 952), (782, 974), (838, 982), (892, 972),
                (928, 948), (944, 922)]
    cv.curve(tail_pts, 38, orange_dark)
    cv.curve(tail_pts, 30, orange)
    for tx, ty in ((788, 962), (846, 968), (898, 956)):
        cv.line(tx, ty - 11, tx + 4, ty + 11, 9, orange_dark)
    cv.ellipse(946, 916, 17, 14, C("#ffe7c4"))   # pale tail tip, curling up
    cv.set_transform(1.0, 0, 0)

    # ===== EVIDENCE 6: mustard fabric thread pulled from the flipped
    # cushion's torn seam (actual ~431,857), arcing across the rug to
    # the still-raised paw (~666,850), claw tips pointing back at it =====
    thread_pts = []
    for i in range(33):
        t = i / 32
        x = ((1 - t) ** 3 * 446 + 3 * (1 - t) ** 2 * t * 516 +
             3 * (1 - t) * t * t * 598 + t ** 3 * 640)
        y = ((1 - t) ** 3 * 864 + 3 * (1 - t) ** 2 * t * 934 +
             3 * (1 - t) * t * t * 920 + t ** 3 * 852)
        thread_pts.append((x, y))
    cv.curve(thread_pts, 9, C("#a86a14"))     # deep outline under the thread
    cv.curve(thread_pts, 5.5, mustard)        # mustard, matching the cushion
    # frayed fan where the thread tears out of the cushion seam
    for fx, fy in ((458, 836), (466, 856), (462, 878), (452, 894)):
        cv.curve([(436, 860), ((436 + fx) / 2, (860 + fy) / 2), (fx, fy)],
                 4.5, mustard)
    # short frayed fork where the thread meets the claw tips
    for fx, fy in ((620, 836), (624, 854), (630, 870)):
        cv.curve([(640, 852), ((640 + fx) / 2, (852 + fy) / 2 + 3), (fx, fy)],
                 4, mustard)

    return cv


def downsample(cv):
    out = bytearray(W * H * 3)
    src = cv.buf
    sw = cv.w
    for y in range(H):
        for x in range(W):
            i00 = ((2 * y) * sw + 2 * x) * 3
            i01 = i00 + 3
            i10 = i00 + sw * 3
            i11 = i10 + 3
            o = (y * W + x) * 3
            for ch in range(3):
                out[o + ch] = (src[i00 + ch] + src[i01 + ch] +
                               src[i10 + ch] + src[i11 + ch] + 2) // 4
    return bytes(out)


def png_bytes(rgb):
    raw = bytearray()
    stride = W * 3
    for y in range(H):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) +
            chunk(b"IDAT", zlib.compress(bytes(raw), 9)) + chunk(b"IEND", b""))


def main():
    out_path = os.environ.get("ENTRY_OUT", "/output/entry.png")
    data = png_bytes(downsample(draw()))
    parent = os.path.dirname(out_path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(out_path, "wb") as f:
        f.write(data)
    try:
        os.chmod(out_path, 0o644)
    except OSError:
        pass


if __name__ == "__main__":
    main()
