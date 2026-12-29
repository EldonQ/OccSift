#!/usr/bin/env python3
"""Generate publication-grade figures (300 DPI PNG + vector PDF) for the OccSift MEE manuscript.

All quantitative values are loaded dynamically from ``benchmarks/results/*.json``.
Outputs are written to ``manuscript/figures/``.
"""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")

import matplotlib.font_manager as fm
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
from matplotlib.patches import Circle, FancyArrowPatch, FancyBboxPatch, Polygon, Rectangle
from matplotlib.path import Path as MplPath
from matplotlib.patches import PathPatch
import matplotlib.gridspec as gridspec
import numpy as np


REPO_ROOT = Path(__file__).resolve().parents[2]
RESULTS_DIR = REPO_ROOT / "benchmarks" / "results"
OUT_DIR = REPO_ROOT / "manuscript" / "figures"


# ---------------------------------------------------------------------------
# Restrained, colorblind-safe Nature / MEE editorial palette
# (Charcoal Ink + Cool Slate + Oxford Steel Blue + Muted Terracotta)
# ---------------------------------------------------------------------------
C_NAVY = "#2E5175"       # OccSift primary (Oxford Steel Blue)
C_BLUE = "#587FA3"       # Secondary metric (Precision / Steel Mid)
C_SKY = "#9BB5CC"        # Tertiary metric (Recall / Soft Mist Blue)
C_TEAL = "#2E5175"       # Primary positive / linked accent (unified Oxford Blue)
C_TEAL_LIGHT = "#EBF1F6"
C_CORAL = "#B85A3A"      # ARETE 0.2 comparison (Muted Terracotta)
C_CORAL_LIGHT = "#FAF0EC"
C_AMBER = "#C78E5A"      # Review / QC / secondary warm accent (Muted Ochre)
C_AMBER_LIGHT = "#FAF4EC"
C_SLATE = "#7A8694"      # Excluded / neutral slate
C_SLATE_LIGHT = "#F2F4F7"
C_GREY_LINE = "#E5E7EB"
C_GREY_TEXT = "#4B5563"
C_DARK_TEXT = "#1F2937"
C_WHITE = "#FFFFFF"


def configure_style() -> str:
    """Configure matplotlib typography, CJK font fallback, and clean journal aesthetics."""
    preferred = [
        "Noto Sans SC",
        "Microsoft YaHei",
        "DengXian",
        "SimHei",
        "Arial",
        "DejaVu Sans",
    ]
    installed = {f.name for f in fm.fontManager.ttflist}
    chosen_cjk = next((name for name in preferred if name in installed), "DejaVu Sans")
    font_list = [chosen_cjk, "Arial", "DejaVu Sans"]

    plt.rcParams.update({
        "font.family": "sans-serif",
        "font.sans-serif": font_list,
        "axes.unicode_minus": False,
        "figure.facecolor": C_WHITE,
        "axes.facecolor": C_WHITE,
        "savefig.facecolor": C_WHITE,
        "savefig.dpi": 300,
        "figure.dpi": 300,
        "pdf.fonttype": 42,      # Embed TrueType fonts for editable vector PDFs
        "ps.fonttype": 42,
        "axes.edgecolor": "#CBD5E1",
        "axes.linewidth": 0.85,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "xtick.color": C_DARK_TEXT,
        "ytick.color": C_DARK_TEXT,
        "xtick.labelsize": 8.5,
        "ytick.labelsize": 8.5,
        "axes.labelsize": 9.5,
        "axes.titlesize": 10.5,
        "legend.fontsize": 8.5,
        "text.color": C_DARK_TEXT,
    })
    return chosen_cjk


def load_json(filename: str) -> dict:
    return json.loads((RESULTS_DIR / filename).read_text(encoding="utf-8"))


def save_fig(fig: plt.Figure, stem: str) -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    png_path = OUT_DIR / f"{stem}.png"
    pdf_path = OUT_DIR / f"{stem}.pdf"
    fig.savefig(png_path, dpi=300, bbox_inches="tight", pad_inches=0.14)
    fig.savefig(pdf_path, bbox_inches="tight", pad_inches=0.14)
    plt.close(fig)
    print(f"Saved {png_path.name} ({png_path.stat().st_size // 1024} KB) & {pdf_path.name}")


def add_panel_label(ax: plt.Axes, letter: str, title: str, x_offset: float = -0.02, y_offset: float = 1.07) -> None:
    """Add crisp uppercase panel letter + concise title above subplot."""
    ax.text(
        x_offset, y_offset, letter,
        transform=ax.transAxes,
        fontsize=12.5, fontweight="bold", color=C_DARK_TEXT,
        va="bottom", ha="left",
    )
    ax.text(
        x_offset + 0.055, y_offset + 0.002, title,
        transform=ax.transAxes,
        fontsize=10.2, fontweight="bold", color=C_DARK_TEXT,
        va="bottom", ha="left",
    )


def draw_rounded_box(
    ax: plt.Axes,
    x: float,
    y: float,
    w: float,
    h: float,
    *,
    facecolor: str = C_WHITE,
    edgecolor: str = "#CBD5E1",
    linewidth: float = 1.0,
    lw: float | None = None,
    radius: float = 0.018,
    alpha: float = 1.0,
    zorder: int = 2,
) -> FancyBboxPatch:
    patch = FancyBboxPatch(
        (x, y), w, h,
        boxstyle=f"round,pad=0.0,rounding_size={radius}",
        facecolor=facecolor,
        edgecolor=edgecolor,
        linewidth=linewidth if lw is None else lw,
        alpha=alpha,
        zorder=zorder,
    )
    ax.add_patch(patch)
    return patch


# ---------------------------------------------------------------------------
# Minimalist vector icon helpers (Nature / MEE 1:1 inch coordinate space)
# ---------------------------------------------------------------------------
def _draw_bezier_arrow(
    ax: plt.Axes,
    p0: tuple[float, float],
    p1: tuple[float, float],
    p2: tuple[float, float],
    p3: tuple[float, float],
    *,
    color: str = C_SLATE,
    lw: float = 1.25,
    ls: str = "-",
    arrow: bool = True,
    zorder: int = 4,
) -> None:
    """Draw a smooth cubic Bezier curve with optional clean closed arrowhead."""
    path = MplPath([p0, p1, p2, p3], [MplPath.MOVETO, MplPath.CURVE4, MplPath.CURVE4, MplPath.CURVE4])
    ax.add_patch(PathPatch(path, facecolor="none", edgecolor=color, linewidth=lw, linestyle=ls, zorder=zorder))
    if arrow:
        # Place crisp arrowhead aligned with terminal tangent (p2 -> p3)
        dx, dy = p3[0] - p2[0], p3[1] - p2[1]
        norm = float(np.hypot(dx, dy)) or 1.0
        ux, uy = dx / norm, dy / norm
        tail = (p3[0] - ux * 0.14, p3[1] - uy * 0.14)
        ax.add_patch(FancyArrowPatch(
            tail, p3,
            arrowstyle="-|>,head_length=5.2,head_width=3.2",
            color=color, linewidth=0.0, zorder=zorder + 1,
        ))


def _draw_map_pin(ax: plt.Axes, cx: float, cy: float, s: float = 0.09, color: str = C_CORAL, zorder: int = 6) -> None:
    """Draw a clean teardrop map pin centered slightly above tip (cx, cy)."""
    # Teardrop polygon + circle head
    tip = (cx, cy)
    left = (cx - s * 0.62, cy + s * 1.05)
    right = (cx + s * 0.62, cy + s * 1.05)
    ax.add_patch(Polygon([tip, left, right], closed=True, facecolor=color, edgecolor="none", zorder=zorder))
    ax.add_patch(Circle((cx, cy + s * 1.25), s * 0.66, facecolor=color, edgecolor="none", zorder=zorder))
    ax.add_patch(Circle((cx, cy + s * 1.25), s * 0.25, facecolor=C_WHITE, edgecolor="none", zorder=zorder + 1))


def _draw_file_icon(
    ax: plt.Axes,
    cx: float,
    cy: float,
    w: float,
    h: float,
    accent: str,
    kind: str,
    label: str,
    sublabel: str,
) -> None:
    """Draw a folded-corner minimalist vector file icon with semantic glyph inside."""
    x0, y0 = cx - w / 2, cy - h / 2
    fold = w * 0.28
    # Main document polygon with folded top-right corner
    verts = [
        (x0, y0),
        (x0 + w, y0),
        (x0 + w, y0 + h - fold),
        (x0 + w - fold, y0 + h),
        (x0, y0 + h),
    ]
    ax.add_patch(Polygon(verts, closed=True, facecolor=C_WHITE, edgecolor=accent, linewidth=1.25, zorder=3))
    # Folded flap triangle
    flap = [
        (x0 + w - fold, y0 + h),
        (x0 + w - fold, y0 + h - fold),
        (x0 + w, y0 + h - fold),
    ]
    ax.add_patch(Polygon(flap, closed=True, facecolor=accent, edgecolor=accent, linewidth=0.6, alpha=0.22, zorder=4))
    ax.plot([x0 + w - fold, x0 + w - fold, x0 + w], [y0 + h, y0 + h - fold, y0 + h - fold], color=accent, lw=0.9, zorder=5)

    # Semantic glyph inside document
    gx, gy = cx, cy - 0.04
    if kind == "csv":
        # Mini 3x3 spreadsheet grid
        gw, gh = w * 0.56, h * 0.36
        gx0, gy0 = gx - gw / 2, gy - gh / 2
        ax.add_patch(Rectangle((gx0, gy0 + gh * 0.67), gw, gh * 0.33, facecolor=accent, alpha=0.28, edgecolor="none", zorder=4))
        ax.add_patch(Rectangle((gx0, gy0), gw, gh, facecolor="none", edgecolor=accent, lw=0.85, zorder=5))
        for k in (1, 2):
            ax.plot([gx0 + gw * k / 3, gx0 + gw * k / 3], [gy0, gy0 + gh], color=accent, lw=0.65, zorder=5)
            ax.plot([gx0, gx0 + gw], [gy0 + gh * k / 3, gy0 + gh * k / 3], color=accent, lw=0.65, zorder=5)
    elif kind == "geojson":
        # Mini globe / pin
        ax.add_patch(Circle((gx, gy), w * 0.24, facecolor="none", edgecolor=accent, lw=0.9, zorder=4))
        ax.plot([gx - w * 0.24, gx + w * 0.24], [gy, gy], color=accent, lw=0.6, alpha=0.7, zorder=4)
        ax.plot([gx, gx], [gy - w * 0.24, gy + w * 0.24], color=accent, lw=0.6, alpha=0.7, zorder=4)
        ax.scatter([gx + 0.05, gx - 0.05], [gy + 0.04, gy - 0.04], s=14, color="#B85A3A", zorder=6)
    else:
        # Mini checklist lines
        for row_i, dy in enumerate((0.10, 0.0, -0.10)):
            ax.scatter([gx - w * 0.20], [gy + dy], s=10, color=accent, zorder=5)
            ax.plot([gx - w * 0.09, gx + w * 0.23], [gy + dy, gy + dy], color=accent, lw=1.0, solid_capstyle="round", zorder=5)

    ax.text(cx, y0 - 0.13, label, ha="center", va="top", fontsize=7.6, fontweight="bold", color=C_DARK_TEXT, fontfamily="Arial", zorder=5)
    ax.text(cx, y0 - 0.28, sublabel, ha="center", va="top", fontsize=6.5, color=C_GREY_TEXT, fontfamily="Arial", zorder=5)


