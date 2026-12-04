#!/usr/bin/env python3
"""Render the intro videos for the Neon Foundry wallpapers.

Omarchy plays backgrounds/intros/<name>.mp4 once when the session starts, and
when the theme or that wallpaper is chosen, then hands over to the still
backgrounds/<name>.png. Each intro here is one of the unlock screen's scenes
played out on its own wallpaper, and every character finishes exactly where
the wallpaper has it, so the hand-over shows no jump:

    02-abduction   the saucer drifts in, beam down, a beetle rising in it
    03-crew        the nine walk to their posts
    05-patrol      the snake comes out of the wormhole
    06-off-shift   the cat walks in and sits, the lamb grazes, the devil ambles

    python3 -I tools/gen_intros.py [--out DIR] [--size WxH] [--seed N] [--only NAMES]

--size and --seed must be the ones the wallpapers were generated with, since
the layout and every random detail are drawn again from them. The frames are
drawn here; ffmpeg lays on the vignette and the caption, the two passes
gen_backgrounds.py makes last, and encodes H.264.
"""

import argparse
import math
import multiprocessing
import os
import random
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import gen_backgrounds as G
import sprites as S
from canvas import Canvas, hex_rgb

FPS = 60
DURATION = 6.0     # Omarchy asks for five to seven seconds
SETTLE = 5.2       # every motion has finished by here; the rest is the still


# --- timing ----------------------------------------------------------------
def clamp01(p):
    return 0.0 if p < 0 else 1.0 if p > 1 else p


def ease_out(p):
    p = clamp01(p)
    return 1 - (1 - p) * (1 - p)


def ease_in_out(p):
    p = clamp01(p)
    return 2 * p * p if p < 0.5 else 1 - (-2 * p + 2) ** 2 / 2


def steps_left(t, end, interval):
    """How many frame changes of a sprite cycle are still to come before `end`.

    Counting back from the end is what lands every cycle on the frame the
    still shows: frame = still's frame - steps_left(...).
    """
    return 0 if t >= end else math.ceil((end - t) / interval)


# --- drawing ---------------------------------------------------------------
def disc(c, cx, cy, radius, color, alpha):
    """Canvas.disc with the per-pixel call inlined: the same pixels, faster.

    The intros draw a dozen of these per frame where a wallpaper draws them
    once, and px() is most of the cost.
    """
    r, g, b = hex_rgb(color) if isinstance(color, str) else color
    buf, w, h = c.buf, c.w, c.h
    r2 = radius * radius
    x_lo, x_hi = max(0, int(cx - radius)), min(w - 1, int(cx + radius))
    for y in range(int(cy - radius), int(cy + radius) + 1):
        if y < 0 or y >= h:
            continue
        dy = y - cy
        row = y * w
        for x in range(x_lo, x_hi + 1):
            dx = x - cx
            d2 = dx * dx + dy * dy
            if d2 > r2:
                continue
            fall = 1.0 - (d2 / r2)
            a = alpha * fall * fall
            i = (row + x) * 3
            buf[i] = int(buf[i] * (1 - a) + r * a)
            buf[i + 1] = int(buf[i + 1] * (1 - a) + g * a)
            buf[i + 2] = int(buf[i + 2] * (1 - a) + b * a)


