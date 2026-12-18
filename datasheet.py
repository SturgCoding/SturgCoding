"""
Renders the profile as a component datasheet (SVG), in a light and a dark theme.

Layout: title block across the top, a DIP-16 pinout drawing on the left,
FEATURES + ELECTRICAL CHARACTERISTICS (live GitHub stats) on the right.

Everything personal lives in content.py; this file is layout only.
Run `python datasheet.py` to render a preview with sample numbers (no token needed).
"""
import datetime as dt
from dataclasses import dataclass
from xml.sax.saxutils import escape

import content

WIDTH, HEIGHT = 985, 572
MARGIN = 24
SANS = "'Segoe UI', 'Helvetica Neue', Helvetica, Arial, sans-serif"
MONO = "ui-monospace, 'Cascadia Mono', Consolas, 'Liberation Mono', monospace"

# Monochrome to match sturg.uk; green/red kept only for the +/- line counts.
THEMES = {
    'dark_mode.svg': {
        'bg': '#0b0b0c', 'fg': '#e8e8e8', 'muted': '#9b9b9b', 'rule': '#343436', 'grid': '#1d1d1f',
        'chip': '#1b1b1d', 'chip_edge': '#5a5a5e', 'chip_text': '#cfcfcf', 'pin': '#a9a9ad',
        'add': '#3fb950', 'del': '#f85149',
    },
    'light_mode.svg': {
        'bg': '#fafafa', 'fg': '#141414', 'muted': '#5c5c5c', 'rule': '#d2d2d2', 'grid': '#ececec',
        'chip': '#1b1b1d', 'chip_edge': '#1b1b1d', 'chip_text': '#d6d6d6', 'pin': '#9c9ca0',
        'add': '#1a7f37', 'del': '#cf222e',
    },
}


@dataclass
class Stats:
    repos: int
    contributed: int
    commits: int
    stars: int
    followers: int
    loc_add: int
    loc_del: int
    years: float          # time since the GitHub account was created
    updated: dt.date


def _t(x, y, text, size=12, fill='fg', family=SANS, anchor='start', weight=400, spacing=0, extra=''):
    """One <text> element. `fill` is a theme key; text is XML-escaped here."""
    ls = f' letter-spacing="{spacing}"' if spacing else ''
    return (f'<text x="{x}" y="{y}" font-family="{family}" font-size="{size}" font-weight="{weight}" '
            f'text-anchor="{anchor}" class="{fill}"{ls}{extra}>{escape(str(text))}</text>')


def _symbol(x, y, base, sub):
    """Datasheet-style symbol with a subscript, e.g. N_own. Uses dy rather than baseline-shift (Firefox)."""
    return (f'<text x="{x}" y="{y}" font-family="{MONO}" font-size="12" class="fg" font-style="italic">'
            f'{escape(base)}<tspan dy="3" font-size="9">{escape(sub)}</tspan></text>')


def _section(x, y, title, x2):
    return _t(x, y, title, size=11, weight=600, spacing=2.5) + \
        f'<line x1="{x}" y1="{y + 8}" x2="{x2}" y2="{y + 8}" class="rule-s"/>'


