import hashlib
import io
import json
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from weather_data import fetch

REPOSITORY = "open-numbers/ddf--gapminder--systema_globalis"
INDICATORS = [
    "life_expectancy_at_birth_data_from_ihme",
    "income_per_person_long_series",
    "total_population_with_projections",
]


def download_gapminder(output_dir):
    output_dir = Path(output_dir) / "gapminder"
    output_dir.mkdir(parents=True, exist_ok=True)
    revision = json.loads(fetch(f"https://api.github.com/repos/{REPOSITORY}/commits/master"))["sha"]
    base = f"https://raw.githubusercontent.com/{REPOSITORY}/{revision}/"
    sources, frames = [], []
    for indicator in INDICATORS:
        name = f"ddf--datapoints--{indicator}--by--geo--time.csv"
        url = base + "countries-etc-datapoints/" + name
        raw = fetch(url)
        (output_dir / name).write_bytes(raw)
        frame = pd.read_csv(io.BytesIO(raw))
        selected = frame.loc[
            frame["geo"].isin(["can", "deu", "jpn"]) & frame["time"].between(1990, 2010)
        ]
        frames.append(selected)
        sources.append(
            {"indicator": indicator, "url": url, "sha256": hashlib.sha256(raw).hexdigest()}
        )
    result = frames[0]
    for frame in frames[1:]:
        result = result.merge(frame, on=["geo", "time"], how="inner", validate="one_to_one")
    result.sort_values(["geo", "time"]).to_csv(output_dir / "countries_1990_2010.csv", index=False)
    concepts = fetch(base + "ddf--concepts.csv")
    (output_dir / "concepts.csv").write_bytes(concepts)
    manifest = {
        "repository": REPOSITORY,
        "revision": revision,
        "downloaded_at_utc": datetime.now(timezone.utc).isoformat(),
        "license": "CC BY 4.0; attribution: Gapminder, underlying sources in concepts.csv",
        "sources": sources,
        "selected_rows": len(result),
    }
    (output_dir / "source.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=4) + "\n", encoding="utf-8"
    )
    print(f"Gapminder: {len(result)} selected country-year rows; revision {revision[:12]}")
    return result
