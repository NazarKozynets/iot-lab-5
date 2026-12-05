"""Очищення, статистика та графіки зі збережених CSV."""

import json
import os
from pathlib import Path

import numpy as np
import pandas as pd

from speed_measurements import METRICS, RAW_COLUMNS


def compact_speed(filename):
    redundant = pd.read_csv(filename, names=RAW_COLUMNS, header=None)
    if redundant.empty:
        raise ValueError("Порожній файл вимірювань")
    for suffix, (name, unit) in zip("ABC", METRICS):
        if (
            not redundant[f"Type {suffix}"].eq(name + ":").all()
            or not redundant[f"Units {suffix}"].eq(unit).all()
        ):
            raise ValueError("Неочікувані назви або одиниці вимірювання")
    compact = redundant.copy()
    compact.rename(
        columns={
            "Measure A": "Ping (ms)",
            "Measure B": "Download (Mbit/s)",
            "Measure C": "Upload (Mbit/s)",
        },
        inplace=True,
    )
    compact.drop(
        columns=[f"{kind} {suffix}" for kind in ["Type", "Units"] for suffix in "ABC"], inplace=True
    )
    for column in compact.columns[:3]:
        compact[column] = pd.to_numeric(compact[column], errors="raise")
        if not np.isfinite(compact[column]).all() or compact[column].lt(0).any():
            raise ValueError("Показники мають бути скінченними невід'ємними числами")
    compact["Datetime"] = pd.to_datetime(
        compact["Datetime"], format="%Y-%m-%d %H:%M:%S", errors="raise"
    )
    return redundant, compact


def clean_weather(filename):
    raw = pd.read_csv(filename)
    # Видаляємо лише повністю однакові записи, не усереднюємо суперечливі дані.
    clean = raw.drop_duplicates().copy()
    clean["datetime"] = pd.to_datetime(clean["datetime"], errors="raise")
    for column in ["roadsurfacetemperature", "airtemperature"]:
        clean[column] = pd.to_numeric(clean[column], errors="raise")
        clean[column + "_c"] = (clean[column] - 32) * 5 / 9
    clean["surface_air_difference_c"] = (
        clean["roadsurfacetemperature_c"] - clean["airtemperature_c"]
    )
    return raw, clean