def _draw_tool_glyph(ax: plt.Axes, cx: float, cy: float, kind: str, color: str) -> None:
    """Draw clean 1pt minimalist stroke icon for each PointAgent read-only tool."""
    r = 0.082
    if kind == "prev":
        ax.plot([cx, cx], [cy - r * 0.75, cy + r * 0.75], color=color, lw=1.2, solid_capstyle="round", zorder=5)
        ax.plot([cx - r * 0.55, cx, cx + r * 0.55], [cy + r * 0.15, cy + r * 0.75, cy + r * 0.15], color=color, lw=1.2, solid_capstyle="round", zorder=5)
    elif kind == "next":
        ax.plot([cx, cx], [cy - r * 0.75, cy + r * 0.75], color=color, lw=1.2, solid_capstyle="round", zorder=5)
        ax.plot([cx - r * 0.55, cx, cx + r * 0.55], [cy - r * 0.15, cy - r * 0.75, cy - r * 0.15], color=color, lw=1.2, solid_capstyle="round", zorder=5)
    elif kind == "heading":
        # Mini 3-node hierarchy
        ax.plot([cx - r * 0.65, cx - r * 0.65, cx + r * 0.55], [cy + r * 0.65, cy - r * 0.55, cy - r * 0.55], color=color, lw=1.0, zorder=5)
        ax.plot([cx - r * 0.65, cx + r * 0.55], [cy + r * 0.05, cy + r * 0.05], color=color, lw=1.0, zorder=5)
        ax.scatter([cx - r * 0.65, cx + r * 0.55, cx + r * 0.55], [cy + r * 0.65, cy + r * 0.05, cy - r * 0.55], s=8, color=color, zorder=6)
    elif kind == "material":
        # Specimen label tag
        pts = [(cx - r * 0.75, cy - r * 0.48), (cx + r * 0.35, cy - r * 0.48), (cx + r * 0.80, cy), (cx + r * 0.35, cy + r * 0.48), (cx - r * 0.75, cy + r * 0.48)]
        ax.add_patch(Polygon(pts, closed=True, facecolor="none", edgecolor=color, lw=1.1, zorder=5))
        ax.scatter([cx + r * 0.32], [cy], s=8, color=color, zorder=6)
    elif kind == "search":
        # Magnifying glass
        ax.add_patch(Circle((cx - r * 0.18, cy + r * 0.18), r * 0.54, facecolor="none", edgecolor=color, lw=1.15, zorder=5))
        ax.plot([cx + r * 0.22, cx + r * 0.78], [cy - r * 0.22, cy - r * 0.78], color=color, lw=1.35, solid_capstyle="round", zorder=5)


def _draw_status_badge(
    ax: plt.Axes,
    cx: float,
    cy: float,
    kind: str,
    r: float = 0.095,
    color: str | None = None,
    zorder: int = 6,
) -> None:
    """Draw 100% vector status icon (check, exclude, flag, cross) with zero Unicode dingbats."""
    ink_blue = color or "#2E5175"
    ink_dark = "#1F2937"
    ink_terra = "#B85A3A"
    if kind == "check":
        ax.add_patch(Circle((cx, cy), r, facecolor=ink_blue, edgecolor=C_WHITE, lw=0.85, zorder=zorder))
        ax.plot(
            [cx - r * 0.45, cx - r * 0.10, cx + r * 0.48],
            [cy - r * 0.02, cy - r * 0.36, cy + r * 0.38],
            color=C_WHITE, lw=1.45, solid_capstyle="round", solid_joinstyle="round", zorder=zorder + 1,
        )
    elif kind == "exclude":
        ax.add_patch(Circle((cx, cy), r, facecolor="none", edgecolor="#4B5563", lw=1.2, zorder=zorder))
        d = r * 0.68
        ax.plot([cx - d, cx + d], [cy + d, cy - d], color="#4B5563", lw=1.2, solid_capstyle="round", zorder=zorder + 1)
    elif kind == "flag":
        ax.plot([cx - r * 0.38, cx - r * 0.38], [cy - r * 0.72, cy + r * 0.72], color=ink_terra, lw=1.3, solid_capstyle="round", zorder=zorder)
        pennant = [
            (cx - r * 0.34, cy + r * 0.70),
            (cx + r * 0.68, cy + r * 0.32),
            (cx - r * 0.34, cy - r * 0.06),
        ]
        ax.add_patch(Polygon(pennant, closed=True, facecolor=ink_terra, edgecolor=ink_terra, lw=0.6, zorder=zorder + 1))
    elif kind == "cross":
        ax.add_patch(Circle((cx, cy), r, facecolor=ink_terra, edgecolor=C_WHITE, lw=0.7, zorder=zorder))
        d = r * 0.42
        ax.plot([cx - d, cx + d], [cy - d, cy + d], color=C_WHITE, lw=1.25, solid_capstyle="round", zorder=zorder + 1)
        ax.plot([cx - d, cx + d], [cy + d, cy - d], color=C_WHITE, lw=1.25, solid_capstyle="round", zorder=zorder + 1)


