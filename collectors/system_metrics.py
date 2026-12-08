import os
import time
import socket
from datetime import datetime, timezone

import psutil

from database.engine import connect, initialise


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
        "cpu_cores": psutil.cpu_count() or 1,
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
        "network_sent": network.bytes_sent,
        "network_received": network.bytes_recv,
        "uptime_seconds": int(time.time()) - boot_time,
        "boot_time": boot_time,
    }


def store(metrics):
    connection = connect()

    try:
        columns = ", ".join(metrics.keys())
        placeholders = ", ".join(
            f":{key}" for key in metrics
        )

        connection.execute(
            f"""
            INSERT INTO system_metrics ({columns})
            VALUES ({placeholders})
            """,
            metrics,
        )

        connection.commit()

    finally:
        connection.close()


def main():
    initialise()
    metrics = collect()
    store(metrics)

    gib = 1024 ** 3

    print("=" * 48)
    print("Vox Observatory | System Metrics")
    print("=" * 48)
    print(f"Host:       {metrics['hostname']}")
    print(f"Timestamp:  {metrics['timestamp']}")
    print(f"CPU:        {metrics['cpu_percent']:.1f}%")
    print(f"CPU cores:  {metrics['cpu_cores']}")
    print(f"Memory:     {metrics['memory_percent']:.1f}%")
    print(f"Disk:       {metrics['disk_percent']:.1f}%")
    print(f"Load:       {metrics['load_1']:.2f}")
    print(
        f"Net sent:   "
        f"{metrics['network_sent'] / gib:.3f} GiB"
    )
    print(
        f"Net recv:   "
        f"{metrics['network_received'] / gib:.3f} GiB"
    )
    print(
        f"Uptime:     "
        f"{metrics['uptime_seconds'] / 3600:.2f} hours"
    )
    print("=" * 48)
    print("Metrics stored successfully.")


if __name__ == "__main__":
    main()
