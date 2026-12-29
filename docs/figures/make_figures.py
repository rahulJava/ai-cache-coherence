#!/usr/bin/env python3
"""Editable source for the redesigned article diagrams.

Each figure is built as hand-placed SVG (zones, cards, orthogonal
connectors) and rendered to PNG. Re-run after editing coordinates or
labels:  PYTHONPATH=/tmp/pylibs python3 make_diagrams.py
(repository copy: make_figures.py)
"""
import html
import math
import re
import os

OUT = os.path.dirname(os.path.abspath(__file__))

# ---- design tokens -------------------------------------------------------
BG = "#FAFAF8"
INK = "#17222E"
MUTED = "#5F6B78"
FAINT = "#8A95A3"
EDGE = "#D9DFE7"
ZONE = "#F1F4F7"
CARD = "#FFFFFF"
NAVY = "#1B2A3A"
TEAL = "#0E7C7B"
TEAL_BG = "#E7F2F1"
AMBER = "#C26A0A"
AMBER_BG = "#FBF1E2"
RED = "#B3402E"
RED_BG = "#FAECE9"
GREEN = "#1E7A4C"
GREEN_BG = "#E9F4EC"
BLUE = "#3E6D9C"
BLUE_BG = "#EAF0F6"
FONT = "Inter, 'Noto Sans', 'DejaVu Sans', 'Helvetica Neue', Arial, sans-serif"
MONO = "'JetBrains Mono', 'DejaVu Sans Mono', monospace"


def esc(s):
    return html.escape(str(s), quote=True)


class Svg:
    def __init__(self, w, h, grid=True):
        self.w, self.h = w, h
        self.parts = []
        defs = [
            '<defs>',
            '<filter id="sh" x="-20%" y="-20%" width="140%" height="140%">'
            '<feDropShadow dx="0" dy="1.5" stdDeviation="2.5" '
            'flood-color="#17222E" flood-opacity="0.07"/></filter>',
        ]
        for name, col in [("ink", INK), ("teal", TEAL), ("amber", AMBER),
                          ("red", RED), ("green", GREEN), ("blue", BLUE),
                          ("muted", MUTED)]:
            defs.append(
                f'<marker id="ar-{name}" viewBox="0 0 10 10" refX="8.5" refY="5" '
                f'markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
                f'<path d="M0.5,1 L9,5 L0.5,9 z" fill="{col}"/></marker>')
        if grid:
            defs.append(
                '<pattern id="dots" width="26" height="26" patternUnits="userSpaceOnUse">'
                '<circle cx="1.2" cy="1.2" r="1.2" fill="#DFE5EC"/></pattern>')
        defs.append('</defs>')
        self.parts.append(
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
            f'viewBox="0 0 {w} {h}" font-family="{FONT}">')
        self.parts.extend(defs)
        self.parts.append(f'<rect width="{w}" height="{h}" fill="{BG}"/>')
        if grid:
            self.parts.append(f'<rect width="{w}" height="{h}" fill="url(#dots)"/>')

    def add(self, s):
        self.parts.append(s)

    def done(self):
        self.parts.append('</svg>')
        return "\n".join(self.parts)

    # -- primitives ---------------------------------------------------------
    def rect(self, x, y, w, h, fill=CARD, stroke=EDGE, sw=1.2, rx=10,
             dash=None, shadow=False, opacity=None):
        d = f' stroke-dasharray="{dash}"' if dash else ''
        sh = ' filter="url(#sh)"' if shadow else ''
        op = f' opacity="{opacity}"' if opacity is not None else ''
        self.add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" '
                 f'fill="{fill}" stroke="{stroke}" stroke-width="{sw}"{d}{sh}{op}/>')

    def line(self, x1, y1, x2, y2, col=INK, sw=1.6, dash=None, arrow=None,
             opacity=None):
        d = f' stroke-dasharray="{dash}"' if dash else ''
        a = f' marker-end="url(#ar-{arrow})"' if arrow else ''
        op = f' opacity="{opacity}"' if opacity is not None else ''
        self.add(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{col}" '
                 f'stroke-width="{sw}" stroke-linecap="round"{d}{a}{op}/>')

    def path(self, d, col=INK, sw=1.6, dash=None, arrow=None, fill="none",
             opacity=None):
        ds = f' stroke-dasharray="{dash}"' if dash else ''
        a = f' marker-end="url(#ar-{arrow})"' if arrow else ''
        op = f' opacity="{opacity}"' if opacity is not None else ''
        self.add(f'<path d="{d}" fill="{fill}" stroke="{col}" stroke-width="{sw}" '
                 f'stroke-linecap="round" stroke-linejoin="round"{ds}{a}{op}/>')

    def elbow(self, pts, col=INK, sw=1.6, dash=None, arrow="ink", r=12):
        """Orthogonal connector through pts with rounded corners."""
        if len(pts) == 2:
            self.line(*pts[0], *pts[1], col=col, sw=sw, dash=dash, arrow=arrow)
            return
        d = f'M{pts[0][0]},{pts[0][1]}'
        for i in range(1, len(pts) - 1):
            (x0, y0), (x1, y1), (x2, y2) = pts[i - 1], pts[i], pts[i + 1]
            d1 = math.hypot(x1 - x0, y1 - y0) or 1
            d2 = math.hypot(x2 - x1, y2 - y1) or 1
            rr = min(r, d1 / 2, d2 / 2)
            ax, ay = x1 - (x1 - x0) / d1 * rr, y1 - (y1 - y0) / d1 * rr
            bx, by = x1 + (x2 - x1) / d2 * rr, y1 + (y2 - y1) / d2 * rr
            d += f' L{ax:.1f},{ay:.1f} Q{x1},{y1} {bx:.1f},{by:.1f}'
        d += f' L{pts[-1][0]},{pts[-1][1]}'
        self.path(d, col=col, sw=sw, dash=dash, arrow=arrow)

    def text(self, x, y, s, size=14, fill=INK, weight=400, anchor="start",
             spacing=None, mono=False, style=None, opacity=None):
        ls = f' letter-spacing="{spacing}"' if spacing else ''
        ff = f' font-family="{MONO}"' if mono else ''
        st = f' font-style="{style}"' if style else ''
        op = f' opacity="{opacity}"' if opacity is not None else ''
        body = re.sub(r'([\u2192\u2260\u2713\u2715\u21bb\u25d0])',
                      r'<tspan font-family="DejaVu Sans">\1</tspan>', esc(s))
        self.add(f'<text x="{x}" y="{y}" font-size="{size}" fill="{fill}" '
                 f'font-weight="{weight}" text-anchor="{anchor}"{ls}{ff}{st}{op}>'
                 f'{body}</text>')

    def texts(self, x, y, lines, size=13, fill=MUTED, weight=400, lh=18,
              anchor="start"):
        for i, ln in enumerate(lines):
            self.text(x, y + i * lh, ln, size=size, fill=fill, weight=weight,
                      anchor=anchor)