def turned_sprite(c, matrix, cx, cy, angle, colormap, outline, size, alpha, outline_px):
    """An outlined sprite turned by `angle` degrees clockwise about (cx, cy).

    The unlock screen turns the lifted beetle smoothly; the wallpaper only
    ever shows it square to the grid. Each screen pixel is mapped back into
    the unturned sprite and takes the colour of the cell it lands on, so the
    pixels stay hard-edged at every angle.
    """
    rows, cols = len(matrix), len(matrix[0])
    sw, sh = cols * size, rows * size
    ca, sa = math.cos(math.radians(angle)), math.sin(math.radians(angle))
    reach = math.hypot(sw, sh) / 2 + outline_px + 1
    body = {ch: hex_rgb(colormap[ch]) for row in matrix for ch in row
            if ch != "." and colormap.get(ch)}
    rim = hex_rgb(outline)
    offsets = ((outline_px, 0), (-outline_px, 0), (0, outline_px), (0, -outline_px))

    def cell(u, v):
        if u < 0 or v < 0 or u >= sw or v >= sh:
            return None
        return body.get(matrix[int(v // size)][int(u // size)])

    for y in range(int(cy - reach), int(cy + reach) + 1):
        for x in range(int(cx - reach), int(cx + reach) + 1):
            dx, dy = x + 0.5 - cx, y + 0.5 - cy
            u = dx * ca + dy * sa + sw / 2
            v = -dx * sa + dy * ca + sh / 2
            col = cell(u, v)
            if col:
                c.px(x, y, col)
                continue
            # The rim is the sprite stamped four times at `alpha`, as
            # Canvas.outlined_sprite stamps it.
            n = sum(1 for ox, oy in offsets if cell(u - ox, v - oy))
            if n:
                c.px(x, y, rim, 1 - (1 - alpha) ** n)


def wormhole(c, cx, cy, scale, spins):
    """Canvas.wormhole with each ring's angle given rather than drawn from rng."""
    for ring in range(3):
        r = (5 + ring * 5) * scale
        n = int((6 + ring * 4) * max(1, scale / 2.0))
        for k in range(n):
            a = spins[ring] + (k * math.pi * 2) / n
            col = "#ff2e8b" if (k + ring) % 2 else "#31e5ff"
            c.rect(cx + r * math.cos(a) - scale, cy + r * math.sin(a) - scale,
                   3 * scale, 3 * scale, col, 0.9 - ring * 0.2)
    c.rect(cx - 3 * scale, cy - 3 * scale, 6 * scale, 6 * scale, "#050508")


# --- scenes ----------------------------------------------------------------
# Each scene repeats its gen_backgrounds.py counterpart line for line, with
# time added, and draws from the same rng in the same order. At t = SETTLE
# every offset is zero and every cycle is on the still's frame, so the last
# frame is the wallpaper.

class Scene:
    def plate(self, c):
        """Anything that never moves and is drawn before everything that does."""

    def draw(self, c, t):
        raise NotImplementedError


class Crew(Scene):
    """The unlock screen's crew walk their lane with the four-step walk; here
    each of the nine walks to the post the wallpaper has them at, at the
    unlock screen's pace, and takes up its pose there."""

    STEP = 0.130                                   # walk frame, as on the unlock screen
    ARRIVAL_ORDER = [3, 0, 6, 1, 8, 4, 2, 7, 5]    # who reaches their post when

    def __init__(self, w, h, rng):
        self.lanes = [G.snap(h * 0.32), G.snap(h * 0.54), G.snap(h * 0.76)]
        self.pile_x = G.snap(w * 0.70)
        self.workers = []
        sprite_w = 5 * G.W_PX
        for i in range(S.WORKERS):
            kind = i % 3
            mode = i % 4
            if mode == 0:
                pose = S.worker_frame(kind, i, working=True)
            elif mode == 3:
                pose = S.worker_frame(kind, 0, moving=False, idle_wipe=True)
            else:
                pose = S.worker_frame(kind, i, moving=True)
            hat = S.PALETTE[i % len(S.PALETTE)]
            tool = S.PALETTE[(i + 3) % len(S.PALETTE)]
            load = S.PALETTE[(i + 1) % len(S.PALETTE)] if mode == 1 else None
            self.workers.append({
                "i": i, "kind": kind, "pose": pose, "hat": hat,
                "colors": S.worker_colors(hat, tool, load),
                "lane": self.lanes[i // 3],
                "x": G.snap(w * (0.16 + 0.27 * (i % 3))),
                "flip": i % 3 == 1,
                # The unlock screen's walkers cross in 26-47 s.
                "speed": (w + 2 * sprite_w) / (26 + 5.2 * (i % 5)),
                "arrive": 2.4 + 0.35 * self.ARRIVAL_ORDER[i],
            })

    def draw(self, c, t):
        for wk in self.workers:
            left = max(0.0, wk["arrive"] - t)
            heading = -1 if wk["flip"] else 1
            x = wk["x"] - heading * round(wk["speed"] * left)
            if left > 0:
                step = wk["i"] - steps_left(t, wk["arrive"], self.STEP)
                frame = S.worker_frame(wk["kind"], step, moving=True)
            else:
                frame = wk["pose"]
            lane = wk["lane"]
            disc(c, x + 2 * G.W_PX, lane - 4 * G.W_PX, 165, wk["hat"], 0.06)
            c.sprite(frame, x, lane - 8 * G.W_PX, wk["colors"], G.W_PX, flip=wk["flip"])

        for k in range(5):
            c.rect(self.pile_x + k * G.PILE, self.lanes[1] - G.PILE, G.PILE - 3, G.PILE - 3,
                   S.PALETTE[k % len(S.PALETTE)], 0.85)


class Abduction(Scene):
    """The saucer drifts in with its beam down and its lights running, the
    beetle in the beam rises and turns as it goes up, and the rest bolt to
    where the wallpaper catches them."""

    ARRIVE = 4.4          # the saucer comes to a stop
    BOB = 2.5             # seconds per bob while it drifts
    LIGHTS = 0.260        # running lights step, as on the unlock screen
    RISE = (0.6, 5.0)     # the lifted beetle leaves the ground, reaches its place
    SCUTTLE = 0.090

    def __init__(self, w, h, rng):
        U, B = G.U_PX, G.B_PX
        self.ground = ground = G.snap(h * 0.76)
        self.ufo_x, self.ufo_y = ufo_x, ufo_y = G.snap(w * 0.50), G.snap(h * 0.14)
        self.ufo_w = ufo_w = len(S.UFO[0]) * U
        self.drift = w * 0.22
        self.bob = 2 * B

        self.beam_top, self.beam_bottom = beam_top, beam_bottom = ufo_y + 4 * U, ground
        self.beam = []                    # (x from the saucer's centre, y, colour, alpha)
        for y in range(beam_top, beam_bottom, 6):
            p = (y - beam_top) / max(1, beam_bottom - beam_top)
            half = int(ufo_w * 0.18 + ufo_w * 0.95 * p)
            for x in range(ufo_x - half, ufo_x + half, 12):
                if rng.random() < 0.6 - 0.3 * p:
                    col = S.LINK if (x // 12 + y // 6) % 2 else S.PALETTE[4]
                    self.beam.append((x - ufo_x, y, hex_rgb(col), (1 - p * 0.8) * 0.55))
        self.light_shift = rng.randrange(5)

        self.lifted = S.rot90(S.BUG_TWITCH)
        self.lifted_w = len(self.lifted[0]) * B
        self.lifted_y = beam_top + (beam_bottom - beam_top) // 3

        self.runners = []
        for i, (fx, fy, rotated) in enumerate((
            (0.13, 0.80, False), (0.27, 0.90, False), (0.73, 0.86, True), (0.87, 0.78, False),
        )):
            frames = [S.rot90(f) if rotated else f for f in S.BUG_RUN]
            pose = i % 3
            bug_w = len(S.BUG_RUN[0][0]) * B
            self.runners.append({
                "frames": frames, "pose": pose,
                "x": G.snap(w * fx), "y": G.snap(h * fy) - len(frames[pose]) * B,
                "colors": S.bug_colors(S.PALETTE[i % len(S.PALETTE)]),
                "flip": i >= 2,
                # Turned a quarter, a beetle runs down its grid line; otherwise
                # along it, the way it faces.
                "dir": (0, 1) if rotated else ((-1, 0) if i >= 2 else (1, 0)),
                "speed": (w + 2 * bug_w) / (14 + 3.5 * (i % 3)),
                # The second runs in from off-screen rather than starting on
                # the caption.
                "arrive": (3.4, 4.9, 4.6, 3.0)[i],
            })

    def draw(self, c, t):
        U, B = G.U_PX, G.B_PX
        p = ease_out(t / self.ARRIVE)
        ox = round(-self.drift * (1 - p))
        oy = round(self.bob * (1 - p) * math.sin(2 * math.pi * (t - self.ARRIVE) / self.BOB))
        ux, uy = self.ufo_x + ox, self.ufo_y + oy

        for dx, y, col, a in self.beam:
            c.rect(ux + dx, y + oy, 5, 5, col, a)
        disc(c, ux, (self.beam_top + self.beam_bottom) // 2 + oy, self.ufo_w * 1.3, S.LINK, 0.09)

        c.sprite(S.UFO, ux - self.ufo_w // 2, uy, {"D": S.LINK, "W": S.PALETTE[4], "#": S.UFO_HULL}, U)
        shift = self.light_shift - steps_left(t, self.ARRIVE, self.LIGHTS)
        for rx, ch in enumerate(S.UFO[3]):
            if ch == "L":
                c.rect(ux - self.ufo_w // 2 + rx * U, uy + 3 * U, U, U,
                       S.PALETTE[(rx // 2 + shift) % len(S.PALETTE)])
        disc(c, ux, uy + 2 * U, self.ufo_w * 0.7, S.LINK, 0.20)

        rise = ease_in_out((t - self.RISE[0]) / (self.RISE[1] - self.RISE[0]))
        colors = S.bug_colors(S.PALETTE[3])
        if rise >= 1 and ox == 0:
            c.outlined_sprite(self.lifted, self.ufo_x - self.lifted_w // 2, self.lifted_y,
                              colors, S.LINK, B, 0.5, outline_px=4)
        else:
            # From lying on the ground, square to it, to its place in the beam
            # turned a quarter: the centre moves, the sprite turns about it.
            low = self.ground - len(S.BUG_TWITCH) * B / 2
            high = self.lifted_y + len(self.lifted) * B / 2
            turned_sprite(c, S.BUG_TWITCH, ux, low + (high - low) * rise, 90 * rise,
                          colors, S.LINK, B, 0.5, 4)

        for r in self.runners:
            left = max(0.0, r["arrive"] - t)
            x = r["x"] - r["dir"][0] * round(r["speed"] * left)
            y = r["y"] - r["dir"][1] * round(r["speed"] * left)
            frame = r["frames"][(r["pose"] - steps_left(t, r["arrive"], self.SCUTTLE)) % 3]
            c.sprite(frame, x, y, r["colors"], B, flip=r["flip"])

        c.sprite(S.BUG_DEAD, G.snap(c.w * 0.40), self.ground - len(S.BUG_DEAD) * B,
                 S.bug_colors(S.PALETTE[1]), B)


class Patrol(Scene):
    """The snake comes the rest of the way out of the wormhole along the
    wallpaper's curve, tongue flicking, while the rings slow to a stop and the
    beetles get out of its way."""

    ARRIVE = 5.0
    OUT_AT_START = 0.5       # how much of the snake is already out
    TONGUE = 0.9
    RING_TURN = 2 * math.pi / 7    # radians a second, as on the unlock screen
    SCUTTLE = 0.095

    def __init__(self, w, h, rng):
        control = [(0.07, 0.56), (0.19, 0.72), (0.33, 0.67), (0.44, 0.47),
                   (0.56, 0.34), (0.69, 0.35), (0.80, 0.27)]
        self.coarse = coarse = [(fx * w, fy * h) for fx, fy in control]
        self.girth = 78
        body = G._resample(G._chaikin(coarse, 4), self.girth * 0.18)
        self.path = body                  # from the wormhole out to the head
        self.n = len(body)
        self.spins = [rng.random() * 6.28 for _ in range(3)]

        self.beetles = []
        for i in range(3):
            bug_w = len(S.BUG_RUN[0][0]) * G.B_PX
            self.beetles.append({
                "pose": i % 3, "x": G.snap(w * (0.46 + 0.17 * i)), "y": G.snap(h * 0.86),
                "colors": S.bug_colors(S.PALETTE[(i + 1) % len(S.PALETTE)]),
                "flip": i == 1,
                "speed": (w + 2 * bug_w) / (16 + 4.2 * (i % 2)),
                "arrive": (3.6, 4.4, 5.0)[i],
            })

    def draw(self, c, t):
        n, girth, path = self.n, self.girth, self.path
        start = self.OUT_AT_START * (n - 1)
        # The head glides between the path's samples rather than jumping a
        # sample at a time, and comes to rest on the last one.
        head = start + (n - 1 - start) * ease_out(t / self.ARRIVE)

        def at(k):
            i = min(int(k), n - 2)
            f = k - i
            (x0, y0), (x1, y1) = path[i], path[i + 1]
            return x0 + (x1 - x0) * f, y0 + (y1 - y0) * f

        # Tail first, so each blob is overlapped by the thicker one ahead of
        # it. Segment i sits i samples behind the head; what is still behind
        # the wormhole is not drawn.
        for i in range(n - 1, 0, -1):
            j = head - i
            if j < 0:
                continue
            bx, by = at(j)
            taper = 1 - (i / max(1, n - 1)) * 0.68
            size = max(3, round(girth * taper))
            col = "#8fbf00" if (i // 4) % 2 else S.PALETTE[0]
            c.rect(bx - size / 2, by - size / 2, size, size, col)

        hx, hy = at(head)
        hs = round(girth * 1.15)
        c.rect(hx - hs / 2, hy - hs / 2, hs, hs, S.PALETTE[0])

        ahead = at(max(0, head - min(8, n - 1)))
        vx, vy = hx - ahead[0], hy - ahead[1]
        mag = max(1e-6, (vx * vx + vy * vy) ** 0.5)
        dx, dy = vx / mag, vy / mag
        px_, py_ = -dy, dx
        k = girth / 8.0
        eye = max(3, round(2.0 * k))
        for side in (1, -1):
            c.rect(hx + dx * 1.5 * k + px_ * side * 2.2 * k - eye / 2,
                   hy + dy * 1.5 * k + py_ * side * 2.2 * k - eye / 2,
                   eye, eye, "#121215")

        if steps_left(t, self.ARRIVE, self.TONGUE) % 2 == 0:
            tx, ty = hx + dx * (hs / 2 + k * 0.4), hy + dy * (hs / 2 + k * 0.4)
            c.rect(tx - eye / 2, ty - eye / 2, eye, eye, "#ff2e8b")
            for fork in (1, -1):
                c.rect(tx + dx * 2.4 * k + px_ * fork * 1.7 * k - eye / 2,
                       ty + dy * 2.4 * k + py_ * fork * 1.7 * k - eye / 2,
                       eye, eye, "#ff2e8b")

        disc(c, hx, hy, 300, S.PALETTE[0], 0.09)

        # The rings turn in alternate directions, as on the unlock screen, at
        # its speed to begin with, and slow evenly to a stop at ARRIVE, on the
        # wallpaper's angles.
        left = max(0.0, self.ARRIVE - t)
        turned = self.RING_TURN * left * left / (2 * self.ARRIVE)
        spins = [s - (1 if ring % 2 == 0 else -1) * turned
                 for ring, s in enumerate(self.spins)]
        wormhole(c, self.coarse[0][0], self.coarse[0][1], 10.0, spins)

        for b in self.beetles:
            heading = -1 if b["flip"] else 1
            x = b["x"] - heading * round(b["speed"] * max(0.0, b["arrive"] - t))
            frame = S.BUG_RUN[(b["pose"] - steps_left(t, b["arrive"], self.SCUTTLE)) % 3]
            c.sprite(frame, x, b["y"], b["colors"], G.B_PX, flip=b["flip"])


class OffShift(Scene):
    """The unlock screen's menagerie on the off-shift wallpaper: the cat walks
    in and sits, its sparkles circling; the lamb grazes, breathing, motes
    circling over its back; the devil takes its slow walk, embers rising."""

    SIT = 3.2                       # the cat reaches its spot
    CAT_STEP, CAT_TAIL = 0.150, 0.900
    LAMB_STEP, BREATH = 0.700, 5.2
    DEVIL_STEP = 0.820
    ORBIT = 2 * math.pi / 9         # radians a second, as on the unlock screen
    EMBER_RISE = 48                 # pixels a second

    def __init__(self, w, h, rng):
        C, L, D = G.CAT_PX, G.LAMB_PX, G.DEVIL_PX
        self.ground = ground = G.snap(h * 0.68)

        self.cat_x = G.snap(w * 0.20)
        self.cat_cx, self.cat_cy = self.cat_x + 6 * C, ground - 4 * C
        self.cat_walk = self.cat_x + 12 * C + 10      # starts just off the left edge
        self.sparkles = []
        for k in range(10):
            a = k * 1.047 + rng.random()
            rx = 120 + rng.randrange(60)
            ry = 80 + rng.randrange(40)
            col = S.CAT_GOLD if k % 2 else S.CAT_HALO_HI
            self.sparkles.append((a, rx, ry, col, 0.5 + rng.random() * 0.5))

        self.lamb_x = G.snap(w * 0.50)
        self.lamb_cx, self.lamb_cy = self.lamb_x + 6 * L, ground - 5 * L
        lamb_w, lamb_h = len(S.LAMB_GRAZE[0][0]) * L, len(S.LAMB_GRAZE[0]) * L
        self.lamb_box = (self.lamb_x - 4, ground - 9 * L - 4, lamb_w + 8, lamb_h + 8)

        self.devil_x = G.snap(w * 0.80)
        self.sway = w * 0.03
        self.embers = []
        for e in range(26):
            ex = self.devil_x + rng.randrange(-70, 9 * D + 70)
            ey = ground - rng.randrange(0, 90)
            col = ("#f5c542", S.PALETTE[1], S.DEVIL_RED)[e % 3]
            self.embers.append((ex, ground - ey, col, 0.45 + rng.random() * 0.45))

    def plate(self, c):
        # The lamb never moves, and its aura is clear of everything that
        # does, so it can be laid down once.
        for ring in range(6):
            disc(c, self.lamb_cx, self.lamb_cy, 160 + ring * 26,
                 S.LAMB_AURA if ring % 2 else S.LAMB_WOOL, 0.03)

    def draw(self, c, t):
        C, L, D = G.CAT_PX, G.LAMB_PX, G.DEVIL_PX
        ground = self.ground

        # --- the cat
        walking = t < self.SIT
        ox = -round(self.cat_walk * (self.SIT - t) / self.SIT) if walking else 0
        cx = self.cat_cx + ox
        for ring in range(6):
            disc(c, cx, self.cat_cy, 150 + ring * 26,
                 S.CAT_GOLD if ring % 2 else S.CAT_HALO_HI, 0.035)
        if walking:
            frame = S.CAT_WALK[-steps_left(t, self.SIT, self.CAT_STEP) % 2]
        else:
            frame = S.CAT_SIT[-steps_left(t, SETTLE, self.CAT_TAIL) % 2]
        c.outlined_sprite(frame, self.cat_x + ox, ground - 7 * C,
                          S.CAT_COLORS, S.CAT_GOLD, C, 1.0, outline_px=5)
        turn = 1.4 * self.ORBIT * (SETTLE - t)
        for a, rx, ry, col, alpha in self.sparkles:
            c.rect(cx + math.cos(a - turn) * rx, self.cat_cy + math.sin(a - turn) * ry,
                   5, 5, col, alpha)

        # --- the lamb, breathing: the unlock screen fades it between 80% and
        # full, and it is full on the wallpaper.
        breath = 0.8 + 0.2 * (1 + math.cos(2 * math.pi * (t - SETTLE) / self.BREATH)) / 2
        frame = S.LAMB_GRAZE[-steps_left(t, SETTLE, self.LAMB_STEP) % 2]
        bx, by, bw, bh = self.lamb_box
        before = [bytes(c.buf[((by + y) * c.w + bx) * 3:((by + y) * c.w + bx + bw) * 3])
                  for y in range(bh)] if breath < 1 else None
        c.outlined_sprite(frame, self.lamb_x, ground - 9 * L,
                          S.LAMB_COLORS, S.LAMB_AURA, L, 0.7, outline_px=4)
        if before:
            for y, old in enumerate(before):
                i = ((by + y) * c.w + bx) * 3
                for j in range(len(old)):
                    c.buf[i + j] = int(old[j] * (1 - breath) + c.buf[i + j] * breath)
        turn = self.ORBIT * (SETTLE - t)
        for k in range(5):
            a = (k * math.pi * 2) / 5 + 0.4 - turn
            c.rect(self.lamb_cx + math.cos(a) * 150, self.lamb_cy - 110 + math.sin(a) * 50, 5, 5,
                   S.LAMB_AURA if k % 2 else S.LAMB_WOOL, 0.75)

        # --- the devil: a slow walk left that comes to rest where it stands
        ox = round(self.sway * (1 - math.cos(0.4 * self.ORBIT * (SETTLE - t))))
        dx = self.devil_x + ox
        disc(c, dx + 4 * D, ground - 5 * D, 300, S.DEVIL_RED, 0.055)
        frame = S.DEVIL[-steps_left(t, SETTLE, self.DEVIL_STEP) % 2]
        c.outlined_sprite(frame, dx, ground - 12 * D, S.DEVIL_COLORS,
                          S.DEVIL_DARK, D, 0.8, flip=True, outline_px=5)
        rise = self.EMBER_RISE * (SETTLE - t)
        for ex, height, col, alpha in self.embers:
            c.rect(ex + ox, ground - (height - rise) % 90, 5, 5, col, alpha)


INTROS = {
    "02-abduction": Abduction,
    "03-crew": Crew,
    "05-patrol": Patrol,
    "06-off-shift": OffShift,
}


# --- rendering -------------------------------------------------------------
_job = {}


def _render(t):
    """One frame, as raw RGB. Runs in the worker processes."""
    c = Canvas.__new__(Canvas)
    c.w, c.h = _job["w"], _job["h"]
    c.buf = bytearray(_job["plate"])
    _job["scene"].draw(c, t)
    return bytes(c.buf)


def overlays(w, h, title, subtitle, tmp):
    """The two passes gen_backgrounds.py makes after the scene: the vignette,
    as a mask to multiply by, and the caption, on a transparent layer."""
    mask = Canvas(w, h, "#ffffff")
    mask.vignette(0.5)
    mask_path = os.path.join(tmp, "vignette.png")
    mask.write_png(mask_path)

    caption_path = os.path.join(tmp, "caption.png")
    subprocess.run(["magick", "-size", f"{w}x{h}", "xc:none", caption_path], check=True)
    subprocess.run(G.caption_args(caption_path, w, h, title, subtitle),
                   check=True, capture_output=True)
    return mask_path, caption_path


def encode(path, w, h, mask, caption):
    return subprocess.Popen([
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", str(FPS), "-i", "pipe:0",
        "-loop", "1", "-framerate", str(FPS), "-i", mask,
        "-loop", "1", "-framerate", str(FPS), "-i", caption,
        "-filter_complex",
        "[0:v]format=gbrp[f];[1:v]format=gbrp[m];"
        "[f][m]blend=all_mode=multiply:shortest=1[v];"
        "[v][2:v]overlay=shortest=1:format=gbrp,"
        "scale=out_color_matrix=bt709:out_range=tv:flags=accurate_rnd+full_chroma_int,"
        "format=yuv420p,"
        "setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709:range=tv[out]",
        "-map", "[out]", "-an",
        "-c:v", "libx264", "-preset", "slow", "-crf", "16", "-tune", "animation",
        "-movflags", "+faststart",
        path,
    ], stdin=subprocess.PIPE)


def main():
    ap = argparse.ArgumentParser()
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    ap.add_argument("--out", default=G.default_out(here, os.path.join("backgrounds", "intros")),
                    help="defaults to the installed theme's backgrounds/intros/")
    ap.add_argument("--size", default="2880x1800", help="the wallpapers' size")
    ap.add_argument("--seed", type=int, default=20261012, help="the wallpapers' seed")
    ap.add_argument("--only", default=None, help="comma-separated scene names")
    args = ap.parse_args()

    w, h = (int(v) for v in args.size.lower().split("x"))
    os.makedirs(args.out, exist_ok=True)
    wanted = args.only.split(",") if args.only else None
    frames = round(DURATION * FPS)
    moving = math.ceil(SETTLE * FPS) + 1          # frames up to and including the still

    for index, (name, _, title, subtitle) in enumerate(G.SCENES):
        if name not in INTROS or (wanted and name not in wanted):
            continue
        rng = random.Random(args.seed + index * 7919)   # as gen_backgrounds.py seeds it
        scene = INTROS[name](w, h, rng)
        plate = G.base(w, h)
        scene.plate(plate)
        _job.update(scene=scene, plate=bytes(plate.buf), w=w, h=h)

        path = os.path.join(args.out, f"{name}.mp4")
        with tempfile.TemporaryDirectory() as tmp:
            mask, caption = overlays(w, h, title, subtitle, tmp)
            ff = encode(path, w, h, mask, caption)
            times = [min(k / FPS, SETTLE) for k in range(moving)]
            with multiprocessing.get_context("fork").Pool() as pool:
                last = None
                for last in pool.imap(_render, times):
                    ff.stdin.write(last)
            for _ in range(frames - moving):
                ff.stdin.write(last)
            ff.stdin.close()
            if ff.wait() != 0:
                sys.exit(f"gen_intros: ffmpeg failed on {name}")
        print(f"  intros/{name}.mp4  {os.path.getsize(path) // 1024} KiB")


if __name__ == "__main__":
    main()
