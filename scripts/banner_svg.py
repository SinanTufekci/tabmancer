"""docs/banner.svg: the banner of the README and the GitHub profile, 1720x340 (the height of a row of the
profile's two-column project table at full width): Bit arriving from the far distance by jetpack with
flames and smoke, landing with squash & dust, running through its signature moves on the floor ledge,
then igniting its jetpack, blasting off into a 360-degree aerial loop-de-loop, and streaking away into
the distance before seamlessly looping back in — beside a Look 2 desktop Sessions card (Claude Code,
Antigravity and Codex), a live mini Teams graph with flying message comets, and a 14-day token chart.

usage: uv run python scripts/banner_svg.py [out.svg]"""

from __future__ import annotations

import base64
import dataclasses
import math
import sys
from pathlib import Path

import bit_sprites

from tabmancer import bitart, bitmoves, card
from tabmancer.mascot import FPS, GREEN, Mascot

W, H = 1720, 340
ACCENT = (217, 119, 87)
MONO = "ui-monospace, 'Cascadia Mono', 'SF Mono', Menlo, Consolas, monospace"
SANS = "'Segoe UI', system-ui, -apple-system, 'Helvetica Neue', Arial, sans-serif"

CELL = bitart.WT_CELL  # 110x78 sprite frame
FRAME_W, FRAME_H = bitart.size(CELL)
BASE_SCALE = 2.4
ANCHOR_X, ANCHOR_Y = 55.0, 42.0  # sprite-space pivot for smooth perspective scaling
LEDGE_Y = 268.0
STAGE_Y = LEDGE_Y - (76.0 - ANCHOR_Y) * BASE_SCALE  # center y when feet rest on LEDGE_Y
HOME_X = 198.0

# Jetpack pixel-art colours (matching desktop/bitpet.py)
JET_OUTLINE: bitart.Colour = (18, 22, 30)
JET_METAL: bitart.Colour = (138, 149, 164)
JET_SHINE: bitart.Colour = (220, 229, 240)
JET_BELL: bitart.Colour = (64, 72, 86)
FLAME_OUTER: bitart.Colour = (255, 128, 56)
FLAME_MID: bitart.Colour = (255, 224, 118)
FLAME_CORE: bitart.Colour = (230, 250, 255)


def hexc(c: tuple[int, int, int]) -> str:
    return f"#{c[0]:02x}{c[1]:02x}{c[2]:02x}"


def _inv_affine(m: tuple[float, float, float, float, float, float], u: float, v: float) -> tuple[float, float]:
    ax, bx, cx, ay, by, cy = m
    det = ax * by - bx * ay
    du, dv = u - cx, v - cy
    return (by * du - bx * dv) / det, (-ay * du + ax * dv) / det


def _fill_poly_bg(rows: list[bytearray], pts: list[tuple[float, float]], col_idx: int, w: int, h: int) -> None:
    """Fill a convex/simple polygon ONLY into empty (0) pixels so the jetpack stays behind Bit."""
    ys = [p[1] for p in pts]
    y0 = max(0, math.floor(min(ys)))
    y1 = min(h - 1, math.ceil(max(ys)))
    n = len(pts)
    for y in range(y0, y1 + 1):
        py = y + 0.5
        xs: list[float] = []
        for i in range(n):
            x_a, y_a = pts[i]
            x_b, y_b = pts[(i + 1) % n]
            if (y_a <= py < y_b) or (y_b <= py < y_a):
                t = (py - y_a) / (y_b - y_a)
                xs.append(x_a + t * (x_b - x_a))
        xs.sort()
        row = rows[y]
        for k in range(0, len(xs) - 1, 2):
            xa = max(0, math.ceil(xs[k] - 0.5))
            xb = min(w - 1, math.floor(xs[k + 1] - 0.5))
            for x in range(xa, xb + 1):
                if row[x] == 0:
                    row[x] = col_idx


