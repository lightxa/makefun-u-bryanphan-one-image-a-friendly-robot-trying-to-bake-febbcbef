#!/usr/bin/env python3
"""A tiny earnest kitchen robot, dusted in flour, proudly holding a
hilariously lopsided sourdough loaf. Drawn procedurally with the pure
standard library (struct / zlib / math), supersampled 2x and box
downsampled to a 1024x1024 PNG. Deterministic, no network.
"""
import math
import os
import struct
import zlib

SS = 2                      # supersampling factor
W = H = 1024 * SS           # working canvas
OUT = 1024                  # final size

# ---------------------------------------------------------------- canvas
px = bytearray(W * H * 3)


def _span(y, x0, x1, col):
    """Fill one horizontal span with an opaque colour (fast slice)."""
    if y < 0 or y >= H:
        return
    x0 = max(0, int(x0))
    x1 = min(W - 1, int(x1))
    if x1 < x0:
        return
    i = (y * W + x0) * 3
    px[i:i + (x1 - x0 + 1) * 3] = bytes(col) * (x1 - x0 + 1)


def _span_a(y, x0, x1, col, a):
    """Fill one horizontal span, alpha-blended (a in 0..1)."""
    if y < 0 or y >= H or a <= 0:
        return
    x0 = max(0, int(x0))
    x1 = min(W - 1, int(x1))
    if x1 < x0:
        return
    r, g, b = col
    ia = 1.0 - a
    base = (y * W + x0) * 3
    for k in range(x1 - x0 + 1):
        i = base + k * 3
        px[i] = int(r * a + px[i] * ia)
        px[i + 1] = int(g * a + px[i + 1] * ia)
        px[i + 2] = int(b * a + px[i + 2] * ia)


def S(v):
    return v * SS


def ellipse(cx, cy, rx, ry, col, a=1.0):
    cx, cy, rx, ry = S(cx), S(cy), S(rx), S(ry)
    y0, y1 = int(cy - ry), int(cy + ry)
    for y in range(y0, y1 + 1):
        t = (y - cy) / ry
        if abs(t) > 1:
            continue
        dx = rx * math.sqrt(1 - t * t)
        if a >= 1.0:
            _span(y, cx - dx, cx + dx, col)
        else:
            _span_a(y, cx - dx, cx + dx, col, a)


def rrect(x0, y0, x1, y1, rad, col, a=1.0):
    """Rounded rectangle (design coordinates)."""
    x0, y0, x1, y1, rad = S(x0), S(y0), S(x1), S(y1), S(rad)
    for y in range(int(y0), int(y1) + 1):
        if y < y0 + rad:
            t = (y - (y0 + rad)) / rad
            inset = rad - rad * math.sqrt(max(0.0, 1 - t * t))
        elif y > y1 - rad:
            t = (y - (y1 - rad)) / rad
            inset = rad - rad * math.sqrt(max(0.0, 1 - t * t))
        else:
            inset = 0
        if a >= 1.0:
            _span(y, x0 + inset, x1 - inset, col)
        else:
            _span_a(y, x0 + inset, x1 - inset, col, a)


def poly_spans(points):
    """Scanline spans {y: (x0, x1)} for a polygon in design coords."""
    pts = [(S(x), S(y)) for x, y in points]
    ys = [p[1] for p in pts]
    spans = {}
    n = len(pts)
    for y in range(int(min(ys)), int(max(ys)) + 1):
        xs = []
        for i in range(n):
            x1, y1 = pts[i]
            x2, y2 = pts[(i + 1) % n]
            if (y1 <= y < y2) or (y2 <= y < y1):
                xs.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
        if len(xs) >= 2:
            spans[y] = (min(xs), max(xs))
    return spans


def fill_spans(spans, col, a=1.0):
    for y, (x0, x1) in spans.items():
        if a >= 1.0:
            _span(y, x0, x1, col)
        else:
            _span_a(y, x0, x1, col, a)


def polygon(points, col, a=1.0):
    fill_spans(poly_spans(points), col, a)


def capsule(x0, y0, x1, y1, r, col, a=1.0):
    """Thick line with round caps, stamped as small ellipses."""
    dist = math.hypot(x1 - x0, y1 - y0)
    steps = max(2, int(dist / max(2.0, r * 0.35)))
    for i in range(steps + 1):
        t = i / steps
        ellipse(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, r, r, col, a)


