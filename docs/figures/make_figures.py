#!/usr/bin/env python3
"""Editable source for the cache-coherence article figures.

Draws hero + Figures 1-3 as PNG (300 dpi) and SVG (editable text).
Run:  python3 make_figures.py
Consistent story: return-window policy v17 (30 days) -> v18 (14 days).
Solid lines = request path. Dashed lines = change / invalidation events.
Status is always labelled in words + symbol, never by colour alone.
"""
import matplotlib
matplotlib.use("Agg")
matplotlib.rcParams["svg.fonttype"] = "none"
matplotlib.rcParams["font.family"] = "DejaVu Sans"
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch, Circle, Polygon
from pathlib import Path

OUT = Path(__file__).resolve().parent
INK   = "#12202E"; MUTED = "#52616E"; BG = "#F7F9FA"; CARD = "#FFFFFF"
TEAL  = "#0E7C7B"; TEAL_BG = "#E0F2F1"; BLUE = "#175CD3"; BLUE_BG = "#EAF1FE"
AMBER = "#B54708"; AMBER_BG = "#FEF0C7"; RED = "#B42318"; RED_BG = "#FEE4E2"
GREEN = "#067647"; GREEN_BG = "#D1FADF"; SLATE_BG = "#EAEEF1"; DARK = "#16232F"
LINE  = "#C4CED6"

def fig(w, h):
    f, ax = plt.subplots(figsize=(w, h))
    ax.set_xlim(0, 160); ax.set_ylim(0, h / w * 160)
    ax.set_aspect("equal"); ax.axis("off")
    f.patch.set_facecolor(BG); ax.set_facecolor(BG)
    return f, ax

def save(f, name):
    for ext in ("png", "svg"):
        f.savefig(OUT / f"{name}.{ext}", dpi=300, facecolor=BG,
                  bbox_inches="tight", pad_inches=0.12)
    plt.close(f); print("wrote", name)

def box(ax, x, y, w, h, fc=CARD, ec=LINE, lw=1.4, r=1.6, ls="-", z=2):
    p = FancyBboxPatch((x, y), w, h, boxstyle=f"round,pad=0,rounding_size={r}",
                       fc=fc, ec=ec, lw=lw, linestyle=ls, zorder=z)
    ax.add_patch(p); return p

def text(ax, x, y, s, size=11, color=INK, weight="normal", ha="center",
         va="center", z=6, style="normal", ls=1.35, rotation=0):
    ax.text(x, y, s, fontsize=size, color=color, fontweight=weight, ha=ha,
            va=va, zorder=z, style=style, linespacing=ls, rotation=rotation)

def arrow(ax, p1, p2, color=INK, lw=1.9, ls="-", rad=0.0, z=4, ms=15,
          shrinkA=0, shrinkB=0):
    a = FancyArrowPatch(p1, p2, arrowstyle="-|>", mutation_scale=ms,
                        color=color, lw=lw, linestyle=ls, zorder=z,
                        shrinkA=shrinkA, shrinkB=shrinkB,
                        connectionstyle=f"arc3,rad={rad}")
    ax.add_patch(a); return a

def elbow(ax, pts, color=INK, lw=1.9, ls="-", z=4, ms=15):
    for a, b in zip(pts[:-2], pts[1:-1]):
        ax.plot([a[0], b[0]], [a[1], b[1]], color=color, lw=lw,
                linestyle=ls, zorder=z, solid_capstyle="round")
    arrow(ax, pts[-2], pts[-1], color=color, lw=lw, ls=ls, z=z, ms=ms)

def pill(ax, cx, cy, s, fc, ec, tc, size=9.5, w=None):
    w = w or max(11, len(s) * size * 0.115)
    box(ax, cx - w/2, cy - 1.9, w, 3.8, fc=fc, ec=ec, lw=1.2, r=1.9, z=5)
    text(ax, cx, cy, s, size=size, color=tc, weight="bold", z=6)

def badge(ax, cx, cy, sym, fc, tc="white", r=2.5, size=12):
    ax.add_patch(Circle((cx, cy), r, fc=fc, ec="white", lw=1.6, zorder=7))
    text(ax, cx, cy + 0.1, sym, size=size, color=tc, weight="bold", z=8)

def title_block(ax, top, title, sub):
    text(ax, 80, top, title, size=21, weight="bold")
    text(ax, 80, top - 5.2, sub, size=12, color=MUTED)

