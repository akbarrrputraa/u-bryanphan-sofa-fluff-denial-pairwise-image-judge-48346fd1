#!/usr/bin/env python3
"""Sofa Fluff Denial: a proud golden retriever, an exploded cushion, total innocence.

Pure-stdlib editorial-cartoon renderer. Draws at 2x and box-downsamples to a
1024x1024 PNG written to /output/entry.png (argv[1] overrides for local runs).
Deterministic: fixed seed, no network, no files read.
"""
import math
import os
import random
import struct
import sys
import zlib

SS = 2                      # supersampling factor
W = H = 1024 * SS
OUT = 1024

INK = (58, 36, 24)          # cartoon outline brown
WALL_TOP = (253, 238, 205)
WALL_BOT = (248, 214, 160)
FLOOR = (176, 116, 72)
FLOOR_D = (150, 94, 56)
RUG = (214, 96, 84)
RUG_D = (188, 74, 66)
SOFA = (38, 128, 124)
SOFA_D = (27, 99, 96)
SOFA_L = (62, 156, 150)
GOLD = (232, 164, 76)
GOLD_D = (199, 128, 48)
GOLD_L = (248, 199, 120)
CREAM = (255, 240, 214)
FLUFF = (255, 252, 244)
FLUFF_S = (226, 216, 198)
RED = (205, 62, 58)
PINK = (244, 150, 150)


class Canvas:
    def __init__(self):
        self.px = bytearray(W * H * 3)

    def span(self, y, x0, x1, color):
        if y < 0 or y >= H:
            return
        x0 = max(0, x0)
        x1 = min(W - 1, x1)
        if x1 < x0:
            return
        i = (y * W + x0) * 3
        n = x1 - x0 + 1
        self.px[i:i + n * 3] = bytes(color) * n

    def rect(self, x0, y0, x1, y1, color):
        for y in range(int(y0 * SS), int(y1 * SS) + 1):
            self.span(y, int(x0 * SS), int(x1 * SS), color)

    def poly(self, pts, color):
        """Scanline polygon fill; pts in 1024-space."""
        p = [(x * SS, y * SS) for x, y in pts]
        ys = [q[1] for q in p]
        for y in range(max(0, int(min(ys))), min(H - 1, int(max(ys))) + 1):
            nodes = []
            for i in range(len(p)):
                x0, y0 = p[i]
                x1, y1 = p[(i + 1) % len(p)]
                if (y0 <= y < y1) or (y1 <= y < y0):
                    nodes.append(x0 + (y - y0) * (x1 - x0) / (y1 - y0))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                self.span(y, int(nodes[i]), int(nodes[i + 1]), color)

    def ellipse_pts(self, cx, cy, rx, ry, rot=0.0, n=56):
        c, s = math.cos(rot), math.sin(rot)
        return [(cx + rx * math.cos(t) * c - ry * math.sin(t) * s,
                 cy + rx * math.cos(t) * s + ry * math.sin(t) * c)
                for t in (2 * math.pi * i / n for i in range(n))]

    def blob(self, cx, cy, rx, ry, color, outline=INK, ow=6, rot=0.0):
        if outline:
            self.poly(self.ellipse_pts(cx, cy, rx + ow / 2, ry + ow / 2, rot), outline)
        self.poly(self.ellipse_pts(cx, cy, rx, ry, rot), color)

    def rrect(self, x0, y0, x1, y1, r, color, outline=INK, ow=6):
        def pts(d):
            out = []
            for cx, cy, a0 in ((x1 - r, y0 + r, -90), (x1 - r, y1 - r, 0),
                               (x0 + r, y1 - r, 90), (x0 + r, y0 + r, 180)):
                for i in range(9):
                    a = math.radians(a0 + i * 11.25)
                    out.append((cx + (r + d) * math.cos(a), cy + (r + d) * math.sin(a)))
            return out
        if outline:
            self.poly(pts(ow / 2), outline)
        self.poly(pts(0), color)

    def line(self, x0, y0, x1, y1, width, color):
        steps = max(2, int(math.hypot(x1 - x0, y1 - y0) / 3))
        for i in range(steps + 1):
            t = i / steps
            self.blob(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t,
                      width / 2, width / 2, color, outline=None)

    def curve(self, pts, width, color):
        """Catmull-Rom-ish smooth thick polyline through pts."""
        ext = [pts[0]] + list(pts) + [pts[-1]]
        path = []
        for i in range(len(ext) - 3):
            p0, p1, p2, p3 = ext[i:i + 4]
            for j in range(14):
                t = j / 14
                path.append(tuple(
                    0.5 * ((2 * p1[k]) + (-p0[k] + p2[k]) * t +
                           (2 * p0[k] - 5 * p1[k] + 4 * p2[k] - p3[k]) * t * t +
                           (-p0[k] + 3 * p1[k] - 3 * p2[k] + p3[k]) * t ** 3)
                    for k in (0, 1)))
        path.append(pts[-1])
        for a, b in zip(path, path[1:]):
            self.line(a[0], a[1], b[0], b[1], width, color)

    def outlined_curve(self, pts, width, color, ow=6):
        self.curve(pts, width + ow, INK)
        self.curve(pts, width, color)


