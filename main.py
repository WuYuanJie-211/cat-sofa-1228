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
        x0, y0, x1, y1 = int(x0 * SS), int(y0 * SS), int(x1 * SS), int(y1 * SS)
        for y in range(max(0, y0), min(self.h, y1)):
            for x in range(max(0, x0), min(self.w, x1)):
                self._px(x, y, rgb, alpha)

    def ellipse(self, cx, cy, rx, ry, rgb, alpha=1.0):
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
        cx, cy, rx, ry, width = cx * SS, cy * SS, rx * SS, ry * SS, width * SS
        x0, x1 = int(cx - rx - width), int(cx + rx + width) + 1
        y0, y1 = int(cy - ry - width), int(cy + ry + width) + 1
        for y in range(max(0, y0), min(self.h, y1)):
            for x in range(max(0, x0), min(self.w, x1)):
                d = math.sqrt(((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2)
                if abs(d - 1.0) * min(rx, ry) <= width / 2:
                    self._px(x, y, rgb, alpha)

    def rrect(self, x0, y0, x1, y1, r, rgb, alpha=1.0):
        x0, y0, x1, y1, r = x0 * SS, y0 * SS, x1 * SS, y1 * SS, r * SS
        for y in range(max(0, int(y0)), min(self.h, int(y1) + 1)):
            for x in range(max(0, int(x0)), min(self.w, int(x1) + 1)):
                qx = max(x0 + r - x, 0, x - (x1 - r))
                qy = max(y0 + r - y, 0, y - (y1 - r))
                if qx * qx + qy * qy <= r * r:
                    self._px(x, y, rgb, alpha)

    def poly(self, pts, rgb, alpha=1.0):
        pts = [(x * SS, y * SS) for x, y in pts]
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
    cv.rrect(806, 56, 990, 330, 14, C("#8a5a33"))
    cv.rrect(822, 72, 974, 314, 8, C("#bfe3f2"))
    cv.ellipse(925, 130, 34, 34, C("#ffd94d"))
    cv.ellipse(872, 250, 70, 34, C("#9fd08a"))
    cv.ellipse(950, 268, 62, 30, C("#7fb96e"))
    cv.rect(892, 72, 904, 314, C("#8a5a33"))
    cv.rect(822, 186, 974, 198, C("#8a5a33"))
    cv.poly([(806, 56), (856, 56), (842, 340), (806, 340)], C("#d96f4e"))
    cv.poly([(990, 56), (946, 56), (958, 340), (990, 340)], C("#d96f4e"))

    # ---- picture frames (no text) ----
    cv.rrect(96, 84, 330, 268, 10, wood)
    cv.rrect(112, 100, 314, 252, 6, C("#cfe8dd"))
    cv.ellipse(268, 142, 26, 26, C("#ffd94d"))
    cv.poly([(112, 252), (190, 150), (258, 252)], green_dark)
    cv.poly([(200, 252), (268, 168), (314, 252)], green)
    cv.rrect(368, 104, 500, 236, 10, wood)
    cv.rrect(382, 118, 486, 222, 6, C("#f9e2c8"))
    cv.ellipse(434, 168, 30, 34, orange)          # tiny cat portrait
    cv.poly([(410, 146), (416, 118), (434, 140)], orange)
    cv.poly([(458, 146), (452, 118), (434, 140)], orange)
    cv.ellipse(422, 164, 5, 7, ink)
    cv.ellipse(446, 164, 5, 7, ink)
    cv.ellipse(434, 178, 5, 4, pink)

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
    cv.ellipse(700, 150, 52, 52, wood)
    cv.ellipse(700, 150, 43, 43, cream)
    cv.line(700, 150, 700, 118, 8, ink)
    cv.line(700, 150, 726, 162, 8, ink)
    cv.ellipse(700, 150, 7, 7, C("#d94f4f"))

    # ---- side table + mug (far right) ----
    cv.rrect(906, 560, 1010, 584, 8, wood)
    cv.line(922, 584, 916, 760, 10, wood)
    cv.line(994, 584, 1000, 760, 10, wood)
    cv.rrect(938, 514, 982, 560, 8, C("#d94f4f"))
    cv.ring(990, 537, 14, 15, 7, C("#d94f4f"))
    cv.ellipse(960, 518, 20, 6, C("#7a4a28"))

    # ================= SOFA =================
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
    # throw blanket over left arm
    cv.poly([(84, 520), (168, 500), (176, 700), (150, 726), (128, 694), (106, 724), (88, 688)], mustard)
    cv.line(92, 580, 172, 562, 10, C("#c97e22"))
    cv.line(94, 640, 174, 622, 10, C("#c97e22"))
    # remaining pillow on sofa (squashed, left seat, leaning)
    cv.poly([(214, 492), (330, 470), (352, 586), (236, 608)], C("#e2725b"))
    cv.poly([(232, 506), (322, 488), (338, 574), (248, 592)], C("#ec8a70"))
    for dx_, dy_ in ((262, 522), (302, 514), (272, 556), (312, 548)):
        cv.ellipse(dx_, dy_, 11, 11, cream)

    # ===== EVIDENCE 1: cat-shaped dent pressed into right seat cushion =====
    dent = C("#0d3d42")
    cv.ellipse(530, 640, 104, 42, dent)                      # body imprint
    cv.ellipse(530, 602, 52, 34, dent)                       # head imprint
    cv.poly([(488, 590), (494, 548), (520, 580)], dent)      # ear L
    cv.poly([(572, 590), (566, 548), (540, 580)], dent)      # ear R
    cv.curve([(628, 656), (656, 640), (648, 616)], 20, dent)  # tail imprint
    cv.ellipse(530, 652, 84, 30, C("#11484e"))               # soft inner shading
    cv.ellipse(498, 644, 17, 10, C("#0a3238"))               # paw prints in dent
    cv.ellipse(562, 644, 17, 10, C("#0a3238"))
    cv.ring(530, 640, 104, 42, 6, C("#2b8a91"))               # rim light of dent

    # ===== EVIDENCE 2: three big claw rips down the seat front, cotton out =====
    for sx in (452, 486, 520):
        cv.curve([(sx, 684), (sx - 9, 714), (sx - 5, 748)], 20, C("#08303a"))
    for cx_, cy_, r_ in ((448, 720, 20), (484, 736, 23), (518, 712, 18)):
        blob(cv, cx_, cy_, r_, white)
        blob(cv, cx_ - 3, cy_ - 4, r_ * 0.55, C("#f2ede2"))
    # matching rips on the front of the right arm (left of the cat's head)
    for sx in (664, 688):
        cv.line(sx, 542, sx - 10, 636, 18, C("#08303a"))
    blob(cv, 668, 594, 20, white)
    blob(cv, 664, 588, 11, C("#f2ede2"))

    # ===== EVIDENCE 3: flat orange fur tufts ringing the dent, trailing off =====
    for cx_, cy_, r_ in ((428, 606, 22), (632, 592, 20), (442, 662, 20),
                         (620, 676, 22), (676, 724, 20), (716, 786, 19),
                         (752, 842, 18)):
        for k in range(-5, 6):
            sway = (k % 3 - 1) * 7
            cv.curve([(cx_ + k * 5, cy_ + 5), (cx_ + k * 6 + sway, cy_ - r_ * 0.35),
                      (cx_ + k * 8 + sway * 1.6, cy_ - r_ * 0.72)], 5,
                     orange_light if k % 2 else orange)
        cv.ellipse(cx_, cy_ + 4, r_ * 1.05, r_ * 0.3, orange)

    # ===== EVIDENCE 4: cushion flipped onto the floor =====
    cv.ellipse(312, 900, 132, 24, C("#8a5a33"), alpha=0.4)
    cv.poly([(246, 900), (434, 876), (434, 902), (246, 926)], C("#b97f2e"))
    cv.poly([(214, 806), (396, 786), (434, 876), (246, 900)], C("#d9a441"))
    cv.poly([(234, 818), (388, 800), (416, 866), (260, 886)], C("#e9b95c"))
    for dx_, dy_ in ((282, 832), (340, 824), (296, 862), (354, 854)):
        cv.ellipse(dx_, dy_, 10, 9, cream)
    blob(cv, 428, 820, 19, white)  # cotton leaking from its corner
    blob(cv, 424, 814, 10, C("#f2ede2"))

    # yarn ball + loose strand (daily detail, lower left)
    cv.ellipse(120, 918, 46, 42, C("#7a5fd0"))
    for off in (-26, -9, 9, 26):
        cv.ring(120, 918, 44 - abs(off) // 2, 40 - abs(off) // 2, 5, C("#5f45ad"))
    cv.curve([(160, 940), (230, 962), (300, 946), (356, 968)], 7, C("#7a5fd0"))

    # ================= THE CAT (foreground right, innocent) =================
    cat_x = 838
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
    cv.ellipse(cat_x, 836, 76, 112, C("#ffd9a8"))            # cream chest/belly
    # body stripes
    for sx, sy, ex, ey in ((742, 744, 776, 756), (738, 802, 772, 812),
                           (934, 744, 900, 756), (938, 802, 904, 812)):
        cv.line(sx, sy, ex, ey, 12, orange_dark)
    # front legs pressed neatly together (very well-behaved)
    cv.rrect(cat_x - 52, 806, cat_x - 6, 952, 22, orange)
    cv.rrect(cat_x + 6, 806, cat_x + 52, 952, 22, orange)
    cv.line(cat_x, 820, cat_x, 940, 6, orange_dark)
    # front paws
    cv.ellipse(cat_x - 29, 956, 34, 20, orange_light)
    cv.ellipse(cat_x + 29, 956, 34, 20, orange_light)
    for px in (cat_x - 42, cat_x - 29, cat_x - 16, cat_x + 16, cat_x + 29, cat_x + 42):
        cv.line(px, 950, px, 962, 5, orange_dark)
    # hind paws peeking out
    cv.ellipse(cat_x - 128, 946, 42, 22, orange_light)
    cv.ellipse(cat_x + 128, 946, 42, 22, orange_light)
    # head
    cv.ellipse(cat_x, 596, 122, 108, orange)
    # ears, upright and alert
    cv.poly([(cat_x - 108, 556), (cat_x - 96, 428), (cat_x - 30, 512)], orange)
    cv.poly([(cat_x + 108, 556), (cat_x + 96, 428), (cat_x + 30, 512)], orange)
    cv.poly([(cat_x - 92, 540), (cat_x - 86, 462), (cat_x - 48, 516)], pink)
    cv.poly([(cat_x + 92, 540), (cat_x + 86, 462), (cat_x + 48, 516)], pink)
    # forehead stripes
    for off in (-44, -15, 15, 44):
        cv.line(cat_x + off, 500, cat_x + off * 0.8, 542, 11, orange_dark)
    # cream muzzle
    cv.ellipse(cat_x, 656, 66, 46, C("#ffe7c4"))
    # HUGE innocent eyes, gazing up at the viewer
    for ex in (cat_x - 52, cat_x + 52):
        cv.ellipse(ex, 596, 34, 40, white)
        cv.ellipse(ex, 588, 25, 31, C("#2e7d4f"))
        cv.ellipse(ex, 586, 14, 20, ink)
        cv.ellipse(ex - 8, 572, 8, 8, white)
        cv.ellipse(ex + 9, 600, 5, 5, white)
    # raised brows = pure innocence
    cv.curve([(cat_x - 84, 540), (cat_x - 52, 528), (cat_x - 22, 540)], 8, orange_dark)
    cv.curve([(cat_x + 22, 540), (cat_x + 52, 528), (cat_x + 84, 540)], 8, orange_dark)
    # nose + tiny w mouth
    cv.poly([(cat_x - 13, 640), (cat_x + 13, 640), (cat_x, 656)], C("#e56b8c"))
    cv.curve([(cat_x, 656), (cat_x - 12, 670), (cat_x - 26, 664)], 6, ink)
    cv.curve([(cat_x, 656), (cat_x + 12, 670), (cat_x + 26, 664)], 6, ink)
    # whiskers
    for sgn in (-1, 1):
        for wy, tilt in ((640, -14), (656, 0), (672, 14)):
            cv.line(cat_x + sgn * 58, wy, cat_x + sgn * 152, wy + tilt, 5, C("#8a6a4a"))
    # cheek stripes
    for sgn in (-1, 1):
        cv.line(cat_x + sgn * 118, 612, cat_x + sgn * 88, 620, 10, orange_dark)
        cv.line(cat_x + sgn * 114, 646, cat_x + sgn * 86, 646, 10, orange_dark)

    # tail curled neatly around the front paws (drawn over the body)
    tail_pts = [(732, 942), (754, 972), (824, 988), (898, 982), (942, 956)]
    cv.curve(tail_pts, 28, orange)
    for tx, ty in ((782, 962), (842, 972), (900, 964)):
        cv.line(tx, ty - 12, tx + 5, ty + 12, 9, orange_dark)
    cv.ellipse(946, 948, 18, 15, orange_light)   # tail tip

    # ===== EVIDENCE 5: teal thread sagging from the ripped arm to the paw =====
    thread_pts = []
    for i in range(33):
        t = i / 32
        # cubic bezier: out of the rip, sagging left, then to the paw
        x = ((1 - t) ** 3 * 676 + 3 * (1 - t) ** 2 * t * 612 +
             3 * (1 - t) * t * t * 700 + t ** 3 * 802)
        y = ((1 - t) ** 3 * 626 + 3 * (1 - t) ** 2 * t * 800 +
             3 * (1 - t) * t * t * 900 + t ** 3 * 938)
        thread_pts.append((x, y))
    cv.curve(thread_pts, 7, teal_light)
    cv.curve(thread_pts, 3, C("#35a3ab"))
    # ===== EVIDENCE 6: cotton fluff stuck on tail tip and paw =====
    blob(cv, 938, 952, 24, white)
    blob(cv, 934, 946, 13, C("#f2ede2"))
    blob(cv, cat_x - 58, 938, 16, white)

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