LAYERS = [
    ("GPU KV / prefix", "prefix state only\n— not the rule"),
    ("Semantic answer", "cached answer"),
    ("Retrieval / vector", "policy chunk"),
    ("Agent memory", "stored claim"),
    ("Tool result", "eligibility result"),
]

# ---------------------------------------------------------------- hero
def hero():
    f, ax = fig(16, 9)                       # 160 x 90
    title_block(ax, 86, "One policy change. Five caches.",
                "Each layer can still hold a copy of yesterday's answer.")
    # focal point: the policy change
    box(ax, 38, 66, 84, 13.5, fc=DARK, ec=DARK, r=2.2)
    text(ax, 80, 76.6, "RETURN-WINDOW POLICY", size=10.5, color="#9ADBD8",
         weight="bold")
    text(ax, 57, 71.2, "v17 · 30 days", size=16, color="#FDBA74", weight="bold")
    arrow(ax, (73, 71.2), (86, 71.2), color="white", lw=3.2, ms=24)
    text(ax, 103, 71.2, "v18 · 14 days", size=16, color="white", weight="bold")
    # five layer cards
    notes = ["compatibility\ncheck first", "stale answer\nblocked",
             "chunk\nrevalidated", "claim\nregenerated",
             "result\nrechecked"]
    for i, ((name, what), note) in enumerate(zip(LAYERS, notes)):
        x = 4 + i * 31.2
        arrow(ax, (min(max(x + 14, 46), 114), 65.8), (x + 14, 58.5),
              color=TEAL, lw=1.6, ls=(0, (4, 2.5)),
              rad=0.10 if i < 2 else (-0.10 if i > 2 else 0))
        box(ax, x, 34, 28, 24.5, ec=TEAL, lw=1.6)
        text(ax, x + 14, 54.6, name, size=11.5, weight="bold")
        text(ax, x + 14, 49.3, what, size=9.5, color=MUTED)
        ax.plot([x + 3, x + 25], [45.6, 45.6], color=LINE, lw=1.1, zorder=3)
        text(ax, x + 14, 41.6, note, size=10.5, color=TEAL, weight="bold")
        badge(ax, x + 14, 36.6, "✓", TEAL, r=2.3, size=11)
    text(ax, 80, 30.8, "dashed = the change must reach every layer",
         size=10, color=MUTED, style="italic")
    # outcome bar
    box(ax, 4, 6, 70, 20, fc=RED_BG, ec=RED, lw=1.6)
    badge(ax, 12, 20.5, "✕", RED, r=2.6)
    text(ax, 44, 21.5, "Without coherence", size=12.5, weight="bold", color=RED)
    text(ax, 39, 14.8, "“Yes, return it on day 21”", size=13, weight="bold")
    text(ax, 39, 10.2, "served from a stale v17 copy", size=10, color=MUTED)
    arrow(ax, (75.5, 16), (84.5, 16), color=INK, lw=2.6, ms=20)
    box(ax, 86, 6, 70, 20, fc=GREEN_BG, ec=GREEN, lw=1.6)
    badge(ax, 94, 20.5, "✓", GREEN, r=2.6)
    text(ax, 126, 21.5, "With coherence", size=12.5, weight="bold", color=GREEN)
    text(ax, 121, 14.8, "“No — the window is 14 days”", size=13, weight="bold")
    text(ax, 121, 10.2, "validated against policy v18 before use",
         size=10, color=MUTED)
    save(f, "hero")