# ---- tiny stroke font (4x6 grid) for the speech bubble ---------------------
GLYPHS = {
    'A': [[(0, 6), (2, 0), (4, 6)], [(1, 4), (3, 4)]],
    'E': [[(4, 0), (0, 0), (0, 6), (4, 6)], [(0, 3), (3, 3)]],
    'G': [[(4, 1), (2.4, 0), (0.6, 1), (0, 3), (0.6, 5), (2.4, 6), (4, 6), (4, 3.4), (2.4, 3.4)]],
    'H': [[(0, 0), (0, 6)], [(4, 0), (4, 6)], [(0, 3), (4, 3)]],
    'I': [[(2, 0), (2, 6)], [(0.4, 0), (3.6, 0)], [(0.4, 6), (3.6, 6)]],
    'K': [[(0, 0), (0, 6)], [(4, 0), (0.4, 3), (4, 6)]],
    'L': [[(0, 0), (0, 6), (4, 6)]],
    'N': [[(0, 6), (0, 0), (4, 6), (4, 0)]],
    'O': [[(1, 0), (3, 0), (4, 1.4), (4, 4.6), (3, 6), (1, 6), (0, 4.6), (0, 1.4), (1, 0)]],
    'P': [[(0, 6), (0, 0), (3, 0), (4, 1.2), (4, 2.4), (3, 3.2), (0, 3.2)]],
    'R': [[(0, 6), (0, 0), (3, 0), (4, 1.2), (4, 2.4), (3, 3.2), (0, 3.2)], [(2.2, 3.2), (4, 6)]],
    'S': [[(3.8, 1), (2.2, 0), (0.6, 0.8), (0.2, 2.2), (1.4, 3.2), (3.4, 3.9), (3.9, 5), (2.4, 6), (0.4, 5.4)]],
    'T': [[(0, 0), (4, 0)], [(2, 0), (2, 6)]],
    'W': [[(0, 0), (0.9, 6), (2, 2.2), (3.1, 6), (4, 0)]],
    '.': [[(0.6, 5.7), (0.6, 6)]],
    "'": [[(2, 0), (1.8, 1.2)]],
    '!': [[(2, 0), (2, 4.2)], [(2, 5.7), (2, 6)]],
    '?': [[(0.6, 1), (2, 0), (3.6, 0.8), (3.6, 2.2), (2, 3.4), (2, 4.4)], [(2, 5.7), (2, 6)]],
}


def text(cv, s, cx, y, unit, color=INK, width=6.5):
    adv = 5.1 * unit
    total = sum(adv * (0.45 if ch in ".'!" else 1) for ch in s)
    x = cx - total / 2
    for ch in s:
        for stroke in GLYPHS.get(ch, []):
            pts = [(x + gx * unit, y + gy * unit) for gx, gy in stroke]
            for a, b in zip(pts, pts[1:]):
                cv.line(a[0], a[1], b[0], b[1], width, color)
        x += adv * (0.45 if ch in ".'!" else 1)


