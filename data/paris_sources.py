"""Cache the official Île-de-France Mobilités timetable and reference tables."""

import json
from pathlib import Path
from urllib.parse import urlencode

from subway_sources import acquire_snapshot, download, request

CACHE = Path(__file__).resolve().parent / ".cache" / "paris-transit" / "snapshots"
IDFM = "https://data.iledefrance-mobilites.fr"
API = f"{IDFM}/api/explore/v2.1/catalog/datasets"
PORTAL = "https://transport.data.gouv.fr/datasets/reseau-urbain-et-interurbain-dile-de-france-mobilites"
GTFS = "https://eu.ftp.opendatasoft.com/stif/GTFS/IDFM-gtfs.zip"
REFERENCE = {
    "lines": ("referentiel-des-lignes", "id_line", "transportmode in ('metro','rail')"),
    "stops": ("arrets", "arrid", None),
    "areas": ("zones-d-arrets", "zdaid", None),
    "complexes": ("zones-de-correspondance", "zdcid", None),
}


def dataset_version(identifier):
    with request(f"{API}/{identifier}") as response:
        return json.load(response)["metas"]["default"]["modified"]


def collect(snapshot):
    sources = {
        "gtfs": {**download(GTFS, snapshot / "IDFM-gtfs.zip"),
                 "dataset": "Île-de-France Mobilités regional static GTFS", "catalog_url": PORTAL},
    }
    for key, (dataset, order, where) in REFERENCE.items():
        version = dataset_version(dataset)
        params = {"order_by": order}
        if where:
            params["where"] = where
        sources[key] = {
            **download(f"{API}/{dataset}/exports/csv?{urlencode(params)}", snapshot / f"{key}.csv"),
            "dataset": dataset, "catalog_url": f"{IDFM}/explore/dataset/{dataset}/",
            "publisher_data_updated_utc": version,
        }
        if dataset_version(dataset) != version:
            raise ValueError(f"{dataset} changed during download. Retry with --refresh.")
    return sources


def acquire(refresh=False):
    return acquire_snapshot(CACHE, refresh, collect)


if __name__ == "__main__":
    print(acquire())