# ---- line icons (24x24 stroke paths) --------------------------------------
ICONS = {
    "database": '<ellipse cx="12" cy="5" rx="7" ry="3"/><path d="M5 5v14c0 1.7 3.1 3 7 3s7-1.3 7-3V5"/><path d="M5 12c0 1.7 3.1 3 7 3s7-1.3 7-3"/>',
    "chip": '<rect x="7" y="7" width="10" height="10" rx="2"/><rect x="10.5" y="10.5" width="3" height="3"/><path d="M10 7V4M14 7V4M10 20v-3M14 20v-3M7 10H4M7 14H4M20 10h-3M20 14h-3"/>',
    "chat": '<path d="M4 5.5A1.5 1.5 0 0 1 5.5 4h13A1.5 1.5 0 0 1 20 5.5v9a1.5 1.5 0 0 1-1.5 1.5H9l-5 4z"/><path d="M8 9h8M8 12.5h5"/>',
    "search": '<circle cx="11" cy="11" r="6.5"/><path d="M15.8 15.8 20.5 20.5"/>',
    "memory": '<circle cx="12" cy="12" r="3"/><circle cx="5" cy="6" r="2"/><circle cx="19" cy="6" r="2"/><circle cx="6" cy="19" r="2"/><circle cx="18" cy="19" r="2"/><path d="M6.5 7.5 9.8 10M17.5 7.5 14.2 10M7.5 17.5 9.8 14.2M16.5 17.5 14.2 14.2"/>',
    "tool": '<path d="M14.8 6.2a4.6 4.6 0 0 0-6.1 6.1L3 18l3 3 5.7-5.7a4.6 4.6 0 0 0 6.1-6.1L14 13l-3-3z"/>',
    "shield": '<path d="M12 3l7 2.8V12c0 4.4-3 7.4-7 9-4-1.6-7-4.6-7-9V5.8z"/><path d="M9 11.8l2.2 2.2L15.4 9.6"/>',
    "user": '<circle cx="12" cy="8" r="4"/><path d="M4.5 20.5c.8-3.8 3.8-5.5 7.5-5.5s6.7 1.7 7.5 5.5"/>',
    "nodes": '<circle cx="12" cy="5" r="2.4"/><circle cx="5" cy="19" r="2.4"/><circle cx="19" cy="19" r="2.4"/><path d="M10.8 7 6.4 16.8M13.2 7l4.4 9.8M7.4 19h9.2"/>',
    "doc": '<path d="M7 3h7l4 4v14H7z"/><path d="M14 3v4h4M10 12h5M10 16h5"/>',
    "clock": '<circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 2"/>',
    "key": '<circle cx="8" cy="15" r="4.5"/><path d="M11.2 11.8 20 3M16.5 6.5l3 3M13.8 9.2l2.4 2.4"/>',
    "queue": '<rect x="4" y="5" width="16" height="4.5" rx="1.5"/><rect x="4" y="14.5" width="16" height="4.5" rx="1.5"/><path d="M7 7.2h.01M7 16.7h.01"/>',
    "clipboard": '<rect x="6" y="4.5" width="12" height="16.5" rx="2"/><path d="M9.5 4.5a2.5 2.5 0 0 1 5 0"/><path d="M9.3 14.5l2 2 3.6-3.8"/>',
    "refresh": '<path d="M20 12a8 8 0 1 1-2.3-5.6"/><path d="M20.5 3.5v4h-4"/>',
    "ban": '<circle cx="12" cy="12" r="8.5"/><path d="M6 6l12 12"/>',
    "check": '<path d="M4.5 12.5l5 5L19.5 7"/>',
    "scale": '<path d="M12 4v13M6 20h12M12 6H5m7 0h7"/><path d="M5 6l-2.4 5.2a3.4 3.4 0 0 0 4.8 0zM19 6l-2.4 5.2a3.4 3.4 0 0 0 4.8 0z"/>',
    "layers": '<path d="M12 4 21 9l-9 5-9-5z"/><path d="M3.5 13.5 12 18l8.5-4.5"/>',
    "hash": '<path d="M9 4 7.5 20M16.5 4 15 20M4.5 9h16M4 15h16"/>',
    "link": '<path d="M10 14a4.5 4.5 0 0 0 6.4 0l3-3a4.5 4.5 0 1 0-6.4-6.4l-1.5 1.5"/><path d="M14 10a4.5 4.5 0 0 0-6.4 0l-3 3a4.5 4.5 0 1 0 6.4 6.4l1.5-1.5"/>',
}


def icon(svg, name, x, y, size=36, col=TEAL, bg=TEAL_BG):
    svg.rect(x, y, size, size, fill=bg, stroke="none", rx=9)
    sc = (size - 14) / 24
    svg.add(f'<g transform="translate({x + 7},{y + 7}) scale({sc:.3f})" '
            f'fill="none" stroke="{col}" stroke-width="1.9" '
            f'stroke-linecap="round" stroke-linejoin="round">{ICONS[name]}</g>')


def header(svg, title, subtitle, legend=None):
    svg.text(64, 62, title, size=23, weight=650, fill=INK)
    svg.text(64, 90, subtitle, size=14.5, fill=MUTED)
    if legend:
        x = svg.w - 64
        items = list(reversed(legend))
        for label, col, dash in items:
            wlab = len(label) * 7.4 + 52
            x -= wlab
            svg.line(x, 56, x + 34, 56, col=col, sw=1.8, dash=dash,
                     arrow={INK: "ink", AMBER: "amber", TEAL: "teal",
                            RED: "red", GREEN: "green"}.get(col, "ink"))
            svg.text(x + 42, 61, label, size=13, fill=MUTED)


def zone(svg, x, y, w, h, label, fill=ZONE, stroke=EDGE, dash=None):
    svg.rect(x, y, w, h, fill=fill, stroke=stroke, sw=1.1, rx=14, dash=dash)
    svg.text(x + 18, y + 27, label, size=11.5, weight=650, fill=FAINT,
             spacing="1.6")