def analyze(data_dir, output_dir):
    data_dir, output_dir = Path(data_dir), Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("MPLCONFIGDIR", str(output_dir / ".mpl-cache"))
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    redundant, compact = compact_speed(data_dir / "rpi_data_long.csv")
    compact.to_csv(
        output_dir / "rpi_data_compact.csv", index=False, date_format="%Y-%m-%d %H:%M:%S"
    )
    compact.iloc[:, :3].describe().to_csv(
        output_dir / "speed_statistics.csv", index_label="Statistic"
    )
    redundant.head(20).to_csv(output_dir / "first_20_rows.csv", index=False)
    (output_dir / "dataframe-preview.txt").write_text(
        "Original DataFrame\n"
        + redundant.head(10).to_string(index=False)
        + "\n\nCompact DataFrame\n"
        + compact.head(10).to_string(index=False)
        + "\n",
        encoding="utf-8",
    )
    raw, weather = clean_weather(data_dir / "Road_Weather_Information_Stations.csv")
    weather.to_csv(output_dir / "weather_clean.csv", index=False)
    demo_file = output_dir / "test.txt"
    with demo_file.open("w", encoding="utf-8") as stream:
        stream.write("test_msg")
    with demo_file.open(encoding="utf-8") as stream:
        file_demo_ok = stream.read() == "test_msg"
    grouped = weather.groupby("stationname").agg(
        records=("datetime", "size"),
        air_mean_c=("airtemperature_c", "mean"),
        surface_mean_c=("roadsurfacetemperature_c", "mean"),
        difference_mean_c=("surface_air_difference_c", "mean"),
    )
    grouped.to_csv(output_dir / "weather_by_station.csv")
    speed_summary = {
        c: {k: float(v) for k, v in compact[c].agg(["mean", "median", "min", "max", "std"]).items()}
        for c in compact.columns[:3]
    }
    matching = weather.assign(equal=weather["roadsurfacetemperature"].eq(weather["airtemperature"]))
    equal_stations = matching.groupby("stationname")["equal"].agg(["sum", "count"])
    summary = {
        "file_demo_ok": file_demo_ok,
        "speed": {
            "count": len(compact),
            "first": str(compact.Datetime.min()),
            "last": str(compact.Datetime.max()),
            "statistics": speed_summary,
            "method": "speedtest-cli 2.1.3, HTTPS, single connection; client timestamp Europe/Kyiv",
        },
        "weather": {
            "raw_rows": len(raw),
            "columns": list(raw.columns),
            "duplicates_removed": len(raw) - len(weather),
            "clean_rows": len(weather),
            "stations": int(weather.stationname.nunique()),
            "missing_cells": int(raw.isna().sum().sum()),
            "first": str(weather.datetime.min()),
            "last": str(weather.datetime.max()),
            "air_mean_c": float(weather.airtemperature_c.mean()),
            "surface_mean_c": float(weather.roadsurfacetemperature_c.mean()),
            "mean_difference_c": float(weather.surface_air_difference_c.mean()),
            "identical_temperature_stations": equal_stations[
                equal_stations["sum"].eq(equal_stations["count"])
            ].to_dict(orient="index"),
            "warning": "Datetime has no explicit timezone; snapshot contains June data, not current weather.",
        },
    }
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "font.size": 10,
            "axes.spines.top": False,
            "axes.spines.right": False,
        }
    )
    fig, axes = plt.subplots(2, 1, figsize=(9, 5.2), sharex=True, constrained_layout=True)
    index = np.arange(1, len(compact) + 1)
    for column, label, color in [
        ("Download (Mbit/s)", "Завантаження", "#24638a"),
        ("Upload (Mbit/s)", "Відвантаження", "#9b5f35"),
    ]:
        axes[0].plot(index, compact[column], marker="o", label=label, color=color)
    axes[0].set_ylabel("Мбіт/с")
    axes[0].legend(loc="best")
    axes[0].grid(alpha=0.2)
    axes[1].plot(index, compact["Ping (ms)"], marker="o", color="#53515f")
    axes[1].set_ylabel("Ping, мс")
    axes[1].set_xlabel("Номер вимірювання")
    axes[1].set_xticks(index)
    axes[1].grid(alpha=0.2)
    fig.savefig(output_dir / "speed_measurements.png", dpi=180)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(9, 4.5), constrained_layout=True)
    shown = grouped.sort_values("air_mean_c")
    names = [name.replace("UpperNorthBridge", " Bridge").replace("_", " ") for name in shown.index]
    y = np.arange(len(shown))
    ax.barh(y - 0.18, shown.air_mean_c, height=0.34, label="Повітря", color="#24638a")
    ax.barh(y + 0.18, shown.surface_mean_c, height=0.34, label="Покриття", color="#9b5f35")
    ax.set_yticks(y, names)
    ax.set_xlabel("Середня температура, °C")
    ax.legend(loc="lower right", bbox_to_anchor=(1, 1.01), ncol=2, frameon=False)
    ax.grid(axis="x", alpha=0.2)
    fig.savefig(output_dir / "weather_temperatures.png", dpi=180)
    plt.close(fig)

    gapfile = data_dir / "gapminder/countries_1990_2010.csv"
    if gapfile.exists():
        frame = pd.read_csv(gapfile)
        income = "income_per_person_long_series"
        life = "life_expectancy_at_birth_data_from_ihme"
        pop = "total_population_with_projections"
        baseline = frame[frame.time.eq(1990)].set_index("geo")[income]
        frame["income_index_1990"] = frame[income] / frame.geo.map(baseline) * 100
        frame.to_csv(output_dir / "gapminder_country_comparison.csv", index=False)
        fig, ax = plt.subplots(figsize=(9, 4.6), constrained_layout=True)
        for country, label, color in [
            ("can", "Канада", "#24638a"),
            ("deu", "Німеччина", "#9b5f35"),
            ("jpn", "Японія", "#5d7856"),
        ]:
            sample = frame[frame.geo.eq(country) & frame.time.isin([1990, 2000, 2010])]
            ax.plot(sample.income_index_1990, sample[life], color=color, linewidth=1.2, alpha=0.7)
            ax.scatter(
                sample.income_index_1990,
                sample[life],
                s=sample[pop] / 400_000,
                color=color,
                alpha=0.65,
                label=label,
            )
            for row in sample.itertuples(index=False):
                ax.annotate(
                    str(row.time),
                    (row.income_index_1990, getattr(row, life)),
                    xytext=(5, 4),
                    textcoords="offset points",
                    fontsize=8,
                )
        ax.set_xlabel("Індекс доходу на особу, 1990 = 100 (окремо для кожної країни)")
        ax.set_ylabel("Очікувана тривалість життя при народженні, років")
        ax.legend()
        ax.grid(alpha=0.2)
        fig.savefig(output_dir / "gapminder_comparison.png", dpi=180)
        plt.close(fig)
        summary["gapminder"] = {
            "rows": len(frame),
            "first_year": int(frame.time.min()),
            "last_year": int(frame.time.max()),
            "latest": frame[frame.time.eq(2010)].to_dict(orient="records"),
            "note": "Historical series; bubble area proportional to population; income is indexed, not a cross-country absolute income comparison.",
        }
    (output_dir / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=4) + "\n", encoding="utf-8"
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return summary
