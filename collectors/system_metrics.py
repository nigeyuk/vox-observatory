import os
import sqlite3
import time
import socket
from datetime import datetime, timezone

import psutil

from database.engine import SchemaError, initialise, store_sample


def uptime_seconds():
    try:
        seconds = time.clock_gettime(time.CLOCK_BOOTTIME)
    except (AttributeError, OSError):
        return None
    return int(seconds) if seconds >= 0 else None


def collect():
    cpu_percent = psutil.cpu_percent(interval=1)
    memory = psutil.virtual_memory()
    swap = psutil.swap_memory()
    disk = psutil.disk_usage("/")
    network = psutil.net_io_counters()
    load_1, load_5, load_15 = os.getloadavg()
    boot_time = int(psutil.boot_time())

    return {
        "timestamp": datetime.now(timezone.utc).isoformat(
            timespec="seconds"
        ),
        "hostname": socket.gethostname(),
        "cpu_percent": cpu_percent,
        "cpu_cores": psutil.cpu_count() or None,
        "load_1": load_1,
        "load_5": load_5,
        "load_15": load_15,
        "memory_total": memory.total,
        "memory_used": memory.total - memory.available,
        "memory_percent": memory.percent,
        "swap_total": swap.total,
        "swap_used": swap.used,
        "disk_total": disk.total,
        "disk_used": disk.used,
        "disk_percent": disk.percent,
        "network_sent": network.bytes_sent if network else None,
        "network_received": network.bytes_recv if network else None,
        "uptime_seconds": uptime_seconds(),
        "boot_time": boot_time,
    }


def store(metrics):
    return store_sample("system_metrics", metrics)


def main():
    try:
        initialise()
        metrics = collect()
        inserted = store(metrics)
    except SchemaError as error:
        print(f"status=failed reason={error}")
        return 1
    except (OSError, sqlite3.Error, psutil.Error):
        print("status=failed reason=System metrics source or database unavailable.")
        return 1
    if not inserted:
        print("status=skipped reason=Sample already recorded.")
        return 75

    gib = 1024 ** 3

    def format_value(value, divisor=1, precision=0, unit=""):
        return "Unavailable" if value is None else f"{value / divisor:.{precision}f}{unit}"

    print("=" * 48)
    print("Vox Observatory | System Metrics")
    print("=" * 48)
    print(f"Host:       {metrics['hostname']}")
    print(f"Timestamp:  {metrics['timestamp']}")
    print(f"CPU:        {metrics['cpu_percent']:.1f}%")
    print(f"CPU cores:  {format_value(metrics['cpu_cores'])}")
    print(f"Memory:     {metrics['memory_percent']:.1f}%")
    print(f"Disk:       {metrics['disk_percent']:.1f}%")
    print(f"Load:       {metrics['load_1']:.2f}")
    print(
        f"Net sent:   "
        f"{format_value(metrics['network_sent'], gib, 3, ' GiB')}"
    )
    print(
        f"Net recv:   "
        f"{format_value(metrics['network_received'], gib, 3, ' GiB')}"
    )
    print(
        f"Uptime:     "
        f"{format_value(metrics['uptime_seconds'], 3600, 2, ' hours')}"
    )
    print("=" * 48)
    print("status=success")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