def _paint_jetpack_pixels(palette: list[bitart.Colour | None], rows: list[bytearray],
                          pose: bitart.Pose, jetpack: tuple[float, int, int]) -> None:
    """Rasterize crisp pixel-art twin-nozzle jetpack pods & flickering 3-layer flames behind Bit."""
    thrust, phase_i, direction = jetpack
    h, w = len(rows), len(rows[0])
    index = {c: i for i, c in enumerate(palette)}

    def idx(colour: bitart.Colour) -> int:
        n = index.get(colour)
        if n is None:
            n = index[colour] = len(palette)
            palette.append(colour)
        return n

    space = bitart._Space(pose, CELL)
    lean_rad = math.radians(pose.lean)
    down_x, down_y = -math.sin(lean_rad), math.cos(lean_rad)
    right_x, right_y = math.cos(lean_rad), math.sin(lean_rad)
    bx_off, _ = space.turned(0.0, -18.0)
    pack_cx, pack_cy = _inv_affine(space._body, 55.0 + bx_off, 64.5)

    scale_x = FRAME_W / 132.0  # proportions relative to desktop 2x sprite
    pod_offsets = (-14.0 * scale_x, 14.0 * scale_x) if abs(pose.turn % 360) < 10 else (
        -13.0 * scale_x * direction, -3.5 * scale_x * direction
    )
    phase = phase_i * 1.4
    nozzles: list[tuple[float, float]] = []

    def local_rect(px: float, py: float, x0: float, y0: float, x1: float, y1: float) -> list[tuple[float, float]]:
        return [
            (px + right_x * x0 + down_x * y0, py + right_y * x0 + down_y * y0),
            (px + right_x * x1 + down_x * y0, py + right_y * x1 + down_y * y0),
            (px + right_x * x1 + down_x * y1, py + right_y * x1 + down_y * y1),
            (px + right_x * x0 + down_x * y1, py + right_y * x0 + down_y * y1),
        ]

    # Draw nozzles/pods first into background, then flames behind/under them
    c_out = idx(JET_OUTLINE)
    c_met = idx(JET_METAL)
    c_shn = idx(JET_SHINE)
    c_acc = idx(ACCENT)
    c_bel = idx(JET_BELL)
    for off in pod_offsets:
        px, py = pack_cx + right_x * off, pack_cy + right_y * off
        # Paint inner details before outline so inner colours win in empty pixels (back-to-front fill on 0s)
        _fill_poly_bg(rows, local_rect(px, py, -3.0, -1.6, 3.0, 0.8), c_acc, w, h)
        _fill_poly_bg(rows, local_rect(px, py, -2.6, -5.4, -1.0, 3.4), c_shn, w, h)
        _fill_poly_bg(rows, local_rect(px, py, -3.6, -6.2, 3.6, 4.8), c_met, w, h)
        _fill_poly_bg(rows, local_rect(px, py, -4.4, -7.0, 4.4, 5.6), c_out, w, h)
        bell = [
            (px + right_x * -2.2 + down_x * 4.8, py + right_y * -2.2 + down_y * 4.8),
            (px + right_x * 2.2 + down_x * 4.8, py + right_y * 2.2 + down_y * 4.8),
            (px + right_x * 3.5 + down_x * 7.8, py + right_y * 3.5 + down_y * 7.8),
            (px + right_x * -3.5 + down_x * 7.8, py + right_y * -3.5 + down_y * 7.8),
        ]
        _fill_poly_bg(rows, bell, c_bel, w, h)
        nozzles.append((px + down_x * 7.6, py + down_y * 7.6))

    if thrust > 0.05:
        c_core = idx(FLAME_CORE)
        c_mid = idx(FLAME_MID)
        c_outer = idx(FLAME_OUTER)
        for i, (nx, ny) in enumerate(nozzles):
            flicker = 0.84 + 0.24 * math.sin(phase * 3.1 + i * 2.1)
            flen = (9.5 + 11.5 * thrust) * flicker
            fw = (3.2 + 1.9 * thrust) * (0.92 + 0.1 * math.cos(phase * 2.3 + i))
            sway = math.sin(phase * 4.0 + i) * 1.2
            # Paint hot core first, then mid yellow, then outer orange (since _fill_poly_bg writes only on 0)
            cw = fw * 0.38
            core = [
                (nx - right_x * cw, ny - right_y * cw),
                (nx + right_x * cw, ny + right_y * cw),
                (nx + down_x * (flen * 0.42), ny + down_y * (flen * 0.42)),
            ]
            _fill_poly_bg(rows, core, c_core, w, h)
            mw = fw * 0.66
            mid = [
                (nx - right_x * mw, ny - right_y * mw),
                (nx + right_x * mw, ny + right_y * mw),
                (nx + down_x * (flen * 0.72) + right_x * (sway * 0.5),
                 ny + down_y * (flen * 0.72) + right_y * (sway * 0.5)),
            ]
            _fill_poly_bg(rows, mid, c_mid, w, h)
            outer = [
                (nx - right_x * fw, ny - right_y * fw),
                (nx + right_x * fw, ny + right_y * fw),
                (nx + down_x * flen + right_x * sway, ny + down_y * flen + right_y * sway),
            ]
            _fill_poly_bg(rows, outer, c_outer, w, h)


@dataclasses.dataclass
class KeyStep:
    frame: bitart.Frame
    jetpack: tuple[float, int, int] | None
    x: float
    y: float
    scale: float
    opacity: float = 1.0


def _catmull(p0: float, p1: float, p2: float, p3: float, t: float) -> float:
    t2, t3 = t * t, t * t * t
    return 0.5 * (
        2 * p1
        + (-p0 + p2) * t
        + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t2
        + (-p0 + 3 * p1 - 3 * p2 + p3) * t3
    )


def _sample_spline(pts: list[tuple[float, float, float]], u: float) -> tuple[float, float, float]:
    """Smooth Catmull-Rom interpolation across (x, y, scale) control points for u in [0, 1]."""
    n = len(pts) - 1
    seg_f = max(0.0, min(float(n) - 1e-6, u * n))
    i = int(seg_f)
    t = seg_f - i
    p0 = pts[max(0, i - 1)]
    p1 = pts[i]
    p2 = pts[min(n, i + 1)]
    p3 = pts[min(n, i + 2)]
    return (
        _catmull(p0[0], p1[0], p2[0], p3[0], t),
        _catmull(p0[1], p1[1], p2[1], p3[1], t),
        max(0.10, _catmull(p0[2], p1[2], p2[2], p3[2], t)),
    )