# ------------------------------------------------- figure 1 architecture
def figure1():
    f, ax = fig(16, 10.6)                    # 160 x 106
    title_block(ax, 102.5, "Figure 1 · Coherence architecture",
                "A cache hit is only a candidate. It becomes usable after validation.")
    # legend
    ax.plot([6, 16], [93.5, 93.5], color=INK, lw=2.2, zorder=4)
    arrow(ax, (14.5, 93.5), (16.5, 93.5), ms=13)
    text(ax, 18, 93.5, "request path", size=10, ha="left")
    ax.plot([48, 58], [93.5, 93.5], color=AMBER, lw=2.2, ls=(0, (4, 2.5)), zorder=4)
    arrow(ax, (56.5, 93.5), (58.5, 93.5), color=AMBER, ls=(0, (4, 2.5)), ms=13)
    text(ax, 60, 93.5, "change / invalidation events", size=10, ha="left")

    # left: requester + orchestrator
    box(ax, 3, 76, 24, 12, ec=INK, lw=1.6)
    text(ax, 15, 84.6, "Requester", size=12, weight="bold")
    text(ax, 15, 80.2, "“Return on day 21?”", size=9.5, color=MUTED)
    box(ax, 3, 58, 24, 14, fc=BLUE_BG, ec=BLUE, lw=1.8)
    text(ax, 15, 68.2, "Orchestrator", size=12, weight="bold")
    text(ax, 15, 63.6, "router + agent\nruntime", size=9.5, color=MUTED)
    arrow(ax, (15, 76), (15, 72.4))
    text(ax, 17, 74.2, "1", size=10, weight="bold", color=BLUE, ha="left")
    # compatibility check before warm replica
    box(ax, 3, 36, 24, 17, fc=AMBER_BG, ec=AMBER, lw=1.6)
    text(ax, 15, 49.6, "Compatibility\ncheck", size=11, weight="bold", color=AMBER)
    text(ax, 15, 42.8, "model · prompt ·\ntokenizer match?", size=9, color=MUTED)
    elbow(ax, [(15, 58), (15, 53.4)])
    text(ax, 17, 55.6, "2", size=10, weight="bold", color=BLUE, ha="left")
    text(ax, 15, 33.2, "only then route to\na warm KV replica", size=9,
         color=MUTED, style="italic")

    # centre: five stores
    text(ax, 50, 90.2, "FIVE CACHE STORES", size=10.5, weight="bold", color=MUTED)
    store_y = []
    for i, (name, what) in enumerate(LAYERS):
        y = 79 - i * 10.6; store_y.append(y + 4.5)
        box(ax, 34, y, 32, 9, ec=TEAL, lw=1.5)
        text(ax, 50, y + 6.1, name, size=10.5, weight="bold")
        text(ax, 50, y + 2.8, what, size=8.8, color=MUTED)
    arrow(ax, (27, 67), (33.4, 67))                      # orchestrator -> stores
    text(ax, 30, 69.6, "3", size=10, weight="bold", color=BLUE)
    elbow(ax, [(27, 42), (29.5, 42), (29.5, 83.5), (33.4, 83.5)], color=AMBER)
    # candidate hit -> validation gate -> use
    box(ax, 73, 58, 24, 20, fc=AMBER_BG, ec=AMBER, lw=2.0)
    text(ax, 85, 73.6, "Validation\ngate", size=12.5, weight="bold", color=AMBER)
    text(ax, 85, 66.4, "epoch + dependency\n+ permission check", size=9, color=MUTED)
    text(ax, 85, 61.4, "candidate ≠ usable", size=9.5, weight="bold", color=RED)
    for y in (83.5, 72.9, 62.3, 51.7, 41.1):             # hits converge
        elbow(ax, [(66, y), (70, y), (70, 68), (72.4, 68)], color=MUTED, lw=1.3)
    text(ax, 68.6, 62, "4 · candidate hits", size=9.5, weight="bold", color=BLUE, rotation=90)
    box(ax, 73, 40, 24, 12, fc=GREEN_BG, ec=GREEN, lw=1.8)
    text(ax, 85, 48.4, "Use / answer", size=11.5, weight="bold", color=GREEN)
    text(ax, 85, 44, "only if validated", size=9, color=MUTED)
    badge(ax, 73, 78, "5", BLUE, r=2.4, size=10)
    arrow(ax, (85, 58), (85, 52.4), color=GREEN, lw=2.4)
    text(ax, 87.5, 55.2, "6", size=10, weight="bold", color=BLUE, ha="left")
    # rejected path back for recompute
    elbow(ax, [(73, 60.5), (71.2, 60.5), (71.2, 36.5), (58, 36.5)], color=RED, lw=1.5,
          ls=(0, (4, 2.5)))
    text(ax, 63, 33.8, "rejected → recompute\nfrom v18, then re-cache", size=8.8,
         color=RED, ha="center")

    # right: authoritative services + registry + dependency lookup
    box(ax, 101.5, 61.5, 57, 29, fc=(0, 0, 0, 0), ec=MUTED, lw=1.2, ls=(0, (5, 3)), z=1)
    box(ax, 111, 88.7, 38, 3.6, fc=BG, ec=BG, r=0.5, z=3)
    text(ax, 130, 90.5, "AUTHORITATIVE STATE", size=10, weight="bold", color=MUTED)
    box(ax, 104, 78, 24, 10.5, fc=DARK, ec=DARK)
    text(ax, 116, 85, "Policy service", size=11, weight="bold", color="white")
    text(ax, 116, 81.2, "v18 · 14 days", size=9.5, color="#9ADBD8", weight="bold")
    box(ax, 132, 78, 24, 10.5, fc=DARK, ec=DARK)
    text(ax, 144, 85, "Auth service", size=11, weight="bold", color="white")
    text(ax, 144, 81.2, "permission scope", size=9.5, color="#C4CED6")
    box(ax, 104, 64, 24, 10.5, ec=BLUE, lw=1.6)
    text(ax, 116, 71, "Epoch registry", size=11, weight="bold")
    text(ax, 116, 67.2, "current epoch\nper evidence item", size=8.8, color=MUTED)
    box(ax, 132, 64, 24, 10.5, ec=BLUE, lw=1.6)
    text(ax, 144, 71, "Dependency\nlookup", size=11, weight="bold")
    text(ax, 144, 66.6, "evidence →\ndependents", size=8.8, color=MUTED)
    # validation queries authoritative state
    elbow(ax, [(97, 72), (100.5, 72), (100.5, 83), (103.4, 83)], lw=1.7)
    elbow(ax, [(97, 67), (103.4, 67)], lw=1.7)
    text(ax, 99.2, 76.5, "validate", size=8.8, color=MUTED, style="italic", rotation=90)
    # final eligibility check before refund
    box(ax, 104, 46, 24, 13, fc=AMBER_BG, ec=AMBER, lw=1.9)
    text(ax, 116, 55.6, "Final eligibility\ncheck", size=11, weight="bold",
         color=AMBER)
    text(ax, 116, 49.6, "authoritative,\njust before acting", size=8.8, color=MUTED)
    box(ax, 132, 46, 24, 13, fc=SLATE_BG, ec=INK, lw=1.7)
    text(ax, 144, 55.6, "Refund action", size=11, weight="bold")
    text(ax, 144, 50.4, "only if eligible\nunder v18", size=8.8, color=MUTED)
    elbow(ax, [(97, 46), (100.5, 46), (100.5, 52.5), (103.4, 52.5)], lw=2.0)
    text(ax, 99, 42.8, "7", size=10, weight="bold", color=BLUE)
    arrow(ax, (128, 52.5), (131.4, 52.5), lw=2.4)
    badge(ax, 132, 59, "8", BLUE, r=2.4, size=10)
    elbow(ax, [(116, 59), (116, 63.4)], color=MUTED, lw=1.3)   # re-check source
    text(ax, 108, 38.5, "Day 21 > 14 days → no refund.\n"
         "The cached “yes” never\nreaches the refund action.",
         size=9.5, color=MUTED, style="italic")

    # bottom: durable event bus, dashed fan-out
    box(ax, 34, 14, 122, 11, fc="#FFF7E8", ec=AMBER, lw=1.8, ls=(0, (5, 3)))
    text(ax, 95, 21.6, "Durable event bus", size=12, weight="bold", color=AMBER)
    text(ax, 95, 17.4, "PolicyChanged v18 · PermissionRevoked · DocumentDeleted"
         " — replayable, at-least-once", size=9.5, color=MUTED)
    for x in (124, 136):                                 # services publish,
        elbow(ax, [(x, 78), (x, 76.2), (130, 76.2)], color=AMBER, lw=1.5,
              ls=(0, (4, 2.5)))                          # routed via the gap
    elbow(ax, [(130, 76.2), (130, 25.6)], color=AMBER, lw=1.6, ls=(0, (4, 2.5)))
    text(ax, 127.8, 31, "publish", size=8.8, color=AMBER, style="italic",
         rotation=90)
    for y in store_y:                                    # bus invalidates stores
        elbow(ax, [(40, 25), (40, 28.5), (32.2, 28.5), (32.2, y), (33.4, y)],
              color=AMBER, lw=1.2, ls=(0, (4, 2.5)))
    elbow(ax, [(152, 25), (158.5, 25), (158.5, 69), (156.6, 69)], color=AMBER,
          lw=1.2, ls=(0, (4, 2.5)))                      # bus updates lookup
    arrow(ax, (131.6, 69), (128.6, 69), color=AMBER, lw=1.4, ls=(0, (4, 2.5)))
    text(ax, 80, 10.2, "Events clean up copies eventually. Validation is what "
         "protects the request that arrives before the event does.",
         size=10, color=MUTED, style="italic")
    text(ax, 80, 5.6, "GPU KV/prefix holds model state, not the business rule — "
         "it needs compatibility, not policy invalidation.",
         size=10, color=MUTED, style="italic")
    save(f, "figure1-architecture")

