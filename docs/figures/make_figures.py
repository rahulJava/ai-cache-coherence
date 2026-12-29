#!/usr/bin/env python3
"""Editable source for the article figures.

Figure order follows first appearance in the article:
  Figure 1 dependency graph, Figure 2 architecture, Figure 3 sequence,
  Figure 4 benchmark, Figure 5 sensitivity.
The policy-change overview is unnumbered supplementary material.
The opening image (hero.png) is NOT generated here and must not be touched.

Diagrams are hand-placed SVG with live text. Charts (Figures 4-5) are
generated from ../../results/*.json and ../../configs/main.json, so after
the simulator results change, one rerun refreshes every chart number:

    cd docs/figures && PYTHONPATH=/tmp/pylibs python3 make_figures.py

(cairosvg is only needed to render PNGs from the SVGs; without it the
SVGs and .mmd sources are still written.)
"""
import html
import json
import math
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
RESULTS = os.path.join(REPO, "results")
CONFIG = os.path.join(REPO, "configs", "main.json")

BG = "#FAFAF8"; INK = "#17222E"; MUTED = "#52606E"; FAINT = "#7C8896"
EDGE = "#D5DCE5"; ZONE = "#EFF3F7"; CARD = "#FFFFFF"; NAVY = "#1B2A3A"
TEAL = "#0B7372"; TEAL_BG = "#E4F1F0"; AMBER = "#B25E05"; AMBER_BG = "#FBF0DE"
RED = "#AE3A28"; RED_BG = "#FAECE9"; GREEN = "#1C7348"; GREEN_BG = "#E7F3EB"
BLUE = "#38648F"; BLUE_BG = "#E9EFF6"; GREY_BG = "#EEF1F4"
FONT = "Inter, 'Noto Sans', 'DejaVu Sans', 'Helvetica Neue', Arial, sans-serif"
MONO = "'JetBrains Mono', 'DejaVu Sans Mono', monospace"
STRATEGIES = [("ttl_only", "TTL only", "#B3402E"),
              ("short_ttl", "Short TTL", "#C26A0A"),
              ("event_invalidation", "Event invalidation", "#3E6D9C"),
              ("invalidation_plus_validation", "Invalidation + validation", "#0B7372")]


def esc(s):
    return html.escape(str(s), quote=True)


class Svg:
    def __init__(self, w, h, title, desc, grid=True):
        self.w, self.h, self.parts = w, h, []
        defs = ['<defs>',
                '<filter id="sh" x="-20%" y="-20%" width="140%" height="140%">'
                '<feDropShadow dx="0" dy="1.5" stdDeviation="2.5" '
                'flood-color="#17222E" flood-opacity="0.07"/></filter>']
        for name, col in [("ink", INK), ("teal", TEAL), ("amber", AMBER),
                          ("red", RED), ("green", GREEN), ("blue", BLUE),
                          ("muted", MUTED)]:
            defs.append(f'<marker id="ar-{name}" viewBox="0 0 10 10" refX="8.5" refY="5" '
                        f'markerWidth="6.5" markerHeight="6.5" orient="auto-start-reverse">'
                        f'<path d="M0.5,1 L9,5 L0.5,9 z" fill="{col}"/></marker>')
        if grid:
            defs.append('<pattern id="dots" width="26" height="26" patternUnits="userSpaceOnUse">'
                        '<circle cx="1.2" cy="1.2" r="1.2" fill="#DFE5EC"/></pattern>')
        defs.append('</defs>')
        self.parts.append(f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
                          f'viewBox="0 0 {w} {h}" font-family="{FONT}" role="img">')
        self.parts.append(f'<title>{esc(title)}</title><desc>{esc(desc)}</desc>')
        self.parts.extend(defs)
        self.parts.append(f'<rect width="{w}" height="{h}" fill="{BG}"/>')
        if grid:
            self.parts.append(f'<rect width="{w}" height="{h}" fill="url(#dots)"/>')

    def add(self, s):
        self.parts.append(s)

    def done(self):
        self.parts.append('</svg>')
        return "\n".join(self.parts)

    def rect(self, x, y, w, h, fill=CARD, stroke=EDGE, sw=1.3, rx=12,
             dash=None, shadow=False, opacity=None):
        d = f' stroke-dasharray="{dash}"' if dash else ''
        sh = ' filter="url(#sh)"' if shadow else ''
        op = f' opacity="{opacity}"' if opacity is not None else ''
        self.add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" '
                 f'fill="{fill}" stroke="{stroke}" stroke-width="{sw}"{d}{sh}{op}/>')

    def line(self, x1, y1, x2, y2, col=INK, sw=2, dash=None, arrow=None, opacity=None):
        d = f' stroke-dasharray="{dash}"' if dash else ''
        a = f' marker-end="url(#ar-{arrow})"' if arrow else ''
        op = f' opacity="{opacity}"' if opacity is not None else ''
        self.add(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{col}" '
                 f'stroke-width="{sw}" stroke-linecap="round"{d}{a}{op}/>')

    def path(self, d, col=INK, sw=2, dash=None, arrow=None, fill="none", opacity=None):
        ds = f' stroke-dasharray="{dash}"' if dash else ''
        a = f' marker-end="url(#ar-{arrow})"' if arrow else ''
        op = f' opacity="{opacity}"' if opacity is not None else ''
        self.add(f'<path d="{d}" fill="{fill}" stroke="{col}" stroke-width="{sw}" '
                 f'stroke-linecap="round" stroke-linejoin="round"{ds}{a}{op}/>')

    def curve(self, x1, y1, x2, y2, col=INK, sw=2, dash=None, arrow="ink", opacity=None):
        mx = (x1 + x2) / 2
        self.path(f'M{x1},{y1} C{mx},{y1} {mx},{y2} {x2},{y2}',
                  col=col, sw=sw, dash=dash, arrow=arrow, opacity=opacity)

    def elbow(self, pts, col=INK, sw=2, dash=None, arrow="ink", r=12):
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

    def text(self, x, y, s, size=16, fill=INK, weight=400, anchor="start",
             spacing=None, mono=False, style=None):
        ls = f' letter-spacing="{spacing}"' if spacing else ''
        ff = f' font-family="{MONO}"' if mono else ''
        st = f' font-style="{style}"' if style else ''
        body = re.sub(r'([\u2192\u2260\u2713\u2715\u21bb\u25d0\u2265\u00d7])',
                      r'<tspan font-family="DejaVu Sans">\1</tspan>', esc(s))
        self.add(f'<text x="{x}" y="{y}" font-size="{size}" fill="{fill}" '
                 f'font-weight="{weight}" text-anchor="{anchor}"{ls}{ff}{st}>{body}</text>')

    def texts(self, x, y, lines, size=15, fill=MUTED, weight=400, lh=21, anchor="start"):
        for i, ln in enumerate(lines):
            self.text(x, y + i * lh, ln, size=size, fill=fill, weight=weight, anchor=anchor)

    def circle(self, cx, cy, r, fill, stroke="none", sw=1.5):
        self.add(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{fill}" '
                 f'stroke="{stroke}" stroke-width="{sw}"/>')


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
    "key": '<circle cx="8" cy="15" r="4.5"/><path d="M11.2 11.8 20 3M16.5 6.5l3 3M13.8 9.2l2.4 2.4"/>',
    "queue": '<rect x="4" y="5" width="16" height="4.5" rx="1.5"/><rect x="4" y="14.5" width="16" height="4.5" rx="1.5"/><path d="M7 7.2h.01M7 16.7h.01"/>',
    "clipboard": '<rect x="6" y="4.5" width="12" height="16.5" rx="2"/><path d="M9.5 4.5a2.5 2.5 0 0 1 5 0"/><path d="M9.3 14.5l2 2 3.6-3.8"/>',
    "ban": '<circle cx="12" cy="12" r="8.5"/><path d="M6 6l12 12"/>',
    "layers": '<path d="M12 4 21 9l-9 5-9-5z"/><path d="M3.5 13.5 12 18l8.5-4.5"/>',
    "hash": '<path d="M9 4 7.5 20M16.5 4 15 20M4.5 9h16M4 15h16"/>',
    "link": '<path d="M10 14a4.5 4.5 0 0 0 6.4 0l3-3a4.5 4.5 0 1 0-6.4-6.4l-1.5 1.5"/><path d="M14 10a4.5 4.5 0 0 0-6.4 0l-3 3a4.5 4.5 0 1 0 6.4 6.4l1.5-1.5"/>',
}


