"""Збір п'яти вимірювань speedtest-cli у форматі CSV із методички."""

import csv
import math
import re
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

RAW_COLUMNS = [
    "Type A",
    "Measure A",
    "Units A",
    "Type B",
    "Measure B",
    "Units B",
    "Type C",
    "Measure C",
    "Units C",
    "Datetime",
]
METRICS = (("Ping", "ms"), ("Download", "Mbit/s"), ("Upload", "Mbit/s"))


def parse_output(output):
    """Не покладаємося на позиції слів: помилки сервісу не є вимірюваннями."""
    values = []
    for name, unit in METRICS:
        match = re.search(
            rf"^{name}:\s*([0-9]+(?:\.[0-9]+)?)\s+{re.escape(unit)}\s*$",
            output,
            re.MULTILINE,
        )
        if match is None:
            raise ValueError(f"Немає коректного показника {name}")
        value = float(match.group(1))
        if not math.isfinite(value) or value < 0:
            raise ValueError(f"Некоректне значення {name}")
        values.append(value)
    return values


def speedtest():
    timestamp = datetime.now(ZoneInfo("Europe/Kyiv")).strftime("%Y-%m-%d %H:%M:%S")
    # Дочірній процес використовує той самий Python і перевірку TLS.
    bootstrap = (
        "import runpy; "
        "import truststore; truststore.inject_into_ssl(); "
        "runpy.run_module('speedtest', run_name='__main__')"
    )
    process = subprocess.run(
        [sys.executable, "-c", bootstrap, "--secure", "--simple", "--single", "--timeout", "20"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=180,
    )
    if process.returncode != 0:
        raise RuntimeError(process.stderr.strip() or process.stdout.strip())
    values = parse_output(process.stdout)
    row = []
    for (name, unit), value in zip(METRICS, values):
        row.extend([f"{name}:", value, unit])
    row.append(timestamp)
    return row, process.stdout.strip()


def save_to_csv(data, filename):
    path = Path(filename)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8", newline="") as stream:
        csv.writer(stream).writerow(data)


def print_from_csv(filename):
    with Path(filename).open(encoding="utf-8", newline="") as stream:
        for row in csv.reader(stream):
            print(row)


def collect(output_dir, count=5, interval=2):
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    path = output_dir / "rpi_data_long.csv"
    if path.exists():
        raise FileExistsError(f"Файл уже існує: {path}; вимірювання не перезаписано")
    for index in range(count):
        row, output = speedtest()
        save_to_csv(row, path)
        # У простому виводі немає IP клієнта чи географічних координат.
        (output_dir / f"speedtest-{index + 1}.txt").write_text(
            f"{row[-1]} Europe/Kyiv\n{output}\n",
            encoding="utf-8",
        )
        print(f"Test {index + 1}/{count}: {row}", flush=True)
        if index + 1 < count:
            time.sleep(interval)
    print_from_csv(path)
    return path
