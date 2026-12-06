"""Cache and verify a set of official MTA source files."""

from datetime import datetime, timezone
from hashlib import file_digest
import json
from pathlib import Path
import shutil
import ssl
from tempfile import TemporaryDirectory
from urllib.request import Request, urlopen

import certifi

MTA_DEVELOPERS = "https://www.mta.info/developers"
OPEN_DATA = "https://data.ny.gov"
OPEN_DATASETS = {
    "stations": ("39hk-dx4f", "MTA Subway Stations"),
    "complexes": ("5f5g-n3cz", "MTA Subway Stations and Complexes"),
    "colors": ("3uhz-sej2", "MTA Colors"),
}
GTFS = "https://rrgtfsfeeds.s3.amazonaws.com/gtfs_subway.zip"
TLS = ssl.create_default_context(cafile=certifi.where())
CACHE = Path(__file__).resolve().parent / ".cache" / "mta" / "snapshots"


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def sha256(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def request(url):
    return urlopen(Request(url, headers={"User-Agent": "Interchange/MTA-data-pipeline"}), timeout=60, context=TLS)


def download(url, path):
    with request(url) as response, path.open("wb") as stream:
        shutil.copyfileobj(response, stream)
        headers = response.headers
    return {
        "url": url,
        "file": path.name,
        "retrieved_at_utc": utc_now(),
        "last_modified": headers.get("Last-Modified"),
        "etag": headers.get("ETag"),
        "sha256": sha256(path),
    }


def open_data_version(dataset_id):
    with request(f"{OPEN_DATA}/api/views/{dataset_id}.json") as response:
        record = json.load(response)
    return datetime.fromtimestamp(record["rowsUpdatedAt"], timezone.utc).isoformat()


def download_open_data(snapshot, key, dataset_id, name):
    version = open_data_version(dataset_id)
    source = {
        **download(f"{OPEN_DATA}/resource/{dataset_id}.csv?$limit=5000&$order=:id", snapshot / f"{key}.csv"),
        "catalog_url": f"{OPEN_DATA}/d/{dataset_id}",
        "dataset_id": dataset_id,
        "dataset": name,
        "publisher_data_updated_utc": version,
    }
    if open_data_version(dataset_id) != version:
        raise ValueError(f"{name} changed during acquisition. Retry with --refresh.")
    return source


def acquire_snapshot(cache, refresh, collect):
    current = cache / "current"
    if current.is_file() and not refresh:
        return cache / current.read_text(encoding="utf-8").strip()

    cache.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=cache) as temporary:
        working = Path(temporary)
        snapshot = working / "snapshot"
        snapshot.mkdir()
        sources = collect(snapshot)
        (snapshot / "sources.json").write_text(json.dumps(sources, indent=2) + "\n", encoding="utf-8")
        name = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        destination = cache / name
        snapshot.rename(destination)
        pointer = working / "current"
        pointer.write_text(name + "\n", encoding="utf-8")
        pointer.replace(current)
    return destination


def collect_subway_sources(snapshot):
    return {
        "gtfs": {
            **download(GTFS, snapshot / "gtfs_subway.zip"),
            "catalog_url": MTA_DEVELOPERS,
            "dataset": "MTA Regular Subway GTFS",
        },
        **{key: download_open_data(snapshot, key, dataset_id, name)
           for key, (dataset_id, name) in OPEN_DATASETS.items()},
    }


def acquire(refresh=False):
    return acquire_snapshot(CACHE, refresh, collect_subway_sources)


def verify_snapshot(snapshot):
    sources = json.loads((snapshot / "sources.json").read_text(encoding="utf-8"))
    for record in sources.values():
        if sha256(snapshot / record["file"]) != record["sha256"]:
            raise ValueError(f"Checksum mismatch for cached {record['file']}.")
    return sources


if __name__ == "__main__":
    print(acquire())
