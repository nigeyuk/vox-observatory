import os
import socket
import sqlite3
import tempfile
from contextlib import closing

from datetime import datetime, timezone, timedelta
from pathlib import Path
from uuid import uuid4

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

from database.engine import SchemaError, connect, initialise
from runtime_files import PublicationDurabilityError, private_directory, publish_file


PROJECT_ROOT = Path(__file__).resolve().parents[1]
REPORT_DIR = PROJECT_ROOT / "reports"
MIB = 1024 ** 2
HOSTNAME = socket.gethostname()
SYSTEM_INTERVAL = timedelta(minutes=5)
REPOSITORY_INTERVAL = timedelta(hours=1)
REPORT_WINDOW = timedelta(hours=24)


def load_data(as_of, *, path=None, hostname=HOSTNAME):
    if as_of.utcoffset() is None:
        raise ValueError("Report reference time must include a time zone.")
    as_of = as_of.astimezone(timezone.utc)
    cutoff = (as_of - REPORT_WINDOW).isoformat(timespec="seconds")
    upper = as_of.isoformat(timespec="seconds")
    with closing(connect(path, read_only=True)) as connection, connection:
        connection.execute("BEGIN")
        system = connection.execute("""
            SELECT *
            FROM system_metrics
            WHERE hostname = ? AND timestamp BETWEEN ? AND ?
            ORDER BY timestamp, id
        """, (hostname, cutoff, upper)).fetchall()
        latest_repository = connection.execute("""
            SELECT repository_id
            FROM repository_metrics
            WHERE hostname = ? AND timestamp BETWEEN ? AND ? AND repository_id IS NOT NULL
            ORDER BY timestamp DESC, id DESC
            LIMIT 1
        """, (hostname, cutoff, upper)).fetchone()
        repository_id = latest_repository["repository_id"] if latest_repository else None

        repository = connection.execute("""
            SELECT *
            FROM repository_metrics
            WHERE hostname = ? AND timestamp BETWEEN ? AND ? AND repository_id IS ?
            ORDER BY timestamp, id
        """, (hostname, cutoff, upper, repository_id)).fetchall()

        return system, repository


def timestamps(rows):
    return [
        datetime.fromisoformat(row["timestamp"])
        for row in rows
    ]


def gap_threshold(interval):
    return interval * 1.5


def chart_series(rows, column, interval, *, divisor=1):
    times = []
    values = []
    previous = None
    for timestamp, row in zip(timestamps(rows), rows):
        if previous is not None and timestamp - previous > gap_threshold(interval):
            times.append(previous)
            values.append(float("nan"))
        value = row[column]
        times.append(timestamp)
        values.append(float("nan") if value is None else value / divisor)
        previous = timestamp
    return times, values


def coverage(rows, label, interval, as_of):
    if not rows:
        return f"{label}  |  No samples in the last 24 hours"
    times = timestamps(rows)
    age = as_of - times[-1]
    state = "stale" if age > gap_threshold(interval) else "current"
    gaps = sum(right - left > gap_threshold(interval) for left, right in zip(times, times[1:]))
    return (
        f"{label}  |  {len(rows)} samples  |  {times[0]:%d %b %H:%M} to {times[-1]:%d %b %H:%M} UTC"
        f"  |  Last seen {int(age.total_seconds() // 60)} min ago ({state})  |  Gaps: {gaps}"
    )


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
            "%d %H:%M", tz=timezone.utc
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

    times, values = chart_series(rows, column, SYSTEM_INTERVAL)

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

    latest = rows[-1][column]
    label = f"{latest:.1f}%" if latest is not None else "Unavailable"
    ax.set_title(f"{title}  |  Latest: {label}", loc="left", pad=14)