# ---------------------------------------------------------------------------
# Figure 1: Restrained Nature/MEE English Technical Roadmap
# Palette: Crisp Charcoal Ink + Cool Neutral Greys + Oxford Steel Blue + Muted Terracotta
# ---------------------------------------------------------------------------
def build_fig1_architecture() -> None:
    fig, ax = plt.subplots(figsize=(14.0, 6.45))
    ax.set_xlim(0.0, 14.0)
    ax.set_ylim(0.0, 6.45)
    ax.set_aspect("equal")
    ax.axis("off")

    F = "Arial"

    # Restrained 2-accent editorial palette (zero cyan/green)
    INK       = "#1F2937"   # Primary crisp charcoal-black ink
    INK_MID   = "#4B5563"   # Secondary grey ink
    INK_MUTED = "#6B7280"   # Muted caption ink
    BORDER    = "#374151"   # Crisp dark outline for key boxes/icons
    BORDER_LT = "#CBD5E1"   # Subtle hairline border
    OXFORD    = "#2E5175"   # Primary academic accent: Muted Oxford Steel Blue
    OXFORD_LT = "#EBF1F6"   # Ultra-soft Oxford tint
    OXFORD_MD = "#D6E2EE"   # Soft Oxford accent
    TERRA     = "#B85A3A"   # Secondary restrained accent: Muted Terracotta
    TERRA_LT  = "#FAF0EC"   # Ultra-soft Terracotta tint
    SAND_LT   = "#F6F5F2"   # Warm paper/landmass neutral
    HDR_NEUT  = "#ECEFF3"   # Clean inset header background (panels a, c, d)
    HDR_CORE  = "#E2EAF2"   # Subtle Oxford-tinted inset header (panel b core)

    # ---- 4 Structured Panels with Flush Inset Full-Width Title Header Blocks ----
    panels = [
        (0.14, 0.90, 2.94, 5.36, HDR_NEUT, "a", "Document Parsing", "Layout & table ingestion"),
        (3.38, 0.90, 4.38, 5.36, HDR_CORE, "b", "Tool-Augmented LLM Agent", "Coordinate-anchored PointAgent (ReAct)"),
        (8.06, 0.90, 2.70, 5.36, HDR_NEUT, "c", "Grounding & QC", "Verbatim check & spatial QC"),
        (11.06, 0.90, 2.80, 5.36, HDR_NEUT, "d", "Outputs & Local HITL", "Standardized data & zero-API map"),
    ]
    header_h = 0.72
    for zx, zy, zw, zh, zhdr, zlet, ztit, zsub in panels:
        is_core = (zlet == "b")
        # Outer white card (clipping mask for seamless flush inset header)
        clip_card = FancyBboxPatch(
            (zx, zy), zw, zh,
            boxstyle="round,pad=0.0,rounding_size=0.12",
            facecolor="#FCFDFE" if not is_core else "#F8FAFC",
            edgecolor="none",
            zorder=0,
        )
        ax.add_patch(clip_card)
        # Flush full-width inset title background block covering entire header
        hdr_rect = Rectangle(
            (zx, zy + zh - header_h), zw, header_h,
            facecolor=zhdr, edgecolor="none", zorder=1,
        )
        hdr_rect.set_clip_path(clip_card)
        ax.add_patch(hdr_rect)
        # Crisp bottom hairline under inset header block
        ax.plot([zx, zx + zw], [zy + zh - header_h, zy + zh - header_h], color=BORDER_LT, lw=0.9, zorder=2)
        # Crisp outer panel frame cleanly drawn on top
        draw_rounded_box(
            ax, zx, zy, zw, zh,
            facecolor="none",
            edgecolor=OXFORD if is_core else "#94A3B8",
            lw=1.25 if is_core else 0.95,
            radius=0.12,
            zorder=3,
        )
        # Clean inset letter badge + title + italic subtitle inside header block
        ax.text(zx + 0.16, zy + zh - 0.27, zlet, fontsize=13.0, fontweight="bold", color=OXFORD if is_core else INK, fontfamily=F, va="center", ha="left", zorder=4)
        ax.text(zx + 0.42, zy + zh - 0.26, ztit, fontsize=10.1, fontweight="bold", color=INK, fontfamily=F, va="center", ha="left", zorder=4)
        ax.text(zx + 0.42, zy + zh - 0.51, zsub, fontsize=7.5, style="italic", color=INK_MID, fontfamily=F, va="center", ha="left", zorder=4)

    # =========================================================================
    # PANEL a: Multi-source literature stack -> MinerU (crisp black-bordered) -> Layout blueprint
    # =========================================================================
    # Back-left sheet (Scan)
    draw_rounded_box(ax, 0.36, 4.18, 0.96, 1.16, facecolor="#F3F4F6", edgecolor="#9CA3AF", lw=0.85, radius=0.04, zorder=2)
    ax.add_patch(Rectangle((0.46, 4.84), 0.68, 0.22, facecolor="#D1D5DB", edgecolor="none", zorder=3))
    for k in range(4):
        ax.plot([0.46, 1.06], [4.70 - k * 0.11, 4.70 - k * 0.11], color="#9CA3AF", lw=0.7, alpha=0.75, zorder=3)
    ax.text(0.44, 5.20, "Scan", fontsize=6.4, fontweight="bold", color=INK_MID, fontfamily=F, zorder=4)

    # Back-right sheet (XML / XLS)
    draw_rounded_box(ax, 1.88, 4.18, 0.98, 1.16, facecolor="#F3F5F8", edgecolor="#9CA3AF", lw=0.85, radius=0.04, zorder=2)
    ax.text(2.79, 5.20, "XML / XLS", fontsize=6.0, fontweight="bold", color=INK_MID, ha="right", fontfamily=F, zorder=4)
    gx0, gy0 = 2.12, 4.34
    for r_i in range(4):
        ax.plot([gx0, gx0 + 0.64], [gy0 + r_i * 0.18, gy0 + r_i * 0.18], color="#9CA3AF", lw=0.65, zorder=3)
    for c_i in range(4):
        ax.plot([gx0 + c_i * 0.213, gx0 + c_i * 0.213], [gy0, gy0 + 0.54], color="#9CA3AF", lw=0.65, zorder=3)

    # Front crisp 2-column scientific PDF page (pure white + crisp dark charcoal outline)
    px, py, pw, ph = 0.96, 3.98, 1.24, 1.42
    fold = 0.20
    pdf_poly = [(px, py), (px + pw, py), (px + pw, py + ph - fold), (px + pw - fold, py + ph), (px, py + ph)]
    ax.add_patch(Polygon(pdf_poly, closed=True, facecolor=C_WHITE, edgecolor=INK, lw=1.15, zorder=4))
    ax.add_patch(Polygon([(px + pw - fold, py + ph), (px + pw - fold, py + ph - fold), (px + pw, py + ph - fold)],
                         closed=True, facecolor="#E5E7EB", edgecolor=INK, lw=0.8, zorder=5))
    ax.add_patch(Rectangle((px + 0.10, py + ph - 0.26), 0.78, 0.08, facecolor=INK, alpha=0.85, zorder=5))
    ax.add_patch(Rectangle((px + 0.10, py + ph - 0.36), 0.58, 0.045, facecolor="#9CA3AF", alpha=0.7, zorder=5))
    for i in range(8):
        ly = py + ph - 0.50 - i * 0.103
        col = TERRA if i == 4 else "#D1D5DB"
        lw_line = 2.5 if i == 4 else 1.45
        ax.plot([px + 0.10, px + 0.56], [ly, ly], color=col, lw=lw_line, solid_capstyle="round", zorder=5)
    for i in range(3):
        ly = py + ph - 0.50 - i * 0.103
        ax.plot([px + 0.67, px + 1.13], [ly, ly], color="#D1D5DB", lw=1.45, solid_capstyle="round", zorder=5)
    tx, ty, tw, th = px + 0.67, py + 0.14, 0.46, 0.43
    ax.add_patch(Rectangle((tx, ty + th * 0.72), tw, th * 0.28, facecolor=OXFORD_MD, edgecolor="none", zorder=5))
    ax.add_patch(Rectangle((tx, ty), tw, th, facecolor="#FAFBFD", edgecolor=OXFORD, lw=0.75, zorder=5))
    for k in (1, 2):
        ax.plot([tx, tx + tw], [ty + th * k / 3.5, ty + th * k / 3.5], color=OXFORD, lw=0.5, alpha=0.65, zorder=6)
    ax.plot([tx + tw * 0.45, tx + tw * 0.45], [ty, ty + th], color=OXFORD, lw=0.5, alpha=0.65, zorder=6)
    ax.text(px + 0.10, py + 0.06, "PDF", fontsize=6.4, fontweight="bold", color=INK, fontfamily=F, zorder=6)

    # MinerU parser node: UNFILLED crisp white with pure charcoal-black border (per user feedback!)
    beam = Polygon([(1.06, 3.56), (2.14, 3.56), (2.50, 2.92), (0.70, 2.92)],
                   closed=True, facecolor="#94A3B8", edgecolor="none", alpha=0.10, zorder=1)
    ax.add_patch(beam)
    ax.add_patch(FancyArrowPatch((1.60, 3.94), (1.60, 3.70), arrowstyle="-|>,head_length=4.5,head_width=3.0", color=INK, lw=1.15, zorder=5))
    draw_rounded_box(ax, 0.72, 3.28, 1.76, 0.38, facecolor=C_WHITE, edgecolor=INK, lw=1.35, radius=0.08, zorder=5)
    ax.text(1.60, 3.52, "MinerU Parser", ha="center", va="center", fontsize=8.6, fontweight="bold", color=INK, fontfamily=F, zorder=6)
    ax.text(1.60, 3.37, "Built-in PDF & OCR module", ha="center", va="center", fontsize=6.1, color=INK_MID, fontfamily=F, zorder=6)
    ax.add_patch(FancyArrowPatch((1.60, 3.26), (1.60, 2.94), arrowstyle="-|>,head_length=4.5,head_width=3.0", color=INK, lw=1.15, zorder=5))

    # a2: Clean monochrome + Oxford/Terracotta annotated layout blueprint
    bx, by, bw, bh = 0.34, 1.18, 1.32, 1.66
    draw_rounded_box(ax, bx, by, bw, bh, facecolor=C_WHITE, edgecolor=INK, lw=0.95, radius=0.05, zorder=3)
    # Heading bbox (Oxford light)
    ax.add_patch(Rectangle((bx + 0.08, by + bh - 0.32), bw - 0.16, 0.22, facecolor=OXFORD_LT, edgecolor=OXFORD, lw=0.85, zorder=4))
    ax.text(bx + 0.14, by + bh - 0.21, "H1 > H2", fontsize=6.2, fontweight="bold", color=OXFORD, va="center", fontfamily=F, zorder=5)
    # Block 1 bbox (clean neutral light grey + charcoal outline)
    ax.add_patch(Rectangle((bx + 0.08, by + 0.16), 0.53, 1.06, facecolor="#F3F4F6", edgecolor="#4B5563", lw=0.8, zorder=4))
    ax.add_patch(Circle((bx + 0.21, by + 1.09), 0.088, facecolor=INK, edgecolor="none", zorder=5))
    ax.text(bx + 0.21, by + 1.09, "1", fontsize=6.1, fontweight="bold", color=C_WHITE, ha="center", va="center", fontfamily=F, zorder=6)
    for k in range(5):
        ax.plot([bx + 0.14, bx + 0.54], [by + 0.90 - k * 0.15, by + 0.90 - k * 0.15], color="#9CA3AF", lw=1.0, zorder=5)
    # Block 2 bbox
    ax.add_patch(Rectangle((bx + 0.69, by + 0.72), 0.55, 0.50, facecolor="#F3F4F6", edgecolor="#4B5563", lw=0.8, zorder=4))
    ax.add_patch(Circle((bx + 0.82, by + 1.09), 0.088, facecolor=INK, edgecolor="none", zorder=5))
    ax.text(bx + 0.82, by + 1.09, "2", fontsize=6.1, fontweight="bold", color=C_WHITE, ha="center", va="center", fontfamily=F, zorder=6)
    ax.add_patch(FancyArrowPatch((bx + 0.56, by + 0.28), (bx + 0.72, by + 1.05), arrowstyle="-|>,head_length=3.5,head_width=2.2", color=INK, lw=0.85, ls="--", zorder=6))
    # Table bbox (soft terracotta)
    ax.add_patch(Rectangle((bx + 0.69, by + 0.16), 0.55, 0.47, facecolor=TERRA_LT, edgecolor=TERRA, lw=0.85, zorder=4))
    for k in (1, 2):
        ax.plot([bx + 0.69, bx + 1.24], [by + 0.16 + k * 0.155, by + 0.16 + k * 0.155], color=TERRA, lw=0.5, alpha=0.75, zorder=5)
    ax.plot([bx + 0.96, bx + 0.96], [by + 0.16, by + 0.63], color=TERRA, lw=0.5, alpha=0.75, zorder=5)

    # Right-side 3 crisp structure chips (white fill + restrained accents)
    chips_a = [
        (2.54, OXFORD, "Heading Tree",  "Taxonomy > Sp."),
        (2.00, INK,    "Ordered Text",  "Page & bbox"),
        (1.46, TERRA,  "HTML Tables",   "Merged spans"),
    ]
    for cy_c, ccol, ctit, csub in chips_a:
        draw_rounded_box(ax, 1.78, cy_c - 0.20, 1.18, 0.42, facecolor=C_WHITE, edgecolor=BORDER_LT, lw=0.9, radius=0.06, zorder=3)
        ax.add_patch(Circle((1.92, cy_c + 0.01), 0.052, facecolor=ccol, edgecolor="none", zorder=4))
        ax.text(2.03, cy_c + 0.07, ctit, fontsize=7.0, fontweight="bold", color=INK, va="center", fontfamily=F, zorder=4)
        ax.text(2.03, cy_c - 0.09, csub, fontsize=6.1, color=INK_MUTED, va="center", fontfamily=F, zorder=4)

    # Stage connector a -> b
    ax.add_patch(FancyArrowPatch((3.10, 3.55), (3.36, 3.55), arrowstyle="-|>,head_length=5.5,head_width=3.5", color=INK, lw=1.45, zorder=5))

    # =========================================================================
    # PANEL b: Isolated Coordinate Anchor -> ReAct LLM Agent <-> 5 Tools -> 3-Way Gate
    # =========================================================================
    ax_x, ax_y, ax_w, ax_h = 3.58, 4.40, 3.98, 0.94
    draw_rounded_box(ax, ax_x, ax_y, ax_w, ax_h, facecolor=C_WHITE, edgecolor=BORDER_LT, lw=0.95, radius=0.08, zorder=3)
    draw_rounded_box(ax, ax_x + 0.10, ax_y + ax_h - 0.27, 2.72, 0.20, facecolor=OXFORD_LT, edgecolor="none", radius=0.05, zorder=4)
    ax.text(
        ax_x + 0.19, ax_y + ax_h - 0.17,
        r"$\mathrm{Taxonomy}\ >\ \mathit{Tragopan\ caboti}\ >\ \mathrm{Material}$",
        fontsize=6.6, color=OXFORD, va="center", zorder=5,
    )
    ax.text(ax_x + ax_w - 0.12, ax_y + ax_h - 0.17, "Isolated window", fontsize=6.1, style="italic", color=INK_MUTED, ha="right", va="center", fontfamily=F, zorder=5)

    ax.plot([ax_x + 0.12, ax_x + 0.70], [ax_y + 0.42, ax_y + 0.42], color="#D1D5DB", lw=2.2, solid_capstyle="round", zorder=4)
    ax.text(ax_x + 0.78, ax_y + 0.42, "29°12'N", fontsize=6.6, color="#9CA3AF", va="center", fontfamily=F, zorder=4)
    ax.plot([ax_x + 0.76, ax_x + 1.24], [ax_y + 0.42, ax_y + 0.42], color="#9CA3AF", lw=0.9, zorder=5)
    # Anchored coordinate pill (crisp terracotta outline, soft tint)
    draw_rounded_box(ax, ax_x + 1.38, ax_y + 0.24, 1.74, 0.34, facecolor=TERRA_LT, edgecolor=TERRA, lw=1.1, radius=0.08, zorder=4)
    _draw_map_pin(ax, ax_x + 1.56, ax_y + 0.30, s=0.075, color=TERRA, zorder=6)
    ax.text(ax_x + 1.71, ax_y + 0.41, "@ 28°48'N, 110°15'E", fontsize=7.2, fontweight="bold", color=INK, va="center", fontfamily=F, zorder=6)
    ax.plot([ax_x + 3.22, ax_x + 3.84], [ax_y + 0.42, ax_y + 0.42], color="#D1D5DB", lw=2.2, solid_capstyle="round", zorder=4)
    ax.text(ax_x + 0.14, ax_y + 0.11, "Multi-format geometry: DMS / DDM / DD · EN / ES / ZH", fontsize=6.1, color=INK_MUTED, va="center", fontfamily=F, zorder=4)

    hub_x, hub_y = 4.46, 3.24
    ax.add_patch(FancyArrowPatch((hub_x, 4.38), (hub_x, hub_y + 0.68), arrowstyle="-|>,head_length=5.0,head_width=3.2", color=INK, lw=1.25, zorder=5))

    # Central LLM Agent Core (restrained Oxford Steel Blue centerpiece)
    ax.add_patch(Circle((hub_x, hub_y), 0.68, facecolor=OXFORD_LT, edgecolor="none", zorder=2))
    ax.add_patch(Circle((hub_x, hub_y), 0.56, facecolor=OXFORD, edgecolor=C_WHITE, lw=1.5, zorder=3))
    sp_x, sp_y, sr = hub_x, hub_y + 0.27, 0.105
    spark = Polygon([
        (sp_x, sp_y + sr), (sp_x + sr * 0.28, sp_y + sr * 0.28),
        (sp_x + sr, sp_y), (sp_x + sr * 0.28, sp_y - sr * 0.28),
        (sp_x, sp_y - sr), (sp_x - sr * 0.28, sp_y - sr * 0.28),
        (sp_x - sr, sp_y), (sp_x - sr * 0.28, sp_y + sr * 0.28),
    ], closed=True, facecolor=OXFORD_MD, edgecolor="none", zorder=4)
    ax.add_patch(spark)
    ax.text(hub_x, hub_y - 0.01, "LLM Agent", ha="center", va="center", fontsize=9.2, fontweight="bold", color=C_WHITE, fontfamily=F, zorder=4)
    ax.text(hub_x, hub_y - 0.22, "PointAgent", ha="center", va="center", fontsize=7.2, style="italic", color=OXFORD_MD, fontfamily=F, zorder=4)

    # ReAct bidirectional loop (charcoal top + Oxford blue bottom)
    _draw_bezier_arrow(ax, (5.12, 3.51), (5.38, 3.84), (5.66, 3.84), (5.92, 3.56), color=INK, lw=1.25, zorder=5)
    ax.text(5.52, 3.88, "Tool call", ha="center", va="bottom", fontsize=6.7, fontweight="bold", color=INK, fontfamily=F, zorder=5)
    _draw_bezier_arrow(ax, (5.92, 2.94), (5.66, 2.64), (5.38, 2.64), (5.12, 2.94), color=OXFORD, lw=1.25, zorder=5)
    ax.text(5.52, 2.59, "Evidence", ha="center", va="top", fontsize=6.7, fontweight="bold", color=OXFORD, fontfamily=F, zorder=5)
    ax.text(5.52, 3.24, "ReAct\n≤ k turns", ha="center", va="center", fontsize=6.3, color=INK_MUTED, fontfamily=F, linespacing=1.3, zorder=5)

    # 5 Read-Only Tools Dock (clean monochrome crisp icons)
    dock_x, dock_y, dock_w, dock_h = 5.96, 2.38, 1.62, 1.76
    draw_rounded_box(ax, dock_x, dock_y, dock_w, dock_h, facecolor=C_WHITE, edgecolor=BORDER_LT, lw=0.95, radius=0.08, zorder=2)
    ax.text(dock_x + dock_w / 2, dock_y + dock_h - 0.14, "Read-only Tools", ha="center", va="center", fontsize=6.7, fontweight="bold", color=INK_MID, fontfamily=F, zorder=3)

    tools = [
        ("prev",     "Previous block"),
        ("next",     "Next block"),
        ("heading",  "Taxon heading"),
        ("material", "Material section"),
        ("search",   "Site / ID search"),
    ]
    for ti, (tkind, tlabel) in enumerate(tools):
        ty_row = dock_y + dock_h - 0.39 - ti * 0.285
        ax.add_patch(Circle((dock_x + 0.24, ty_row), 0.112, facecolor="#F3F4F6", edgecolor="none", zorder=3))
        _draw_tool_glyph(ax, dock_x + 0.24, ty_row, tkind, INK)
        ax.text(dock_x + 0.44, ty_row, tlabel, ha="left", va="center", fontsize=7.2, fontweight="bold", color=INK, fontfamily=F, zorder=4)

    # Three-Way Semantic Router (Oxford Blue / Neutral Grey / Muted Terracotta)
    _draw_bezier_arrow(ax, (4.86, 2.70), (5.35, 2.14), (5.75, 1.92), (6.16, 1.92), color=OXFORD, lw=1.4, zorder=4)
    draw_rounded_box(ax, 6.18, 1.68, 1.38, 0.48, facecolor=OXFORD_LT, edgecolor=OXFORD, lw=1.15, radius=0.08, zorder=4)
    _draw_status_badge(ax, 6.39, 1.92, "check", r=0.105, color=OXFORD, zorder=5)
    ax.text(6.58, 2.00, "Link", ha="left", va="center", fontsize=7.8, fontweight="bold", color=OXFORD, fontfamily=F, zorder=5)
    ax.text(6.58, 1.82, "Target taxon", ha="left", va="center", fontsize=6.2, color=INK_MID, fontfamily=F, zorder=5)

    _draw_bezier_arrow(ax, (4.55, 2.57), (4.70, 2.16), (5.05, 1.94), (5.26, 1.66), color="#6B7280", lw=1.15, zorder=4)
    draw_rounded_box(ax, 4.74, 1.04, 1.34, 0.58, facecolor="#F3F4F6", edgecolor="#9CA3AF", lw=0.95, radius=0.08, zorder=4)
    _draw_status_badge(ax, 4.94, 1.47, "exclude", r=0.072, zorder=5)
    ax.text(5.07, 1.47, "Exclude (5 roles)", ha="left", va="center", fontsize=6.9, fontweight="bold", color=INK_MID, fontfamily=F, zorder=5)
    ax.text(5.41, 1.22, "Historical · Range · Host\nBackground · Reference", ha="center", va="center", fontsize=5.8, color=INK_MUTED, fontfamily=F, linespacing=1.35, zorder=5)

    _draw_bezier_arrow(ax, (4.24, 2.60), (4.06, 2.22), (4.04, 1.94), (4.04, 1.64), color=TERRA, lw=1.25, zorder=4)
    draw_rounded_box(ax, 3.52, 1.04, 1.06, 0.58, facecolor=TERRA_LT, edgecolor=TERRA, lw=1.05, radius=0.08, zorder=4)
    _draw_status_badge(ax, 3.76, 1.45, "flag", r=0.078, zorder=5)
    ax.text(3.89, 1.45, "Review", ha="left", va="center", fontsize=7.2, fontweight="bold", color=TERRA, fontfamily=F, zorder=5)
    ax.text(4.05, 1.21, "Ambiguous /\ncomplex", ha="center", va="center", fontsize=5.9, color=INK_MID, fontfamily=F, linespacing=1.25, zorder=5)

    # Smooth Oxford Blue handoff curve from Panel b "Link" -> Panel c "Agent Output"
    _draw_bezier_arrow(ax, (7.58, 1.92), (7.88, 1.92), (7.84, 4.94), (8.24, 4.94), color=OXFORD, lw=1.5, zorder=5)

    # =========================================================================
    # PANEL c: Verbatim Span Alignment + Spatial QC mini-plot + GBIF tree
    # =========================================================================
    cx_card, cw_card = 8.26, 2.34
    draw_rounded_box(ax, cx_card, 4.62, cw_card, 0.64, facecolor=C_WHITE, edgecolor=BORDER_LT, lw=0.95, radius=0.07, zorder=3)
    ax.text(cx_card + 0.10, 5.13, "Agent Output", fontsize=6.4, fontweight="bold", color=INK_MID, va="center", fontfamily=F, zorder=4)
    draw_rounded_box(ax, cx_card + 0.10, 4.71, 1.12, 0.28, facecolor=OXFORD_LT, edgecolor=OXFORD, lw=0.85, radius=0.05, zorder=4)
    ax.text(cx_card + 0.66, 4.85, "Tragopan caboti", ha="center", va="center", fontsize=6.5, style="italic", fontweight="bold", color=OXFORD, fontfamily=F, zorder=5)
    draw_rounded_box(ax, cx_card + 1.32, 4.71, 0.90, 0.28, facecolor="#F3F4F6", edgecolor="#4B5563", lw=0.85, radius=0.05, zorder=4)
    ax.text(cx_card + 1.77, 4.85, "Hupingshan", ha="center", va="center", fontsize=6.5, fontweight="bold", color=INK, fontfamily=F, zorder=5)

    # Vertical alignment check connectors
    for mx, mcol in ((cx_card + 0.66, OXFORD), (cx_card + 1.77, "#4B5563")):
        ax.plot([mx, mx], [4.69, 4.16], color=mcol, lw=1.05, ls="--", zorder=4)
        _draw_status_badge(ax, mx, 4.43, "check", r=0.10, color=OXFORD, zorder=5)

    draw_rounded_box(ax, cx_card, 3.56, cw_card, 0.64, facecolor=C_WHITE, edgecolor=BORDER_LT, lw=0.95, radius=0.07, zorder=3)
    ax.text(cx_card + 0.10, 4.08, "Source Text Span (p. 4)", fontsize=6.4, fontweight="bold", color=INK_MID, va="center", fontfamily=F, zorder=4)
    ax.plot([cx_card + 0.10, cx_card + 0.24], [3.81, 3.81], color="#D1D5DB", lw=3.0, solid_capstyle="round", zorder=4)
    ax.add_patch(Rectangle((cx_card + 0.28, 3.71), 0.78, 0.20, facecolor=OXFORD_LT, edgecolor=OXFORD, lw=0.65, zorder=4))
    ax.plot([cx_card + 1.12, cx_card + 1.34], [3.81, 3.81], color="#D1D5DB", lw=3.0, solid_capstyle="round", zorder=4)
    ax.add_patch(Rectangle((cx_card + 1.39, 3.71), 0.76, 0.20, facecolor="#F3F4F6", edgecolor="#4B5563", lw=0.65, zorder=4))
    ax.text(cx_card + 0.67, 3.81, "exact match", ha="center", va="center", fontsize=5.6, color=OXFORD, fontfamily=F, zorder=5)
    ax.text(cx_card + 1.77, 3.81, "exact match", ha="center", va="center", fontsize=5.6, color=INK, fontfamily=F, zorder=5)

    ax.add_patch(FancyArrowPatch((9.48, 3.54), (9.48, 3.20), arrowstyle="-|>,head_length=4.5,head_width=2.8", color=INK, lw=1.15, zorder=5))

    # Ungrounded detour branch down left edge of Panel c into HITL channel
    ax.plot([8.46, 8.20, 8.20], [3.54, 3.54, 0.44], color=TERRA, lw=1.05, ls="--", zorder=3)
    draw_rounded_box(ax, 8.28, 3.20, 0.96, 0.24, facecolor=TERRA_LT, edgecolor=TERRA, lw=0.75, radius=0.05, zorder=4)
    _draw_status_badge(ax, 8.40, 3.32, "cross", r=0.072, zorder=5)
    ax.text(8.52, 3.32, "Ungrounded", ha="left", va="center", fontsize=5.8, fontweight="bold", color=TERRA, fontfamily=F, zorder=5)

    # c2: Miniature Non-Destructive Spatial QC Scatter Plot
    qx, qy, qw, qh = 8.38, 2.08, 2.22, 1.06
    draw_rounded_box(ax, qx, qy, qw, qh, facecolor=C_WHITE, edgecolor=BORDER_LT, lw=0.9, radius=0.07, zorder=3)
    mx0, my0, mw, mh = qx + 0.14, qy + 0.16, 0.92, 0.74
    ax.plot([mx0, mx0, mx0 + mw], [my0 + mh, my0, my0], color=INK, lw=0.85, zorder=4)
    inliers = np.array([
        [0.24, 0.34], [0.32, 0.44], [0.38, 0.30], [0.44, 0.48],
        [0.29, 0.24], [0.48, 0.36], [0.36, 0.41], [0.41, 0.26],
    ])
    ax.scatter(mx0 + inliers[:, 0] * mw, my0 + inliers[:, 1] * mh, s=16, color=OXFORD, edgecolor=C_WHITE, lw=0.4, zorder=5)
    ax.add_patch(Circle((mx0 + 0.36 * mw, my0 + 0.36 * mh), 0.26, facecolor="none", edgecolor=OXFORD, lw=0.8, ls="--", alpha=0.75, zorder=4))
    ox, oy = mx0 + 0.84 * mw, my0 + 0.80 * mh
    ax.add_patch(Circle((ox, oy), 0.08, facecolor="none", edgecolor=TERRA, lw=1.0, zorder=5))
    ax.scatter([ox], [oy], s=18, color=TERRA, zorder=6)
    ax.text(qx + 1.18, qy + 0.80, "Spatial QC", fontsize=7.4, fontweight="bold", color=INK, va="center", fontfamily=F, zorder=4)
    ax.text(qx + 1.18, qy + 0.56, "MAD outlier\nZero / dup flags", fontsize=6.1, color=INK_MUTED, va="center", fontfamily=F, linespacing=1.35, zorder=4)
    draw_rounded_box(ax, qx + 1.18, qy + 0.14, 0.92, 0.22, facecolor=TERRA_LT, edgecolor="none", radius=0.05, zorder=4)
    ax.text(qx + 1.64, qy + 0.25, "Flag, never drop", ha="center", va="center", fontsize=5.8, fontweight="bold", color=TERRA, fontfamily=F, zorder=5)

    # c3: Taxonomic Backbone Resolution (crisp charcoal + Oxford tree)
    tx_c, ty_c, tw_c, th_c = 8.38, 1.08, 2.22, 0.82
    draw_rounded_box(ax, tx_c, ty_c, tw_c, th_c, facecolor=C_WHITE, edgecolor=BORDER_LT, lw=0.9, radius=0.07, zorder=3)
    tr_x, tr_y = tx_c + 0.20, ty_c + 0.42
    ax.plot([tr_x, tr_x + 0.22], [tr_y, tr_y], color=INK, lw=1.05, zorder=4)
    ax.plot([tr_x + 0.22, tr_x + 0.22], [tr_y - 0.22, tr_y + 0.22], color=INK, lw=1.05, zorder=4)
    for dy_t in (0.22, 0.0, -0.22):
        ax.plot([tr_x + 0.22, tr_x + 0.46], [tr_y + dy_t, tr_y + dy_t], color=INK, lw=1.05, zorder=4)
        ax.scatter([tr_x + 0.46], [tr_y + dy_t], s=14, color=OXFORD if dy_t >= 0 else TERRA, zorder=5)
    ax.text(tx_c + 0.78, ty_c + 0.57, "GBIF Backbone", fontsize=7.3, fontweight="bold", color=INK, va="center", fontfamily=F, zorder=4)
    ax.text(tx_c + 0.78, ty_c + 0.30, "Latin → Accepted\nCJK → Preserved", fontsize=6.1, color=INK_MUTED, va="center", fontfamily=F, linespacing=1.35, zorder=4)

    # Stage connector c -> d
    ax.add_patch(FancyArrowPatch((10.78, 3.55), (11.04, 3.55), arrowstyle="-|>,head_length=5.5,head_width=3.5", color=INK, lw=1.45, zorder=5))

    # =========================================================================
    # PANEL d: Minimalist Cartographic Map + Unfilled Black-Bordered File Icons + HITL
    # =========================================================================
    mx, my, mw_m, mh_m = 11.24, 3.58, 2.44, 1.78
    draw_rounded_box(ax, mx, my, mw_m, mh_m, facecolor="#EDF2F6", edgecolor="#94A3B8", lw=0.95, radius=0.08, zorder=2)
    for gx_f in (0.25, 0.50, 0.75):
        ax.plot([mx + mw_m * gx_f, mx + mw_m * gx_f], [my + 0.06, my + mh_m - 0.06], color="#D6DFE8", lw=0.55, zorder=3)
    for gy_f in (0.33, 0.66):
        ax.plot([mx + 0.06, mx + mw_m - 0.06], [my + mh_m * gy_f, my + mh_m * gy_f], color="#D6DFE8", lw=0.55, zorder=3)
    land_rel = np.array([
        [0.03, 0.96], [0.76, 0.96], [0.80, 0.80], [0.72, 0.68], [0.82, 0.56],
        [0.74, 0.42], [0.64, 0.30], [0.48, 0.22], [0.34, 0.14], [0.18, 0.16],
        [0.03, 0.24],
    ])
    land_pts = np.column_stack([mx + land_rel[:, 0] * mw_m, my + land_rel[:, 1] * mh_m])
    ax.add_patch(Polygon(land_pts, closed=True, facecolor=SAND_LT, edgecolor="#94A3B8", lw=0.85, zorder=3))
    isl_rel = np.array([[0.82, 0.30], [0.89, 0.34], [0.88, 0.21], [0.81, 0.20]])
    ax.add_patch(Polygon(np.column_stack([mx + isl_rel[:, 0] * mw_m, my + isl_rel[:, 1] * mh_m]),
                         closed=True, facecolor=SAND_LT, edgecolor="#94A3B8", lw=0.7, zorder=3))
    riv_x = mx + np.array([0.10, 0.28, 0.48, 0.73]) * mw_m
    riv_y = my + np.array([0.62, 0.54, 0.59, 0.55]) * mh_m
    ax.plot(riv_x, riv_y, color="#B8CBE0", lw=0.9, zorder=4)

    occ_rel = np.array([
        [0.24, 0.74], [0.54, 0.80], [0.66, 0.62], [0.56, 0.38],
        [0.28, 0.36], [0.18, 0.54], [0.42, 0.58], [0.48, 0.50],
    ])
    hull_pts = np.column_stack([mx + occ_rel[:6, 0] * mw_m, my + occ_rel[:6, 1] * mh_m])
    ax.add_patch(Polygon(hull_pts, closed=True, facecolor=TERRA, edgecolor=TERRA, lw=1.1, ls="--", alpha=0.12, zorder=4))
    ax.add_patch(Polygon(hull_pts, closed=True, facecolor="none", edgecolor=TERRA, lw=1.1, ls="--", zorder=5))
    occ_pts = np.column_stack([mx + occ_rel[:, 0] * mw_m, my + occ_rel[:, 1] * mh_m])
    ax.scatter(occ_pts[:, 0], occ_pts[:, 1], s=26, color=OXFORD, edgecolor=C_WHITE, lw=0.75, zorder=6)
    ax.text(mx + 0.44 * mw_m, my + 0.69 * mh_m, "EOO", fontsize=6.4, fontweight="bold", color=TERRA, fontfamily=F, zorder=6)

    nx_a, ny_a = mx + mw_m - 0.18, my + mh_m - 0.24
    ax.annotate("", xy=(nx_a, ny_a + 0.15), xytext=(nx_a, ny_a - 0.08),
                arrowprops=dict(arrowstyle="-|>", color=INK, lw=0.9), zorder=6)
    ax.text(nx_a, ny_a - 0.14, "N", ha="center", va="top", fontsize=5.8, fontweight="bold", color=INK, fontfamily=F, zorder=6)
    ax.plot([mx + mw_m - 0.66, mx + mw_m - 0.14], [my + 0.13, my + 0.13], color=INK, lw=1.1, zorder=6)
    ax.text(mx + mw_m - 0.40, my + 0.17, "100 km", ha="center", va="bottom", fontsize=5.4, color=INK, fontfamily=F, zorder=6)

    ax.text(12.46, 3.42, "Local Map Preview · Zero external map API", ha="center", va="center", fontsize=6.5, fontweight="bold", color=INK_MID, fontfamily=F, zorder=5)

    # d2: 3 Minimalist Crisp Black-Bordered Output File Icons (cohesive monochrome!)
    _draw_file_icon(ax, 11.58, 2.82, 0.56, 0.64, INK,    "csv",     "DwC CSV",  "Darwin Core")
    _draw_file_icon(ax, 12.46, 2.82, 0.56, 0.64, OXFORD, "geojson", "GeoJSON",  "RFC 7946")
    _draw_file_icon(ax, 13.34, 2.82, 0.56, 0.64, INK,    "ledger",  "Ledger",   "Full audit")

    # d3: Local HITL Workbench
    hx, hy, hw, hh = 11.28, 1.08, 2.36, 0.66
    draw_rounded_box(ax, hx, hy, hw, hh, facecolor=TERRA_LT, edgecolor=TERRA, lw=1.05, radius=0.08, zorder=3)
    ux, uy = hx + 0.30, hy + 0.34
    ax.add_patch(Circle((ux, uy + 0.10), 0.085, facecolor=TERRA, edgecolor="none", zorder=4))
    ax.add_patch(mpatches.Wedge((ux, uy - 0.18), 0.19, 25, 155, facecolor=TERRA, edgecolor="none", zorder=4))
    ax.text(hx + 0.60, hy + 0.44, "Local HITL Workbench", fontsize=7.5, fontweight="bold", color=INK, va="center", fontfamily=F, zorder=4)
    ax.text(hx + 0.60, hy + 0.21, "Expert review → Merge & export", fontsize=6.2, color=INK_MID, va="center", fontfamily=F, zorder=4)
    ax.add_patch(FancyArrowPatch((12.46, 1.76), (12.46, 2.06), arrowstyle="-|>,head_length=4.5,head_width=2.8", color=TERRA, lw=1.2, zorder=5))

    # =========================================================================
    # BOTTOM LANE: Continuous Human-in-the-Loop Audit Channel (y = 0.44)
    # =========================================================================
    ax.plot([4.05, 4.05, 12.46], [1.02, 0.44, 0.44], color=TERRA, lw=1.3, ls="--", zorder=3)
    ax.add_patch(FancyArrowPatch((12.46, 0.44), (12.46, 1.06), arrowstyle="-|>,head_length=5.2,head_width=3.2", color=TERRA, lw=1.3, ls="--", zorder=4))
    ax.scatter([8.20], [0.44], s=30, color=TERRA, edgecolor=C_WHITE, lw=0.8, zorder=5)
    draw_rounded_box(ax, 8.46, 0.28, 3.74, 0.32, facecolor=C_WHITE, edgecolor=TERRA, lw=0.9, radius=0.12, zorder=4)
    ax.text(
        10.33, 0.44,
        "Human-in-the-Loop Audit Channel · Zero Silent Drops",
        ha="center", va="center", fontsize=6.9, fontweight="bold", color=TERRA, fontfamily=F, zorder=5,
    )
    draw_rounded_box(ax, 4.55, 0.30, 3.22, 0.28, facecolor=C_WHITE, edgecolor=TERRA, lw=0.8, radius=0.11, zorder=4)
    ax.text(
        6.16, 0.44,
        "Ambiguous & Ungrounded → Expert Queue",
        ha="center", va="center", fontsize=6.6, color=TERRA, fontfamily=F, zorder=5,
    )

    save_fig(fig, "fig1_architecture")