def card(svg, x, y, w, h, ic, title, subs, col=TEAL, bg=TEAL_BG,
         stroke=EDGE, sw=1.2, title_size=16, right=None, right_col=None):
    svg.rect(x, y, w, h, fill=CARD, stroke=stroke, sw=sw, rx=11, shadow=True)
    if ic:
        icon(svg, ic, x + 16, y + (h - 38) / 2, 38, col, bg)
        tx = x + 68
    else:
        tx = x + 18
    if subs:
        svg.text(tx, y + h / 2 - 4, title, size=title_size, weight=620)
        svg.texts(tx, y + h / 2 + 18, subs, size=12.5, lh=16)
    else:
        svg.text(tx, y + h / 2 + 5.5, title, size=title_size, weight=620)
    if right:
        svg.text(x + w - 16, y + h / 2 + 4.5, right, size=12.5,
                 fill=right_col or col, weight=600, anchor="end")


def step(svg, x, y, n):
    svg.text(x, y, f"{n}.", size=12.5, fill=FAINT, weight=650, mono=True)


def note(svg, x, y, s, size=12.5, col=MUTED, anchor="start"):
    svg.text(x, y, s, size=size, fill=col, anchor=anchor)


# ---- policy-change overview ------------------------------------------------
def policy_overview():
    s = Svg(1600, 900)
    header(s, "One policy change, five caches",
           "Contractor access to project documents shortens from 30 days after project end to 14. Every layer that reused the old answer must hear it.",
           legend=[("change event", AMBER, "6 5")])
    # source of truth, left
    zone(s, 64, 140, 316, 560, "SOURCE OF TRUTH")
    card(s, 88, 196, 268, 92, "database", "Policy service",
         ["authoritative access rule"], col=NAVY, bg="#E4E9F0")
    s.rect(88, 312, 268, 150, fill=CARD, stroke=EDGE, rx=11, shadow=True)
    s.text(108, 348, "v17", size=17, weight=650, fill=FAINT, mono=True)
    s.text(160, 348, "30 days", size=17, fill=FAINT)
    s.line(108, 342, 268, 342, col=RED, sw=1.6)
    s.text(336, 348, "superseded", size=12, fill=RED, weight=600, anchor="end")
    s.line(108, 372, 336, 372, col=EDGE, sw=1)
    s.text(108, 410, "v18", size=17, weight=650, fill=TEAL, mono=True)
    s.text(160, 410, "14 days", size=17, weight=620)
    s.text(336, 410, "current", size=12, fill=TEAL, weight=600, anchor="end")
    s.text(108, 440, "commits 09:00 · no grandfathering", size=12, fill=MUTED)
    card(s, 88, 540, 268, 120, "user", "Contractor asks, 09:07",
         ["“Open this project document?”",
          "project ended 21 days ago", "day 21 > 14-day access"],
         col=BLUE, bg=BLUE_BG)
    # reuse layers, middle
    zone(s, 452, 140, 560, 560, "REUSE LAYERS — WHAT EACH ONE HOLDS")
    layers = [
        ("chip", "GPU KV / prefix", "prefix state only — not the rule",
         "compatibility check first"),
        ("chat", "Semantic answer", "cached answer: “Yes, you can open it”",
         "stale answer blocked"),
        ("search", "Retrieval / vector", "policy chunk quoting v17",
         "chunk revalidated"),
        ("memory", "Agent memory", "stored claim: “contractor has access”",
         "claim regenerated"),
        ("tool", "Tool result", "access result: access = true",
         "result rechecked"),
    ]
    ys = []
    for i, (ic, t, sub, act) in enumerate(layers):
        y = 196 + i * 100
        ys.append(y + 42)
        card(s, 476, y, 512, 84, ic, t, [sub], right=act)
    # dashed change-event spine from policy service to each layer
    s.elbow([(380, 242), (416, 242), (416, ys[-1])], col=AMBER, sw=1.7,
            dash="6 5", arrow=None)
    for cy in ys:
        s.line(416, cy, 468, cy, col=AMBER, sw=1.7, dash="6 5", arrow="amber")
    # outcomes, right
    zone(s, 1084, 140, 452, 560, "WHAT THE CONTRACTOR HEARS")
    s.rect(1108, 196, 404, 210, fill="#FDF6F4", stroke="#E3C4BC", rx=11,
           shadow=True)
    icon(s, "ban", 1132, 222, 38, RED, RED_BG)
    s.text(1184, 240, "Without coherence", size=16, weight=620, fill=RED)
    s.text(1184, 262, "each layer answers from yesterday", size=12.5, fill=MUTED)
    s.text(1132, 322, "“Yes, you can open it.”", size=20, weight=620)
    s.text(1132, 352, "Served from a stale v17 copy. The", size=13,
           fill=MUTED)
    s.text(1132, 372, "document should stay closed.", size=13, fill=MUTED)
    s.rect(1108, 446, 404, 210, fill="#F3F9F4", stroke="#BFDCC9", rx=11,
           shadow=True)
    icon(s, "shield", 1132, 472, 38, GREEN, GREEN_BG)
    s.text(1184, 490, "With coherence", size=16, weight=620, fill=GREEN)
    s.text(1184, 512, "validated against v18 before use", size=12.5, fill=MUTED)
    s.text(1132, 572, "“No — access ended after 14 days.”", size=20, weight=620)
    s.text(1132, 602, "Or, if it cannot verify: do not grant", size=13, fill=MUTED)
    s.text(1132, 622, "access or open the document.", size=13, fill=MUTED)
    s.elbow([(1012, 420), (1048, 420), (1048, 301), (1100, 301)], col=MUTED,
            sw=1.5, arrow="muted")
    s.elbow([(1012, 470), (1048, 470), (1048, 551), (1100, 551)], col=TEAL,
            sw=1.7, arrow="teal")
    note(s, 64, 756, "The GPU KV / prefix layer holds model state, not the access rule — it needs a compatibility check, not policy invalidation.")
    note(s, 64, 784, "Saying access is allowed is not granting it; authorization is checked again authoritatively before the document opens.")
    return s.done()