def icon(svg, name, x, y, size=42, col=TEAL, bg=TEAL_BG):
    svg.rect(x, y, size, size, fill=bg, stroke="none", rx=10)
    sc = (size - 15) / 24
    svg.add(f'<g transform="translate({x + 7.5},{y + 7.5}) scale({sc:.3f})" '
            f'fill="none" stroke="{col}" stroke-width="1.9" '
            f'stroke-linecap="round" stroke-linejoin="round">{ICONS[name]}</g>')


def header(svg, title, subtitle, legend=None):
    svg.text(56, 58, title, size=27, weight=650)
    svg.text(56, 88, subtitle, size=16.5, fill=MUTED)
    if legend:
        x = svg.w - 56
        for label, col, dash in reversed(legend):
            wlab = len(label) * 8.6 + 58
            x -= wlab
            svg.line(x, 50, x + 38, 50, col=col, sw=2.2, dash=dash,
                     arrow={INK: "ink", AMBER: "amber", TEAL: "teal",
                            RED: "red", GREEN: "green"}.get(col, "ink"))
            svg.text(x + 47, 56, label, size=15, fill=MUTED)


def zone(svg, x, y, w, h, label, fill=ZONE, stroke=EDGE, dash=None):
    svg.rect(x, y, w, h, fill=fill, stroke=stroke, sw=1.2, rx=15, dash=dash)
    if label:
        svg.text(x + 18, y + 30, label, size=13, weight=650, fill=FAINT, spacing="1.7")


def card(svg, x, y, w, h, ic, title, subs=(), col=TEAL, bg=TEAL_BG,
         stroke=EDGE, sw=1.3, title_size=18, sub_size=15, fill=CARD):
    svg.rect(x, y, w, h, fill=fill, stroke=stroke, sw=sw, rx=12, shadow=True)
    tx = x + 20
    if ic:
        icon(svg, ic, x + 16, y + 16, 42, col, bg)
        tx = x + 74
    svg.text(tx, y + 34, title, size=title_size, weight=650)
    svg.texts(tx, y + 60, list(subs), size=sub_size, lh=21)


def chip(svg, x, y, label, col, bg):
    w = len(label) * 9.4 + 26
    svg.rect(x, y, w, 27, fill=bg, stroke=col, sw=1.2, rx=13)
    svg.text(x + w / 2, y + 19, label, size=13.5, fill=col, weight=700, anchor="middle")
    return w


def node(svg, x, y, w, h, title, subs, status, scol, sbg, stroke=EDGE, sw=1.4):
    svg.rect(x, y, w, h, fill=CARD, stroke=stroke, sw=sw, rx=12, shadow=True)
    svg.rect(x, y, 7, h, fill=scol, stroke="none", rx=3)
    svg.text(x + 22, y + 34, title, size=18, weight=650)
    svg.texts(x + 22, y + 58, subs, size=14.5, lh=19)
    chip(svg, x + 20, y + h - 40, status, scol, sbg)


# =====================================================================
# Figure 1 - dependency graph (branching / converging)
# =====================================================================
def fig1_dependency():
    W, H = 1600, 1220
    s = Svg(W, H, "Figure 1 - What one policy change invalidates",
            "Dependency graph: policy v17, the project completion date and an "
            "independent assignment record feed retrieved chunks, semantic answers, "
            "memory claims, an access conclusion and a pending grant. Policy v18 "
            "regenerates the affected entries; independent claims are unaffected.")
    header(s, "Figure 1 · What one policy change invalidates",
           "Arrows point from evidence to dependents: A → B means B depends on A, so changing A affects B.")
    s.rect(56, 112, W - 112, 54, fill=NAVY, stroke="none", rx=12)
    s.text(84, 147, "Policy v18 commits", size=18, weight=650, fill="#FFFFFF")
    s.text(330, 147, "contractor access to project documents: 30 days → 14 days after project end",
           size=16.5, fill="#C9D4E0")
    s.text(W - 84, 147, "selective, not a full flush", size=15, fill="#C9D4E0", anchor="end")
    for x, lab in [(56, "SOURCES (EVIDENCE)"), (500, "DERIVED ENTRIES — CANDIDATES, NOT ANSWERS"),
                   (1050, "OUTCOME AFTER REASSESSMENT")]:
        s.text(x + 4, 202, lab, size=13, weight=650, fill=FAINT, spacing="1.7")

    src = {"v17": (56, 222, 330, 128), "done": (56, 386, 330, 128),
           "assign": (56, 550, 330, 128), "v18": (56, 714, 330, 128)}
    mid = {"chunk": (500, 222, 420, 104), "semantic": (500, 350, 420, 104),
           "memory": (500, 478, 420, 132), "conclusion": (500, 634, 420, 132),
           "grant": (500, 790, 420, 104), "indep": (500, 918, 420, 132)}
    out = {"quar": (1050, 222, 494, 150), "regen": (1050, 478, 494, 288),
           "blocked": (1050, 790, 494, 104), "unaff": (1050, 918, 494, 132)}

    def cy(b):
        return b[1] + b[3] / 2

    edges = []
    for t in ("chunk", "semantic", "memory"):          # v17 branches
        edges.append((src["v17"], mid[t], RED, "red", None))
    for t in ("memory", "conclusion", "indep"):        # completion date converges
        edges.append((src["done"], mid[t], MUTED, "muted", None))
    edges.append((src["assign"], mid["indep"], MUTED, "muted", None))
    for t in ("memory", "conclusion"):                 # v18 regeneration source
        edges.append((src["v18"], mid[t], TEAL, "teal", "7 6"))
    for a, b, col, ar, dash in edges:
        s.curve(a[0] + a[2], cy(a), b[0] - 4, cy(b), col=col, sw=2, dash=dash,
                arrow=ar, opacity=0.85)
    for a, b in [("chunk", "semantic"), ("memory", "conclusion"), ("conclusion", "grant")]:
        ba, bb = mid[a], mid[b]
        s.line(ba[0] + 60, ba[1] + ba[3], bb[0] + 60, bb[1] - 3,
               col=MUTED, sw=2, arrow="muted", opacity=0.85)
    for a, b, col, ar in [("chunk", "quar", RED, "red"), ("semantic", "quar", RED, "red"),
                          ("memory", "regen", BLUE, "blue"), ("conclusion", "regen", BLUE, "blue"),
                          ("grant", "blocked", RED, "red"), ("indep", "unaff", GREEN, "green")]:
        ba, bb = mid[a], out[b]
        s.curve(ba[0] + ba[2], cy(ba), bb[0] - 4, cy(bb), col=col, sw=2.2, arrow=ar)

    node(s, *src["v17"], "Policy v17", ["30 days after project end"],
         "SUPERSEDED", AMBER, AMBER_BG, stroke=AMBER, sw=1.8)
    node(s, *src["done"], "Project record",
         ["completion date — project ended", "21 days ago · unchanged"],
         "— UNCHANGED", MUTED, GREY_BG)
    node(s, *src["assign"], "Assignment record",
         ["independent record:", "preferred language · unchanged"],
         "— UNCHANGED", MUTED, GREY_BG)
    node(s, *src["v18"], "Policy v18",
         ["14 days after project end", "current source for regeneration"],
         "CURRENT", TEAL, TEAL_BG, stroke=TEAL, sw=2)

    node(s, *mid["chunk"], "Retrieved chunks", ["retrieval / vector · chunks quoting v17"],
         "INVALID — QUARANTINED", RED, RED_BG)
    node(s, *mid["semantic"], "Semantic answers", ["semantic cache · “Yes — 30 days”"],
         "QUARANTINED — DO NOT SERVE", RED, RED_BG)
    node(s, *mid["memory"], "Memory claim — two sources converge",
         ["agent memory · “contractor can access”",
          "depends on policy + completion date"], "REASSESSED", BLUE, BLUE_BG)
    node(s, *mid["conclusion"], "Derived access conclusion",
         ["tool result · access = true",
          "depends on policy + completion date"], "REGENERATED UNDER v18", BLUE, BLUE_BG)
    node(s, *mid["grant"], "Pending access grant", ["action waiting to execute"],
         "BLOCKED — PENDING REASSESSMENT", RED, RED_BG)
    node(s, *mid["indep"], "Independent claims",
         ["“project ended 21 days ago” · preferred language",
          "no path from policy v17"], "UNAFFECTED", GREEN, GREEN_BG)

    b = out["quar"]
    s.rect(*b, fill=RED_BG, stroke=RED, sw=1.6, rx=12)
    s.text(b[0] + 24, b[1] + 40, "✕ Quarantined / invalid", size=19, weight=650, fill=RED)
    s.texts(b[0] + 24, b[1] + 72, ["v17 chunks and the “Yes — 30 days” answer",
            "must not be served or used as evidence.",
            "They stay quarantined until re-indexed under v18."], size=15.5, lh=23)
    b = out["regen"]
    s.rect(*b, fill=BLUE_BG, stroke=BLUE, sw=1.6, rx=12)
    s.text(b[0] + 24, b[1] + 40, "↻ Reassessed and regenerated under v18",
           size=19, weight=650, fill=BLUE)
    s.texts(b[0] + 24, b[1] + 74, ["Memory claim rebuilt: “access ended 14 days",
            "after project end.” Access conclusion rebuilt:",
            "access = false, because day 21 > 14.",
            "Fresh chunks and answers are re-cached",
            "with v18 dependency metadata.",
            "Revalidated entries keep their identity;",
            "only the superseded content is replaced."], size=15.5, lh=24)
    b = out["blocked"]
    s.rect(*b, fill=RED_BG, stroke=RED, sw=1.6, rx=12)
    s.text(b[0] + 24, b[1] + 40, "✕ Blocked pending reassessment", size=19, weight=650, fill=RED)
    s.texts(b[0] + 24, b[1] + 70, ["The grant cannot execute until the conclusion is",
            "rebuilt and final authorization passes."], size=15.5, lh=22)
    b = out["unaff"]
    s.rect(*b, fill=GREEN_BG, stroke=GREEN, sw=1.6, rx=12)
    s.text(b[0] + 24, b[1] + 40, "✓ Independent and unaffected", size=19, weight=650, fill=GREEN)
    s.texts(b[0] + 24, b[1] + 72, ["Project completion date and preferred language",
            "are preserved as-is — no work needed."], size=15.5, lh=23)

    x = 56
    for lab, col in [("◐ superseded", AMBER), ("✕ blocked / quarantined", RED),
                     ("↻ reassessed / regenerated", BLUE),
                     ("✓ revalidated / unaffected", GREEN),
                     ("- - new evidence (v18)", TEAL)]:
        s.text(x, 1086, lab, size=15, fill=col, weight=650)
        x += len(lab) * 8.8 + 34
    s.text(56, 1136, "Takeaway: selective invalidation touches only dependents of the changed evidence —",
           size=17, weight=600)
    s.text(56, 1166, "unrelated memory survives, and the pending grant stays held until reassessment finishes.",
           size=17, weight=600)
    return s.done()