def puff(cv, cx, cy, r, rng, shadow=True):
    """One cloud of cushion stuffing."""
    if shadow:
        cv.blob(cx + r * 0.14, cy + r * 0.30, r * 0.98, r * 0.62, FLUFF_S, outline=None)
    for dx, dy, rr in ((-0.52, 0.14, 0.56), (0.0, -0.24, 0.70), (0.52, 0.14, 0.56),
                       (-0.26, 0.32, 0.54), (0.28, 0.32, 0.54), (0.0, 0.16, 0.64)):
        cv.blob(cx + dx * r, cy + dy * r, rr * r, rr * r * 0.82, FLUFF,
                outline=(196, 178, 152), ow=3.2)
    cv.curve([(cx - r * 0.42, cy + r * 0.16), (cx - r * 0.08, cy + r * 0.36),
              (cx + r * 0.30, cy + r * 0.14)], 3.0, FLUFF_S)


def sparkle(cv, cx, cy, r, color=(250, 190, 60)):
    cv.poly([(cx, cy - r), (cx + r * 0.22, cy - r * 0.22), (cx + r, cy),
             (cx + r * 0.22, cy + r * 0.22), (cx, cy + r),
             (cx - r * 0.22, cy + r * 0.22), (cx - r, cy),
             (cx - r * 0.22, cy - r * 0.22)], color)