# ---- Figure 1 · architecture -----------------------------------------------
def figure1():
    s = Svg(1600, 1120)
    header(s, "Figure 1 · Coherence architecture",
           "A cache hit is only a candidate. It becomes usable after validation.",
           legend=[("request path", INK, None), ("change events", AMBER, "6 5")])
    # left column: request side
    zone(s, 64, 140, 280, 560, "REQUEST SIDE")
    card(s, 88, 196, 232, 88, "user", "Requester",
         ["“Open project doc?”", "Project ended 21 days ago"],
         col=BLUE, bg=BLUE_BG)
    card(s, 88, 330, 232, 104, "nodes", "Orchestrator",
         ["router + agent runtime"], col=BLUE, bg=BLUE_BG)
    card(s, 88, 500, 232, 128, "chip", "Compatibility check",
         ["model · prompt · tokenizer", "match? Only then route to", "a warm KV replica"],
         col=AMBER, bg=AMBER_BG, stroke="#E4CDA8")
    s.line(204, 284, 204, 322, col=INK, sw=1.7, arrow="ink")
    step(s, 216, 310, 1)
    s.line(204, 434, 204, 492, col=INK, sw=1.7, arrow="ink")
    step(s, 216, 470, 2)
    # cache stores
    zone(s, 404, 140, 384, 560, "FIVE CACHE LAYERS")
    stores = [
        ("chip", "GPU KV / prefix", "prefix state only — not the rule"),
        ("chat", "Semantic answer", "cached answer"),
        ("search", "Retrieval / vector", "policy chunk"),
        ("memory", "Agent memory", "stored claim"),
        ("tool", "Tool result", "access result"),
    ]
    for i, (ic, t, sub) in enumerate(stores):
        card(s, 428, 196 + i * 100, 336, 84, ic, t, [sub])
    s.elbow([(320, 382), (362, 382), (362, 238), (420, 238)], col=INK, sw=1.7,
            arrow="ink")
    step(s, 330, 368, 3)
    # candidate hits into validation gate: all five stores feed one
    # vertical trunk (x=820, spanning every store row), which branches
    # into the gate at y=420
    s.elbow([(764, 238), (820, 238), (820, 638)], col=MUTED, sw=1.4, arrow=None)
    for i in range(5):
        cy = 238 + i * 100
        s.line(764, cy, 820, cy, col=MUTED, sw=1.4)
        s.add(f'<circle cx="820" cy="{cy}" r="3" fill="{MUTED}"/>')
    s.line(820, 420, 876, 420, col=INK, sw=1.7, arrow="ink")
    s.add(f'<circle cx="820" cy="420" r="3.5" fill="{INK}"/>')
    # label sits in the gap between the semantic (y=338) and retrieval
    # (y=438) branches so no connector crosses the text
    s.add('<text x="806" y="388" font-size="12.5" fill="' + MUTED +
          '" text-anchor="middle" transform="rotate(-90 806 388)">'
          '4. candidates</text>')
    # validation gate
    s.rect(884, 330, 252, 180, fill=CARD, stroke=TEAL, sw=2, rx=12, shadow=True)
    icon(s, "shield", 908, 354, 40, TEAL, TEAL_BG)
    s.text(962, 374, "Validation gate", size=17, weight=650)
    s.text(962, 396, "step 5", size=12, fill=FAINT, mono=True)
    s.texts(908, 440, ["epoch + dependency + permission",
                       "checked against authoritative state"],
            size=12.5, lh=17)
    s.text(908, 488, "candidate ≠ usable", size=13.5, weight=650, fill=AMBER)
    # rejected loop back to stores
    s.elbow([(1010, 510), (1010, 716), (596, 716), (596, 688)], col=RED, sw=1.5,
            dash="6 5", arrow="red")
    # label under the horizontal run, clear of the amber invalidate
    # riser at x=500 and the Use/answer card at x=884. Start-anchored:
    # middle-anchored text containing the arrow tspan mis-renders in
    # cairosvg (glyphs before the arrow overlap the following word).
    s.text(548, 744, "rejected → recompute from v18 · re-cache", size=12.5,
            fill=RED)
    # authoritative state
    zone(s, 1196, 140, 340, 370, "AUTHORITATIVE STATE")
    card(s, 1220, 196, 292, 80, "database", "Policy service",
         ["v18 · 14 days after project end"], col=NAVY, bg="#E4E9F0")
    card(s, 1220, 292, 292, 80, "key", "Auth service",
         ["permission scope"], col=NAVY, bg="#E4E9F0")
    card(s, 1220, 388, 292, 80, "hash", "Epoch registry",
         ["current epoch per evidence item"], col=NAVY, bg="#E4E9F0")
    # dependency lookup sits with the gate side of authoritative state
    card(s, 884, 196, 252, 92, "link", "Dependency lookup",
         ["evidence → dependents"], col=NAVY, bg="#E4E9F0")
    s.elbow([(1010, 330), (1010, 296)], col=INK, sw=1.5, arrow="ink")
    s.text(1022, 318, "which entries depend on it?", size=12, fill=MUTED)
    s.elbow([(1136, 392), (1166, 392), (1166, 428), (1212, 428)], col=INK,
            sw=1.7, arrow="ink")
    s.text(1148, 454, "validate", size=12, fill=MUTED)
    # use / answer + final authorization check + access grant
    card(s, 884, 740, 208, 96, "chat", "Use / answer",
         ["only if validated"], col=GREEN, bg=GREEN_BG, stroke="#BFDCC9")
    s.elbow([(950, 510), (950, 700), (950, 732)], col=GREEN, sw=1.8,
            arrow="green")
    step(s, 962, 640, 6)
    card(s, 1116, 740, 176, 96, "clipboard", "Final check",
         ["authorization,", "before granting"], col=AMBER, bg=AMBER_BG,
         stroke="#E4CDA8", title_size=15)
    card(s, 1316, 740, 192, 96, "key", "Access grant",
         ["if allowed", "under v18"], title_size=15)
    s.line(1092, 788, 1108, 788, col=INK, sw=1.7, arrow="ink")
    step(s, 1094, 776, 7)
    s.line(1292, 788, 1308, 788, col=INK, sw=1.7, arrow="ink")
    step(s, 1294, 776, 8)
    s.elbow([(1204, 740), (1204, 540), (1366, 540), (1366, 476)], col=MUTED,
            sw=1.4, dash="2 4", arrow="muted")
    s.text(1216, 620, "authoritative", size=12, fill=MUTED)
    note(s, 884, 872, "Day 21 > 14 days → no access grant. The cached “yes” never opens the document.")
    # durable event bus band
    s.rect(404, 930, 1132, 118, fill="#FDF8EF", stroke="#E4CDA8", sw=1.2,
           rx=14, dash="7 6")
    icon(s, "queue", 432, 966, 42, AMBER, AMBER_BG)
    s.text(492, 960, "DURABLE EVENT BUS", size=11.5, weight=650, fill=AMBER,
           spacing="1.6")
    s.text(492, 992, "PolicyChanged v18 · PermissionRevoked · DocumentDeleted",
            size=15, weight=600, mono=True)
    s.text(492, 1018, "replayable, at-least-once — dependency lookup marks affected entries stale",
            size=12.5, fill=MUTED)
    # publish: policy/auth down to bus
    s.elbow([(1524, 510), (1524, 922)], col=AMBER, sw=1.6, dash="6 5",
            arrow="amber")
    s.text(1512, 720, "publish", size=12, fill=AMBER, anchor="end")
    # invalidate: bus up into stores + dependency lookup
    s.elbow([(500, 930), (500, 708)], col=AMBER, sw=1.6, dash="6 5",
            arrow="amber")
    s.text(512, 846, "invalidate dependents in every layer", size=12, fill=AMBER)
    note(s, 64, 1088, "Events make caches converge eventually. Validation is what protects the request that arrives before the event does.")
    return s.done()