# =====================================================================
# Figure 2 - architecture
# =====================================================================
def fig2_architecture():
    W, H = 1600, 1220
    s = Svg(W, H, "Figure 2 - Coherence architecture",
            "Requester and orchestrator look up five cache layers; candidate hits pass "
            "a logical validation gate checked against policy, authorization, epoch "
            "registry and dependency lookup. Only validated results are used, and "
            "final authorization is rechecked before any access grant.")
    header(s, "Figure 2 · Coherence architecture",
           "A cache hit is only a candidate. It becomes usable after validation.",
           legend=[("synchronous request", INK, None), ("asynchronous events", AMBER, "7 6")])
    zone(s, 56, 122, 330, 560, "REQUEST SIDE")
    zone(s, 452, 122, 360, 560, "FIVE CACHE LAYERS")
    zone(s, 878, 122, 666, 560, "VALIDATION + AUTHORITY")

    card(s, 80, 168, 282, 104, "user", "Requester",
         ["“Open this project document?”", "Project ended 21 days ago"])
    card(s, 80, 300, 282, 96, "nodes", "Orchestrator", ["router + agent runtime"],
         col=BLUE, bg=BLUE_BG)
    s.line(221, 272, 221, 296, col=INK, sw=2.2, arrow="ink")
    s.text(234, 290, "1", size=15, fill=FAINT, weight=700, mono=True)
    s.rect(80, 424, 282, 232, fill=AMBER_BG, stroke=AMBER, sw=1.8, rx=12, shadow=True)
    icon(s, "chip", 96, 440, 42, AMBER, "#FFFFFF")
    s.text(154, 466, "KV compatibility first", size=18, weight=650)
    s.texts(100, 500, ["1 · Filter to compatible replicas:",
            "model, tokenizer, prompt /",
            "template, adapter, prefix match",
            "2 · Only then choose by locality",
            "and latency among compatible ones.",
            "KV holds prefix state, not the rule."], size=14.5, lh=23)
    s.line(221, 396, 221, 420, col=INK, sw=2.2, arrow="ink")
    s.text(234, 414, "2", size=15, fill=FAINT, weight=700, mono=True)

    layers = [("chip", "GPU KV / prefix", "prefix state only — not the rule"),
              ("chat", "Semantic answer", "cached answer: “Yes — 30 days”"),
              ("search", "Retrieval / vector", "policy chunk quoting v17"),
              ("memory", "Agent memory", "stored claim"),
              ("tool", "Tool result", "access result: access = true")]
    ly = []
    for i, (ic, t, sub) in enumerate(layers):
        y = 168 + i * 100
        ly.append(y + 42)
        card(s, 476, y, 312, 84, ic, t, [sub], title_size=17.5)
    s.elbow([(362, 348), (420, 348), (420, ly[1])], col=INK, sw=2.2, arrow=None)
    s.line(420, ly[1], 420, ly[4], col=INK, sw=2.2)
    for y in ly[1:]:
        s.line(420, y, 472, y, col=INK, sw=2.2, arrow="ink")
    s.elbow([(362, 500), (420, 500), (420, ly[0]), (472, ly[0])],
            col=AMBER, sw=2.4, arrow="amber")
    s.text(420, 294, "3 · look up", size=15, fill=MUTED, anchor="middle")

    s.line(842, ly[0], 842, ly[4], col=AMBER, sw=2.6)
    for y in ly:
        s.line(788, y, 842, y, col=AMBER, sw=2.2)
        s.circle(842, y, 4.5, AMBER)
    s.line(842, 380, 906, 380, col=AMBER, sw=2.8, arrow="amber")
    s.text(632, 668, "4 · candidate hits — candidate is not usable", size=15.5,
           fill=AMBER, weight=700, anchor="middle")

    s.rect(910, 168, 262, 424, fill=TEAL_BG, stroke=TEAL, sw=2.4, rx=14, shadow=True)
    icon(s, "shield", 930, 188, 46, TEAL, "#FFFFFF")
    s.text(990, 218, "Validation gate", size=20, weight=700)
    s.texts(934, 258, ["Checks every candidate:",
            "• epoch still current?",
            "• dependencies unchanged?",
            "• permission still in scope?",
            "",
            "Logical check, not necessarily",
            "centralized: it can run in the",
            "orchestrator, a cache client,",
            "or a validation service.",
            "",
            "Reject → recompute under v18,",
            "then re-cache fresh copies."], size=15.5, lh=24, fill=INK)
    services = [("database", "Policy service", "current rule: v18 · 14 days", "policy v18"),
                ("key", "Authorization service", "permission scope", "permission"),
                ("hash", "Epoch registry", "current epoch per item", "epoch"),
                ("link", "Dependency lookup", "evidence → dependents", "dependents")]
    for i, (ic, t, sub, rel) in enumerate(services):
        y = 168 + i * 108
        card(s, 1262, y, 258, 88, ic, t, [sub], col=NAVY, bg=GREY_BG,
             title_size=16.5, sub_size=14)
        s.line(1172, y + 40, 1258, y + 40, col=INK, sw=2.2, arrow="ink")
        s.line(1258, y + 58, 1176, y + 58, col=MUTED, sw=1.8, arrow="muted")
        s.text(1215, y + 30, rel, size=13.5, fill=MUTED, anchor="middle")
    s.text(1041, 570, "solid = synchronous checks + replies", size=13,
           fill=MUTED, anchor="middle")

    s.elbow([(1000, 592), (1000, 724), (720, 724), (720, 686)], col=RED, sw=2.2, arrow="red")
    s.text(825, 712, "rejected: recompute from v18, re-cache",
           size=15, fill=RED, weight=650, anchor="middle")

    s.rect(878, 762, 300, 118, fill=GREEN_BG, stroke=GREEN, sw=2.2, rx=12, shadow=True)
    icon(s, "chat", 898, 782, 42, GREEN, "#FFFFFF")
    s.text(956, 808, "Validated result", size=18.5, weight=700, fill=GREEN)
    s.texts(956, 836, ["only validated results", "may be used or answered"], size=15, lh=21)
    s.elbow([(1056, 592), (1056, 700), (1028, 700), (1028, 758)],
            col=GREEN, sw=2.8, arrow="green")
    s.text(1084, 672, "5 · validated", size=15, fill=GREEN, weight=700)

    s.rect(1214, 752, 330, 148, fill="#FFF7E8", stroke=AMBER, sw=4, rx=14, shadow=True)
    icon(s, "clipboard", 1234, 772, 46, AMBER, "#FFFFFF")
    s.text(1296, 798, "6 · FINAL AUTHORIZATION", size=17.5, weight=750, fill=AMBER)
    s.texts(1238, 830, ["Recheck authoritative permission",
            "immediately before granting / opening.",
            "Day 21 > 14: DENY — no grant,",
            "document stays closed."], size=15.5, lh=22, fill=INK)
    s.line(1178, 821, 1210, 821, col=GREEN, sw=2.8, arrow="green")
    s.elbow([(1520, 800), (1576, 800), (1576, 320), (1524, 320)],
            col=AMBER, sw=2.4, arrow="amber")
    s.text(1520, 740, "recheck", size=14.5, fill=AMBER, weight=650, anchor="end")

    s.rect(56, 762, 560, 118, fill=CARD, stroke=EDGE, sw=1.4, rx=12, shadow=True)
    s.text(80, 800, "Candidate vs validated", size=18, weight=650)
    chip(s, 80, 818, "CANDIDATE — untrusted", AMBER, AMBER_BG)
    chip(s, 330, 818, "VALIDATED — usable", GREEN, GREEN_BG)
    s.text(80, 868, "Nothing reaches “use / answer” or a grant in candidate state.",
           size=15, fill=MUTED)

    s.rect(56, 946, W - 112, 128, fill=AMBER_BG, stroke=AMBER, sw=1.6, rx=14, dash="8 6")
    icon(s, "queue", 84, 986, 46, AMBER, "#FFFFFF")
    s.text(150, 982, "DURABLE EVENT BUS — asynchronous change events (dashed)",
           size=14, weight=700, fill=AMBER, spacing="1.4")
    s.text(150, 1018, "PolicyChanged v18 · PermissionRevoked · DocumentDeleted",
           size=19, weight=650)
    s.text(150, 1050, "Replayable, at-least-once. Events clean up copies eventually; "
           "validation protects the request that arrives first.", size=15.5, fill=MUTED)
    s.elbow([(1520, 212), (1556, 212), (1556, 1010), (1548, 1010)],
            col=AMBER, sw=2.2, dash="7 6", arrow="amber")
    s.text(1540, 930, "publish", size=14.5, fill=AMBER, weight=650, anchor="end")
    s.elbow([(640, 946), (640, 686)], col=AMBER, sw=2.2, dash="7 6", arrow="amber")
    s.text(654, 920, "invalidate dependents in every layer", size=15, fill=AMBER, weight=650)
    s.elbow([(1196, 946), (1196, 724), (1330, 724), (1330, 584)],
            col=AMBER, sw=2.2, dash="7 6", arrow="amber")
    s.text(1210, 920, "mark affected entries stale", size=15, fill=AMBER, weight=650)
    s.text(56, 1124, "Events make caches converge eventually. Validation makes each "
           "individual request safe now.", size=17, weight=600)
    return s.done()