def arc(cx, cy, rx, ry, a0, a1, r, col, alpha=1.0):
    """Elliptical arc stroke; angles in degrees, 0 = east, CCW positive
    in maths sense but screen y grows downward, so 90 = top."""
    steps = max(8, int(abs(a1 - a0) / 3))
    prev = None
    for i in range(steps + 1):
        t = math.radians(a0 + (a1 - a0) * i / steps)
        p = (cx + rx * math.cos(t), cy - ry * math.sin(t))
        if prev is not None:
            capsule(prev[0], prev[1], p[0], p[1], r, col, alpha)
        prev = p


def blob_points(cx, cy, rx, ry, wobble, phase=0.0, tilt=0.0, n=72):
    """Irregular closed blob outline; wobble = list of (freq, amp)."""
    pts = []
    ct, st = math.cos(math.radians(tilt)), math.sin(math.radians(tilt))
    for i in range(n):
        t = 2 * math.pi * i / n
        m = 1.0 + sum(amp * math.sin(freq * t + phase) for freq, amp in wobble)
        x, y = rx * m * math.cos(t), ry * m * math.sin(t)
        pts.append((cx + x * ct - y * st, cy + x * st + y * ct))
    return pts


def lerp(c1, c2, t):
    return tuple(int(c1[i] + (c2[i] - c1[i]) * t) for i in range(3))


# ---------------------------------------------------------------- palette
CREAM_TOP = (255, 243, 219)
CREAM_BOT = (252, 222, 178)
HALO = (255, 233, 183)
FLOOR = (238, 183, 130)
FLOOR_D = (226, 163, 108)
INK = (38, 64, 66)            # deep teal outline
TEAL = (64, 168, 160)
TEAL_L = (120, 205, 194)
TEAL_D = (43, 128, 124)
FACE = (255, 250, 238)
CHEEK = (250, 156, 138)
CORAL = (244, 110, 88)
CORAL_D = (214, 82, 64)
CRUST = (205, 128, 52)
CRUST_L = (232, 168, 88)
CRUST_D = (160, 90, 34)
CRUMB = (250, 226, 176)
FLOUR = (255, 253, 247)
STEAM = (255, 252, 244)


# ---------------------------------------------------------------- scene
def background():
    for y in range(H):
        t = y / H
        _span(y, 0, W - 1, lerp(CREAM_TOP, CREAM_BOT, t))
    # soft halo so the silhouette reads at thumbnail size
    ellipse(512, 468, 408, 408, HALO, 0.85)
    ellipse(512, 468, 352, 352, (255, 240, 203), 0.8)
    # a few quiet wall tiles, far behind the subject
    for i in range(6):
        x = 66 + i * 164
        rrect(x, 92, x + 132, 196, 18, (255, 238, 205), 0.55)
    # floor + warm shadow pool
    for y in range(int(S(842)), H):
        t = (y - S(842)) / (H - S(842))
        _span(y, 0, W - 1, lerp(FLOOR, FLOOR_D, t))
    ellipse(512, 842, 560, 26, (244, 198, 148))
    ellipse(512, 924, 348, 40, (196, 126, 76), 0.45)
    ellipse(512, 918, 292, 32, (182, 112, 64), 0.35)


def flour_dust(spots):
    """Deterministic flour splats: a soft blob plus satellite dots."""
    for (cx, cy, r, seed) in spots:
        pts = blob_points(cx, cy, r, r * 0.72,
                          [(3, 0.16), (5, 0.10)], phase=seed)
        polygon(pts, FLOUR, 0.92)
        for k in range(7):
            ang = seed + k * 2.399963  # golden angle scatter
            d = r * (1.25 + 0.16 * ((k * 37 + int(seed * 10)) % 5))
            rr = max(2.2, r * 0.16 * (1 - k * 0.09))
            ellipse(cx + d * math.cos(ang), cy + d * math.sin(ang) * 0.7,
                    rr, rr, FLOUR, 0.9)


