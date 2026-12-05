"""Відтворюваний знімок відкритих дорожніх сенсорів Seattle."""

import csv
import hashlib
import io
import json
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import truststore

BASE = "https://data.seattle.gov"
DATASET = "egc4-d24i"


def fetch(url):
    truststore.inject_into_ssl()
    request = urllib.request.Request(url, headers={"User-Agent": "IoT-Lab5/1.0"})
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read()


def download_weather(output_dir):
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    metadata_url = f"{BASE}/api/views/{DATASET}.json"
    metadata_raw = fetch(metadata_url)
    metadata = json.loads(metadata_raw)
    fields = [c for c in metadata["columns"] if not c["fieldName"].startswith(":")]
    count_url = f"{BASE}/resource/{DATASET}.json?" + urllib.parse.urlencode({"$select": "count(*)"})
    count = int(json.loads(fetch(count_url))[0]["count"])
    if count > 100_000:
        raise ValueError(
            "Набір виріс: потрібне сторінкове завантаження, обрізану вибірку не зберігаємо"
        )
    query = {
        "$select": ",".join(c["fieldName"] for c in fields),
        "$limit": 100_000,
        "$order": "datetime,stationname,recordid",
    }
    csv_url = f"{BASE}/resource/{DATASET}.csv?" + urllib.parse.urlencode(query)
    content = fetch(csv_url)
    rows = list(csv.DictReader(io.StringIO(content.decode("utf-8-sig"))))
    if not rows:
        raise ValueError("Портал повернув порожній набір")
    (output_dir / "Road_Weather_Information_Stations.csv").write_bytes(content)
    (output_dir / "weather-metadata.json").write_bytes(metadata_raw)
    provenance = {
        "dataset": DATASET,
        "title": metadata["name"],
        "downloaded_at_utc": datetime.now(timezone.utc).isoformat(),
        "metadata_url": metadata_url,
        "csv_url": csv_url,
        "count_at_request": count,
        "downloaded_rows": len(rows),
        "field_names": list(rows[0]),
        "sha256": hashlib.sha256(content).hexdigest(),
        "description": metadata.get("description"),
        "note": "API count and CSV are separate requests; a live dataset may change between them.",
    }
    (output_dir / "weather-source.json").write_text(
        json.dumps(provenance, ensure_ascii=False, indent=4) + "\n", encoding="utf-8"
    )
    print(f"Seattle: {len(rows)} rows, {len(rows[0])} columns; API count {count}")
    return provenance