# =====================================================================
# Figure 3 - sequence: the race validation has to win
# =====================================================================
def fig3_sequence():
    W, H = 1600, 1330
    s = Svg(W, H, "Figure 3 - The race validation has to win",
            "Sequence with requester, orchestrator, cache layers, policy and epoch "
            "registry, authorization service and event bus. The registry returns "
            "policy v18 and rejects the v17 candidate before the delayed event "
            "arrives; final authorization denies access on day 21. If the registry "
            "is unavailable the system fails closed.")
    header(s, "Figure 3 · The race validation has to win",
           "The invalidation event is late. Validation stops the stale answer anyway.",
           legend=[("synchronous request", INK, None), ("asynchronous events", AMBER, "7 6")])
    parts = [("user", "Requester", ""), ("nodes", "Orchestrator", ""),
             ("layers", "Cache layers", ""), ("database", "Policy + epoch registry", "authoritative"),
             ("key", "Authorization service", "authoritative"), ("queue", "Event bus", "durable")]
    xs = [150, 405, 660, 925, 1190, 1445]
    for (ic, t, sub), x in zip(parts, xs):
        s.rect(x - 118, 122, 236, 76, fill=CARD, stroke=EDGE, sw=1.4, rx=12, shadow=True)
        icon(s, ic, x - 102, 139, 42, TEAL if ic != "queue" else AMBER,
             TEAL_BG if ic != "queue" else AMBER_BG)
        # wrap long participant names on two lines
        if len(t) > 18:
            a, b = t.rsplit(" ", 1)
            s.text(x - 48, 152, a, size=16.5, weight=650)
            s.text(x - 48, 174, b + (f" · {sub}" if sub else ""), size=14.5, fill=MUTED)
        else:
            s.text(x - 48, 158, t, size=16.5, weight=650)
            if sub:
                s.text(x - 48, 180, sub, size=14, fill=MUTED)
        s.line(x, 198, x, 950, col=EDGE, sw=1.6, dash="4 6")
    R, O, C, P, A, B = xs

    def msg(x1, x2, y, label, col=INK, ar="ink", dash=None, sub=None, weight=550, tcol=None):
        s.line(x1, y, x2, y, col=col, sw=2.3, dash=dash, arrow=ar)
        lx = min(x1, x2) + 10
        s.text(lx, y - 10, label, size=16, fill=tcol or col, weight=weight)
        if sub:
            s.text(lx, y + 24, sub, size=14.5, fill=MUTED)

    def time(y, t):
        s.text(56, y + 5, t, size=15, fill=FAINT, weight=700, mono=True)

    time(252, "09:00:00.000")
    s.text(P - 118, 240, "commit policy v18 · access ends after 14 days",
           size=16, weight=700)
    msg(P, B, 268, "publish PolicyChanged v18", col=AMBER, ar="amber", dash="7 6",
        sub="delivery delayed…")
    time(340, "+50 ms")
    msg(R, O, 340, "“Can I open this project document?”",
        sub="project ended 21 days ago")
    msg(O, C, 404, "look up candidate", sub="semantic · retrieval · memory · tool")
    time(468, "+100 ms")
    msg(C, O, 468, "candidate: v17 “yes, access allowed”", col=RED, ar="red",
        sub="candidate is not usable")

    # Alt A box
    s.rect(O - 40, 516, B - O + 110, 378, fill="none", stroke=TEAL, sw=1.8, rx=14, dash="2 0")
    s.rect(O - 40, 516, 430, 34, fill=TEAL, stroke="none", rx=8)
    s.text(O - 22, 539, "alt A · registry available — validate, then act",
           size=15.5, weight=700, fill="#FFFFFF")
    msg(O, P, 592, "validate epoch + dependencies + permission")
    msg(P, O, 648, "registry returns current policy v18 (14 days)", col=TEAL, ar="teal",
        sub="REJECT v17 candidate — superseded; recompute")
    s.text(O + 10, 700, "recompute from v18 · re-cache fresh copies",
           size=16, fill=TEAL, weight=650)
    time(748, "+300 ms")
    msg(B, C, 748, "invalidation event arrives — copies evicted",
        col=AMBER, ar="amber", dash="7 6",
        sub="useful cleanup, too late to protect this request")
    msg(O, A, 812, "final authorization check (day 21 vs 14-day access)")
    # label sits left of orchestrator to avoid crossing lifelines text
    msg(A, O, 868, "", col=GREEN, ar="green")
    s.text(O + 10, 858, "access DENIED — day 21 > 14 · no grant, do not open",
           size=16, fill=GREEN, weight=700)

    msg(O, R, 936, "“No — access ended after 14 days”", col=GREEN, ar="green", weight=650)

    # Alt B box
    s.rect(R - 40, 976, W - R - 16, 138, fill=RED_BG, stroke=RED, sw=1.8, rx=14, dash="8 6")
    s.rect(R - 40, 976, 470, 34, fill=RED, stroke="none", rx=8)
    s.text(R - 22, 999, "alt B · registry unavailable — fail closed",
           size=15.5, weight=700, fill="#FFFFFF")
    s.texts(R - 16, 1046, ["Do not use the candidate. No access grant, no document opening.",
            "Reply “I cannot verify your access yet” — then retry or escalate."],
            size=16.5, lh=26, fill=INK, weight=550)

    s.text(56, 1164, "Consistency assumption: the registry read above reflects the committed v18 epoch "
           "(a linearizable / read-your-writes policy read).", size=15.5, fill=MUTED)
    s.text(56, 1192, "Validation only wins this race if that read is current; a stale registry replica "
           "must fail closed (alt B), not approve from v17.", size=15.5, fill=MUTED)
    s.text(56, 1232, "GPU KV / prefix state is compatibility-checked separately — it does not hold the access rule.",
           size=15.5, fill=MUTED)
    return s.done()