# ---- Figure 2 · dependency graph -------------------------------------------
def figure2():
    s = Svg(1600, 940)
    header(s, "Figure 2 · What one policy change invalidates",
           "Arrows point from evidence to dependents: A → B means B depends on A, so a change to A affects B.")
    # commit line
    s.rect(64, 128, 1472, 56, fill=NAVY, stroke=NAVY, rx=10)
    s.text(92, 163, "Policy v18 commits", size=16, weight=650, fill="#FFFFFF")
    s.text(300, 163, "contractor access 30 days → 14 days after project end", size=15, fill="#B9C6D4")
    s.text(1508, 163, "steps 1–5", size=13, fill="#8FA3B8",
           anchor="end", mono=True)
    chain = [
        ("doc", "Policy v17", ["evidence", "30 days after project end"], "◐ SUPERSEDED", AMBER),
        ("search", "Retrieved chunk", ["retrieval / vector", "chunk quoting v17"],
         "✓ REVALIDATED", TEAL),
        ("chat", "Cached answer", ["semantic cache", "“Yes, you can open it”"],
         "✕ BLOCKED", RED),
        ("memory", "Agent claim", ["agent memory", "“contractor has access”"],
         "↻ REGENERATED", BLUE),
        ("tool", "Access conclusion", ["tool result", "access = true"],
         "↻ REGENERATED", BLUE),
        ("key", "Pending access grant", ["action waiting", "to execute"],
         "✕ BLOCKED — HELD", RED),
    ]
    x0, w, gap, y, h = 64, 226, 23.2, 248, 216
    for i, (ic, t, subs, status, col) in enumerate(chain):
        x = x0 + i * (w + gap)
        s.rect(x, y, w, h, fill=CARD, stroke=EDGE, rx=12, shadow=True)
        s.rect(x + 16, y + 14, w - 32, 4, fill=col, stroke="none", rx=2)
        icon(s, ic, x + 20, y + 26, 40, col,
             {AMBER: AMBER_BG, TEAL: TEAL_BG, RED: RED_BG, BLUE: BLUE_BG}[col])
        s.text(x + 20, y + 108, t, size=16.5, weight=620)
        s.texts(x + 20, y + 134, subs, size=12.5, lh=17)
        s.line(x + 20, y + h - 48, x + w - 20, y + h - 48, col=EDGE, sw=1)
        s.text(x + 20, y + h - 20, status, size=12.5, weight=650, fill=col,
               spacing="0.6")
        if i < 5:
            ax = x + w + 3
            s.line(ax, y + h / 2, ax + gap - 6, y + h / 2, col=INK, sw=1.8,
                   arrow="ink")
            s.text(ax + gap / 2 - 3, y + h / 2 - 14, str(i + 1), size=12.5,
                   fill=FAINT, weight=650, anchor="middle", mono=True)
    s.text(64, 512, "The access conclusion is regenerated under v18 before the held access grant can move.",
           size=12.5, fill=MUTED)
    # unrelated branch
    zone(s, 64, 556, 880, 252, "NO PATH FROM POLICY v17 — NO WORK NEEDED")
    s.rect(92, 622, 368, 150, fill=CARD, stroke=EDGE, rx=12, shadow=True)
    icon(s, "database", 116, 646, 40, MUTED, ZONE)
    s.text(172, 668, "Independent evidence", size=16, weight=620)
    s.texts(116, 712, ["project end date, from the project record"], size=12.5)
    s.text(116, 748, "— UNCHANGED", size=12.5, weight=650, fill=MUTED,
           spacing="0.6")
    s.line(468, 697, 540, 697, col=MUTED, sw=1.7, arrow="muted")
    s.rect(548, 622, 368, 150, fill=CARD, stroke="#BFDCC9", rx=12, shadow=True)
    icon(s, "memory", 572, 646, 40, GREEN, GREEN_BG)
    s.text(628, 668, "Unrelated claim", size=16, weight=620)
    s.texts(572, 712, ["agent memory: “team roster confirmed”"], size=12.5)
    s.text(572, 748, "✓ UNAFFECTED — preserved as-is", size=12.5, weight=650,
           fill=GREEN, spacing="0.6")
    # reading guide
    zone(s, 976, 556, 560, 252, "HOW TO READ THIS")
    rows = [
        (RED, "✕  blocked", "must not be served or executed"),
        (TEAL, "✓  revalidated / unaffected", "checked, still safe to use"),
        (BLUE, "↻  regenerated", "rebuilt from current evidence"),
        (AMBER, "◐  superseded", "replaced by a newer version"),
    ]
    for i, (col, a, b) in enumerate(rows):
        yy = 632 + i * 44
        s.text(1004, yy, a, size=14, weight=620, fill=col)
        s.text(1296, yy, b, size=13, fill=MUTED)
    note(s, 64, 884, "Targeted invalidation: only dependents of the changed evidence are touched. Unrelated memory survives;")
    note(s, 64, 908, "the pending access grant stays held until the access conclusion is regenerated under v18 and passes the final check.")
    return s.done()


