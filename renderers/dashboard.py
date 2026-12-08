import os
import socket

from datetime import datetime, timezone, timedelta
from pathlib import Path

from renderers.theme import (
    apply_theme,
    ORANGE,
    GREEN,
    BLUE,
    YELLOW,
    MUTED,
)

import matplotlib.pyplot as plt
import matplotlib.dates as mdates

from database.engine import connect


PROJECT_ROOT = Path(__file__).resolve().parents[1]
REPORT_DIR = PROJECT_ROOT / "reports"
MIB = 1024 ** 2
HOSTNAME = socket.gethostname()


def load_data():
    connection = connect()

    cutoff = (
        datetime.now(timezone.utc) - timedelta(hours=24)
    ).isoformat(timespec="seconds")

    try:
        system = connection.execute("""
            SELECT *
            FROM system_metrics
            WHERE hostname = ? AND timestamp >= ?
            ORDER BY timestamp
        """, (HOSTNAME, cutoff)).fetchall()

        repository = connection.execute("""
            SELECT *
            FROM repository_metrics
            WHERE hostname = ? AND timestamp >= ?
            ORDER BY timestamp
        """, (HOSTNAME, cutoff)).fetchall()

        return system, repository

    finally:
        connection.close()


def timestamps(rows):
    return [
        datetime.fromisoformat(row["timestamp"])
        for row in rows
    ]


def prepare_axis(ax, title, ylabel):
    ax.set_title(title, loc="left", pad=14)
    ax.set_ylabel(ylabel)
    ax.grid(True, axis="y")
    ax.set_axisbelow(True)

    ax.xaxis.set_major_locator(
        mdates.AutoDateLocator()
    )

    ax.xaxis.set_major_formatter(
        mdates.DateFormatter(
            "%H:%M", tz=timezone.utc
        )
    )

    ax.set_xlabel("UTC")

    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)


def empty_panel(ax):
    ax.text(
        0.5, 0.5,
        "No samples available",
        transform=ax.transAxes,
        ha="center",
        va="center",
        color=MUTED
    )


def metric_chart(ax, rows, column, title, colour):
    prepare_axis(ax, title, "Utilisation (%)")
    ax.set_ylim(0, 100)

    if not rows:
        empty_panel(ax)
        return

    times = timestamps(rows)
    values = [row[column] for row in rows]

    ax.plot(
        times, values,
        color=colour,
        marker="o",
        markersize=3
    )

    ax.fill_between(
        times, values, 0,
        color=colour,
        alpha=0.12
    )

    ax.set_title(
        f"{title}  |  Latest: {values[-1]:.1f}%",
        loc="left",
        pad=14
    )


def repository_chart(ax, rows):
    prepare_axis(ax, "Repository Growth", "MiB")

    if not rows:
        empty_panel(ax)
        return

    times = timestamps(rows)

    ax.plot(
        times,
        [r["logical_bytes"] / MIB for r in rows],
        color=ORANGE,
        marker="o",
        label="Logical data"
    )

    ax.plot(
        times,
        [r["stored_bytes"] / MIB for r in rows],
        color=GREEN,
        marker="o",
        label="Stored blob data"
    )

    ax.set_ylim(bottom=0)
    ax.legend(loc="best")


def efficiency_chart(ax, rows):
    prepare_axis(
        ax,
        "Storage Efficiency",
        "Space saving (%)"
    )

    if not rows:
        empty_panel(ax)
        return

    ax.plot(
        timestamps(rows),
        [r["overall_saving"] for r in rows],
        color=ORANGE,
        marker="o",
        label="Overall reduction"
    )

    ax.plot(
        timestamps(rows),
        [r["compression_saving"] for r in rows],
        color=BLUE,
        marker="o",
        label="Compression alone"
    )

    ax.legend(loc="best")


def snapshot_chart(ax, rows):
    prepare_axis(ax, "Snapshot History", "Snapshots")

    if not rows:
        empty_panel(ax)
        return

    times = timestamps(rows)

    for column, colour, label in [
        ("development_count", ORANGE, "Development"),
        ("configuration_count", BLUE, "Configuration"),
        ("other_count", YELLOW, "Other")
    ]:
        ax.step(
            times,
            [r[column] for r in rows],
            where="post",
            color=colour,
            label=label
        )

        ax.scatter(
            times,
            [r[column] for r in rows],
            color=colour,
            s=10
        )

    ax.set_ylim(bottom=0)
    ax.legend(loc="best")


def main():
    os.umask(0o077)

    apply_theme()

    REPORT_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    system, repository = load_data()

    fig, axes = plt.subplots(
        3, 2,
        figsize=(16, 13)
    )

    metric_chart(
        axes[0, 0], system,
        "cpu_percent",
        "CPU History", ORANGE
    )

    metric_chart(
        axes[0, 1], system,
        "memory_percent",
        "Memory History", BLUE
    )

    metric_chart(
        axes[1, 0], system,
        "disk_percent",
        "System Disk Capacity", GREEN
    )

    repository_chart(
        axes[1, 1], repository
    )

    efficiency_chart(
        axes[2, 0], repository
    )

    snapshot_chart(
        axes[2, 1], repository
    )

    now = datetime.now(timezone.utc)

    fig.text(
        0.06, 0.965,
        "VOX OBSERVATORY",
        fontsize=28,
        fontweight="bold",
        color=ORANGE
    )

    fig.text(
        0.06, 0.935,
        "INFRASTRUCTURE INTELLIGENCE",
        fontsize=12,
        color=MUTED
    )

    fig.text(
        0.94, 0.96,
        HOSTNAME.upper(),
        ha="right",
        fontsize=15,
        fontweight="bold"
    )

    fig.text(
        0.94, 0.935,
        now.strftime("%d %B %Y | %H:%M UTC"),
        ha="right",
        color=MUTED
    )

    fig.text(
        0.06, 0.025,
        f"System samples: {len(system)}   |   "
        f"Repository samples: {len(repository)}   |   "
        "Last 24 hours",
        fontsize=10,
        color=MUTED
    )

    fig.text(
        0.94, 0.025,
        "VOX AETERNA",
        ha="right",
        color=ORANGE,
        fontweight="bold"
    )

    fig.tight_layout(
        rect=[0.04, 0.05, 0.96, 0.90],
        h_pad=3.0,
        w_pad=3.0
    )

    output = REPORT_DIR / (
        f"observatory-{now:%Y-%m-%d_%H-%M-%S}.png"
    )

    fig.savefig(output)
    plt.close(fig)

    print("=" * 48)
    print("Vox Observatory | Graph Engine")
    print("=" * 48)
    print(f"System samples:     {len(system)}")
    print(f"Repository samples: {len(repository)}")
    print(f"Report: {output}")
    print(f"Size: {output.stat().st_size / 1024:.2f} KiB")
    print("Rendering completed successfully.")
    print("=" * 48)


if __name__ == "__main__":
    main()