def repository_chart(ax, rows):
    prepare_axis(ax, "Repository Size", "MiB")

    if not rows:
        empty_panel(ax)
        return

    ax.plot(
        *chart_series(rows, "logical_bytes", REPOSITORY_INTERVAL, divisor=MIB),
        color=ORANGE,
        marker="o",
        label="Aggregate restore size"
    )

    ax.plot(
        *chart_series(rows, "stored_bytes", REPOSITORY_INTERVAL, divisor=MIB),
        color=GREEN,
        marker="o",
        label="Referenced blob bytes"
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
        *chart_series(rows, "overall_saving", REPOSITORY_INTERVAL),
        color=ORANGE,
        marker="o",
        label="Blob saving vs restore size" + (
            " (unavailable)" if all(row["overall_saving"] is None for row in rows) else ""
        )
    )

    ax.plot(
        *chart_series(rows, "compression_saving", REPOSITORY_INTERVAL),
        color=BLUE,
        marker="o",
        label="Restic compression saving" + (
            " (unavailable)" if all(row["compression_saving"] is None for row in rows) else ""
        )
    )

    ax.legend(loc="best")


def snapshot_chart(ax, rows):
    prepare_axis(ax, "Snapshot History", "Snapshots")

    if not rows:
        empty_panel(ax)
        return

    times = timestamps(rows)

    for column, colour, label in [
        ("development_count", ORANGE, "Local development"),
        ("configuration_count", BLUE, "Local configuration"),
        ("other_count", YELLOW, "Other")
    ]:
        ax.step(
            *chart_series(rows, column, REPOSITORY_INTERVAL),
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


def draw_dashboard(fig, axes, system, repository, now):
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

    for ax in axes.flat:
        ax.set_xlim(now - REPORT_WINDOW, now)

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

    repository_label = "Repository"
    if repository:
        repository_id = repository[-1]["repository_id"]
        if repository_id is None:
            repository_label = "Repository (legacy, source and classification unverified)"
        else:
            repository_label = f"Repository {repository_id[:12]}"
    fig.text(0.06, 0.043, coverage(system, "System", SYSTEM_INTERVAL, now), fontsize=10, color=MUTED)
    fig.text(0.06, 0.025, coverage(repository, repository_label, REPOSITORY_INTERVAL, now), fontsize=10, color=MUTED)

    fig.text(
        0.94, 0.025,
        "VOX AETERNA",
        ha="right",
        color=ORANGE,
        fontweight="bold"
    )

    fig.tight_layout(
        rect=[0.04, 0.07, 0.96, 0.90],
        h_pad=3.0,
        w_pad=3.0
    )

def save_dashboard(fig, directory, now):
    output = directory / f"observatory-{now:%Y-%m-%d_%H-%M-%S}-{uuid4().hex}.png"
    fd, filename = tempfile.mkstemp(prefix=".observatory-", suffix=".tmp", dir=directory)
    temporary = Path(filename)
    try:
        with os.fdopen(fd, "wb") as stream:
            fig.savefig(stream, format="png")
        publish_file(temporary, output)
        return output
    finally:
        temporary.unlink(missing_ok=True)


def render_dashboard(*, as_of=None, path=None, directory=None):
    now = as_of or datetime.now(timezone.utc)
    if now.utcoffset() is None:
        raise ValueError("Report reference time must include a time zone.")
    now = now.astimezone(timezone.utc).replace(microsecond=0)
    directory = Path(directory or os.environ.get("VOX_OBSERVATORY_REPORTS") or REPORT_DIR).expanduser().absolute()
    private_directory(directory, create=True)
    initialise(path)
    system, repository = load_data(now, path=path)
    apply_theme()
    fig, axes = plt.subplots(3, 2, figsize=(16, 13))
    try:
        draw_dashboard(fig, axes, system, repository, now)
        return save_dashboard(fig, directory, now)
    finally:
        plt.close(fig)


def main():
    try:
        output = render_dashboard()
    except (SchemaError, PublicationDurabilityError) as error:
        print(f"status=failed reason={error}")
        return 1
    except (OSError, sqlite3.Error):
        print("status=failed reason=Report database or output directory unavailable.")
        return 1
    print(f"Report: {output}")
    print("status=success")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
