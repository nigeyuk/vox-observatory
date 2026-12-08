import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt


BACKGROUND = "#141414"
PANEL = "#242424"
ORANGE = "#F97316"
GREEN = "#22C55E"
YELLOW = "#EAB308"
RED = "#EF4444"
BLUE = "#3B82F6"
TEXT = "#F5F5F5"
MUTED = "#A3A3A3"
GRID = "#383838"


def apply_theme():
    plt.rcParams.update({
        "figure.facecolor": BACKGROUND,
        "axes.facecolor": PANEL,
        "axes.edgecolor": GRID,
        "axes.labelcolor": MUTED,
        "axes.titlecolor": TEXT,
        "axes.titleweight": "bold",
        "text.color": TEXT,
        "xtick.color": MUTED,
        "ytick.color": MUTED,
        "grid.color": GRID,
        "grid.alpha": 0.6,
        "grid.linestyle": "--",
        "font.family": "DejaVu Sans",
        "font.size": 10,
        "legend.facecolor": PANEL,
        "legend.edgecolor": GRID,
        "legend.labelcolor": TEXT,
        "lines.linewidth": 2,
        "savefig.facecolor": BACKGROUND,
        "savefig.dpi": 150,
    })