def _jet_cruise_pose(direc: int, beat: int, *, eyes: str = "happy", lean: float = 18.0,
                     turn: float | None = None, lift: float = 10.0) -> bitart.Pose:
    bob = math.sin((beat % 8) * (math.pi / 4.0))
    return bitmoves.steady(bitart.themed(bitart.Pose(
        lift=lift + bob * 1.1,
        squash=1.05,
        turn=direc * 28.0 if turn is None else turn,
        lean=direc * lean,
        tilt=-direc * 6.0,
        tucked=False,
        left_foot=3.0 + bob * 0.8,
        right_foot=1.8 - bob * 0.8,
        left=bitart.Arm("hang", 32 - direc * 8),
        right=bitart.Arm("hang", 32 + direc * 8),
        eyes=eyes,
        look=(direc * 3.0, -0.5),
        antenna=-direc * (22.0 + bob * 3.0),
        beacon=1.0,
        chest=0.95,
    ), ACCENT))


def _choreograph() -> tuple[list[KeyStep], list[tuple[int, float, float, float, bool]]]:
    """Build the full seamless 29.6s banner loop:
    1) Jetpack swoop fly-in from the far distance + retro brake + landing squash
    2) On-stage showcase (wave, walk, laptop, think, idea, cheer, walk back, dance, look up)
    3) Crouch ignition + blast-off + 360-degree aerial loop-de-loop + fly-away shrinking into distance
    4) Brief empty-sky anticipation beat -> seamlessly loops back to fly-in!

    Returns (steps, puff_events) where puff_events are (frame_idx, world_x, world_y, scale, is_spark)."""
    steps: list[KeyStep] = []
    puffs: list[tuple[int, float, float, float, bool]] = []

    def add_puff(frame_i: int, x: float, y: float, sc: float, direc: int, spark: bool = False) -> None:
        puffs.append((frame_i, x - direc * 22.0 * sc, y + 48.0 * sc, sc, spark))

    # --- 1. JETPACK FLY-IN FROM FAR DISTANCE (0.0s .. 3.4s = 68 frames) ---
    in_pts = [
        (34.0, 40.0, 0.16),
        (78.0, 58.0, 0.34),
        (164.0, 108.0, 0.62),
        (244.0, 88.0, 0.84),
        (210.0, 134.0, 0.96),
        (HOME_X, STAGE_Y, 1.00),
    ]
    fly_in_n = 58
    for i in range(fly_in_n):
        u = i / max(1, fly_in_n - 1)
        x, y, sc = _sample_spline(in_pts, bitmoves.ease(u))
        opacity = min(1.0, i / 5.0)
        if u < 0.72:
            direc = 1
            eyes = "star" if (i // 8) % 2 == 0 else "happy"
            pose = _jet_cruise_pose(direc, i, eyes=eyes, lean=18.0)
            thrust = 1.05
        else:
            # Retro-thruster flare & landing brake over the ledge
            direc = -1
            pose = bitmoves.steady(bitart.themed(bitart.Pose(
                lift=5.5,
                squash=1.03,
                turn=10.0,
                lean=-10.0,
                tilt=4.0,
                left_foot=1.5,
                right_foot=0.5,
                left=bitart.Arm("hang", 36),
                right=bitart.Arm("hang", 36),
                eyes="wide",
                look=(0.0, 2.0),
                antenna=14.0,
                beacon=1.0,
                chest=1.0,
            ), ACCENT))
            thrust = 0.95
        effs: list[bitart.Effect] = []
        if u < 0.68 and i % 6 == 0:
            effs.append(bitart.Effect("spark", 32, 32, size=0.85))
        if i % 4 == 0 and i >= 3:
            add_puff(len(steps), x, y, sc, 1 if u < 0.72 else -1, spark=(i % 8 == 0))
        steps.append(KeyStep(bitart.Frame(pose, effs), (thrust, i % 4, 1 if u < 0.72 else -1), x, y, sc, opacity))

    # Landing squash-and-rebound with twin dust puffs (8 frames = 0.4s)
    land_n = 8
    for i in range(land_n):
        t = i / max(1, land_n - 1)
        sq = 0.84 + 0.21 * bitmoves.ease(t / 0.55) if t < 0.55 else 1.05 - 0.05 * bitmoves.ease((t - 0.55) / 0.45)
        dip = 2.2 * max(0.0, 1.0 - t * 2.2)
        pose = bitmoves.steady(bitart.themed(bitart.Pose(
            squash=sq, head_y=dip, antenna=math.sin(t * 2.0 * math.pi) * 8.0, beacon=0.85,
        ), ACCENT))
        effs = []
        if i < 4:
            spread = 11.0 + i * 3.0
            effs.extend((
                bitart.Effect("dust", 55 - spread, 76, size=0.9 - i * 0.18, alpha=0.85 - i * 0.18),
                bitart.Effect("dust", 55 + spread, 76, size=0.9 - i * 0.18, alpha=0.85 - i * 0.18),
            ))
        steps.append(KeyStep(bitart.Frame(pose, effs), None, HOME_X, STAGE_Y, 1.0, 1.0))

    # --- 2. ON-STAGE SHOWCASE (3.3s .. 20.6s = ~346 frames) ---
    bit = Mascot(seed=7, accent=hexc(ACCENT), fine=True)
    stage_moves = [
        bit_sprites.Move("wave", 32, eyes="happy"),
        bit_sprites.Move("idle", 18),
        bit_sprites.Move("walk", 24, direction=1),
        bit_sprites.Move("work", 58),
        bit_sprites.Move("think", 28),
        bit_sprites.Move("idea", 24),
        bit_sprites.Move("cheer", 34, jumps=2, eyes="happy", burst=True),
        bit_sprites.Move("walk", 24, direction=-1),
        bit_sprites.Move("dance", 44, eyes="happy", burst=True),
        bit_sprites.Move("idle", 18),
        bit_sprites.Move("look", 18, eyes="up"),
    ]
    base_x = bit.x
    for move in stage_moves:
        bit.start(move.action, 10**6)
        if move.direction:
            bit.direction = move.direction
        bit.jumps_left = move.jumps
        if move.eyes:
            bit.look(move.eyes, move.frames)
        if move.burst:
            bit.burst([GREEN, hexc(ACCENT), "#ffffff", "#7ee0a1"], 14)
        for _ in range(move.frames):
            bit.advance(200)
            dx_px = (bit.x - base_x) / 2.0 * CELL[0] * BASE_SCALE
            frame = bit.hires(0, 0, CELL)
            pose = frame.pose
            # Add Bit v2 3/4 walk turn on stage walks!
            if move.action == "walk":
                pose = bitmoves.steady(dataclasses.replace(pose, turn=move.direction * 24.0))
            steps.append(KeyStep(bitart.Frame(pose, list(frame.effects)), None, HOME_X + dx_px, STAGE_Y, 1.0, 1.0))
    pad_x = steps[-1].x

    # --- 3. CROUCH IGNITION + BLAST-OFF + 360° LOOP-DE-LOOP + DISTANT FLY-AWAY ---
    # 3a. Crouch ignition on pad (14 frames = 0.7s)
    for i in range(14):
        pose = bitmoves.steady(bitart.themed(bitart.Pose(
            lift=1.5,
            squash=0.86,
            head_y=1.8,
            turn=16.0,
            lean=6.0,
            left=bitart.Arm("hang", 26),
            right=bitart.Arm("hang", 26),
            eyes="focused",
            look=(2.5, -1.8),
            antenna=-12.0,
            beacon=1.0,
            chest=1.0,
        ), ACCENT))
        effs = [bitart.Effect("dust", 41, 76, 0.85, 0.8), bitart.Effect("dust", 69, 76, 0.85, 0.8)] if i % 2 == 0 else []
        if i % 3 == 0:
            add_puff(len(steps), pad_x, STAGE_Y, 1.0, 1, spark=(i % 6 == 0))
        steps.append(KeyStep(bitart.Frame(pose, effs), (0.75 + 0.03 * i, i % 4, 1), pad_x, STAGE_Y, 1.0, 1.0))

    # 3b. Blast-off swoop up-right + 360° aerial loop-de-loop + streak away into far distance (126 frames = 6.3s)
    out_pts = [
        (pad_x, STAGE_Y, 1.00),       # pad lift-off
        (294.0, 134.0, 0.84),         # blast-off climb right
        (286.0, 84.0, 0.72),          # top-right of loop
        (206.0, 76.0, 0.64),          # top-left of loop (mid-spin!)
        (194.0, 122.0, 0.58),         # bottom of loop swoosh
        (274.0, 94.0, 0.48),          # slingshot out of loop!
        (344.0, 62.0, 0.30),          # shrinking into far distance
        (388.0, 38.0, 0.14),          # tiny rocket star on distant horizon
    ]
    fly_out_n = 126
    for i in range(fly_out_n):
        u = i / max(1, fly_out_n - 1)
        x, y, sc = _sample_spline(out_pts, u)
        opacity = 1.0 if u < 0.86 else max(0.0, (1.0 - u) / 0.14)
        effs = []
        if 0.22 <= u <= 0.62:
            # 360-degree mid-air barrel spin with star eyes & sparks!
            spin_t = (u - 0.22) / 0.40
            spin_deg = round(360.0 * bitmoves.ease(spin_t) / 20.0) * 20.0
            pose = bitmoves.steady(bitart.themed(bitart.Pose(
                lift=10.5,
                squash=1.06,
                turn=(28.0 + spin_deg) % 360.0,
                lean=14.0,
                tucked=True,
                left=bitart.Arm("hang", 54),
                right=bitart.Arm("hang", 54),
                eyes="star",
                antenna=-18.0,
                beacon=1.0,
                chest=1.0,
            ), ACCENT))
            if i % 4 < 2:
                effs.append(bitart.Effect("spark", 32, 26, size=0.9))
            direc = 1
        else:
            direc = 1
            eyes = "star" if u > 0.62 or (i // 8) % 2 == 0 else "happy"
            pose = _jet_cruise_pose(direc, i, eyes=eyes, lean=20.0 if u > 0.62 else 18.0)
        if i % 3 == 0 and u < 0.92:
            add_puff(len(steps), x, y, sc, direc, spark=(i % 6 == 0))
        steps.append(KeyStep(bitart.Frame(pose, effs), (1.15 if u > 0.62 else 1.05, i % 4, direc), x, y, sc, opacity))

    # --- 4. BRIEF EMPTY-SKY BEAT BEFORE SEAMLESS LOOP BACK TO FLY-IN (22 frames = 1.1s) ---
    rest_pose = bitmoves.steady(bitart.themed(bitart.Pose(), ACCENT))
    for _ in range(22):
        steps.append(KeyStep(bitart.Frame(rest_pose), None, 34.0, 40.0, 0.16, 0.0))

    return steps, puffs


def _frame_key(step: KeyStep) -> tuple:
    f = step.frame
    ekey = tuple((e.kind, round(e.x), round(e.y), round(e.size, 2), round(e.alpha, 1), e.colour) for e in f.effects)
    return (f.pose, ekey, step.jetpack)


def _build_bit_svg(steps: list[KeyStep], puffs: list[tuple[int, float, float, float, bool]]) -> tuple[str, str]:
    """Pack unique frames (including pixel-art jetpack + flames) into one indexed PNG sprite sheet and
    emit smooth SMIL translate + scale + opacity + world-space exhaust puffs."""
    order: dict[tuple, int] = {}
    for st in steps:
        order.setdefault(_frame_key(st), len(order))

    cols = bit_sprites.SHEET_COLUMNS
    gutter = bit_sprites.GUTTER
    rows_down = (len(order) + cols - 1) // cols
    pitch_x, pitch_y = FRAME_W + gutter, FRAME_H + gutter
    canvas = card.Canvas(cols * pitch_x, rows_down * pitch_y, (0, 0, 0))

    for (pose, ekey, jetpack), n in order.items():
        frame = bitart.Frame(pose, [bitart.Effect(*e) for e in ekey])
        palette, rows = bitart.indexed(frame, CELL)
        mut_rows = [bytearray(r) for r in rows]
        if jetpack is not None:
            if pose.lift >= 5.0:
                sh_idx = next((i for i, c in enumerate(palette) if c == bitart.SHADOW), -1)
                if sh_idx > 0:
                    for r in mut_rows:
                        for x, px in enumerate(r):
                            if px == sh_idx:
                                r[x] = 0
            _paint_jetpack_pixels(palette, mut_rows, pose, jetpack)
        canvas.blit((n % cols) * pitch_x, (n // cols) * pitch_y, palette, [bytes(r) for r in mut_rows])

    png_data = card.png(canvas.width, canvas.height, canvas.palette, canvas.rows, clear=True)
    b64 = base64.b64encode(png_data).decode()

    total_n = len(steps)
    dur = total_n / FPS

    places = [((order[_frame_key(st)] % cols) * pitch_x, (order[_frame_key(st)] // cols) * pitch_y) for st in steps]
    flip = bit_sprites.steps([f"{-lx} {-ty}" for lx, ty in places], dur)

    # Smooth linear SMIL animations for 2D position, perspective scale, and fade-in/out
    def linear_anim(vals: list[str]) -> str:
        # Compress runs of identical values while preserving endpoints for clean linear interpolation
        kept: list[str] = []
        times: list[float] = []
        for idx, v in enumerate(vals):
            if idx == 0 or idx == len(vals) - 1 or v != vals[idx - 1] or v != vals[idx + 1]:
                kept.append(v)
                times.append(idx / (len(vals) - 1))
        kt = ";".join(f"{t:.5f}".rstrip("0").rstrip(".") or "0" for t in times)
        return f'values="{";".join(kept)}" keyTimes="{kt}" calcMode="linear" dur="{dur:g}s" repeatCount="indefinite"'

    pos_anim = linear_anim([f"{st.x:.1f} {st.y:.1f}" for st in steps])
    scale_anim = linear_anim([f"{st.scale * BASE_SCALE:.3f}" for st in steps])
    op_anim = linear_anim([f"{st.opacity:.2f}" for st in steps])

    # World-space jetpack exhaust smoke & orange spark puffs along the flight curves
    puff_svg: list[str] = []
    # Thin out puffs slightly to keep SVG super lightweight while rich and lively
    for frame_i, px, py, sc, is_spark in puffs:
        t0 = frame_i / total_n
        life = (0.36 if is_spark else 0.72) / dur
        t1 = min(0.999, t0 + life)
        if t1 <= t0 + 0.002:
            continue
        r0 = max(1.2, (2.4 if is_spark else 4.2) * sc)
        r1 = max(0.6, (0.8 if is_spark else 11.5) * sc)
        dx = (-16.0 if is_spark else -24.0) * sc
        dy = (14.0 if is_spark else 8.0) * sc
        col = "#ffbe5c" if is_spark else "#b8c6d8"
        a0 = "0.85" if is_spark else "0.48"
        kt = f"0;{t0:.5f};{min(0.998, t0 + 0.001):.5f};{t1:.5f};1"
        puff_svg.append(
            f'<circle cx="{px:.1f}" cy="{py:.1f}" r="{r0:.1f}" fill="{col}" opacity="0">'
            f'<animate attributeName="opacity" values="0;0;{a0};0;0" keyTimes="{kt}" dur="{dur:g}s" repeatCount="indefinite"/>'
            f'<animate attributeName="r" values="{r0:.1f};{r0:.1f};{r0:.1f};{r1:.1f};{r1:.1f}" keyTimes="{kt}" dur="{dur:g}s" repeatCount="indefinite"/>'
            f'<animate attributeName="cx" values="{px:.1f};{px:.1f};{px:.1f};{px + dx:.1f};{px + dx:.1f}" keyTimes="{kt}" dur="{dur:g}s" repeatCount="indefinite"/>'
            f'<animate attributeName="cy" values="{py:.1f};{py:.1f};{py:.1f};{py + dy:.1f};{py + dy:.1f}" keyTimes="{kt}" dur="{dur:g}s" repeatCount="indefinite"/>'
            "</circle>"
        )

    defs = f'<clipPath id="bit-frame"><rect width="{FRAME_W}" height="{FRAME_H}"/></clipPath>'
    piece = (
        f'<g>{"".join(puff_svg)}</g>'
        f'<g><animate attributeName="opacity" {op_anim}/>'
        f'<g><animateTransform attributeName="transform" type="translate" {pos_anim}/>'
        f'<g><animateTransform attributeName="transform" type="scale" {scale_anim}/>'
        f'<g transform="translate({-ANCHOR_X:g} {-ANCHOR_Y:g})">'
        f'<g clip-path="url(#bit-frame)"><g>'
        f'<animateTransform attributeName="transform" type="translate" {flip}/>'
        f'<image width="{canvas.width}" height="{canvas.height}" href="data:image/png;base64,{b64}" '
        'style="image-rendering:optimizeSpeed;image-rendering:pixelated"/>'
        "</g></g></g></g></g></g>"
    )
    return defs, piece


def main(out_path: str | Path) -> None:
    steps, puffs = _choreograph()
    sprite_defs, bit = _build_bit_svg(steps, puffs)

    # Middle card: Look 2 desktop Sessions panel (Claude Code, Antigravity, Codex, Teams)
    px, py, pw, ph = 420, 28, 842, 284
    rows = [
        ("claude", "#d97757", "web-app", "Fix the login redirect loop", "waiting for you", "#f2665c", "dot"),
        ("agy", "#8ab4f8", "api-server", "Rate limiting for the public API", "working", "#6cb4ff", "arc"),
        ("team", "#d97757", "shop", "Checkout sprint · 3 members", "2 working", "#6cb4ff", "arc"),
        ("codex", "#4cc38a", "pcb-router", "Route the power plane, 4 layers", "limit · 20:00", "#e9a23b", "◐"),
        ("claude", "#d97757", "docs-site", "Rewrite the getting-started guide", "done", "#7d8590", "✓"),
    ]
    lines = []
    for i, (cli, cli_col, project, title, words, colour, glyph) in enumerate(rows):
        y = py + 102 + i * 37
        sx = px + 656
        if i == 1:
            lines.append(
                f'<rect x="{px + 14}" y="{y - 24}" width="{pw - 28}" height="34" rx="5" '
                'fill="#d97757" fill-opacity="0.14" stroke="#d97757" stroke-opacity="0.28"/>'
            )
        pill_w = 56 if cli == "claude" else (48 if cli == "codex" else 42)
        lines.append(
            f'<rect x="{px + 26}" y="{y - 16}" width="{pill_w}" height="20" rx="4" '
            f'fill="{cli_col}" fill-opacity="0.15" stroke="{cli_col}" stroke-opacity="0.38"/>'
            f'<text x="{px + 26 + pill_w / 2:.1f}" y="{y - 2}" text-anchor="middle" '
            f'fill="{cli_col}" font-size="11.5" font-weight="600">{cli}</text>'
        )
        if glyph == "dot":
            mark = (
                f'<circle cx="{sx + 5}" cy="{y - 5}" r="4.8" fill="{colour}">'
                '<animate attributeName="opacity" values="1;0.3;1" dur="2.4s" repeatCount="indefinite"/></circle>'
            )
        elif glyph == "arc":
            mark = (
                f'<g transform="translate({sx + 5} {y - 5})"><g>'
                f'<circle r="5.5" fill="none" stroke="{colour}" stroke-opacity="0.22" stroke-width="1.8"/>'
                f'<path d="M 0 -5.5 A 5.5 5.5 0 0 1 5.5 0" fill="none" stroke="{colour}" '
                'stroke-width="2" stroke-linecap="round"/>'
                '<animateTransform attributeName="transform" type="rotate" from="0" to="360" dur="1.4s" '
                'repeatCount="indefinite"/></g></g>'
            )
        else:
            mark = f'<text x="{sx}" y="{y}" fill="{colour}" font-size="15">{glyph}</text>'
        lines.append(
            f'<text x="{px + 96}" y="{y}" fill="#e6e3dd" font-size="15" font-weight="600">{project}</text>'
            f'<text x="{px + 226}" y="{y}" fill="#9aa3ad" font-size="15">{title}</text>'
            f'{mark}<text x="{sx + 18}" y="{y}" fill="{colour}" font-size="14.5">{words}</text>'
        )

    # Right column: Live Teams graph (top) + compact 14-day Tokens chart (bottom)
    rx, ry, rw = 1284, 28, 408
    gy, gh = ry, 166
    n_lead = (rx + 204, gy + 86)
    n_api = (rx + 96, gy + 70)
    n_ui = (rx + 314, gy + 68)
    n_qa = (rx + 298, gy + 126)
    n_you = (rx + 104, gy + 126)

    wire_lead_api = f"M {n_lead[0]} {n_lead[1]} Q {rx + 150} {gy + 58} {n_api[0]} {n_api[1]}"
    wire_lead_ui = f"M {n_lead[0]} {n_lead[1]} Q {rx + 260} {gy + 56} {n_ui[0]} {n_ui[1]}"
    wire_lead_qa = f"M {n_lead[0]} {n_lead[1]} Q {rx + 256} {gy + 122} {n_qa[0]} {n_qa[1]}"
    wire_lead_you = f"M {n_lead[0]} {n_lead[1]} Q {rx + 150} {gy + 122} {n_you[0]} {n_you[1]}"
    wire_api_ui = f"M {n_api[0]} {n_api[1]} Q {rx + 204} {gy + 34} {n_ui[0]} {n_ui[1]}"

    ty, th = ry + gh + 14, 104
    days = [0, 0, 0.7, 1.5, 1.2, 0.2, 2.3, 3.2, 2.7, 0.6, 3.9, 5.2, 4.5, 6.0]
    cx, cy, cw, ch = rx + 22, ty + 36, rw - 44, 54
    peak = max(days)
    pitch = cw / len(days)
    bars = []
    for n, v in enumerate(days):
        if not v:
            continue
        bh = max(4, v / peak * (ch - 4))
        t = v / peak
        c = tuple(round(a + (b - a) * t) for a, b in zip((68, 60, 56), ACCENT))
        bars.append(
            f'<rect x="{cx + n * pitch + 2.5:.1f}" y="{cy + ch - bh:.1f}" width="{pitch - 5:.1f}" '
            f'height="{bh:.1f}" rx="2.5" fill="{hexc(c)}"/>'
        )

    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" aria-labelledby="t d">
<title id="t">tabmancer</title>
<desc id="d">Bit, tabmancer's robot, flying in by jetpack from the distance, running through moves on its floor ledge, then blasting off into a 360-degree aerial loop and flying away into the distance in a seamless loop — beside a Look 2 desktop Sessions dashboard for Claude Code, Antigravity and Codex, a live Teams graph with flying message comets, and a 14-day token chart.</desc>
<defs>
<linearGradient id="bg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#0d0e11"/><stop offset="1" stop-color="#08080a"/></linearGradient>
<radialGradient id="glow" cx="0.5" cy="0.5" r="0.5"><stop offset="0" stop-color="#d97757" stop-opacity="0.26"/><stop offset="1" stop-color="#d97757" stop-opacity="0"/></radialGradient>
<radialGradient id="workglow" cx="0.5" cy="0.5" r="0.5"><stop offset="0" stop-color="#6cb4ff" stop-opacity="0.45"/><stop offset="1" stop-color="#6cb4ff" stop-opacity="0"/></radialGradient>
<pattern id="grid" width="36" height="36" patternUnits="userSpaceOnUse"><path d="M36 0H0V36" fill="none" stroke="#ffffff" stroke-opacity="0.022"/></pattern>
{sprite_defs}
</defs>
<rect width="{W}" height="{H}" fill="url(#bg)"/>
<rect width="{W}" height="{H}" fill="url(#grid)"/>
<circle cx="212" cy="186" r="205" fill="url(#glow)"/>
<!-- Floor ledge under Bit -->
<line x1="42" y1="{LEDGE_Y:.1f}" x2="386" y2="{LEDGE_Y:.1f}" stroke="#d97757" stroke-opacity="0.30" stroke-width="1.5"/>
<text x="214" y="302" text-anchor="middle" font-family="{SANS}" font-size="11.5" font-weight="600" letter-spacing="2.2" fill="#7d8590">DESKTOP &amp; CLI</text>
<text x="214" y="322" text-anchor="middle" font-family="{MONO}" font-size="12.5" fill="#9aa3ad">Claude Code · Antigravity · Codex</text>
{bit}

<!-- Middle card: Look 2 Desktop Sessions -->
<rect x="{px}" y="{py}" width="{pw}" height="{ph}" rx="10" fill="#141416" stroke="#ffffff" stroke-opacity="0.08"/>
<rect x="{px}" y="{py}" width="{pw}" height="44" rx="10" fill="#19191d"/>
<rect x="{px}" y="{py + 34}" width="{pw}" height="10" fill="#19191d"/>
<line x1="{px}" y1="{py + 44}" x2="{px + pw}" y2="{py + 44}" stroke="#ffffff" stroke-opacity="0.07"/>
<g font-family="{MONO}">
<text x="{px + 24}" y="{py + 28}" font-size="16" font-weight="700" fill="#d97757">◆ tabmancer</text>
<text x="{px + 166}" y="{py + 28}" font-size="13.5" fill="#8b949e">3 open · 13 sessions</text>
<text x="{px + 522}" y="{py + 28}" font-size="13" fill="#8b949e">5h</text>
<rect x="{px + 546}" y="{py + 18}" width="78" height="9" rx="3" fill="#23242a"/>
<rect x="{px + 546}" y="{py + 18}" width="28" height="9" rx="3" fill="#4cc38a"/>
<text x="{px + 632}" y="{py + 28}" font-size="13" fill="#4cc38a">36%</text>
<circle cx="{px + 754}" cy="{py + 23}" r="4.2" fill="#4cc38a"><animate attributeName="opacity" values="1;0.35;1" dur="2.6s" repeatCount="indefinite"/></circle>
<text x="{px + 766}" y="{py + 28}" font-size="13.5" fill="#8b949e">live</text>
<text x="{px + 28}" y="{py + 67}" font-size="11.5" font-weight="600" letter-spacing="1.4" fill="#6e7681">CLI</text>
<text x="{px + 96}" y="{py + 67}" font-size="11.5" font-weight="600" letter-spacing="1.4" fill="#6e7681">PROJECT</text>
<text x="{px + 226}" y="{py + 67}" font-size="11.5" font-weight="600" letter-spacing="1.4" fill="#6e7681">SESSION</text>
<text x="{px + 656}" y="{py + 67}" font-size="11.5" font-weight="600" letter-spacing="1.4" fill="#6e7681">STATUS</text>
{"".join(lines)}
</g>

<!-- Right top card: Live Teams Graph -->
<rect x="{rx}" y="{gy}" width="{rw}" height="{gh}" rx="10" fill="#141416" stroke="#ffffff" stroke-opacity="0.08"/>
<text x="{rx + 20}" y="{gy + 26}" font-family="{SANS}" font-size="12" font-weight="600" letter-spacing="2" fill="#8b949e">TEAMS</text>
<text x="{rx + rw - 20}" y="{gy + 26}" text-anchor="end" font-family="{MONO}" font-size="12" fill="#6e7681">shop-sprint · live</text>
<path d="{wire_lead_api}" fill="none" stroke="#6cb4ff" stroke-opacity="0.38" stroke-width="1.6"/>
<path d="{wire_lead_ui}" fill="none" stroke="#8ab4f8" stroke-opacity="0.32" stroke-width="1.6"/>
<path d="{wire_lead_qa}" fill="none" stroke="#4cc38a" stroke-opacity="0.30" stroke-width="1.5"/>
<path d="{wire_lead_you}" fill="none" stroke="#ffffff" stroke-opacity="0.16" stroke-width="1.4" stroke-dasharray="4 4"/>
<path d="{wire_api_ui}" fill="none" stroke="#ffffff" stroke-opacity="0.12" stroke-width="1.2"/>
<circle r="3.6" fill="#6cb4ff">
  <animateMotion dur="2.6s" repeatCount="indefinite" path="{wire_lead_api}"/>
  <animate attributeName="opacity" values="0;1;1;0" keyTimes="0;0.12;0.88;1" dur="2.6s" repeatCount="indefinite"/>
</circle>
<circle r="3.2" fill="#d97757">
  <animateMotion dur="3.4s" begin="1.1s" repeatCount="indefinite" path="{wire_lead_ui}"/>
  <animate attributeName="opacity" values="0;1;1;0" keyTimes="0;0.12;0.88;1" dur="3.4s" begin="1.1s" repeatCount="indefinite"/>
</circle>
<circle cx="{n_api[0]}" cy="{n_api[1]}" r="24" fill="url(#workglow)"><animate attributeName="r" values="18;27;18" dur="3.0s" repeatCount="indefinite"/></circle>
<circle cx="{n_lead[0]}" cy="{n_lead[1]}" r="12" fill="#1c1c20" stroke="#d97757" stroke-width="2.2"/>
<circle cx="{n_api[0]}" cy="{n_api[1]}" r="10" fill="#1c1c20" stroke="#6cb4ff" stroke-width="2"/>
<circle cx="{n_ui[0]}" cy="{n_ui[1]}" r="10" fill="#1c1c20" stroke="#8ab4f8" stroke-width="2"/>
<circle cx="{n_qa[0]}" cy="{n_qa[1]}" r="9" fill="#1c1c20" stroke="#4cc38a" stroke-width="1.8"/>
<circle cx="{n_you[0]}" cy="{n_you[1]}" r="8" fill="#1c1c20" stroke="#8b949e" stroke-width="1.6"/>
<g font-family="{MONO}" font-size="11.5" text-anchor="middle">
  <text x="{n_lead[0]}" y="{n_lead[1] + 26}" fill="#e6e3dd" font-weight="600">lead</text>
  <text x="{n_api[0]}" y="{n_api[1] + 24}" fill="#6cb4ff">api</text>
  <text x="{n_ui[0]}" y="{n_ui[1] + 24}" fill="#8ab4f8">ui · agy</text>
  <text x="{n_qa[0]}" y="{n_qa[1] + 22}" fill="#4cc38a">qa · codex</text>
  <text x="{n_you[0]}" y="{n_you[1] + 22}" fill="#8b949e">you</text>
</g>

<!-- Right bottom card: 14-day Tokens chart -->
<rect x="{rx}" y="{ty}" width="{rw}" height="{th}" rx="10" fill="#141416" stroke="#ffffff" stroke-opacity="0.08"/>
<text x="{rx + 20}" y="{ty + 24}" font-family="{SANS}" font-size="11.5" font-weight="600" letter-spacing="2" fill="#8b949e">TOKENS · 14 DAYS</text>
<text x="{rx + rw - 20}" y="{ty + 24}" text-anchor="end" font-family="{MONO}" font-size="12" fill="#d97757">1.4B</text>
{"".join(bars)}
<line x1="{cx}" y1="{cy + ch + 1}" x2="{cx + cw}" y2="{cy + ch + 1}" stroke="#ffffff" stroke-opacity="0.1"/>
</svg>
'''
    Path(out_path).write_text(svg, encoding="utf-8")
    print(f"wrote {out_path} ({len(svg) // 1024} KB, {len(steps)} frames = {len(steps)/FPS:.1f}s loop)")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent / "docs" / "banner.svg")