# ---- Figure 3 · sequence race ----------------------------------------------
def figure3():
    s = Svg(1600, 1100)
    header(s, "Figure 3 · The race validation has to win",
           "The invalidation event is late. Validation stops the stale answer anyway.",
           legend=[("request path", INK, None), ("events", AMBER, "6 5")])
    cols = [
        ("user", "Requester", BLUE, BLUE_BG),
        ("nodes", "Orchestrator", BLUE, BLUE_BG),
        ("layers", "Cache layers", TEAL, TEAL_BG),
        ("database", "Authoritative service", NAVY, "#E4E9F0"),
        ("queue", "Durable event bus", AMBER, AMBER_BG),
    ]
    xs = [220, 520, 820, 1140, 1420]
    for (ic, name, col, bg), x in zip(cols, xs):
        w = 252 if x == 1140 else 216
        s.rect(x - w / 2, 132, w, 64, fill=CARD, stroke=EDGE, rx=11,
               shadow=True)
        icon(s, ic, x - w / 2 + 14, 145, 38, col, bg)
        s.text(x - w / 2 + 64, 161, name, size=14.5, weight=620)
        if x == 1140:
            s.text(x - w / 2 + 64, 181, "+ epoch registry", size=12, fill=MUTED)
        s.line(x, 196, x, 986, col="#C9D2DD", sw=1.3, dash="4 6")
    def msg(x1, x2, y, label, col=INK, arrow="ink", dash=None, weight=500,
            size=13.5, sub=None, lx=None):
        s.line(x1, y, x2, y, col=col, sw=1.7, dash=dash, arrow=arrow)
        s.text(lx if lx is not None else min(x1, x2) + 6, y - 12, label,
               size=size, fill=col if col != INK else INK, weight=weight)
        if sub:
            s.text(lx if lx is not None else min(x1, x2) + 6, y + 22, sub,
                   size=12, fill=MUTED)
    def when(y, t):
        s.text(64, y + 4, t, size=12.5, fill=FAINT, weight=600, mono=True)
    # commit + publish
    when(248, "09:00:00.000")
    s.text(1140, 228, "commit policy v18 · access ends after 14 days", size=13.5,
           weight=620, anchor="middle")
    msg(1140, 1412, 268, "publish PolicyChanged v18", col=AMBER, arrow="amber",
        dash="6 5", lx=1152)
    s.text(1420, 292, "delivery delayed…", size=12, fill=AMBER, anchor="middle")
    # request
    when(330, "+50 ms")
    msg(220, 512, 330, "“Can I open this project document?”", weight=600,
        sub="project ended 21 days ago")
    msg(520, 812, 392, "look up candidate", sub="semantic · retrieval · memory · tool")
    when(470, "+100 ms")
    msg(820, 528, 470, "candidate: v17 “yes, access allowed”", col=RED,
        arrow="red", weight=620, lx=536)
    s.text(520, 512, "candidate ≠ usable", size=12.5, fill=RED, weight=650)
    msg(520, 1132, 556, "validate epoch + dependencies + permission")
    msg(1140, 528, 618, "REJECT — v17 superseded by v18; recompute", col=RED,
        arrow="red", weight=620, lx=536)
    s.text(520, 660, "recompute from v18, re-cache fresh copies", size=12.5,
           fill=TEAL, weight=600)
    # late invalidation
    when(716, "+300 ms")
    msg(1420, 828, 716, "invalidation arrives — copies evicted", col=AMBER,
        arrow="amber", dash="6 5", lx=900)
    s.text(900, 742, "useful cleanup, but too late to protect this request",
           size=12, fill=MUTED)
    # final check
    msg(520, 1132, 796, "final authorization check (day 21 vs 14-day access)")
    msg(1140, 528, 852, "access denied — do not open", col=GREEN,
        arrow="green", weight=620, lx=536)
    msg(520, 228, 908, "“No — access ended after 14 days”", col=GREEN,
        arrow="green", weight=620, lx=228)
    # alt box
    s.rect(220, 946, 920, 84, fill="#FDF6F4", stroke="#E3C4BC", rx=11,
           dash="7 6")
    s.text(248, 980, "alt", size=12, weight=650, fill=RED, mono=True)
    s.text(292, 980, "Validation unavailable → don't use the candidate, don't grant access.",
           size=14.5, weight=620, fill=RED)
    s.text(292, 1006, "Reply “I can't verify this yet”, retry or escalate — document stays closed.",
           size=13, fill=MUTED)
    note(s, 64, 1072, "GPU KV / prefix state is compatibility-checked separately — it does not hold the contractor-access rule.")
    return s.done()


# ---- charts -----------------------------------------------------------------
STRATS = ["TTL only", "Short TTL", "Event\ninvalidation", "Invalidation\n+ validation"]
STRATS_SHORT = ["TTL only", "Short TTL", "Event\ninvalid.", "Invalidation\n+ validation"]
SCOL = ["#B3402E", "#C26A0A", "#3E6D9C", "#0E7C7B"]


def panel(s, x, y, w, h, title, sub=None):
    s.rect(x, y, w, h, fill=CARD, stroke=EDGE, rx=14, shadow=True)
    s.text(x + 24, y + 38, title, size=15.5, weight=650)
    if sub:
        s.text(x + 24, y + 60, sub, size=12, fill=MUTED)


def legend_row(s, x, y, items):
    for label, col in items:
        s.rect(x, y - 11, 14, 14, fill=col, stroke="none", rx=3)
        s.text(x + 21, y + 1, label, size=12.5, fill=MUTED)
        x += 21 + len(label) * 7.0 + 26


