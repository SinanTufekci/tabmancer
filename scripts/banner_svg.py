"""docs/banner.svg: the banner of the README and the GitHub profile, 1720x340 (the height of a row of the
profile's two-column project table at full width): Bit, a Look 2 desktop Sessions card (Claude Code,
Antigravity and Codex, with a team row, spinning working arc and breathing waiting dot), a live mini
Teams graph with a flying message comet, and a compact 14-day token chart.

Bit is the dashboard's own, going through its moves in a loop (bit_sprites.py), standing still a while
between them: it waves, walks, has a coffee, works at its laptop, thinks, has an idea, cheers, walks
back, dances, spins, stretches, yawns, sleeps, wakes with a hop, and looks about.

usage: uv run python scripts/banner_svg.py [out.svg]"""

import sys
from pathlib import Path

import bit_sprites
from bit_sprites import Move, play

W, H = 1720, 340
ACCENT = (217, 119, 87)
MONO = "ui-monospace, 'Cascadia Mono', 'SF Mono', Menlo, Consolas, monospace"
SANS = "'Segoe UI', system-ui, -apple-system, 'Helvetica Neue', Arial, sans-serif"


def hexc(c):
    return f"#{c[0]:02x}{c[1]:02x}{c[2]:02x}"


def rest(frames: int = 44) -> Move:
    return Move("idle", frames)


MOVES = [
    rest(50),
    Move("wave", 36, eyes="happy"),
    rest(36),
    Move("walk", 26, direction=1),
    rest(24),
    Move("coffee", 72),
    rest(36),
    Move("work", 76),
    Move("think", 36),
    Move("idea", 28),
    rest(30),
    Move("cheer", 40, jumps=2, eyes="happy", burst=True),
    rest(34),
    Move("walk", 26, direction=-1),
    rest(36),
    Move("dance", 56, eyes="happy", burst=True),
    rest(34),
    Move("spin", 28, burst=True),
    Move("dizzy", 34),
    rest(44),
    Move("stretch", 36),
    rest(26),
    Move("yawn", 36),
    Move("nod", 44),
    Move("sleep", 80, eyes="sleep"),
    Move("wake", 24, jumps=1),
    rest(34),
    Move("look", 28, eyes="left"),
    rest(46),
]


def main(out_path):
    scale = 2.4
    bx, by = 78, (H - 78 * scale) / 2 + 12
    sprite_defs, bit, _ = bit_sprites.svg(play(MOVES, hexc(ACCENT)), bx, by, scale)

    # Middle card: Look 2 desktop Sessions panel (Claude Code, Antigravity, Codex, Teams)
    px, py, pw, ph = 420, 28, 842, 284
    rows = [
        # (cli_tag, cli_col, project, title, status_words, status_col, glyph)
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
        if i == 1:  # highlighted selected row (Look 2 lifted card surface)
            lines.append(
                f'<rect x="{px + 14}" y="{y - 24}" width="{pw - 28}" height="34" rx="5" '
                'fill="#d97757" fill-opacity="0.14" stroke="#d97757" stroke-opacity="0.28"/>'
            )
        # CLI pill badge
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
    # Top card: Teams graph
    gy, gh = ry, 166
    # Node positions inside right-top card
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

    # Bottom card: 14-day Tokens chart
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
<desc id="d">Bit, tabmancer's robot, beside a Look 2 desktop Sessions dashboard for Claude Code, Antigravity and Codex, an interactive Teams graph with messages flying between agents, and a 14-day token chart.</desc>
<defs>
<linearGradient id="bg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#0d0e11"/><stop offset="1" stop-color="#08080a"/></linearGradient>
<radialGradient id="glow" cx="0.5" cy="0.5" r="0.5"><stop offset="0" stop-color="#d97757" stop-opacity="0.26"/><stop offset="1" stop-color="#d97757" stop-opacity="0"/></radialGradient>
<radialGradient id="workglow" cx="0.5" cy="0.5" r="0.5"><stop offset="0" stop-color="#6cb4ff" stop-opacity="0.45"/><stop offset="1" stop-color="#6cb4ff" stop-opacity="0"/></radialGradient>
<pattern id="grid" width="36" height="36" patternUnits="userSpaceOnUse"><path d="M36 0H0V36" fill="none" stroke="#ffffff" stroke-opacity="0.022"/></pattern>
{sprite_defs}
</defs>
<rect width="{W}" height="{H}" fill="url(#bg)"/>
<rect width="{W}" height="{H}" fill="url(#grid)"/>
<circle cx="{bx + 72 * scale}" cy="{by + 40 * scale}" r="205" fill="url(#glow)"/>
<!-- Floor ledge under Bit -->
<line x1="42" y1="{by + 74 * scale:.1f}" x2="386" y2="{by + 74 * scale:.1f}" stroke="#d97757" stroke-opacity="0.28" stroke-width="1.5"/>
<text x="214" y="54" text-anchor="middle" font-family="{SANS}" font-size="12" font-weight="600" letter-spacing="2.2" fill="#7d8590">DESKTOP &amp; CLI</text>
<text x="214" y="76" text-anchor="middle" font-family="{MONO}" font-size="13" fill="#b4bcc6">Claude Code · Antigravity · Codex</text>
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
<!-- Animated message comets flying between teammates -->
<circle r="3.6" fill="#6cb4ff">
  <animateMotion dur="2.6s" repeatCount="indefinite" path="{wire_lead_api}"/>
  <animate attributeName="opacity" values="0;1;1;0" keyTimes="0;0.12;0.88;1" dur="2.6s" repeatCount="indefinite"/>
</circle>
<circle r="3.2" fill="#d97757">
  <animateMotion dur="3.4s" begin="1.1s" repeatCount="indefinite" path="{wire_lead_ui}"/>
  <animate attributeName="opacity" values="0;1;1;0" keyTimes="0;0.12;0.88;1" dur="3.4s" begin="1.1s" repeatCount="indefinite"/>
</circle>
<!-- Breathing working glow on api -->
<circle cx="{n_api[0]}" cy="{n_api[1]}" r="24" fill="url(#workglow)"><animate attributeName="r" values="18;27;18" dur="3.0s" repeatCount="indefinite"/></circle>
<!-- Nodes -->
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
    print(f"wrote {out_path} ({len(svg) // 1024} KB)")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent / "docs" / "banner.svg")