def robot_body():
    # legs and shoes peeking under the loaf
    capsule(438, 812, 428, 892, 30, INK)
    capsule(438, 812, 428, 892, 21, TEAL_D)
    capsule(592, 812, 604, 892, 30, INK)
    capsule(592, 812, 604, 892, 21, TEAL_D)
    ellipse(420, 908, 82, 36, INK)
    ellipse(420, 902, 74, 30, CORAL)
    ellipse(396, 890, 34, 12, (255, 170, 150), 0.8)
    ellipse(612, 908, 82, 36, INK)
    ellipse(612, 902, 74, 30, CORAL)
    ellipse(588, 890, 34, 12, (255, 170, 150), 0.8)
    # arms reaching forward (hands land on the loaf later)
    for sx, ex, hx, hy in ((352, 248, 304, 764), (672, 782, 726, 686)):
        capsule(sx, 566, ex, 652, 42, INK)
        capsule(ex, 652, hx, hy, 42, INK)
        capsule(sx, 566, ex, 652, 32, TEAL)
        capsule(ex, 652, hx, hy, 32, TEAL)
        ellipse(ex, 652, 34, 34, TEAL_D)
        ellipse(ex - 8, 642, 13, 13, TEAL_L)
    # plump enamel body, chest proudly out
    rrect(326, 462, 698, 856, 96, INK)
    rrect(340, 476, 684, 842, 84, TEAL)
    ellipse(408, 610, 46, 140, TEAL_L, 0.4)       # soft side light, in-body
    # cream belly panel (top of it peeks above the loaf)
    rrect(408, 548, 616, 828, 70, (255, 246, 226))
    rrect(408, 548, 616, 640, 70, (255, 251, 240))
    # little heart lamp on the chest: proud baker status light
    ellipse(493, 580, 17, 17, CORAL)
    ellipse(531, 580, 17, 17, CORAL)
    polygon([(479, 588), (545, 588), (512, 628)], CORAL)
    ellipse(497, 574, 6, 5, (255, 190, 170))
    # rivets
    for x, y in ((372, 512), (652, 512), (372, 806), (652, 806)):
        ellipse(x, y, 9, 9, TEAL_D)
        ellipse(x - 3, y - 3, 3.5, 3.5, TEAL_L)
    # coral neckerchief
    polygon([(448, 478), (576, 478), (512, 556)], INK)
    polygon([(458, 482), (566, 482), (512, 544)], CORAL)
    ellipse(512, 490, 17, 15, CORAL_D)


def robot_head():
    # ear knobs
    for ex in (296, 728):
        ellipse(ex, 348, 40, 48, INK)
        ellipse(ex, 348, 31, 39, CORAL)
        ellipse(ex, 348, 15, 20, CORAL_D)
    # dome head
    ellipse(512, 332, 208, 184, INK)
    ellipse(512, 332, 196, 172, TEAL)
    ellipse(428, 252, 96, 62, TEAL_L, 0.6)
    # cream face screen
    ellipse(512, 352, 162, 134, INK)
    ellipse(512, 352, 152, 124, FACE)
    # dome seam + bolts so he reads unmistakably as a robot
    arc(512, 352, 178, 156, 18, 162, 4, TEAL_D, 0.65)
    for bx, by in ((348, 300), (676, 300), (342, 408), (682, 408)):
        ellipse(bx, by, 8, 8, TEAL_D)
        ellipse(bx - 2, by - 2, 3, 3, TEAL_L)
    # earnest raised brows
    arc(448, 322, 34, 22, 25, 155, 7, INK)
    arc(578, 322, 34, 22, 25, 155, 7, INK)
    # big lovable eyes, glancing down at the loaf with pride
    for ex in (448, 578):
        ellipse(ex, 358, 31, 43, INK)
        ellipse(ex + 3, 368, 24, 33, (24, 42, 46))
        ellipse(ex - 9, 342, 10, 13, (255, 255, 255))
        ellipse(ex + 11, 378, 5.5, 7, (255, 255, 255), 0.9)
    # button nose, open proud smile, tongue
    ellipse(512, 398, 13, 10, CORAL)
    ellipse(512, 432, 44, 34, INK)
    rrect(466, 398, 558, 434, 6, FACE)            # flatten the top of smile
    ellipse(512, 452, 24, 13, (244, 130, 120))
    arc(512, 432, 44, 34, 195, 345, 6, INK)
    # rosy cheeks
    ellipse(398, 420, 34, 20, CHEEK, 0.75)
    ellipse(626, 420, 34, 20, CHEEK, 0.75)
    # flour on one cheek and the dome: he has been WORKING
    flour_dust([(618, 398, 17, 1.3), (392, 238, 20, 4.1), (650, 262, 13, 2.2)])