def figure4():
    s = Svg(1600, 960, grid=False)
    header(s, "Figure 4 · Four strategies, identical traces",
           "10 seeds × 15,000 requests per strategy · 98% dependency coverage · simulation, synthetic units")
    legend_row(s, 760, 62, list(zip(
        ["TTL only", "Short TTL", "Event invalidation", "Invalidation + validation"],
        SCOL)))
    # Panel A: issue breakdown, log scale
    panel(s, 64, 128, 640, 620, "A · Served issue breakdown",
          "% of served requests, pooled · log scale · unauthorized served = 0 in all")
    groups = ["stale", "deleted", "model / prompt\nmismatch", "KV deployment\nmismatch"]
    vals = [  # per group, per strategy
        [3.06, 0.111, 0.147, 0.073],
        [0.170, 0.00867, 0.0065, 0.00578],
        [6.51, 0.283, 0.118, 0.0],
        [0.344, 0.00939, 0.0434, 0.0],
    ]
    labels = [["3.06%", "0.111%", "0.147%", "0.073%"],
              ["0.170%", "0.00867%", "0.0065%", "0.00578%"],
              ["6.51%", "0.283%", "0.118%", "0"],
              ["0.344%", "0.00939%", "0.0434%", "0"]]
    ax, ay, aw, ah = 128, 240, 520, 400  # plot area, ay top
    lo, hi = -3.0, 1.15  # log10 range
    def ly(v):
        return ay + ah - (math.log10(max(v, 0.001)) - lo) / (hi - lo) * ah
    for gv, gl in [(10, "10"), (1, "1"), (0.1, "0.1"), (0.01, "0.01"),
                   (0.001, "0.001")]:
        yy = ly(gv)
        s.line(ax, yy, ax + aw, yy, col="#E7EBF0", sw=1)
        s.text(ax - 10, yy + 4, gl, size=11.5, fill=FAINT, anchor="end",
               mono=True)
    s.text(ax - 10, ay - 14, "%", size=11.5, fill=FAINT, anchor="end")
    gw = aw / 4
    for gi, g in enumerate(groups):
        gx = ax + gi * gw
        for si in range(4):
            bx = gx + 14 + si * 30
            v = vals[gi][si]
            top = ly(v) if v > 0 else ay + ah
            s.rect(bx, top, 24, ay + ah - top, fill=SCOL[si], stroke="none",
                   rx=3)
            s.add(f'<text x="{bx + 14}" y="{top - 7}" font-size="10.5" '
                  f'fill="{MUTED}" text-anchor="start" '
                  f'transform="rotate(-52 {bx + 14} {top - 7})">'
                  f'{labels[gi][si]}</text>')
        for li, ln in enumerate(g.split("\n")):
            s.text(gx + gw / 2, ay + ah + 26 + li * 17, ln, size=12.5,
                   fill=MUTED, anchor="middle")
    s.line(ax, ay + ah, ax + aw, ay + ah, col="#C9D2DD", sw=1.2)
    # Panel B: served from cache
    panel(s, 736, 128, 400, 620, "B · Served from cache",
          "% of all requests · mean of 10 seeds, 95% CI")
    any_v = [80.54, 40.14, 79.63, 78.77]
    full_v = [50.48, 21.36, 49.17, 48.69]
    any_ci = [(80.04, 81.04), (39.65, 40.63), (79.10, 80.16), (78.06, 79.48)]
    full_ci = [(50.06, 50.91), (20.94, 21.79), (48.77, 49.56), (48.19, 49.19)]
    bx0, by, bw, bh = 800, 240, 288, 400
    def byy(v):
        return by + bh - v / 90 * bh
    for gv in [0, 30, 60, 90]:
        yy = byy(gv)
        s.line(bx0, yy, bx0 + bw, yy, col="#E7EBF0", sw=1)
        s.text(bx0 - 10, yy + 4, str(gv), size=11.5, fill=FAINT,
               anchor="end", mono=True)
    for si in range(4):
        gx = bx0 + si * 72
        for j, (v, ci) in enumerate([(any_v[si], any_ci[si]),
                                     (full_v[si], full_ci[si])]):
            x = gx + 6 + j * 30
            op = 1.0 if j == 0 else 0.38
            s.rect(x, byy(v), 26, by + bh - byy(v), fill=SCOL[si],
                   stroke="none", rx=3, opacity=op)
            s.line(x + 13, byy(ci[1]), x + 13, byy(ci[0]), col=INK, sw=1.3)
            s.line(x + 8, byy(ci[1]), x + 18, byy(ci[1]), col=INK, sw=1.3)
            s.line(x + 8, byy(ci[0]), x + 18, byy(ci[0]), col=INK, sw=1.3)
        for li, ln in enumerate(STRATS[si].split("\n")):
            s.text(gx + 36, by + bh + 26 + li * 17, ln, size=11.5,
                   fill=MUTED, anchor="middle")
    s.line(bx0, by + bh, bx0 + bw, by + bh, col="#C9D2DD", sw=1.2)
    s.rect(800, 700, 14, 14, fill=INK, stroke="none", rx=3)
    s.text(822, 712, "any layer served", size=12.5, fill=MUTED)
    s.rect(800, 726, 14, 14, fill=INK, stroke="none", rx=3, opacity=0.38)
    s.text(822, 738, "fully from cache", size=12.5, fill=MUTED)
    # Panel C: cost
    panel(s, 1168, 128, 368, 620, "C · Cost per request",
          "mean synthetic cost units · latency annotated")
    cost = [5.05, 10.94, 5.34, 5.81]
    cost_ci = [(5.01, 5.09), (10.86, 11.03), (5.29, 5.39), (5.75, 5.87)]
    lat = [119, 258, 124, 129]
    cx0, cy, cw, ch = 1232, 240, 256, 400
    def cyy(v):
        return cy + ch - v / 12 * ch
    for gv in [0, 4, 8, 12]:
        yy = cyy(gv)
        s.line(cx0, yy, cx0 + cw, yy, col="#E7EBF0", sw=1)
        s.text(cx0 - 10, yy + 4, str(gv), size=11.5, fill=FAINT,
               anchor="end", mono=True)
    for si in range(4):
        gx = cx0 + si * 64
        x = gx + 10
        s.rect(x, cyy(cost[si]), 42, cy + ch - cyy(cost[si]), fill=SCOL[si],
               stroke="none", rx=4)
        lo_c, hi_c = cost_ci[si]
        s.line(x + 21, cyy(hi_c), x + 21, cyy(lo_c), col=INK, sw=1.3)
        s.text(x + 21, cyy(cost[si]) - 26, f"{cost[si]:.2f}", size=13,
               weight=650, anchor="middle")
        s.text(x + 21, cyy(cost[si]) - 9, f"lat {lat[si]}", size=11,
               fill=MUTED, anchor="middle")
        for li, ln in enumerate(STRATS_SHORT[si].split("\n")):
            s.text(gx + 32, cy + ch + 26 + li * 17, ln, size=11.5,
                   fill=MUTED, anchor="middle")
    s.line(cx0, cy + ch, cx0 + cw, cy + ch, col="#C9D2DD", sw=1.2)
    note(s, 64, 806, "Pooled content issues: TTL only 3.233% (4,476 / 138,467) · short TTL 0.119% · event invalidation 0.153% · invalidation + validation 0.079% (109 / 138,372).")
    note(s, 64, 834, "Short TTL nearly matches validation on issues but serves far less from cache at roughly double the cost. Identical saved traces replayed per strategy.")
    note(s, 64, 862, "Synthetic mechanism test — not production rates.", col=FAINT)
    return s.done()