def _pinout(cx, top):
    """DIP-16, top view. Pins 1-8 run down the left, 9-16 run up the right (standard numbering)."""
    pins = list(content.PINS)[:16]
    pins += ['NC'] * (16 - len(pins))  # unused pins are "no connect", as on a real part
    pitch, body_w, pad = 36, 120, 34
    body_h = pitch * 7 + pad * 2
    left, right = cx - body_w // 2, cx + body_w // 2
    out = [
        _t(MARGIN, top - 26, 'PINOUT', size=11, weight=600, spacing=2.5),
        _t(MARGIN + 74, top - 26, 'DIP-16 · TOP VIEW', size=11, fill='muted', spacing=1.5),
        f'<rect x="{left}" y="{top}" width="{body_w}" height="{body_h}" rx="4" class="chip"/>',
        # orientation notch + pin-1 dot
        f'<path d="M{cx - 11},{top} a11,11 0 0,0 22,0" class="notch"/>',
        f'<circle cx="{left + 16}" cy="{top + 16}" r="3.5" class="dot"/>',
        f'<text transform="translate({cx + 5},{top + body_h / 2}) rotate(-90)" font-family="{SANS}" '
        f'font-size="15" font-weight="300" letter-spacing="5" text-anchor="middle" class="chip-text">'
        f'{escape(content.PART_NUMBER)}</text>',
    ]
    for i in range(8):
        y = top + pad + i * pitch
        for side, num in (('L', i + 1), ('R', 16 - i)):
            label = pins[num - 1]
            if side == 'L':
                out.append(f'<rect x="{left - 20}" y="{y - 5}" width="20" height="10" class="pin"/>')
                out.append(_t(left + 8, y + 4, num, size=10, fill='chip-text', family=MONO))
                out.append(_t(left - 28, y + 4, label, size=12, family=MONO, anchor='end',
                              fill='muted' if label == 'NC' else 'fg'))
            else:
                out.append(f'<rect x="{right}" y="{y - 5}" width="20" height="10" class="pin"/>')
                out.append(_t(right - 8, y + 4, num, size=10, fill='chip-text', family=MONO, anchor='end'))
                out.append(_t(right + 28, y + 4, label, size=12, family=MONO,
                              fill='muted' if label == 'NC' else 'fg'))
    out.append(_t(cx, top + body_h + 34, 'Fig. 1 — Pin configuration', size=11, fill='muted',
                  anchor='middle', extra=' font-style="italic"'))
    return out


def _characteristics(x, y, x2, s):
    col_sym, col_val, col_unit = x + 230, x2 - 118, x2 - 106
    rows = [
        ('Repositories owned', 'N', 'own', f'{s.repos:,}', '—'),
        ('Repositories contributed to', 'N', 'con', f'{s.contributed:,}', '—'),
        ('Commits authored', 'N', 'com', f'{s.commits:,}', '—'),
        ('Stars received', 'N', 'star', f'{s.stars:,}', '—'),
        ('Followers', 'N', 'fol', f'{s.followers:,}', '—'),
        ('Lines of code, net', 'LOC', 'net', f'{s.loc_add - s.loc_del:,}', 'lines'),
        ('Lines added / removed', 'LOC', '±', None, 'lines'),
        ('Time in service', 't', 'svc', f'{s.years:.1f}', 'years'),
    ]
    out = [
        _section(x, y, 'ELECTRICAL CHARACTERISTICS', x2),
        _t(x2, y, 'GITHUB · AUTO-UPDATED DAILY', size=10, fill='muted', anchor='end', spacing=1.5),
    ]
    hy = y + 30
    for text, cx, anchor in (('PARAMETER', x, 'start'), ('SYMBOL', col_sym, 'start'),
                             ('VALUE', col_val, 'end'), ('UNIT', col_unit, 'start')):
        out.append(_t(cx, hy, text, size=10, fill='muted', weight=600, spacing=1.5, anchor=anchor))
    out.append(f'<line x1="{x}" y1="{hy + 8}" x2="{x2}" y2="{hy + 8}" class="rule-s"/>')
    for i, (param, sym, sub, val, unit) in enumerate(rows):
        ry = hy + 30 + i * 21
        out.append(_t(x, ry, param, size=13))
        out.append(_symbol(col_sym, ry, sym, sub))
        if val is None:  # added / removed, coloured like a diff
            out.append(f'<text x="{col_val}" y="{ry}" font-family="{MONO}" font-size="13" text-anchor="end">'
                       f'<tspan class="add">+{s.loc_add:,}</tspan><tspan class="muted"> / </tspan>'
                       f'<tspan class="del">−{s.loc_del:,}</tspan></text>')
        else:
            out.append(_t(col_val, ry, val, size=13, family=MONO, anchor='end', weight=600))
        out.append(_t(col_unit, ry, unit, size=12, fill='muted'))
        if i < len(rows) - 1:
            out.append(f'<line x1="{x}" y1="{ry + 8}" x2="{x2}" y2="{ry + 8}" class="rule-f"/>')
    last = hy + 30 + (len(rows) - 1) * 21 + 8
    out.append(f'<line x1="{x}" y1="{last}" x2="{x2}" y2="{last}" class="rule-s"/>')
    out.append(_t(x, last + 20, 'Typical values at TA = 25 °C. Source: GitHub GraphQL API, owned + contributed repositories.',
                  size=10, fill='muted', extra=' font-style="italic"'))
    return out