# =====================================================================
# Supplementary - policy-change overview (unnumbered)
# =====================================================================
def policy_overview():
    W, H = 1600, 1040
    s = Svg(W, H, "Supplementary - One policy change, five caches",
            "Policy v17 (30 days) is superseded by v18 (14 days). Without coherence "
            "the contractor is wrongly told access is allowed; with coherence the "
            "answer is validated against v18 and access is denied on day 21.")
    header(s, "Supplementary · One policy change, five caches",
           "Contractor access to project documents shortens from 30 days after project end to 14.",
           legend=[("asynchronous change event", AMBER, "7 6")])
    zone(s, 56, 122, 400, 700, "SOURCE OF TRUTH")
    zone(s, 540, 122, 560, 700, "REUSE LAYERS — WHAT EACH ONE HOLDS")
    zone(s, 1184, 122, 360, 700, "WHAT THE CONTRACTOR HEARS")

    card(s, 80, 168, 352, 96, "database", "Policy service",
         ["authoritative access rule"], col=NAVY, bg=GREY_BG)
    s.rect(80, 288, 352, 196, fill=CARD, stroke=EDGE, sw=1.3, rx=12, shadow=True)
    s.text(104, 336, "v17", size=19, weight=650, fill=FAINT)
    s.text(160, 336, "30 days", size=19, weight=650, fill=FAINT)
    s.line(100, 328, 300, 328, col=RED, sw=2)
    s.text(408, 336, "superseded", size=15, fill=RED, weight=650, anchor="end")
    s.line(104, 362, 408, 362, col=EDGE, sw=1.2)
    s.text(104, 406, "v18", size=20, weight=700, fill=TEAL)
    s.text(160, 406, "14 days", size=20, weight=700)
    s.text(408, 406, "current", size=15, fill=TEAL, weight=650, anchor="end")
    s.text(104, 444, "commits 09:00 · no grandfathering", size=15, fill=MUTED)
    card(s, 80, 620, 352, 160, "user", "Contractor asks, 09:07",
         ["“Open this project document?”", "project ended 21 days ago",
          "day 21 > 14-day access"])

    layers = [("chip", "GPU KV / prefix", "prefix state only — not the rule", "compatibility check first"),
              ("chat", "Semantic answer", "cached answer: “Yes, you can open it”", "stale answer blocked"),
              ("search", "Retrieval / vector", "policy chunk quoting v17", "chunk revalidated"),
              ("memory", "Agent memory", "stored claim: “contractor has access”", "claim regenerated"),
              ("tool", "Tool result", "access result: access = true", "result rechecked")]
    for i, (ic, t, sub, right) in enumerate(layers):
        y = 168 + i * 128
        card(s, 564, y, 512, 104, ic, t, [sub], title_size=18)
        s.text(1052, y + 34, right, size=15, fill=TEAL, weight=650, anchor="end")
        s.elbow([(456, 386), (500, 386), (500, y + 52), (560, y + 52)],
                col=AMBER, sw=2.2, dash="7 6", arrow="amber")

    s.rect(1208, 168, 312, 300, fill=RED_BG, stroke=RED, sw=1.6, rx=12)
    icon(s, "ban", 1228, 188, 42, RED, "#FFFFFF")
    s.text(1286, 214, "Without coherence", size=18, weight=700, fill=RED)
    s.text(1228, 262, "each layer answers from yesterday", size=15, fill=MUTED)
    s.text(1228, 322, "“Yes, you can open it.”", size=22, weight=700)
    s.texts(1228, 358, ["Served from a stale v17 copy.", "The document should stay closed."],
            size=15.5, lh=23)
    s.rect(1208, 500, 312, 300, fill=GREEN_BG, stroke=GREEN, sw=1.6, rx=12)
    icon(s, "shield", 1228, 520, 42, GREEN, "#FFFFFF")
    s.text(1286, 546, "With coherence", size=18, weight=700, fill=GREEN)
    s.text(1228, 594, "validated against v18 before use", size=15, fill=MUTED)
    s.texts(1228, 650, ["“No — access ended", "after 14 days.”"], size=22, lh=30, fill=INK, weight=700)
    s.texts(1228, 724, ["Or, if it cannot verify: do not grant",
            "access or open the document."], size=15.5, lh=23)
    s.elbow([(1076, 452), (1140, 452), (1140, 318), (1204, 318)], col=MUTED, sw=2, arrow="muted")
    s.elbow([(1076, 708), (1140, 708), (1140, 650), (1204, 650)], col=TEAL, sw=2.4, arrow="teal")

    s.text(56, 884, "The GPU KV / prefix layer holds model state, not the access rule — it needs a "
           "compatibility check, not policy invalidation.", size=16, fill=MUTED)
    s.text(56, 916, "Saying access is allowed is not granting it; authorization is checked again "
           "authoritatively before the document opens.", size=16, fill=MUTED)
    return s.done()


# =====================================================================
# Figures 4-5 - charts generated from results files
# =====================================================================
def load_json(path):
    with open(path) as f:
        return json.load(f)


def metric(entry, name):
    """(mean, ci95_low, ci95_high) for a per-seed metric, clamped at 0."""
    m = entry[name]
    return m["mean"], max(0.0, m.get("ci95_low", m["mean"])), m.get("ci95_high", m["mean"])


def chart_header(s, title, subtitle):
    s.text(56, 58, title, size=27, weight=650)
    s.text(56, 88, subtitle, size=16.5, fill=MUTED)


def strategy_legend(s, x, y, keys):
    for key, label, col in STRATEGIES:
        if key not in keys:
            continue
        s.rect(x, y - 14, 20, 20, fill=col, stroke="none", rx=5)
        s.text(x + 29, y + 2, label, size=15.5, fill=MUTED)
        x += len(label) * 8.4 + 66
    return x


def panel(s, x, y, w, h, title, sub):
    s.rect(x, y, w, h, fill=CARD, stroke=EDGE, sw=1.3, rx=14)
    s.text(x + 24, y + 40, title, size=19, weight=650)
    s.text(x + 24, y + 68, sub, size=14.5, fill=MUTED)