def chef_hat():
    # cheerfully crooked hat, echoing the loaf's lean
    puffs = [(396, 172, 66, 56), (492, 126, 84, 70), (592, 150, 64, 54)]
    for cx, cy, rx, ry in puffs:
        ellipse(cx, cy + 7, rx + 9, ry + 9, INK)
    for cx, cy, rx, ry in puffs:
        ellipse(cx, cy, rx, ry, FLOUR)
        ellipse(cx - rx * 0.3, cy - ry * 0.35, rx * 0.45, ry * 0.4,
                (255, 255, 255))
    polygon([(366, 190), (654, 158), (662, 234), (374, 264)], INK)
    polygon([(378, 196), (644, 166), (650, 226), (384, 254)], FLOUR)
    polygon([(384, 238), (650, 210), (650, 226), (384, 254)],
            (238, 230, 214))
    flour_dust([(452, 214, 12, 0.7)])


def smooth_closed(ctrl, samples=14):
    """Catmull-Rom sampling of a closed control polygon."""
    pts = []
    n = len(ctrl)
    for i in range(n):
        p0, p1 = ctrl[(i - 1) % n], ctrl[i]
        p2, p3 = ctrl[(i + 1) % n], ctrl[(i + 2) % n]
        for j in range(samples):
            t = j / samples
            t2, t3 = t * t, t * t * t
            pts.append(tuple(
                0.5 * ((2 * p1[k]) + (-p0[k] + p2[k]) * t +
                       (2 * p0[k] - 5 * p1[k] + 4 * p2[k] - p3[k]) * t2 +
                       (-p0[k] + 3 * p1[k] - 3 * p2[k] + p3[k]) * t3)
                for k in (0, 1)))
    return pts


def clipped_ellipse(spans, cx, cy, rx, ry, col, a):
    cx, cy, rx, ry = S(cx), S(cy), S(rx), S(ry)
    for y in range(int(cy - ry), int(cy + ry) + 1):
        if y not in spans:
            continue
        t = (y - cy) / ry
        if abs(t) > 1:
            continue
        dx = rx * math.sqrt(1 - t * t)
        x0 = max(spans[y][0], cx - dx)
        x1 = min(spans[y][1], cx + dx)
        if x1 > x0:
            _span_a(y, x0, x1, col, a)


def loaf():
    # THE JOKE, in one silhouette: a noble sourdough that grew a whole
    # extra shoulder on its right side and leans like it means it.
    # left end slumps low, right end rears up in one huge proud shoulder:
    # the whole loaf visibly leans, and he holds it like a trophy anyway
    ctrl = [(302, 736), (330, 668), (428, 640), (528, 644),
            (614, 578), (706, 566), (756, 646), (744, 752),
            (656, 830), (500, 858), (372, 846), (296, 796)]
    outline = smooth_closed(ctrl)
    cx, cy = 520, 716
    big = [(cx + (x - cx) * 1.028, cy + (y - cy) * 1.04) for x, y in outline]
    polygon(big, (110, 62, 26))
    spans = poly_spans(outline)
    ys = sorted(spans)
    top, bot = ys[0], ys[-1]
    for y in ys:
        t = (y - top) / max(1, bot - top)
        col = lerp(CRUST_L, CRUST, min(1.0, t * 1.6)) if t < 0.62 \
            else lerp(CRUST, CRUST_D, (t - 0.62) / 0.38)
        _span(y, spans[y][0], spans[y][1], col)
    # baked sheen on the big shoulder, shade low on the left
    clipped_ellipse(spans, 652, 632, 140, 80, (255, 206, 130), 0.55)
    clipped_ellipse(spans, 420, 668, 120, 56, (255, 220, 160), 0.4)
    clipped_ellipse(spans, 470, 830, 240, 62, (120, 64, 24), 0.35)
    clipped_ellipse(spans, 724, 760, 70, 110, (120, 64, 24), 0.28)
    # proud scoring slashes that climb toward the tall side
    for (x0, y0, x1, y1) in ((388, 700, 462, 676), (512, 678, 592, 646),
                             (632, 640, 700, 618)):
        capsule(x0, y0 + 4, x1, y1 + 4, 11, CRUST_D, 0.5)
        capsule(x0, y0, x1, y1, 10, CRUMB)
        capsule(x0 + 10, y0 - 2, x1 - 10, y1 - 2, 4, (255, 240, 205))
    # rustic cracks + a dusting of flour across the crown
    arc(420, 742, 66, 30, 200, 320, 4, CRUST_D, 0.5)
    arc(640, 724, 58, 34, 215, 330, 4, CRUST_D, 0.45)
    flour_dust([(452, 656, 22, 2.9), (600, 606, 18, 5.2), (700, 640, 13, 1.1)])
    return spans