def render(stats, theme):
    c = theme
    x_r, x2 = 430, WIDTH - MARGIN
    css = f"""
    .fg{{fill:{c['fg']}}} .muted{{fill:{c['muted']}}} .chip-text{{fill:{c['chip_text']}}}
    .add{{fill:{c['add']}}} .del{{fill:{c['del']}}}
    .chip{{fill:{c['chip']};stroke:{c['chip_edge']};stroke-width:1.5}}
    .notch{{fill:{c['bg']};stroke:{c['chip_edge']};stroke-width:1.5}}
    .dot{{fill:{c['chip_text']}}} .pin{{fill:{c['pin']}}}
    .rule-s{{stroke:{c['fg']};stroke-width:1}} .rule-f{{stroke:{c['rule']};stroke-width:1}}
    text{{white-space:pre}}"""
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{HEIGHT}" viewBox="0 0 {WIDTH} {HEIGHT}" '
        f'role="img" aria-labelledby="title desc">',
        f'<title id="title">{escape(content.PART_NUMBER)} — {escape(content.ROLE)}</title>',
        f'<desc id="desc">{escape(content.TAGLINE)}. {stats.repos} repositories, {stats.commits} commits, '
        f'{stats.loc_add - stats.loc_del:,} net lines of code on GitHub.</desc>',
        f'<style>{css}\n</style>',
        '<defs><pattern id="grid" width="16" height="16" patternUnits="userSpaceOnUse">'
        f'<circle cx="1" cy="1" r="1" fill="{c["grid"]}"/></pattern></defs>',
        f'<rect width="{WIDTH}" height="{HEIGHT}" rx="12" fill="{c["bg"]}"/>',
        f'<rect x="{MARGIN}" y="92" width="{x_r - MARGIN - 30}" height="{HEIGHT - 150}" fill="url(#grid)"/>',
        # title block
        _t(MARGIN, 46, content.PART_NUMBER, size=30, weight=300, spacing=7),
        _t(MARGIN, 68, f'{content.ROLE} — {content.TAGLINE}', size=13, fill='muted'),
        _t(x2, 40, 'DATASHEET', size=12, weight=600, spacing=4, anchor='end'),
        _t(x2, 60, f'REV {stats.updated:%Y.%m.%d}', size=11, fill='muted', family=MONO, anchor='end'),
        f'<line x1="{MARGIN}" y1="82" x2="{x2}" y2="82" class="rule-s"/>',
        f'<line x1="{MARGIN}" y1="85" x2="{x2}" y2="85" class="rule-f"/>',
        # features
        _section(x_r, 114, 'FEATURES', x2),
    ]
    for i, feature in enumerate(content.FEATURES[:6]):
        fy = 142 + i * 21
        parts.append(f'<rect x="{x_r + 1}" y="{fy - 8}" width="5" height="5" class="fg"/>')
        parts.append(_t(x_r + 16, fy, feature, size=13))
    parts += _pinout(cx=205, top=140)
    parts += _characteristics(x_r, 274, x2, stats)
    # footer
    parts += [
        f'<line x1="{MARGIN}" y1="{HEIGHT - 40}" x2="{x2}" y2="{HEIGHT - 40}" class="rule-f"/>',
        _t(MARGIN, HEIGHT - 17, '   ·   '.join(content.LINKS), size=11, family=MONO),
        _t(x2, HEIGHT - 17, content.DISCLAIMER, size=10, fill='muted', anchor='end', extra=' font-style="italic"'),
        '</svg>',
    ]
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + '\n'.join(parts) + '\n'


def write_all(stats, directory='.'):
    for filename, theme in THEMES.items():
        with open(f'{directory}/{filename}', 'w', encoding='utf-8', newline='\n') as f:
            f.write(render(stats, theme))


if __name__ == '__main__':
    import sys
    sample = Stats(repos=5, contributed=57, commits=82, stars=1, followers=1,
                   loc_add=65_097, loc_del=33_009, years=1.6, updated=dt.date.today())
    write_all(sample, sys.argv[1] if len(sys.argv) > 1 else '.')
    print('Rendered preview with sample stats.')