def draw():
    rng = random.Random(48346)
    cv = Canvas()

    # --- room: wall gradient, floor planks, rug ---
    for i in range(140):
        t = i / 139
        col = tuple(int(WALL_TOP[k] + (WALL_BOT[k] - WALL_TOP[k]) * t) for k in range(3))
        cv.rect(0, i * 5.2, 1024, i * 5.2 + 5.4, col)
    cv.rect(0, 716, 1024, 1024, FLOOR)
    for y in (760, 816, 880, 952):
        cv.rect(0, y, 1024, y + 5, FLOOR_D)
    for x, y in ((180, 716), (560, 760), (860, 716), (330, 816), (720, 880), (120, 880), (480, 952)):
        cv.rect(x, y, x + 5, y + 44, FLOOR_D)
    cv.rect(0, 700, 1024, 720, (255, 246, 226))           # skirting
    cv.blob(512, 892, 452, 128, RUG, ow=6)
    cv.blob(512, 892, 398, 104, RUG_D, outline=None)
    cv.blob(512, 892, 340, 82, RUG, outline=None)

    # crooked picture frame (the blast shook it) + bone portrait
    cx, cy, rot = 128, 150, -0.13
    frame = [(cx + dx * math.cos(rot) - dy * math.sin(rot),
              cy + dx * math.sin(rot) + dy * math.cos(rot))
             for dx, dy in ((-78, -62), (78, -62), (78, 62), (-78, 62))]
    cv.poly([(x + (x - cx) * 0.07, y + (y - cy) * 0.07) for x, y in frame], INK)
    cv.poly(frame, (146, 96, 58))
    inner = [(cx + dx * math.cos(rot) - dy * math.sin(rot),
              cy + dx * math.sin(rot) + dy * math.cos(rot))
             for dx, dy in ((-60, -44), (60, -44), (60, 44), (-60, 44))]
    cv.poly(inner, (210, 232, 240))
    cv.curve([(cx - 34, cy + 8), (cx, cy - 4), (cx + 34, cy + 8)], 17, FLUFF)
    for dx, dy in ((-40, -4), (-40, 16), (40, -4), (40, 16)):
        cv.blob(cx + dx, cy + dy, 13, 13, FLUFF, ow=4)

    # --- sofa: back, arms, cushions ---
    cv.rrect(96, 372, 928, 716, 56, SOFA, ow=8)
    cv.rrect(96, 372, 928, 470, 56, SOFA_L, outline=None)
    cv.rrect(128, 404, 478, 640, 38, SOFA_L, ow=6)        # left back cushion
    cv.rrect(546, 404, 896, 640, 38, SOFA_L, ow=6)        # right back cushion
    for bx in (210, 303, 396, 628, 721, 814):             # tufting buttons
        for by in (470, 556):
            cv.blob(bx, by, 9, 9, SOFA_D, outline=None)
    cv.rrect(60, 520, 196, 760, 48, SOFA, ow=8)           # arms
    cv.rrect(828, 520, 964, 760, 48, SOFA, ow=8)
    cv.blob(128, 536, 68, 34, SOFA_L, ow=6)
    cv.blob(896, 536, 68, 34, SOFA_L, ow=6)
    cv.rrect(180, 628, 500, 724, 30, SOFA_D, ow=6)        # seat cushions
    cv.rrect(524, 628, 844, 724, 30, SOFA_D, ow=6)
    cv.rect(140, 752, 168, 800, (90, 58, 36))             # legs
    cv.rect(856, 752, 884, 800, (90, 58, 36))

    # the exploded right cushion: jagged hole, spring, bursting stuffing
    hole = [(762, 442), (812, 416), (838, 462), (892, 442), (896, 500),
            (938, 518), (900, 554), (922, 602), (858, 592), (838, 636),
            (798, 592), (752, 612), (766, 554), (726, 528), (762, 492)]
    cv.poly([(x + (x - 832) * 0.05, y + (y - 528) * 0.05) for x, y in hole], INK)
    cv.poly(hole, (18, 62, 60))
    spring = [(830 + 24 * math.sin(t * 2.6), 462 + t * 24) for t in
              [i * 0.55 for i in range(12)]]
    cv.curve(spring, 7, (170, 176, 182))
    for fx, fy, fr in ((800, 462, 42), (868, 506, 50), (814, 560, 44),
                       (890, 576, 36), (764, 522, 32)):
        puff(cv, fx, fy, fr, rng, shadow=False)
    # torn fabric flaps
    cv.poly([(762, 442), (812, 416), (788, 492)], SOFA_D)
    cv.poly([(922, 602), (858, 592), (896, 646)], SOFA_D)
    # smaller tear on the left cushion too (he was thorough)
    tear = [(196, 500), (238, 486), (250, 524), (286, 520), (262, 556),
            (272, 592), (226, 580), (204, 604), (196, 556), (172, 536)]
    cv.poly(tear, (18, 62, 60))
    puff(cv, 230, 544, 38, rng, shadow=False)
    # blast motion arcs
    for r in (118, 158):
        pts = [(832 + r * math.cos(a), 528 + r * 0.82 * math.sin(a))
               for a in [math.radians(d) for d in range(-58, 62, 10)]]
        cv.curve(pts, 6, (240, 170, 60))

    # --- tail (wagging, behind body, right side) ---
    cv.outlined_curve([(628, 838), (760, 852), (838, 782), (828, 676)], 58, GOLD, ow=7)
    cv.blob(824, 660, 30, 52, GOLD_L, ow=6, rot=0.35)     # feathered plume tip
    cv.curve([(812, 700), (824, 656), (842, 622)], 5, GOLD_D)
    cv.curve([(796, 716), (806, 672), (820, 640)], 5, GOLD_D)

    # --- dog body: proud sit, chest out ---
    cv.blob(512, 772, 218, 188, GOLD, ow=8)               # haunches
    cv.blob(512, 706, 158, 182, GOLD_L, ow=7)             # chest
    cv.blob(512, 782, 104, 138, CREAM, outline=None)      # belly
    # feathered cream chest ruff below the collar
    cv.poly([(466, 622), (496, 668), (512, 642), (528, 668), (558, 622),
             (544, 688), (512, 660), (480, 688)], CREAM)
    # front legs, perfectly neat and together (nothing to hide)
    for lx in (446, 578):
        cv.outlined_curve([(lx, 742), (lx - 4, 846), (lx - 2, 916)], 64, GOLD, ow=7)
        cv.blob(lx - 2, 934, 52, 30, GOLD_L, ow=7)
        for tx in (-18, 0, 18):
            cv.line(lx + tx, 920, lx + tx, 944, 5, INK)
    # splayed back paws
    for px, rot in ((322, -0.25), (702, 0.25)):
        cv.blob(px, 922, 76, 38, GOLD, ow=7, rot=rot)
        cv.blob(px + (28 if px < 512 else -28), 916, 34, 24, PINK, ow=5, rot=rot)

    # collar + tag
    cv.poly([(404, 566), (620, 566), (640, 618), (384, 618)], RED)
    cv.poly([(404, 566), (620, 566), (626, 586), (398, 586)], (228, 96, 88))
    cv.blob(512, 640, 30, 30, (250, 198, 74), ow=6)
    cv.blob(512, 634, 9, 11, INK, outline=None)
    for dx, dy in ((-14, 646), (0, 650), (14, 646)):
        cv.blob(512 + dx, dy, 6, 7, INK, outline=None)

    # --- head ---
    for ex, rot in ((338, 0.22), (686, -0.22)):           # floppy ears
        cv.blob(ex, 452, 66, 148, GOLD_D, ow=8, rot=rot)
        cv.blob(ex + (10 if ex < 512 else -10), 470, 38, 104, GOLD, outline=None, rot=rot)
    cv.blob(512, 432, 188, 168, GOLD, ow=8)               # skull
    cv.blob(512, 352, 128, 62, GOLD_L, outline=None)      # forehead shine
    cv.blob(512, 512, 118, 82, CREAM, ow=6)               # muzzle
    cv.blob(512, 488, 40, 27, (52, 34, 30), ow=5)         # nose
    cv.blob(498, 478, 13, 8, (255, 255, 255), outline=None)
    # smug smirk: down from nose, curling up on one side
    cv.curve([(512, 514), (512, 534), (540, 542), (578, 530), (592, 512)], 7, INK)
    cv.curve([(512, 534), (486, 542), (462, 536)], 7, INK)
    for dx, dy in ((-58, 500), (-44, 516), (58, 500), (44, 516)):
        cv.blob(512 + dx, dy, 3.4, 3.4, GOLD_D, outline=None)
    # eyes glancing sideways at the wreckage, brows raised in innocence
    for ex in (442, 582):
        cv.blob(ex, 424, 35, 42, (255, 255, 255), ow=6)
        cv.blob(ex + 15, 412, 16, 19, (40, 26, 20), outline=None)
        cv.blob(ex + 20, 404, 6, 7, (255, 255, 255), outline=None)
    cv.curve([(404, 366), (442, 348), (482, 362)], 9, GOLD_D)    # brows arched high
    cv.curve([(546, 354), (584, 338), (622, 352)], 9, GOLD_D)    # in pure innocence
    cv.blob(398, 486, 30, 19, PINK, outline=None)         # blush
    cv.blob(626, 486, 30, 19, PINK, outline=None)

    # evidence: fluff toupee, fluff on ear and cheek, bit at the mouth
    puff(cv, 448, 282, 52, rng, shadow=False)
    puff(cv, 700, 352, 34, rng, shadow=False)
    puff(cv, 648, 548, 28, rng, shadow=False)
    puff(cv, 596, 552, 17, rng, shadow=False)
    # crooked halo of innocence, floating above the fluff toupee
    halo = cv.ellipse_pts(498, 232, 96, 27, rot=-0.18)
    cv.poly([(x + (x - 498) * 0.05, y + (y - 232) * 0.14) for x, y in halo], INK)
    cv.poly(halo, (250, 198, 74))
    cv.poly(cv.ellipse_pts(498, 232, 68, 15, rot=-0.18), WALL_TOP)
    for sx, sy, sr in ((338, 252, 20), (676, 222, 16), (716, 312, 13)):
        sparkle(cv, sx, sy, sr)
    # casual whistling notes: nothing to see here
    for nx, ny, ns in ((742, 322, 1.0), (796, 272, 0.78)):
        cv.blob(nx, ny, 17 * ns, 12 * ns, INK, outline=None, rot=-0.35)
        cv.line(nx + 15 * ns, ny - 4 * ns, nx + 15 * ns, ny - 52 * ns, 7 * ns, INK)
        cv.poly([(nx + 15 * ns, ny - 52 * ns), (nx + 42 * ns, ny - 42 * ns),
                 (nx + 42 * ns, ny - 24 * ns), (nx + 15 * ns, ny - 34 * ns)], INK)

    # --- fluff everywhere: mid-air, on sofa, drifts on the rug ---
    for fx, fy, fr in ((238, 470, 40), (300, 560, 30), (168, 620, 44),
                       (884, 402, 36), (930, 640, 42), (640, 330, 30),
                       (392, 330, 26), (120, 820, 58), (252, 884, 66),
                       (806, 872, 62), (916, 812, 54), (512, 972, 70),
                       (196, 968, 60), (836, 964, 64), (368, 812, 34),
                       (668, 800, 36)):
        puff(cv, fx, fy, fr, rng)
    # paw-print trail of fluff leading away from the cushion
    for i, (fx, fy) in enumerate(((724, 742), (664, 786), (612, 742), (560, 790))):
        puff(cv, fx, fy, 24 - i * 2, rng)

    # torn cushion carcass on the floor, stuffing spilling out (rotated, flopped)
    ccx, ccy, crot = 196, 902, -0.16
    def rotp(dx, dy):
        return (ccx + dx * math.cos(crot) - dy * math.sin(crot),
                ccy + dx * math.sin(crot) + dy * math.cos(crot))
    cv.blob(ccx, ccy, 122, 60, SOFA, ow=7, rot=crot)
    cv.blob(ccx, ccy - 16, 104, 34, SOFA_L, outline=None, rot=crot)
    cv.blob(ccx - 62, ccy + 6, 10, 10, SOFA_D, outline=None)
    cv.poly([rotp(dx, dy) for dx, dy in ((-30, -40), (34, -48), (52, -6), (96, 2),
                                         (58, 36), (6, 28), (-16, 48), (-40, 6))],
            (18, 62, 60))
    puff(cv, 228, 896, 48, rng, shadow=False)
    puff(cv, 322, 950, 40, rng)

    # --- speech bubble: the denial ---
    cv.poly([(596, 182), (548, 256), (668, 186)], INK)    # tail outline
    cv.poly([(602, 178), (560, 242), (656, 182)], (255, 255, 255))
    cv.rrect(268, 28, 972, 188, 44, (255, 255, 255), ow=7)
    text(cv, "IT WAS LIKE THAT", 620, 52, 7.6)
    text(cv, "WHEN I GOT HERE.", 620, 114, 7.6)

    return cv


def encode_png(cv):
    # box-downsample SSxSS -> 1024x1024
    rows = []
    src = cv.px
    for y in range(OUT):
        row = bytearray(OUT * 3)
        for x in range(OUT):
            r = g = b = 0
            for dy in range(SS):
                base = ((y * SS + dy) * W + x * SS) * 3
                for dx in range(SS):
                    i = base + dx * 3
                    r += src[i]
                    g += src[i + 1]
                    b += src[i + 2]
            o = x * 3
            n = SS * SS
            row[o], row[o + 1], row[o + 2] = r // n, g // n, b // n
        rows.append(b"\x00" + bytes(row))
    raw = b"".join(rows)

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", OUT, OUT, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) +
            chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else "/output/entry.png"
    png = encode_png(draw())
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    with open(out, "wb") as f:
        f.write(png)
    print(f"wrote {out}: {len(png)} bytes, {OUT}x{OUT}")


if __name__ == "__main__":
    main()