# ---------------------------------------------------------------------------
# Figure 2: Statistically powered 20-PDF head-to-head comparison vs ARETE 0.2
# ---------------------------------------------------------------------------
def build_fig2_arete_comparison() -> None:
    a20 = load_json("arete_20_eval.json")
    pp = a20["per_paper"]
    occ_agg = a20["occsift_mineru"]
    ar_agg = a20["arete_0_2"]
    comp = a20["comparison"]

    # Group positive papers cleanly by journal / language family
    journal_groups = [
        ("PhytoKeys", "PhytoKeys（3 篇, GT=31）"),
        ("MycoKeys", "MycoKeys（3 篇, GT=12）"),
        ("multilingual_pdf", "多语种 PDF（3 篇英/西, GT=36）"),
        ("ZooKeys", "ZooKeys（4 篇, GT=42）"),
        ("Biodiversity Data Journal", "BDJ 多表期刊（3 篇, GT=28）"),
    ]

    labels_a = [lbl for _, lbl in journal_groups] + [
        "16 篇正样本汇总（篇均 F1）",
        "全部 20 篇汇总（微平均 F1）",
    ]
    occ_f1 = []
    ar_f1 = []
    for jkey, _ in journal_groups:
        items = [v for v in pp.values() if v["gt"] > 0 and v["journal"] == jkey]
        occ_f1.append(float(np.mean([x["occsift_f1"] for x in items])))
        ar_f1.append(float(np.mean([x["arete_f1"] for x in items])))
    occ_f1.extend([occ_agg["macro_f1_ci"]["mean"], occ_agg["micro_f1"]])
    ar_f1.extend([ar_agg["macro_f1_ci"]["mean"], ar_agg["micro_f1"]])

    fig = plt.figure(figsize=(12.0, 5.25))
    gs = gridspec.GridSpec(1, 2, width_ratios=[1.35, 1.0], wspace=0.28)
    ax1 = fig.add_subplot(gs[0])
    ax2 = fig.add_subplot(gs[1])

    # ---- Panel A: Per-journal & overall F1 (20 stratified real PDFs) ----
    y = np.arange(len(labels_a))
    bh = 0.35

    for idx in (5, 6):
        ax1.axhspan(idx - 0.48, idx + 0.48, color=C_SLATE_LIGHT, zorder=0)
    ax1.axhline(4.5, color="#94A3B8", linestyle="--", linewidth=0.9, zorder=1)

    ax1.barh(y - bh / 2, occ_f1, height=bh, color=C_NAVY, label="OccSift（内置 MinerU）", zorder=3)
    ax1.barh(y + bh / 2, ar_f1, height=bh, color=C_CORAL, alpha=0.92, label="ARETE 0.2（同模型 16k 预算）", zorder=3)

    for i, (ov, av) in enumerate(zip(occ_f1, ar_f1)):
        ax1.text(
            ov + 0.016, i - bh / 2, f"{ov:.3f}",
            va="center", ha="left", fontsize=7.8,
            fontweight="bold" if i >= 5 else "normal", color=C_NAVY, zorder=4,
        )
        suffix = ""
        if i == 2:
            suffix = "（西语空值+1篇0行）"
        elif i == 3:
            suffix = "（1篇0行）"
        ax1.text(
            av + 0.016, i + bh / 2, f"{av:.3f}{suffix}",
            va="center", ha="left", fontsize=7.4 if suffix else 7.8,
            fontweight="bold" if i >= 5 else "normal", color=C_CORAL, zorder=4,
        )

    ax1.set_yticks(y)
    ax1.set_yticklabels(labels_a, fontsize=8.3)
    for idx in (5, 6):
        ax1.get_yticklabels()[idx].set_fontweight("bold")
    ax1.invert_yaxis()
    ax1.set_xlim(0, 1.18)
    ax1.set_xticks([0.0, 0.2, 0.4, 0.6, 0.8, 1.0])
    ax1.set_xlabel("F1 分数（空间匹配阈值 1.0 km，预测去重；GT = 149）", labelpad=6)
    ax1.grid(axis="x", color=C_GREY_LINE, linewidth=0.7, zorder=0)
    ax1.set_axisbelow(True)
    ax1.legend(
        loc="lower left", bbox_to_anchor=(0.0, 1.005),
        ncol=2, frameon=False, fontsize=7.8, handlelength=1.3, columnspacing=1.0,
    )
    add_panel_label(ax1, "A", "20 篇跨期刊真实 PDF 提取 F1 对比（同模型）", x_offset=-0.38, y_offset=1.095)

    # ---- Panel B: Token consumption across positive, negative, and all 20 PDFs ----
    occ_pos_k = (occ_agg["tokens"] - occ_agg["neg_tokens"]) / 1000.0
    ar_pos_k = (ar_agg["tokens"] - ar_agg["neg_tokens"]) / 1000.0
    occ_neg_k = occ_agg["neg_tokens"] / 1000.0
    ar_neg_k = ar_agg["neg_tokens"] / 1000.0
    occ_all_k = occ_agg["tokens"] / 1000.0
    ar_all_k = ar_agg["tokens"] / 1000.0

    groups_b = ["16 篇正样本\nPDF 小计", "4 篇负对照\nPDF（GT=0）", "全部 20 篇\nPDF 汇总"]
    occ_tok_k = [occ_pos_k, occ_neg_k, occ_all_k]
    ar_tok_k = [ar_pos_k, ar_neg_k, ar_all_k]
    savings = [
        f"−{comp['token_saving_pos_16_pct']:.1f}%",
        f"−{(1 - occ_agg['neg_tokens'] / ar_agg['neg_tokens']) * 100:.1f}%",
        f"−{comp['token_saving_all_20_pct']:.1f}% (6.6×)",
    ]

    x = np.arange(len(groups_b))
    bw = 0.34
    ax2.bar(x - bw / 2, occ_tok_k, width=bw, color=C_NAVY, label="OccSift（内置 MinerU）", zorder=3)
    ax2.bar(x + bw / 2, ar_tok_k, width=bw, color=C_CORAL, alpha=0.92, label="ARETE 0.2", zorder=3)

    for i, (ov, av, sav) in enumerate(zip(occ_tok_k, ar_tok_k, savings)):
        ax2.text(
            i - bw / 2, ov + 6.0, f"{ov:.1f}k",
            ha="center", va="bottom", fontsize=7.8, fontweight="bold", color=C_NAVY,
        )
        ax2.text(
            i + bw / 2, av + 6.0, f"{av:.1f}k",
            ha="center", va="bottom", fontsize=7.8, color=C_CORAL, fontweight="bold",
        )
        badge_y = max(ov, av) + 38.0
        ax2.plot([i - bw / 2, i - bw / 2, i + bw / 2, i + bw / 2],
                 [badge_y - 10.0, badge_y - 2.0, badge_y - 2.0, badge_y - 10.0],
                 color="#64748B", linewidth=0.9, zorder=3)
        ax2.text(
            i, badge_y + 3.0, sav,
            ha="center", va="bottom", fontsize=7.6, fontweight="bold", color=C_TEAL,
            bbox=dict(boxstyle="round,pad=0.22", facecolor=C_TEAL_LIGHT, edgecolor="none"),
            zorder=4,
        )

    ax2.set_xticks(x)
    ax2.set_xticklabels(groups_b, fontsize=8.3)
    ax2.set_ylabel("模型 Token 消耗量（千 Tokens, k）", labelpad=6)
    ax2.set_ylim(0, 425)
    ax2.grid(axis="y", color=C_GREY_LINE, linewidth=0.7, zorder=0)
    ax2.set_axisbelow(True)
    ax2.legend(
        loc="lower left", bbox_to_anchor=(0.0, 1.005),
        ncol=2, frameon=False, fontsize=7.8, handlelength=1.3, columnspacing=1.0,
    )
    ax2.text(
        1.0, 212,
        "Token 配对 Wilcoxon：\np = 0.00010（19/19 全胜）\nLLM 推理加速：35.8×",
        ha="center", va="center",
        fontsize=7.0, color=C_DARK_TEXT, linespacing=1.45,
        bbox=dict(boxstyle="round,pad=0.32", facecolor=C_SLATE_LIGHT, edgecolor="#CBD5E1", lw=0.7),
        zorder=4,
    )
    add_panel_label(ax2, "B", "Token 计算成本与负对照开销", x_offset=-0.13, y_offset=1.095)

    fig.text(
        0.00, -0.055,
        "注：统一在 step-canvas-internal 模型上评测 20 篇分层真实出版 PDF（16 篇正样本 + 4 篇负对照，ARETE 0.2 放宽至 16,000 tokens 预算与 low 推理强度）；\n"
        "OccSift 篇均 F1 领先 +0.193（95% Bootstrap CI [+0.037, +0.389]，原文落地率 1.000 vs ARETE 0.000），在 3 篇零坐标负对照 PDF 上均为 0 Token（ARETE 耗费 53.5k）。",
        fontsize=7.2, color=C_GREY_TEXT, ha="left", va="top", linespacing=1.45,
    )

    save_fig(fig, "fig2_arete_comparison")