def whisker(s, x, ytop, ybot, col=INK):
    s.line(x, ytop, x, ybot, col=col, sw=1.8)
    s.line(x - 6, ytop, x + 6, ytop, col=col, sw=1.8)
    s.line(x - 6, ybot, x + 6, ybot, col=col, sw=1.8)


def fig4_benchmark(agg, cfg):
    W, H = 1600, 960
    nseeds = len(cfg.get("seeds", [])) or 10
    req = cfg.get("requests_per_seed", 15000)
    cov = cfg.get("dependency_coverage_pct", 98)
    s = Svg(W, H, "Figure 4 - Four strategies on identical traces",
            "Benchmark panels: served issue breakdown on a log scale, share served "
            "from cache, and synthetic cost per request, for TTL only, short TTL, "
            "event invalidation and invalidation plus validation. Whiskers are "
            "95% confidence intervals across seeds; zero means none observed.",
            grid=False)
    chart_header(s, "Figure 4 · Four strategies, identical traces",
                 f"{nseeds} seeds × {req:,} requests per strategy · {cov:g}% dependency coverage · "
                 "simulation, synthetic units")
    strategy_legend(s, 800, 56, [k for k, _, _ in STRATEGIES])

    # ---- Panel A: issue breakdown, log scale, CI whiskers, zero markers
    ax, ay, aw, ah = 56, 122, 700, 640
    panel(s, ax, ay, aw, ah, "A · Served issue breakdown",
          "% of served requests · log scale (each gridline ×10) · whiskers = 95% CI across seeds")
    cats = [("stale_rate_of_served_pct", "stale"),
            ("deleted_rate_of_served_pct", "deleted"),
            ("model_prompt_mismatch_rate_of_served_pct", "model / prompt\nmismatch"),
            ("kv_deployment_mismatch_rate_of_served_pct", "KV deployment\nmismatch")]
    plot_x, plot_w = ax + 86, aw - 120
    top, bot = ay + 130, ay + ah - 96
    lo, hi = -3.0, 1.3  # log10 percent: 0.001 .. ~20
    def Y(v):
        return bot - (math.log10(max(v, 10 ** lo)) - lo) / (hi - lo) * (bot - top)
    for exp in range(-3, 2):
        v = 10.0 ** exp
        y = Y(v)
        s.line(plot_x, y, plot_x + plot_w, y, col=EDGE, sw=1.1)
        s.text(plot_x - 12, y + 5, f"{v:g}", size=14, fill=FAINT, anchor="end")
    s.text(plot_x - 12, top - 22, "% (log)", size=14, fill=FAINT, anchor="end", weight=650)
    gw = plot_w / len(cats)
    for ci, (mname, clab) in enumerate(cats):
        gx = plot_x + ci * gw
        for si, (key, _lab, col) in enumerate(STRATEGIES):
            mean, clo, chi = metric(agg[key], mname)
            bx = gx + 18 + si * ((gw - 36) / 4)
            bw = (gw - 36) / 4 - 7
            if mean <= 0:
                s.text(bx + bw / 2, bot - 8, "0", size=15, fill=col, weight=700, anchor="middle")
                s.line(bx, bot, bx + bw, bot, col=col, sw=3)
            else:
                s.rect(bx, Y(mean), bw, bot - Y(mean), fill=col, stroke="none", rx=4)
                whisker(s, bx + bw / 2, Y(max(chi, mean)), Y(max(clo, 10 ** lo)))
        for j, ln in enumerate(clab.split("\n")):
            s.text(gx + gw / 2, bot + 30 + j * 21, ln, size=15, fill=MUTED, anchor="middle")
    s.text(ax + 24, ay + ah - 18, "0 = none observed in this synthetic run (not a guarantee). "
           "Unauthorized served = 0 in all four.", size=14.5, fill=MUTED)

    # ---- Panel B: served from cache
    bx0, by0, bw0, bh0 = 788, 122, 400, 640
    panel(s, bx0, by0, bw0, bh0, "B · Served from cache",
          "% of all requests · mean, 95% CI")
    plot_x, plot_w = bx0 + 58, bw0 - 92
    top, bot = by0 + 130, by0 + bh0 - 150
    def Yb(v):
        return bot - v / 100.0 * (bot - top)
    for v in (0, 30, 60, 90):
        s.line(plot_x, Yb(v), plot_x + plot_w, Yb(v), col=EDGE, sw=1.1)
        s.text(plot_x - 10, Yb(v) + 5, str(v), size=14, fill=FAINT, anchor="end")
    gw = plot_w / 4
    for si, (key, lab, col) in enumerate(STRATEGIES):
        gx = plot_x + si * gw
        for j, (mname, alpha) in enumerate(
                [("served_any_cache_rate_of_requests_pct", 1.0),
                 ("served_full_cache_rate_of_requests_pct", 0.38)]):
            mean, clo, chi = metric(agg[key], mname)
            x = gx + 8 + j * ((gw - 16) / 2)
            wbar = (gw - 16) / 2 - 5
            s.rect(x, Yb(mean), wbar, bot - Yb(mean), fill=col, stroke="none",
                   rx=4, opacity=alpha)
            whisker(s, x + wbar / 2, Yb(chi), Yb(clo))
        short_b = {"ttl_only": "TTL only", "short_ttl": "Short TTL",
                   "event_invalidation": "Event\ninvalid.",
                   "invalidation_plus_validation": "Invalid.\n+ valid."}[key]
        for j, ln in enumerate(short_b.split("\n")):
            s.text(gx + gw / 2, bot + 28 + j * 20, ln, size=13.5, fill=MUTED, anchor="middle")
    s.rect(bx0 + 70, by0 + bh0 - 62, 18, 18, fill=INK, stroke="none", rx=4)
    s.text(bx0 + 97, by0 + bh0 - 47, "any layer served", size=15, fill=MUTED)
    s.rect(bx0 + 70, by0 + bh0 - 34, 18, 18, fill=INK, stroke="none", rx=4, opacity=0.38)
    s.text(bx0 + 97, by0 + bh0 - 19, "fully from cache", size=15, fill=MUTED)

    # ---- Panel C: synthetic cost (+ latency annotation)
    cx0, cy0, cw0, ch0 = 1220, 122, 324, 640
    panel(s, cx0, cy0, cw0, ch0, "C · Cost per request",
          "mean synthetic cost units, 95% CI")
    plot_x, plot_w = cx0 + 52, cw0 - 82
    top, bot = cy0 + 150, cy0 + ch0 - 110
    costs = {k: metric(agg[k], "mean_cost_units_per_request") for k, _, _ in STRATEGIES}
    ymax = max(v[2] for v in costs.values()) * 1.18
    def Yc(v):
        return bot - v / ymax * (bot - top)
    tick_max = math.ceil((ymax / 1.18) / 2) * 2
    for vv in (0, tick_max / 2, tick_max):
        s.line(plot_x, Yc(vv), plot_x + plot_w, Yc(vv), col=EDGE, sw=1.1)
        s.text(plot_x - 10, Yc(vv) + 5, f"{vv:g}", size=14, fill=FAINT, anchor="end")
    gw = plot_w / 4
    for si, (key, lab, col) in enumerate(STRATEGIES):
        mean, clo, chi = costs[key]
        lat = agg[key]["mean_latency_units_per_request"]["mean"]
        x = plot_x + si * gw + 7
        wbar = gw - 14
        s.rect(x, Yc(mean), wbar, bot - Yc(mean), fill=col, stroke="none", rx=4)
        whisker(s, x + wbar / 2, Yc(chi), Yc(clo))
        s.text(x + wbar / 2, Yc(chi) - 34, f"{mean:.2f}", size=16, weight=700, anchor="middle")
        s.text(x + wbar / 2, Yc(chi) - 13, f"lat {lat:.0f}", size=13.5, fill=MUTED, anchor="middle")
        short = {"ttl_only": "TTL\nonly", "short_ttl": "Short\nTTL",
                 "event_invalidation": "Event\ninvalid.",
                 "invalidation_plus_validation": "Invalid.\n+ valid."}[key]
        for j, ln in enumerate(short.split("\n")):
            s.text(x + wbar / 2, bot + 28 + j * 20, ln, size=13.5, fill=MUTED, anchor="middle")
    s.text(cx0 + 24, cy0 + ch0 - 18, "lat = synthetic latency units", size=14.5, fill=MUTED)

    pooled = {k: agg[k]["_pooled_rates"]["any_content_issue_rate_of_served"]
              for k, _, _ in STRATEGIES}
    s.text(56, 820, "Pooled content issues (stale / deleted / unauthorized served): " +
           " · ".join(f"{lab} {pooled[k]['pct']:.3f}% "
                      f"({pooled[k]['numerator']:,} / {pooled[k]['denominator']:,})"
                      for k, lab, _ in STRATEGIES[:2]) + " ·", size=15.5, fill=MUTED)
    s.text(56, 850, " · ".join(f"{lab} {pooled[k]['pct']:.3f}% "
           f"({pooled[k]['numerator']:,} / {pooled[k]['denominator']:,})"
           for k, lab, _ in STRATEGIES[2:]) + ".", size=15.5, fill=MUTED)
    s.text(56, 882, "Synthetic mechanism test on identical saved traces — not production rates, "
           "milliseconds, or dollars.", size=15.5, fill=MUTED)
    return s.done()


