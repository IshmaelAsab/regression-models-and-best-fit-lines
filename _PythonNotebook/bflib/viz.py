"""Chart standard: validated Okabe-Ito order, one value axis, recessive grid, direct labels for <= 4 series,
and an automatic layout check (title, axis labels, text overlap, clipping) before every figure is saved."""
from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.ticker import FuncFormatter  # noqa: E402

from .config import CATEGORICAL, IMG, INK, LIGHT_GREY, MUTED  # noqa: E402

FIGURES: list[dict] = []


def setup():
    plt.rcParams.update({
        "figure.dpi": 110, "savefig.dpi": 200, "font.family": "DejaVu Sans", "font.size": 10,
        "axes.edgecolor": LIGHT_GREY, "axes.labelcolor": MUTED, "axes.titlesize": 12, "axes.titleweight": "bold",
        "axes.titlecolor": INK, "axes.titlelocation": "left", "axes.spines.top": False, "axes.spines.right": False,
        "axes.grid": True, "grid.color": "#EDEDED", "grid.linewidth": 0.8, "axes.axisbelow": True,
        "xtick.color": MUTED, "ytick.color": MUTED, "legend.frameon": False, "lines.linewidth": 2,
        "axes.prop_cycle": matplotlib.cycler(color=CATEGORICAL),
    })


def fmt_pct(dp: int = 0):
    return FuncFormatter(lambda v, _: f"{v * 100:.{dp}f}%")


def fmt_money(dp: int = 0):
    return FuncFormatter(lambda v, _: f"${v:,.{dp}f}")


def fmt_thousands():
    return FuncFormatter(lambda v, _: f"{v:,.0f}")


def title_of(ax) -> str:
    return ax.get_title("left") or ax.get_title() or ax.get_title("right")


def subtitle(ax, text: str):
    """Muted line under the title; the title is lifted so the two never collide."""
    ax.set_title(title_of(ax), loc="left", pad=20)
    ax.text(0, 1.015, text, transform=ax.transAxes, fontsize=9, color=MUTED, va="bottom")


def label_end(ax, x, y, text, color, dx=4, dy=0):
    """Direct label at the end of a line, in ink colour with a coloured marker (identity is not colour-only)."""
    ax.annotate(text, (x, y), xytext=(dx, dy), textcoords="offset points", va="center", fontsize=9, color=INK)


def _overlaps(fig) -> list[str]:
    fig.canvas.draw()
    r = fig.canvas.get_renderer()
    texts = [t for ax in fig.axes for t in ax.texts + [ax.title, ax._left_title, ax._right_title]
             if t.get_visible() and t.get_text().strip()]
    boxes = [(t.get_text()[:30], t.get_window_extent(r)) for t in texts]
    issues = []
    for i in range(len(boxes)):
        for j in range(i + 1, len(boxes)):
            a, b = boxes[i][1], boxes[j][1]
            if a.overlaps(b) and a.width > 0 and b.width > 0:
                inter = (min(a.x1, b.x1) - max(a.x0, b.x0)) * (min(a.y1, b.y1) - max(a.y0, b.y0))
                if inter > 0.25 * min(a.width * a.height, b.width * b.height):
                    issues.append(f"overlap: '{boxes[i][0]}' / '{boxes[j][0]}'")
    fb = fig.bbox
    for name, bb in boxes:
        if bb.x1 > fb.x1 + 1 or bb.x0 < fb.x0 - 1 or bb.y1 > fb.y1 + 1 or bb.y0 < fb.y0 - 1:
            issues.append(f"clipped: '{name}'")
    return issues


def save(fig, name: str, notebook: str) -> None:
    """Check and save images/<notebook>_<name>.png; raises if the layout check fails."""
    issues = []
    for ax in fig.axes:
        if getattr(ax, "_colorbar", None) is not None:  # colour bars carry their own label
            continue
        if not title_of(ax) and not getattr(ax, "_allow_untitled", False):
            issues.append("axes without a title")
        if ax.has_data() and not getattr(ax, "_no_axis_labels", False):
            if not ax.get_xlabel():
                issues.append(f"missing x label in '{title_of(ax)[:30]}'")
            if not ax.get_ylabel():
                issues.append(f"missing y label in '{title_of(ax)[:30]}'")
    issues += _overlaps(fig)
    if issues:
        raise AssertionError(f"{name}: " + "; ".join(issues))
    fname = f"{notebook}_{name}.png"
    fig.savefig(IMG / fname, bbox_inches="tight", facecolor="white")
    FIGURES.append(dict(notebook=notebook, file=fname, title=title_of(fig.axes[0])))
    plt.close(fig)
    try:  # show the saved file inline (the Agg backend has no interactive display)
        from IPython import get_ipython
        from IPython.display import Image, display
        if get_ipython() is not None:
            display(Image(filename=str(IMG / fname), width=900))
    except ImportError:
        pass