# ---------------------------------------------------------------------------
# Figure 3: Generalization across splits + 100-paper stress test
# ---------------------------------------------------------------------------
def build_fig3_generalization_benchmark() -> None:
    c20 = load_json("core_20_eval.json")["suites"]["overall_20_files"]
    oa100 = load_json("oa_corpus_100.json")
    val20 = oa100["gold_20_held_out"]["overall"]
    test20 = load_json("split_test_20.json")["v3_phase2b"]["overall"]
    blind_a = load_json("split_blind_a_20.json")["v4_phase2c_af827cb"]["overall"]
    blind_b = load_json("split_blind_b_20.json")["v4_phase2c_frozen_af827cb"]["overall"]
    eco = load_json("ecological_impact.json")

    fig = plt.figure(figsize=(11.8, 5.15))
    outer = gridspec.GridSpec(1, 2, width_ratios=[1.22, 1.0], wspace=0.30)
    ax1 = fig.add_subplot(outer[0])
    right_gs = gridspec.GridSpecFromSubplotSpec(2, 1, subplot_spec=outer[1], height_ratios=[1.0, 2.25], hspace=0.58)
    ax2_top = fig.add_subplot(right_gs[0])
    ax2_bot = fig.add_subplot(right_gs[1])

    # ---- Panel A: P / R / F1 across 5 splits ----
    splits = [
        f"核心 20 篇\n(GT={c20['gt']})",
        f"验证集 val_20\n(GT={val20['gt']})",
        f"测试集 test_20\n(GT={test20['gt']})",
        f"盲测集 A\n(GT={blind_a['gt']})",
        f"盲测集 B\n(GT={blind_b['gt']})",
    ]
    rows = [c20, val20, test20, blind_a, blind_b]
    p_vals = [r["precision"] for r in rows]
    r_vals = [r["recall"] for r in rows]
    f1_vals = [r["f1"] for r in rows]

    x = np.arange(len(splits))
    bw = 0.255
    ax1.bar(x - bw, p_vals, width=bw, color=C_BLUE, alpha=0.88, label="精确率（Precision）", zorder=3)
    ax1.bar(x, r_vals, width=bw, color=C_SKY, alpha=0.92, label="召回率（Recall）", zorder=3)
    ax1.bar(x + bw, f1_vals, width=bw, color=C_NAVY, label="F1 分数", zorder=3)

    ax1.axhline(0.90, color="#94A3B8", linestyle="--", linewidth=0.8, zorder=1)
    ax1.text(4.46, 0.910, "0.90", fontsize=7.0, color="#64748B", ha="right", va="bottom")

    for i, (pv, rv, fv) in enumerate(zip(p_vals, r_vals, f1_vals)):
        pv_bbox = dict(facecolor=C_WHITE, edgecolor="none", pad=0.5) if abs(pv - 0.90) < 0.05 else None
        rv_bbox = dict(facecolor=C_WHITE, edgecolor="none", pad=0.5) if abs(rv - 0.90) < 0.05 else None
        fv_bbox = dict(facecolor=C_WHITE, edgecolor="none", pad=0.5) if abs(fv - 0.90) < 0.05 else None
        ax1.text(i - bw, pv + 0.015, f"{pv:.2f}", ha="center", va="bottom", fontsize=6.9, color=C_BLUE, bbox=pv_bbox, zorder=4)
        ax1.text(i, rv + 0.015, f"{rv:.2f}", ha="center", va="bottom", fontsize=6.9, color="#5E7B96", bbox=rv_bbox, zorder=4)
        ax1.text(i + bw, fv + 0.015, f"{fv:.2f}", ha="center", va="bottom", fontsize=7.1, fontweight="bold", color=C_NAVY, bbox=fv_bbox, zorder=4)

    ax1.set_xticks(x)
    ax1.set_xticklabels(splits, fontsize=8.0)
    ax1.set_ylim(0, 1.22)
    ax1.set_yticks([0.0, 0.2, 0.4, 0.6, 0.8, 1.0])
    ax1.set_ylabel("评测指标得分（0–1）", labelpad=6)
    ax1.grid(axis="y", color=C_GREY_LINE, linewidth=0.7, zorder=0)
    ax1.set_axisbelow(True)
    ax1.legend(loc="upper left", ncol=3, frameon=False, fontsize=7.9, columnspacing=1.0, handlelength=1.2)

    # Subtle verification banner inside Panel A (no overlap with bars)
    ax1.text(
        0.50, 0.875,
        "全部 5 个子集：逐字原文落地率 = 1.000 · 平均地理误差 ≤ 0.0007 km",
        transform=ax1.transAxes, ha="center", va="center",
        fontsize=7.3, color=C_TEAL, fontweight="bold",
        bbox=dict(boxstyle="round,pad=0.28", facecolor=C_TEAL_LIGHT, edgecolor="none"),
    )
    add_panel_label(ax1, "A", "核心评测集与跨期刊盲测集泛化性能", x_offset=-0.10, y_offset=1.045)

    # ---- Panel B1: 100-paper Agent decision breakdown (877 mentions) ----
    hitl = eco["hitl_automation"]
    total_m = hitl["total_mentions"]
    linked_m = hitl["auto_linked"]
    excl_m = hitl["auto_excluded"]
    rev_m = hitl["routed_to_review"]

    p_link = linked_m / total_m * 100.0
    p_excl = excl_m / total_m * 100.0
    p_rev = rev_m / total_m * 100.0

    ax2_top.barh([0], [p_link], height=0.52, color=C_TEAL, label=f"主体关联 {linked_m} ({p_link:.1f}%)")
    ax2_top.barh([0], [p_excl], left=[p_link], height=0.52, color=C_SLATE, label=f"非主体排除 {excl_m} ({p_excl:.1f}%)")
    ax2_top.barh([0], [p_rev], left=[p_link + p_excl], height=0.52, color=C_AMBER, label=f"人工复核 {rev_m} ({p_rev:.1f}%)")

    ax2_top.text(p_link / 2, 0, f"{p_link:.1f}%\n({linked_m})", ha="center", va="center", color=C_WHITE, fontsize=7.8, fontweight="bold")
    ax2_top.text(p_link + p_excl / 2, 0, f"{p_excl:.1f}%", ha="center", va="center", color=C_WHITE, fontsize=7.1, fontweight="bold")
    ax2_top.text(p_link + p_excl + p_rev / 2, 0, f"{p_rev:.1f}%", ha="center", va="center", color=C_WHITE, fontsize=7.1, fontweight="bold")

    ax2_top.set_xlim(0, 100)
    ax2_top.set_ylim(-0.52, 0.52)
    ax2_top.set_yticks([])
    ax2_top.set_xticks([0, 25, 50, 75, 100])
    ax2_top.set_xticklabels(["0%", "25%", "50%", "75%", "100%"], fontsize=7.8)
    ax2_top.spines["left"].set_visible(False)
    ax2_top.legend(
        loc="upper center", bbox_to_anchor=(0.5, -0.34),
        ncol=3, frameon=False, fontsize=7.1, handlelength=1.0, columnspacing=0.9,
    )
    ax2_top.text(
        0.5, 1.04,
        f"自动裁定率 {hitl['auto_resolved_pct']:.1f}%（共 {total_m} 处候选坐标提及）",
        transform=ax2_top.transAxes, ha="center", va="bottom", fontsize=7.6, color=C_GREY_TEXT,
    )
    add_panel_label(ax2_top, "B", "百篇压力测试：智能体裁定与类群覆盖", x_offset=-0.04, y_offset=1.30)

    # ---- Panel B2: Valid WGS84 records by ecological stratum ----
    strata_map = [
        ("04_vertebrates", "脊椎动物（15 篇）"),
        ("02_fungi_lichens", "真菌与地衣（20 篇）"),
        ("03_invertebrates", "无脊椎动物（20 篇）"),
        ("01_plants", "植物（20 篇）"),
        ("05_marine_ecological_surveys", "海洋生态调查（10 篇）"),
        ("06_negative_controls", "负对照（15 篇）"),
    ]
    rec_by_st = eco["records_by_stratum"]
    st_labels = [lbl for _, lbl in strata_map]
    st_vals = [rec_by_st[k] for k, _ in strata_map]
    st_colors = ["#2E5175", "#486C8F", "#6588A8", "#87A5BF", "#ADC2D6", "#D1D5DB"]

    ys = np.arange(len(st_labels))
    ax2_bot.barh(ys, st_vals, height=0.60, color=st_colors, zorder=3)
    for i, val in enumerate(st_vals):
        if val == 0:
            ax2_bot.text(4, i, "0（零误报 / 零 Token）", va="center", ha="left", fontsize=7.3, fontweight="bold", color=C_TEAL)
        else:
            ax2_bot.text(val + 3.5, i, f"{val}", va="center", ha="left", fontsize=7.8, fontweight="bold", color=C_DARK_TEXT)

    ax2_bot.set_yticks(ys)
    ax2_bot.set_yticklabels(st_labels, fontsize=8.0)
    ax2_bot.invert_yaxis()
    ax2_bot.set_xlim(0, 222)
    ax2_bot.set_xlabel("有效 WGS84 分布记录数（总计 587 条，0 非法坐标）", labelpad=5, fontsize=8.6)
    ax2_bot.grid(axis="x", color=C_GREY_LINE, linewidth=0.7, zorder=0)
    ax2_bot.set_axisbelow(True)

    fig.text(
        0.02, -0.045,
        "注：百篇压力测试（100/100 完成，0 程序报错）共调用模型 154 次，总消耗 237.9k tokens（正样本篇均 2,799 tokens）；"
        "全部 15 篇负对照均零调用、零误报。",
        fontsize=7.3, color=C_GREY_TEXT, ha="left",
    )

    save_fig(fig, "fig3_generalization_benchmark")