def sensitivity_series(data, prefix, strat):
    """[(x_value, mean, ci_low, ci_high)] sorted by x, from keys like coverage98:strat."""
    out = []
    for k, v in data.items():
        m = re.match(rf"{prefix}([\d.]+):{strat}$", k)
        if m:
            mean, clo, chi = metric(v, "any_content_issue_rate_of_served_pct")
            out.append((float(m.group(1)), mean, clo, chi))
    return sorted(out)


def fig5_sensitivity(cov_data, da_data, agg, cfg):
    W, H = 1600, 960
    nseeds = len(cfg.get("seeds", [])) or 10
    s = Svg(W, H, "Figure 5 - Sensitivity: coverage, delay, availability",
            "Content-issue rate for event invalidation and invalidation plus "
            "validation as dependency coverage, propagation delay and registry "
            "availability vary. Bands are 95% confidence intervals across seeds. "
            "Dependency coverage is the binding constraint.",
            grid=False)
    chart_header(s, "Figure 5 · Sensitivity: coverage, delay, availability",
                 f"Content issues, % of served requests · mean of {nseeds} seeds, shaded 95% CI band · "
                 "same traces throughout")
    strategy_legend(s, 1010, 56, ["event_invalidation", "invalidation_plus_validation"])
    short_ref = agg["short_ttl"]["_pooled_rates"]["any_content_issue_rate_of_served"]["pct"]

    panels = [
        # x, w, title, sub, series source, prefix, x ticks (value,label), reversed?
        (56, 640, "A · Dependency coverage — the binding constraint",
         "captured dependencies (%) → fewer captured, more issues",
         cov_data, "coverage", [(100, "100"), (99, "99"), (98, "98"), (95, "95"), (90, "90")], True),
        (728, 400, "B · Propagation delay", "delay multiplier (× trace delay)",
         da_data, "delayx", [(0, "0"), (1, "1"), (5, "5")], False),
        (1160, 384, "C · Registry availability", "registry availability (%)",
         da_data, "availability", [(100, "100"), (99, "99"), (95, "95")], True),
    ]
    ymax = 0.62
    for (px, pw, title, sub, data, prefix, ticks, rev) in panels:
        py, ph = 122, 640
        panel(s, px, py, pw, ph, title, sub)
        plot_x, plot_w = px + 72, pw - 112
        top, bot = py + 130, py + ph - 84
        xs = [t[0] for t in ticks]
        xmin, xmax = min(xs), max(xs)
        def X(v, plot_x=plot_x, plot_w=plot_w, xmin=xmin, xmax=xmax, rev=rev):
            f = (v - xmin) / (xmax - xmin) if xmax > xmin else 0
            return plot_x + (1 - f if rev else f) * plot_w
        def Y(v, top=top, bot=bot):
            return bot - min(v, ymax) / ymax * (bot - top)
        for v in (0, 0.2, 0.4, 0.6):
            s.line(plot_x, Y(v), plot_x + plot_w, Y(v), col=EDGE, sw=1.1)
            s.text(plot_x - 10, Y(v) + 5, f"{v:g}", size=14, fill=FAINT, anchor="end")
        s.text(plot_x - 10, top - 22, "%", size=14, fill=FAINT, anchor="end", weight=650)
        for v, lab in ticks:
            s.text(X(v), bot + 30, lab, size=15, fill=MUTED, anchor="middle")
        if prefix == "coverage":
            s.line(plot_x, Y(short_ref), plot_x + plot_w, Y(short_ref),
                   col="#C26A0A", sw=1.8, dash="7 6")
            s.text(plot_x + plot_w, Y(short_ref) - 10,
                   f"short TTL reference {short_ref:.3f}%", size=14.5,
                   fill="#C26A0A", anchor="end", weight=650)
        for key, _lab, col in STRATEGIES:
            if key not in ("event_invalidation", "invalidation_plus_validation"):
                continue
            series = sensitivity_series(data, prefix, key)
            if not series:
                continue
            band = " ".join(f"{X(v):.1f},{Y(chi):.1f}" for v, _m, _lo, chi in series)
            band += " " + " ".join(f"{X(v):.1f},{Y(clo):.1f}"
                                   for v, _m, clo, _hi in reversed(series))
            s.add(f'<polygon points="{band}" fill="{col}" opacity="0.16" stroke="none"/>')
            pts = " ".join(f"{X(v):.1f},{Y(m):.1f}" for v, m, _lo, _hi in series)
            s.add(f'<polyline points="{pts}" fill="none" stroke="{col}" '
                  f'stroke-width="3" stroke-linejoin="round"/>')
            for v, m, _lo, _hi in series:
                s.circle(X(v), Y(m), 6, col, stroke="#FFFFFF", sw=2)
            # endpoint + main-run labels only (less in-chart text)
            labelled = {series[0][0], series[-1][0]}
            if prefix == "coverage":
                labelled.add(98.0)
            for v, m, _lo, _hi in series:
                if v not in labelled:
                    continue
                dy = -16 if key == "event_invalidation" else 30
                if m == 0:
                    dy = -24
                if prefix == "coverage" and key == "event_invalidation" and v == 100.0:
                    dy = -34
                anchor = "middle"
                lx = X(v)
                if lx < plot_x + 44:
                    anchor, lx = "start", plot_x
                if lx > plot_x + plot_w - 44:
                    anchor, lx = "end", plot_x + plot_w
                s.text(lx, Y(m) + dy, f"{m:.3f}%", size=15.5, fill=col,
                       weight=700, anchor=anchor)
    cov_val = dict((v, m) for v, m, _l, _h in
                   sensitivity_series(cov_data, "coverage", "invalidation_plus_validation"))
    s.text(56, 820, f"Coverage is the binding constraint: at 90% captured dependencies, validation "
           f"content issues rise to {cov_val.get(90.0, float('nan')):.3f}% (mean across seeds).",
           size=16, fill=MUTED)
    s.text(56, 852, "Delay hurts event-only invalidation while read-time validation stays flat; "
           "registry availability barely moves either line. Synthetic simulation — not production rates.",
           size=15.5, fill=MUTED)
    return s.done()