# ------------------------------------------- figure 2 dependency graph
def node(ax, x, y, w, h, title, detail, status, fc, ec, sym):
    box(ax, x, y, w, h, fc=fc, ec=ec, lw=1.9)
    text(ax, x + w/2, y + h - 4.6, title, size=11.5, weight="bold")
    text(ax, x + w/2, y + h - 10.5, detail, size=9.3, color=MUTED)
    pill(ax, x + w/2, y + 4.2, f"{sym} {status}", "white", ec, ec, size=9.3,
         w=w - 3)

def figure2():
    f, ax = fig(16, 9.8)                     # 160 x 98
    title_block(ax, 94.5, "Figure 2 · What one policy change invalidates",
                "Follow the arrows: everything downstream of policy v17 must be "
                "blocked, revalidated, or regenerated.")
    box(ax, 30, 80, 100, 7, fc=DARK, ec=DARK, r=2)
    text(ax, 80, 83.5, "Policy v18 commits: return window 30 days → 14 days",
         size=12, weight="bold", color="white")
    # main chain
    y, h, w = 50, 24, 23
    xs = [3 + i * 26.2 for i in range(6)]
    node(ax, xs[0], y, w, h, "Policy v17", "evidence\n30-day window\nsuperseded", "SUPERSEDED", AMBER_BG, AMBER, "◐")
    node(ax, xs[1], y, w, h, "Retrieved chunk", "retrieval / vector\nchunk quoting v17", "REVALIDATED", TEAL_BG, TEAL, "✓")
    node(ax, xs[2], y, w, h, "Cached answer", "semantic cache\n“Yes, 30 days”", "BLOCKED", RED_BG, RED, "✕")
    node(ax, xs[3], y, w, h, "Agent claim", "agent memory\n“customer eligible”", "REGENERATED", BLUE_BG, BLUE, "↻")
    node(ax, xs[4], y, w, h, "Eligibility\nconclusion", "tool result\neligible = true", "REGENERATED", BLUE_BG, BLUE, "↻")
    node(ax, xs[5], y, w, h, "Pending refund", "action waiting\nto execute", "BLOCKED — HELD", RED_BG, RED, "✕")
    for i in range(5):
        arrow(ax, (xs[i] + w + 0.4, y + h/2), (xs[i+1] - 0.4, y + h/2), lw=2.4)
        badge(ax, xs[i] + w + 1.6, y + h/2 + 4.6, str(i + 1), INK, r=2.2, size=10)
    text(ax, 80, 77.6, "propagation order — each step depends on the one before it",
         size=10, color=MUTED, style="italic")
    # independent branch
    node(ax, xs[0], 16, w, 22, "Independent\nevidence", "delivery date\n(order record)", "UNCHANGED", SLATE_BG, MUTED, "—")
    node(ax, xs[2], 16, w, 22, "Unrelated claim", "agent memory\n“address confirmed”", "UNAFFECTED", GREEN_BG, GREEN, "✓")
    arrow(ax, (xs[0] + w + 0.4, 27), (xs[2] - 0.4, 27), color=MUTED, lw=2.0)
    text(ax, 41, 42.5, "no path from policy v17 →\nno work needed", size=9.5,
         color=MUTED, style="italic")
    # legend
    box(ax, 82, 14, 74, 26, fc=CARD, ec=LINE)
    text(ax, 86, 36.4, "How to read this graph", size=11, weight="bold", ha="left")
    arrow(ax, (86, 31.6), (96, 31.6), lw=2.2)
    text(ax, 98, 31.6, "A → B means B depends on A;\na change to A affects B",
         size=9.5, ha="left")
    for i, (sym, lab, c) in enumerate([("✕", "blocked", RED),
                                       ("✓", "revalidated / unaffected", TEAL),
                                       ("↻", "regenerated", BLUE)]):
        yy = 25.4 - i * 4.6
        badge(ax, 88.5, yy, sym, c, r=1.9, size=10)
        text(ax, 92.5, yy, lab, size=9.5, ha="left")
    text(ax, 124, 24, "Status is written on\nevery node, so the graph\n"
         "reads in grayscale too.", size=9.5, color=MUTED, style="italic")
    text(ax, 80, 8.6, "Targeted invalidation: only dependents of the changed "
         "evidence are touched — unrelated memory survives.",
         size=10.5, color=MUTED, style="italic")
    text(ax, 80, 4.4, "The pending refund is held until eligibility is "
         "regenerated under v18 and passes the final check.",
         size=10.5, color=MUTED, style="italic")
    save(f, "figure2-dependency-graph")