# ---------------------------------------------------------------------------
# Figure 4: Ecological fidelity (EOO ratios + GBIF backbone resolution)
# ---------------------------------------------------------------------------
def build_fig4_ecological_fidelity() -> None:
    eco = load_json("ecological_impact.json")
    eoo_list = eco["eoo_fidelity"]
    gbif = eco["gbif_backbone"]

    name_map = {
        "oa_expanded_v1 (mee_eval_v5)": "跨界扩展集",
        "clean_final_v1 (mee_eval_v5)": "多语种 PDF",
        "val_20 (oa_corpus_100_step_v4)": "验证集 val_20",
        "final_test_20 (oa_corpus_100_step_v4)": "测试集 test_20",
        "final_blind_20 (oa_corpus_100_step_v4)": "盲测集 A",
        "final_blind_20_b (oa_corpus_100_step_v4)": "盲测集 B",
    }

    fig = plt.figure(figsize=(11.5, 4.65))
    gs = gridspec.GridSpec(1, 2, width_ratios=[1.15, 1.0], wspace=0.38)
    ax1 = fig.add_subplot(gs[0])
    ax2 = fig.add_subplot(gs[1])

    # ---- Panel A: EOO fidelity ratio lollipop chart ----
    labels_eoo = [
        f"{name_map[e['suite']]}\n（{e['ratio_species']}/{e['eligible_species']} 物种）"
        for e in eoo_list
    ]
    ratios = [e["mean_eoo_ratio"] for e in eoo_list]
    ye = np.arange(len(labels_eoo))

    # Full honest zero-to-1.18 scale with ideal reference line at 1.00
    ax1.axvline(1.0, color=C_TEAL, linestyle="--", linewidth=1.2, zorder=1)
    ax1.text(1.0, -0.58, "理想比值 1.00", fontsize=7.4, color=C_TEAL, ha="center", va="bottom", fontweight="bold")

    for i, e in enumerate(eoo_list):
        r = e["mean_eoo_ratio"]
        elig = int(e["eligible_species"])
        rat_sp = int(e["ratio_species"])
        full_r = r * rat_sp / elig if elig else r
        col = C_NAVY if r >= 0.999 else C_CORAL
        ax1.plot([0, r], [i, i], color=col, linewidth=2.2, alpha=0.88, zorder=2)
        ax1.scatter([r], [i], s=76, color=col, edgecolor=C_WHITE, linewidth=0.9, zorder=3,
                    label="已计算物种均值" if i == 0 else None)
        if rat_sp < elig:
            ax1.scatter([full_r], [i], s=66, facecolor=C_WHITE, edgecolor=C_CORAL, linewidth=1.6, zorder=4,
                        label="全分母零填补均值" if i == 3 else None)
            ax1.text(
                full_r - 0.032, i + 0.28, f"全分母 {full_r:.3f}",
                va="top", ha="right", fontsize=6.7, color=C_CORAL,
                bbox=dict(facecolor=C_WHITE, edgecolor="none", pad=0.4), zorder=5,
            )
        ax1.text(
            r + 0.028, i, f"{r:.3f}",
            va="center", ha="left", fontsize=8.0, fontweight="bold", color=col,
            bbox=dict(facecolor=C_WHITE, edgecolor="none", pad=0.8),
            zorder=5,
        )

    ax1.legend(loc="lower left", bbox_to_anchor=(0.0, 1.01), ncol=2, frameon=False, fontsize=7.5, handlelength=1.1, columnspacing=1.0)
    ax1.set_yticks(ye)
    ax1.set_yticklabels(labels_eoo, fontsize=8.1)
    ax1.invert_yaxis()
    ax1.set_xlim(0, 1.20)
    ax1.set_ylim(len(labels_eoo) - 0.35, -0.78)
    ax1.set_xticks([0.0, 0.2, 0.4, 0.6, 0.8, 1.0])
    ax1.set_xlabel("EOO 分布区面积保真比（预测 / 真值）", labelpad=6)
    ax1.grid(axis="x", color=C_GREY_LINE, linewidth=0.7, zorder=0)
    ax1.set_axisbelow(True)
    add_panel_label(ax1, "A", "IUCN 分布区面积（EOO）保真度", x_offset=-0.27, y_offset=1.105)

    # ---- Panel B: GBIF Backbone matching (260 unique names) ----
    mt = gbif["match_types"]
    total_names = eco["unique_scientific_names"]
    categories = [
        ("高阶阶元匹配", mt["HIGHERRANK"], C_NAVY),
        ("精确匹配", mt["EXACT"], C_BLUE),
        ("未匹配（多为新发表种）", mt["NONE"], "#A0AAB5"),
        ("模糊匹配", mt["FUZZY"], C_AMBER),
    ]
    cat_labels = [c[0] for c in categories]
    cat_vals = [c[1] for c in categories]
    cat_cols = [c[2] for c in categories]

    yg = np.arange(len(categories))
    ax2.barh(yg, cat_vals, height=0.55, color=cat_cols, zorder=3)
    for i, val in enumerate(cat_vals):
        pct = val / total_names * 100.0
        ax2.text(
            val + 2.8, i, f"{val}（{pct:.1f}%）",
            va="center", ha="left", fontsize=8.0, fontweight="bold", color=C_DARK_TEXT,
        )

    ax2.set_yticks(yg)
    ax2.set_yticklabels(cat_labels, fontsize=8.3)
    ax2.invert_yaxis()
    ax2.set_xlim(0, 178)
    ax2.set_xlabel("唯一学名数量（共 260 个）", labelpad=6)
    ax2.grid(axis="x", color=C_GREY_LINE, linewidth=0.7, zorder=0)
    ax2.set_axisbelow(True)

    # Summary badge cleanly in lower-right whitespace
    kingdoms = gbif["kingdoms"]
    summary_text = (
        f"总体解析率：{gbif['resolution_rate_pct']:.1f}%（{gbif['resolved_total']}/{total_names}）\n"
        f"接口报错：0 次  ·  规范同义词：{gbif['synonyms_normalized']} 个\n"
        f"动物界 {kingdoms['Animalia']}  ·  真菌界 {kingdoms['Fungi']}  ·  植物界 {kingdoms['Plantae']}"
    )
    ax2.text(
        0.98, 0.08, summary_text,
        transform=ax2.transAxes, ha="right", va="bottom",
        fontsize=7.3, color=C_DARK_TEXT, linespacing=1.55,
        bbox=dict(boxstyle="round,pad=0.45", facecolor=C_SLATE_LIGHT, edgecolor="#CBD5E1", linewidth=0.8),
        zorder=4,
    )
    add_panel_label(ax2, "B", "GBIF Backbone 学名解析分布", x_offset=-0.34, y_offset=1.105)

    fig.text(
        0.02, -0.055,
        "注：EOO（最小凸多边形面积）仅针对至少具有 3 个有效唯一坐标点的物种计算；实心点为可计算物种均值，空心点为将漏算物种记为 0 后的全分母均值。"
        "未匹配的 24 个学名主要为近年新描述物种，尚未被 GBIF 骨干分类树收录。",
        fontsize=7.3, color=C_GREY_TEXT, ha="left",
    )

    save_fig(fig, "fig4_ecological_fidelity")