# =====================================================================
# Mermaid sources (paste into Eraser / Mermaid Live / BlockDiagram)
# =====================================================================
MMD = {
"figure1-dependency-graph.mmd": """%% Figure 1 - What one policy change invalidates
%% Arrows point from evidence to dependents: A --> B means B depends on A.
%% Policy v18 commits: contractor access 30 days -> 14 days after project end.
flowchart LR
    subgraph SRC["Sources (evidence)"]
        V17["Policy v17<br/>30 days after project end<br/>SUPERSEDED"]
        DONE["Project record<br/>completion date, ended 21 days ago<br/>UNCHANGED"]
        ASG["Assignment record<br/>preferred language<br/>UNCHANGED"]
        V18["Policy v18<br/>14 days after project end<br/>CURRENT"]
    end
    subgraph DER["Derived entries - candidates, not answers"]
        CH["Retrieved chunks<br/>quoting v17<br/>INVALID - QUARANTINED"]
        SEM["Semantic answers<br/>Yes - 30 days<br/>QUARANTINED"]
        MEM["Memory claim<br/>contractor can access<br/>REASSESSED"]
        CON["Derived access conclusion<br/>access = true<br/>REGENERATED UNDER v18"]
        GR["Pending access grant<br/>BLOCKED - PENDING REASSESSMENT"]
        IND["Independent claims<br/>completion date, preferred language<br/>UNAFFECTED"]
    end
    V17 --> CH
    V17 --> SEM
    V17 --> MEM
    DONE --> MEM
    DONE --> CON
    DONE --> IND
    ASG --> IND
    V18 -. "regenerate under v18" .-> MEM
    V18 -. "regenerate under v18" .-> CON
    CH --> SEM
    MEM --> CON
    CON --> GR
    CH --> Q["Quarantined / invalid<br/>must not be served"]
    SEM --> Q
    MEM --> RG["Reassessed and regenerated under v18<br/>access = false, day 21 > 14"]
    CON --> RG
    GR --> BL["Blocked pending reassessment<br/>and final authorization"]
    IND --> UN["Independent and unaffected<br/>preserved as-is"]
""",
"figure2-architecture.mmd": """%% Figure 2 - Coherence architecture
%% Solid = synchronous request path. Dashed = asynchronous change events.
flowchart LR
    subgraph REQ["Request side"]
        R["Requester<br/>Open this project document?<br/>Project ended 21 days ago"]
        O["Orchestrator<br/>router + agent runtime"]
        CC["KV compatibility first<br/>1 filter compatible replicas: model, tokenizer,<br/>prompt/template, adapter, prefix<br/>2 then locality and latency"]
        R -->|"1"| O
        O -->|"2"| CC
    end
    subgraph LAYERS["Five cache layers - candidates"]
        KV["GPU KV / prefix<br/>prefix state only - not the rule"]
        SEM["Semantic answer<br/>cached answer"]
        RET["Retrieval / vector<br/>policy chunk"]
        MEM["Agent memory<br/>stored claim"]
        TOOL["Tool result<br/>access result"]
    end
    CC --> KV
    O -->|"3 look up"| SEM
    O --> RET
    O --> MEM
    O --> TOOL
    LAYERS -->|"4 candidate hits - candidate is not usable"| GATE["Validation gate<br/>epoch + dependency + permission<br/>logical check, not necessarily centralized"]
    subgraph AUTH["Authoritative state"]
        POL["Policy service<br/>v18, 14 days after project end"]
        AUTHSVC["Authorization service<br/>permission scope"]
        EPOCH["Epoch registry<br/>current epoch per evidence item"]
        DEP["Dependency lookup<br/>evidence to dependents"]
    end
    GATE -->|"policy version"| POL
    GATE -->|"permission"| AUTHSVC
    GATE -->|"current epoch"| EPOCH
    GATE -->|"dependents"| DEP
    GATE -->|"5 validated only"| USE["Validated result<br/>may be used or answered"]
    GATE -->|"rejected - recompute from v18, re-cache"| LAYERS
    USE --> FINAL["6 FINAL AUTHORIZATION<br/>recheck before granting or opening<br/>day 21 > 14: DENY, no grant"]
    FINAL -->|"recheck"| AUTHSVC
    BUS["Durable event bus<br/>PolicyChanged v18, PermissionRevoked, DocumentDeleted<br/>replayable, at-least-once"]
    AUTH -. "publish" .-> BUS
    BUS -. "invalidate dependents in every layer" .-> LAYERS
    BUS -. "mark affected entries stale" .-> DEP
""",
"figure3-sequence.mmd": """%% Figure 3 - The race validation has to win
%% Consistency assumption: the registry read reflects committed v18
%% (linearizable / read-your-writes policy read); otherwise fail closed.
sequenceDiagram
    participant R as Requester
    participant O as Orchestrator
    participant C as Cache layers
    participant P as Policy + epoch registry
    participant A as Authorization service
    participant B as Event bus
    Note over P: 09:00:00.000 commit policy v18, access ends after 14 days
    P-->>B: publish PolicyChanged v18 (delivery delayed)
    R->>O: +50 ms - Can I open this project document? Project ended 21 days ago
    O->>C: look up candidate (semantic, retrieval, memory, tool)
    C-->>O: +100 ms - candidate: v17, yes, access allowed (candidate is not usable)
    alt A - registry available
        O->>P: validate epoch + dependencies + permission
        P-->>O: registry returns current policy v18 (14 days) - REJECT v17, recompute
        Note over O: recompute from v18, re-cache fresh copies
        B-->>C: +300 ms - invalidation arrives, copies evicted
        O->>A: final authorization check (day 21 vs 14-day access)
        A-->>O: access DENIED - day 21 > 14, no grant, do not open
        O-->>R: No - access ended after 14 days
    else B - registry unavailable, fail closed
        Note over O,R: do not use the candidate, no grant, no opening - "I cannot verify your access yet", retry or escalate
    end
""",
"policy-change-overview.mmd": """%% Supplementary (unnumbered) - One policy change, five caches
flowchart LR
    subgraph SRC["Source of truth"]
        POL["Policy service<br/>contractor access to project documents<br/>v17, 30 days after project end, superseded<br/>v18, 14 days, current - commits 09:00"]
        CON["Contractor asks, 09:07<br/>Open this project document?<br/>project ended 21 days ago, day 21 > 14"]
    end
    subgraph LAYERS["Reuse layers - what each one holds"]
        KV["GPU KV / prefix<br/>prefix state only - not the rule<br/>compatibility check first"]
        SEM["Semantic answer<br/>cached answer: Yes, you can open it<br/>stale answer blocked"]
        RET["Retrieval / vector<br/>policy chunk quoting v17<br/>chunk revalidated"]
        MEM["Agent memory<br/>stored claim: contractor has access<br/>claim regenerated"]
        TOOL["Tool result<br/>access result: access = true<br/>result rechecked"]
    end
    subgraph OUT["What the contractor hears"]
        BAD["Without coherence<br/>Yes, you can open it."]
        GOOD["With coherence<br/>No - access ended after 14 days.<br/>Cannot verify: do not grant or open."]
    end
    POL -. "change event" .-> KV
    POL -.-> SEM
    POL -.-> RET
    POL -.-> MEM
    POL -.-> TOOL
    LAYERS --> BAD
    LAYERS --> GOOD
""",
}


def main():
    agg = load_json(os.path.join(RESULTS, "aggregate_main.json"))
    cov = load_json(os.path.join(RESULTS, "sensitivity_coverage.json"))
    da = load_json(os.path.join(RESULTS, "sensitivity_delay_availability.json"))
    cfg = load_json(CONFIG) if os.path.exists(CONFIG) else {}
    figures = {
        "figure1-dependency-graph": fig1_dependency(),
        "figure2-architecture": fig2_architecture(),
        "figure3-sequence": fig3_sequence(),
        "figure4-benchmark": fig4_benchmark(agg, cfg),
        "figure5-sensitivity": fig5_sensitivity(cov, da, agg, cfg),
        "policy-change-overview": policy_overview(),
    }
    for name, svg in figures.items():
        with open(os.path.join(HERE, name + ".svg"), "w") as f:
            f.write(svg)
        print("wrote", name + ".svg")
    for name, text in MMD.items():
        with open(os.path.join(HERE, name), "w") as f:
            f.write(text)
        print("wrote", name)
    try:
        import cairosvg
    except ImportError:
        print("cairosvg not available - SVGs written, PNGs skipped. "
              "Install it (pip install cairosvg) and rerun for PNGs.")
        return
    for name in figures:
        cairosvg.svg2png(url=os.path.join(HERE, name + ".svg"),
                         write_to=os.path.join(HERE, name + ".png"),
                         output_width=3000)
        print("wrote", name + ".png (3000px wide)")


if __name__ == "__main__":
    main()