# ------------------------------------------------ figure 3 sequence race
def figure3():
    f, ax = fig(16, 11)                      # 160 x 110
    title_block(ax, 106.5, "Figure 3 · The race validation has to win",
                "The invalidation event is late. Validation stops the stale "
                "answer anyway.")
    lanes = [("Requester", 22), ("Orchestrator", 52), ("Cache layers", 82),
             ("Authoritative service\n+ epoch registry", 114),
             ("Durable\nevent bus", 144)]
    for name, x in lanes:
        box(ax, x - 13, 92.5, 26, 7, fc=DARK, ec=DARK, r=1.6)
        text(ax, x, 96, name, size=10, weight="bold", color="white")
        ax.plot([x, x], [92.5, 9], color=LINE, lw=1.4, ls=(0, (3, 3)), zorder=1)
    def msg(y, x1, x2, label, color=INK, ls="-", bold=False, above=True,
            size=9.8, tc=None):
        arrow(ax, (x1, y), (x2, y), color=color, lw=2.0, ls=ls)
        text(ax, (x1 + x2)/2, y + (2.6 if above else -2.8), label, size=size,
             color=tc or color, weight="bold" if bold else "normal")
    def time(y, s):
        text(ax, 7.5, y, s, size=9, color=MUTED, ha="center", weight="bold")
    # 1 commit + publish (delayed delivery)
    time(89, "09:00:00.000")
    badge(ax, 121, 89.5, "1", INK, r=2.4, size=10)
    text(ax, 104, 85.6, "commit policy v18\n14-day window", size=9.8, weight="bold")
    arrow(ax, (114, 82.4), (144, 82.4), color=AMBER, lw=2.0, ls=(0, (4, 2.5)))
    text(ax, 133, 85.2, "publish PolicyChanged v18", size=9.8, color=AMBER)
    text(ax, 144, 78.6, "delivery\ndelayed…", size=9, color=AMBER, style="italic")
    # 2 request
    time(76, "+50 ms")
    msg(76, 22, 52, "“Can I return this on day 21?”", bold=True)
    # 3 lookup + candidate hit
    msg(70.5, 52, 82, "look up candidate\n(semantic · retrieval · memory · tool)")
    time(64, "+100 ms")
    msg(64, 82, 52, "candidate hit: v17 “yes, 30 days”", color=RED, bold=True)
    text(ax, 39, 59.6, "candidate ≠ usable", size=9.5, color=RED,
         weight="bold", style="italic")
    # 4 validation
    msg(55.5, 52, 114, "validate epoch + dependencies + permission")
    msg(49.5, 114, 52, "REJECT — v17 superseded by v18; recompute",
        color=RED, bold=True)
    text(ax, 52, 44.8, "recompute from v18,\nre-cache fresh copies", size=9.5,
         color=TEAL, weight="bold")
    # 5 delayed invalidation finally arrives
    time(40.5, "+300 ms")
    msg(40.5, 144, 82, "invalidation arrives — copies evicted",
        color=AMBER, ls=(0, (4, 2.5)))
    text(ax, 113, 36.9, "useful cleanup, but too late to protect this request",
         size=9.3, color=MUTED, style="italic")
    # 6 final eligibility + answer
    msg(31.5, 52, 114, "final eligibility check (day 21 vs 14-day window)")
    msg(26.5, 114, 52, "not eligible — do not refund", color=GREEN, bold=True)
    msg(21.5, 52, 22, "“No — the window is now 14 days”", color=GREEN, bold=True)
    # alt: validation unavailable
    box(ax, 36, 8.5, 92, 10.5, fc=RED_BG, ec=RED, lw=1.6, ls=(0, (5, 3)))
    pill(ax, 43, 16.6, "alt", "white", RED, RED, size=9.5, w=10)
    text(ax, 88, 15.8, "Validation unavailable → don't use the candidate, "
         "don't refund.", size=10, weight="bold", color=RED)
    text(ax, 88, 11.8, "Reply “I can't verify this yet” and retry or "
         "escalate — no action taken.", size=9.8, color=INK)
    text(ax, 144, 13.5, "solid = request path\ndashed = events", size=9,
         color=MUTED, style="italic")
    text(ax, 80, 4.6, "GPU KV/prefix state is compatibility-checked separately "
         "— it does not hold the return-window rule.",
         size=9.5, color=MUTED, style="italic")
    save(f, "figure3-sequence-race")

if __name__ == "__main__":
    hero(); figure1(); figure2(); figure3()