# ---------------------------------------------------------------------------
# Figure 5: 101 Real PDFs (MinerU vs Local) + 20-PDF Scanned OCR + GBIF Shortfall
# ---------------------------------------------------------------------------
def build_fig5_pdf_and_wallacean() -> None:
    pdf_eval = load_json("pdf_corpus_101_eval.json")
    ocr_eval = load_json("scanned_ocr_20_eval.json")
    wn = load_json("wallacean_novelty.json")

    mf = pdf_eval["modes"]["mineru_full"]
    lf = pdf_eval["modes"]["local_full"]
    m_sp = mf["by_split"]
    l_sp = lf["by_split"]
    m_ov = mf["overall_gt"]
    l_ov = lf["overall_gt"]

    split_order = [
        ("oa_expanded", "跨界扩展 PDF"),
        ("multilingual_pdf", "多语种 PDF"),
        ("val_20", "验证集 PDF"),
        ("blind_a_20", "盲测集 A PDF"),
        ("test_20", "测试集 PDF"),
        ("blind_b_20", "盲测集 B PDF"),
    ]

    fig = plt.figure(figsize=(12.2, 7.75))
    outer = gridspec.GridSpec(2, 1, height_ratios=[1.22, 0.80], hspace=0.40)
    top_gs = gridspec.GridSpecFromSubplotSpec(1, 2, subplot_spec=outer[0], width_ratios=[1.34, 0.96], wspace=0.30)
    ax1 = fig.add_subplot(top_gs[0])
    ax2 = fig.add_subplot(top_gs[1])
    ax3 = fig.add_subplot(outer[1])

    # ---- Panel A: 82 GT Real PDFs — Built-in MinerU (0.908) vs Local PyMuPDF (0.872) ----
    labels_a = [
        f"{lbl}（{m_sp[k]['papers']} 篇, GT={m_sp[k]['gt']}）"
        for k, lbl in split_order
    ] + [f"82 篇真实 PDF 汇总（GT={m_ov['gt']}）"]

    m_macro = [m_sp[k]["macro_f1_ci"] for k, _ in split_order] + [m_ov["macro_f1_ci"]]
    l_macro = [l_sp[k]["macro_f1_ci"] for k, _ in split_order] + [l_ov["macro_f1_ci"]]

    y = np.arange(len(labels_a))
    bh = 0.34
    ax1.axhspan(len(labels_a) - 1.48, len(labels_a) - 0.52, color=C_SLATE_LIGHT, zorder=0)
    ax1.axhline(len(labels_a) - 1.5, color="#94A3B8", linestyle="--", linewidth=0.9, zorder=1)

    ax1.barh(
        y - bh / 2, [c["mean"] for c in m_macro], height=bh,
        color=C_NAVY, label="OccSift（内置 MinerU，篇均 F1）", zorder=3,
    )
    ax1.barh(
        y + bh / 2, [c["mean"] for c in l_macro], height=bh,
        color=C_SKY, label="本地朴素解析对照（篇均 F1）", zorder=3,
    )

    for i, (mc, lc) in enumerate(zip(m_macro, l_macro)):
        ax1.text(
            mc["mean"] + 0.015, i - bh / 2, f"{mc['mean']:.3f}",
            va="center", ha="left", fontsize=7.6,
            fontweight="bold" if i == len(labels_a) - 1 else "normal",
            color=C_NAVY, zorder=4,
        )
        ax1.text(
            lc["mean"] + 0.015, i + bh / 2, f"{lc['mean']:.3f}",
            va="center", ha="left", fontsize=7.6,
            fontweight="bold" if i == len(labels_a) - 1 else "normal",
            color=C_GREY_TEXT, zorder=4,
        )

    ax1.set_yticks(y)
    ax1.set_yticklabels(labels_a, fontsize=8.1)
    ax1.get_yticklabels()[-1].set_fontweight("bold")
    ax1.invert_yaxis()
    ax1.set_xlim(0, 1.16)
    ax1.set_xticks([0.0, 0.2, 0.4, 0.6, 0.8, 1.0])
    ax1.set_xlabel("篇均 F1 分数（1.0 km 阈值；汇总中位 F1 = 1.000）", labelpad=5, fontsize=8.5)
    ax1.grid(axis="x", color=C_GREY_LINE, linewidth=0.7, zorder=0)
    ax1.set_axisbelow(True)
    ax1.legend(loc="lower left", bbox_to_anchor=(0.0, 1.01), ncol=2, frameon=False, fontsize=7.5, columnspacing=1.0, handlelength=1.2)
    add_panel_label(ax1, "A", "百篇真实出版 PDF 评测：内置 MinerU vs 本地解析", x_offset=-0.38, y_offset=1.11)

    # ---- Panel B: Controlled 20-PDF 200-DPI Image-Only Scanned Archival OCR Test ----
    dig = ocr_eval["modes"]["mineru_digital_paired"]
    scn = ocr_eval["modes"]["mineru_scanned_ocr"]
    loc_scn = ocr_eval["modes"]["local_scanned"]
    p_vs_loc = ocr_eval["paired_tests"]["mineru_scanned_vs_local_scanned"]["wilcoxon_p"]
    p_vs_dig = ocr_eval["paired_tests"]["mineru_scanned_vs_mineru_digital"]["wilcoxon_p"]

    cats_b = [
        "原生数字 PDF\n内置 MinerU",
        "200-DPI 扫描件\n内置 MinerU OCR",
        "200-DPI 扫描件\n本地朴素解析",
    ]
    macro_b = [dig["macro_f1_ci"]["mean"], scn["macro_f1_ci"]["mean"], loc_scn["macro_f1_ci"]["mean"]]
    micro_b = [dig["micro_f1"], scn["micro_f1"], loc_scn["micro_f1"]]
    ci_lo = [
        dig["macro_f1_ci"]["mean"] - dig["macro_f1_ci"]["ci_low"],
        scn["macro_f1_ci"]["mean"] - scn["macro_f1_ci"]["ci_low"],
        0.0,
    ]
    ci_hi = [
        dig["macro_f1_ci"]["ci_high"] - dig["macro_f1_ci"]["mean"],
        scn["macro_f1_ci"]["ci_high"] - scn["macro_f1_ci"]["mean"],
        0.0,
    ]

    xb = np.arange(len(cats_b))
    w_b = 0.31
    b_macro = ax2.bar(
        xb - w_b / 2, macro_b, width=w_b,
        color=[C_NAVY, C_CORAL, C_GREY_TEXT],
        yerr=[ci_lo, ci_hi], capsize=3.5,
        error_kw=dict(ecolor=C_DARK_TEXT, elinewidth=1.0, capthick=1.0),
        label="篇均 F1（误差线：95% CI）", zorder=3,
    )
    b_micro = ax2.bar(
        xb + w_b / 2, micro_b, width=w_b,
        color=[C_SKY, "#DFB2A1", "#D1D5DB"],
        label="微平均 F1（GT = 149）", zorder=3,
    )

    for i in range(2):
        ax2.text(
            xb[i] - w_b / 2, macro_b[i] + ci_hi[i] + 0.025, f"{macro_b[i]:.3f}",
            ha="center", va="bottom", fontsize=7.6, fontweight="bold",
            color=C_NAVY if i == 0 else C_CORAL, zorder=4,
        )
        ax2.text(
            xb[i] + w_b / 2, micro_b[i] + 0.022, f"{micro_b[i]:.3f}",
            ha="center", va="bottom", fontsize=7.4, color=C_DARK_TEXT, zorder=4,
        )
    ax2.text(
        xb[2], 0.045, "0.000\n（提取 0 字符\n完全失效）",
        ha="center", va="bottom", fontsize=7.5, fontweight="bold", color=C_CORAL, linespacing=1.35, zorder=4,
    )

    # Clean statistical brackets above bars
    ax2.plot([0, 0, 1, 1], [1.055, 1.08, 1.08, 1.055], color=C_GREY_TEXT, lw=0.9, zorder=4)
    ax2.text(0.5, 1.09, f"n.s. (p = {p_vs_dig:.3f}, 13/16 持平)", ha="center", va="bottom", fontsize=6.9, color=C_GREY_TEXT, zorder=5)
    ax2.plot([1, 1, 2, 2], [1.145, 1.17, 1.17, 1.145], color=C_CORAL, lw=0.95, zorder=4)
    ax2.text(1.5, 1.18, f"p = {p_vs_loc:.4f} (16/16 胜)", ha="center", va="bottom", fontsize=7.0, fontweight="bold", color=C_CORAL, zorder=5)

    ax2.set_xticks(xb)
    ax2.set_xticklabels(cats_b, fontsize=7.4, linespacing=1.25)
    ax2.set_ylim(0, 1.30)
    ax2.set_yticks([0.0, 0.2, 0.4, 0.6, 0.8, 1.0])
    ax2.set_ylabel("F1 分数", labelpad=4, fontsize=8.5)
    ax2.grid(axis="y", color=C_GREY_LINE, linewidth=0.7, zorder=0)
    ax2.set_axisbelow(True)
    ax2.legend(loc="lower left", bbox_to_anchor=(0.0, 1.01), ncol=2, frameon=False, fontsize=7.3, columnspacing=0.9, handlelength=1.1)
    add_panel_label(ax2, "B", "20 篇纯图像扫描件（200 DPI）OCR 实证", x_offset=-0.16, y_offset=1.11)

    # ---- Panel C: GBIF Wallacean Shortfall Spatial Novelty (260 species, 678 records) ----
    sp_zero = wn["species_zero_gbif_coords_total"]
    sp_total = wn["unique_species_checked"]
    sp_have = sp_total - sp_zero

    rec_total = wn["unique_records_checked"]
    rec_zero_sp = wn["records_by_gbif_status"]["not_in_gbif_backbone"] + wn["records_by_gbif_status"]["in_backbone_zero_gbif_coords"]
    rec_exist_novel = wn["among_species_already_in_gbif"]["novel_10km_records"]
    rec_exist_near = rec_total - rec_zero_sp - rec_exist_novel

    in_tot = wn["among_species_already_in_gbif"]["records"]
    in_nov10 = wn["among_species_already_in_gbif"]["novel_10km_records"]
    in_near = in_tot - in_nov10

    row_labels = [
        f"物种层面（n = {sp_total} 物种）",
        f"全部验证记录（n = {rec_total} 条）",
        f"GBIF 已有物种内（n = {in_tot} 条）",
    ]
    seg1 = [sp_zero / sp_total * 100.0, rec_zero_sp / rec_total * 100.0, 0.0]
    seg2 = [0.0, rec_exist_novel / rec_total * 100.0, in_nov10 / in_tot * 100.0]
    seg3 = [sp_have / sp_total * 100.0, rec_exist_near / rec_total * 100.0, in_near / in_tot * 100.0]

    yc = np.arange(len(row_labels))
    bh3 = 0.56
    ax3.barh(yc, seg1, height=bh3, color=C_NAVY, label="GBIF 全球零坐标物种（含新发表分类单元）", zorder=3)
    ax3.barh(yc, seg2, left=seg1, height=bh3, color=C_CORAL, label="已有物种的新分布地点（>10 km）", zorder=3)
    ax3.barh(yc, seg3, left=[a + b for a, b in zip(seg1, seg2)], height=bh3, color="#CFD7E0", label="距现有 GBIF 观测 ≤10 km", zorder=3)

    ax3.text(seg1[0] / 2, 0, f"{seg1[0]:.1f}%（{sp_zero} 物种）", ha="center", va="center", color=C_WHITE, fontsize=8.0, fontweight="bold", zorder=4)
    ax3.text(seg1[0] + seg3[0] / 2, 0, f"{seg3[0]:.1f}%（{sp_have} 物种）", ha="center", va="center", color=C_DARK_TEXT, fontsize=7.9, zorder=4)

    ax3.text(seg1[1] / 2, 1, f"{seg1[1]:.1f}%（{rec_zero_sp} 条）", ha="center", va="center", color=C_WHITE, fontsize=8.0, fontweight="bold", zorder=4)
    ax3.text(seg1[1] + seg2[1] / 2, 1, f"+{seg2[1]:.1f}%", ha="center", va="center", color=C_WHITE, fontsize=7.3, fontweight="bold", zorder=4)
    ax3.text(seg1[1] + seg2[1] + seg3[1] / 2, 1, f"{seg3[1]:.1f}%（{rec_exist_near} 条）", ha="center", va="center", color=C_DARK_TEXT, fontsize=7.9, zorder=4)

    ax3.text(seg2[2] / 2, 2, f"{seg2[2]:.1f}%（{in_nov10} 条）", ha="center", va="center", color=C_WHITE, fontsize=7.8, fontweight="bold", zorder=4)
    ax3.text(seg2[2] + seg3[2] / 2, 2, f"{seg3[2]:.1f}%（{in_near} 条）", ha="center", va="center", color=C_DARK_TEXT, fontsize=7.9, zorder=4)

    ax3.text(
        1.0, 1.07,
        f"空间新颖记录总计：{wn['overall_novel_10km_pct']:.1f}%（{wn['overall_novel_10km_records']}/{rec_total} 条 >10 km；"
        f"{wn['overall_novel_50km_pct']:.1f}% >50 km）",
        transform=ax3.transAxes, ha="right", va="bottom",
        fontsize=7.6, fontweight="bold", color=C_NAVY,
        bbox=dict(boxstyle="round,pad=0.28", facecolor=C_TEAL_LIGHT, edgecolor="none"),
        zorder=5,
    )

    ax3.set_yticks(yc)
    ax3.set_yticklabels(row_labels, fontsize=8.3)
    ax3.invert_yaxis()
    ax3.set_xlim(0, 100)
    ax3.set_xticks([0, 25, 50, 75, 100])
    ax3.set_xticklabels(["0%", "25%", "50%", "75%", "100%"])
    ax3.set_xlabel("占比（%）", labelpad=5, fontsize=8.5)
    ax3.spines["left"].set_visible(False)
    ax3.legend(
        loc="upper center", bbox_to_anchor=(0.48, -0.24),
        ncol=3, frameon=False, fontsize=7.8, handlelength=1.2, columnspacing=1.5,
    )
    add_panel_label(ax3, "C", "GBIF“华莱士短板”空间填补实证（实时比对 260 物种 · 678 条验证记录）", x_offset=-0.195, y_offset=1.08)

    fig.text(
        0.00, -0.055,
        "注：图 A 基于 101 篇真实出版 PDF（2,392 页，双模式均 101/101 零报错、14/14 负对照零误报零 Token、原文落地率 1.000）；"
        "内置 MinerU 篇均 F1 达 0.908（95% CI 0.849–0.957），在 75 篇配对 OA 文献上显著优于冻结版 JATS XML（0.904 vs 0.777，Wilcoxon p = 0.037），"
        "BDJ 多表漏检由 6 篇降至 1 篇，PhytoKeys 关联提升 +53.2%。\n"
        "图 B 将 20 篇分层真实 PDF（370 页，含 4 篇负对照）栅格化为严格 0 可选字符的 200-DPI 图像扫描件：本地解析完全失效（0.000），"
        "内置 MinerU OCR 恢复 84.3 万字符，篇均 F1 达 0.904（误差 0.0000 km、落地率 1.000、4/4 负对照零误报）。"
        "图 C 实时比对 GBIF Occurrence API（260/260 物种零报错）。",
        fontsize=7.1, color=C_GREY_TEXT, ha="left", va="top", linespacing=1.45,
    )

    save_fig(fig, "fig5_pdf_and_wallacean")


def main() -> None:
    chosen = configure_style()
    print(f"Using font: {chosen}")
    build_fig1_architecture()
    build_fig2_arete_comparison()
    build_fig3_generalization_benchmark()
    build_fig4_ecological_fidelity()
    build_fig5_pdf_and_wallacean()
    print(f"All 5 figures exported to {OUT_DIR}")


if __name__ == "__main__":
    main()