def figure5():
    s = Svg(1600, 900, grid=False)
    header(s, "Figure 5 · Sensitivity: coverage, delay, availability",
           "Content issues, % of served requests · mean of 10 seeds with 95% CI band · same 10 traces throughout")
    legend_row(s, 980, 62, [("Event invalidation", "#3E6D9C"),
                            ("Invalidation + validation", "#0E7C7B")])
    panels = [
        ("A · Dependency coverage", "captured dependencies (%)",
         [100, 99, 98, 95, 90],
         [(0.0411, 0.024, 0.0582), (0.0829, 0.0478, 0.118),
          (0.1534, 0.0786, 0.2282), (0.264, 0.1869, 0.3411),
          (0.4492, 0.3522, 0.5462)],
         [(0.0, 0.0, 0.0), (0.0288, 0.0136, 0.0439),
          (0.0788, 0.0485, 0.1091), (0.1539, 0.1165, 0.1913),
          (0.287, 0.2225, 0.3514)],
         ["0.041%", "0.083%", "0.153%", "0.264%", "0.449%"],
         ["0%", "0.029%", "0.079%", "0.154%", "0.287%"]),
        ("B · Propagation delay", "delay multiplier (× trace delay)",
         [0, 1, 5],
         [(0.1159, 0.0456, 0.1862), (0.1534, 0.0786, 0.2282),
          (0.2805, 0.1971, 0.3639)],
         [(0.0788, 0.0485, 0.1091), (0.0788, 0.0485, 0.1091),
          (0.0795, 0.0481, 0.111)],
         ["0.116%", "0.153%", "0.281%"],
         ["0.079%", "0.079%", "0.080%"]),
        ("C · Registry availability", "registry availability (%)",
         [100, 99, 95],
         [(0.1527, 0.0776, 0.2277), (0.1534, 0.0786, 0.2282),
          (0.1621, 0.0877, 0.2364)],
         [(0.081, 0.0509, 0.1111), (0.0788, 0.0485, 0.1091),
          (0.0761, 0.0339, 0.1183)],
         ["0.153%", "0.153%", "0.162%"],
         ["0.081%", "0.079%", "0.076%"]),
    ]
    ymax = 0.58
    for pi, (title, xlabel, xs, ev, va, ev_lab, va_lab) in enumerate(panels):
        px = 64 + pi * 504
        panel(s, px, 128, 472, 600, title, xlabel)
        ax, ay, aw, ah = px + 72, 232, 344, 400
        def yy(v):
            return ay + ah - v / ymax * ah
        for gv in [0, 0.1, 0.2, 0.3, 0.4, 0.5]:
            s.line(ax, yy(gv), ax + aw, yy(gv), col="#E7EBF0", sw=1)
            if pi == 0:
                s.text(ax - 10, yy(gv) + 4, f"{gv:.1f}", size=11.5,
                       fill=FAINT, anchor="end", mono=True)
        if pi == 0:
            s.text(ax - 10, ay - 14, "%", size=11.5, fill=FAINT, anchor="end")
            # short-TTL reference
            s.line(ax, yy(0.119), ax + aw, yy(0.119), col="#C26A0A", sw=1.4,
                   dash="6 5")
            s.text(ax + aw, yy(0.119) - 9, "short TTL reference 0.119%",
                   size=11.5, fill="#C26A0A", anchor="end")
            s.text(ax + aw, ay + 16, "TTL only 3.23% — off scale", size=11.5,
                   fill="#B3402E", anchor="end")
        xmin, xmax = min(xs), max(xs)
        def xx(v):
            # keep given left-to-right sequence (100 -> 90 etc.)
            return ax + (xmax - v) / (xmax - xmin) * aw if pi != 1 else \
                ax + (v - xmin) / (xmax - xmin) * aw
        for series, col, labs, dy in [(ev, "#3E6D9C", ev_lab, -14),
                                      (va, "#0E7C7B", va_lab, 24)]:
            pts = [(xx(x), yy(v[0])) for x, v in zip(xs, series)]
            band = " ".join(f"{xx(x):.1f},{yy(v[2]):.1f}"
                            for x, v in zip(xs, series))
            band += " " + " ".join(f"{xx(x):.1f},{yy(v[1]):.1f}"
                                   for x, v in reversed(list(zip(xs, series))))
            s.add(f'<polygon points="{band}" fill="{col}" opacity="0.13"/>')
            s.path("M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in pts),
                   col=col, sw=2.4)
            for k, ((x, y), lab) in enumerate(zip(pts, labs)):
                s.add(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="5" fill="{col}" '
                      f'stroke="#FFFFFF" stroke-width="1.6"/>')
                anchor = "middle"
                lx, ldy = x, dy
                if x < ax + 30:
                    anchor, lx = "start", x + 9
                    if dy > 0:
                        ldy = -10
                elif x > ax + aw - 30:
                    anchor, lx = "end", x + 4
                if pi == 0 and dy > 0 and k == 3:
                    ldy = 32
                if pi == 0 and dy > 0 and k == 1:
                    ldy, lx, anchor = -12, x + 10, "start"
                if pi == 2 and k == 1:
                    lx += 18
                s.text(lx, y + ldy, lab, size=11.5, fill=col, weight=600,
                       anchor=anchor)
        for x in xs:
            s.text(xx(x), ay + ah + 28, str(x), size=12, fill=MUTED,
                   anchor="middle", mono=True)
        s.line(ax, ay + ah, ax + aw, ay + ah, col="#C9D2DD", sw=1.2)
    note(s, 64, 788, "Coverage is the binding constraint: at 90% captured dependencies, validation issues rise to 0.287%.")
    note(s, 64, 816, "Delay hurts event-only invalidation (0.116% → 0.281% at 5×) while read-time validation stays flat; registry availability barely moves either line.")
    note(s, 64, 844, "Synthetic mechanism test — not production rates.", col=FAINT)
    return s.done()


FIGURES = {
    "policy-change-overview": policy_overview,
    "figure1-architecture": figure1,
    "figure2-dependency-graph": figure2,
    "figure3-sequence-race": figure3,
    "figure4-benchmark": figure4,
    "figure5-sensitivity": figure5,
}


def main():
    import cairosvg
    for name, fn in FIGURES.items():
        svg = fn()
        with open(os.path.join(OUT, name + ".svg"), "w") as f:
            f.write(svg)
        cairosvg.svg2png(bytestring=svg.encode(),
                         write_to=os.path.join(OUT, name + ".png"),
                         output_width=2400)
        print(name, "ok")


if __name__ == "__main__":
    main()