def hands():
    # cream mittens gripping the loaf's sides, thumbs up front
    for hx, hy, flip in ((302, 766, 1), (728, 688, -1)):
        ellipse(hx, hy, 52, 46, INK)
        ellipse(hx, hy, 43, 37, FACE)
        ellipse(hx + flip * 34, hy - 26, 24, 20, INK)
        ellipse(hx + flip * 34, hy - 26, 17, 14, FACE)
        arc(hx - flip * 6, hy - 6, 26, 22, 200, 330, 4, (214, 196, 170))
        arc(hx - flip * 2, hy + 12, 26, 20, 205, 325, 4, (214, 196, 170))
    flour_dust([(302, 750, 12, 3.3), (716, 672, 11, 0.4)])


def steam_and_sparkles():
    # gentle steam curls escaping either side of his head
    for bx, sway in ((262, 26), (772, -26)):
        prev = None
        for i in range(41):
            t = i / 40
            p = (bx + sway * math.sin(t * 5.2), 596 - t * 196)
            if prev is not None:
                capsule(prev[0], prev[1], p[0], p[1],
                        8 - 3.5 * t, STEAM, 0.72 * math.sin(math.pi * t))
            prev = p
    # three modest sparkles: fresh from the oven, no clutter
    for cx, cy, r in ((196, 318, 26), (836, 286, 30), (852, 512, 20)):
        pts = []
        for k in range(8):
            ang = math.pi / 4 * k
            rad = r if k % 2 == 0 else r * 0.32
            pts.append((cx + rad * math.cos(ang), cy + rad * math.sin(ang)))
        polygon(pts, (246, 190, 84))
        ellipse(cx, cy, 5, 5, (255, 232, 170))
    # flour footprints of a hard morning's work
    flour_dust([(238, 896, 20, 2.0), (792, 884, 24, 4.4), (664, 928, 15, 1.6)])


# ---------------------------------------------------------------- output
def downsample():
    """Box-downsample the supersampled canvas to OUT x OUT RGB rows."""
    rows = []
    for y in range(OUT):
        row = bytearray(OUT * 3)
        for x in range(OUT):
            r = g = b = 0
            for dy in range(SS):
                base = ((y * SS + dy) * W + x * SS) * 3
                for dx in range(SS):
                    i = base + dx * 3
                    r += px[i]
                    g += px[i + 1]
                    b += px[i + 2]
            n = SS * SS
            o = x * 3
            row[o], row[o + 1], row[o + 2] = r // n, g // n, b // n
        rows.append(bytes(row))
    return rows


def write_png(path, rows):
    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    raw = b"".join(b"\x00" + row for row in rows)
    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", OUT, OUT, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(raw, 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


def main():
    background()
    robot_body()
    robot_head()
    chef_hat()
    # flour all over the little baker, before the loaf covers his front
    flour_dust([(386, 536, 17, 5.6), (646, 530, 14, 2.7), (282, 640, 13, 0.9),
                (756, 626, 12, 3.8)])
    loaf()
    hands()
    steam_and_sparkles()
    rows = downsample()
    here = os.path.dirname(os.path.abspath(__file__))
    target = "/output/entry.png" if os.path.isdir("/output") \
        else os.path.join(here, "entry.png")
    size = write_png(target, rows)
    print("wrote %s (%dx%d, %d bytes)" % (target, OUT, OUT, size))


if __name__ == "__main__":
    main()
