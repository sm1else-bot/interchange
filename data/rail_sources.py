"""Official commuter rail source definitions and provenance."""

from datetime import datetime, timezone
import json
from pathlib import Path

from subway_sources import MTA_DEVELOPERS, acquire_snapshot, download, download_open_data, request

CACHE = Path(__file__).resolve().parent / ".cache" / "commuter-rail" / "snapshots"
RAIL_NETWORK = (
    "https://services.arcgis.com/HggmsDF7UJsNN1FK/arcgis/rest/services/"
    "NJRailRoadNetworkOpenData/FeatureServer"
)
FEEDS = {
    "lirr": {
        "name": "Long Island Rail Road", "label": "LIRR", "mode": "rail",
        "url": "https://rrgtfsfeeds.s3.amazonaws.com/gtfslirr.zip", "catalog": MTA_DEVELOPERS,
    },
    "metro-north": {
        "name": "Metro-North Railroad", "label": "Metro-North", "mode": "rail",
        "url": "https://rrgtfsfeeds.s3.amazonaws.com/gtfsmnr.zip", "catalog": MTA_DEVELOPERS,
    },
    "nj-transit": {
        "name": "NJ Transit commuter rail", "label": "NJ Transit", "mode": "rail",
        "url": "https://www.njtransit.com/rail_data.zip", "catalog": "https://www.njtransit.com/developer-tools",
    },
    "path": {
        "name": "PATH", "label": "PATH", "mode": "rapid_transit",
        "url": "https://www.panynj.gov/content/dam/path/gtfs/PATH_GTFS.zip",
        "catalog": "https://www.panynj.gov/path/en/schedules-maps.html",
    },
}


def collect(snapshot):
    sources = {}
    for key, feed in FEEDS.items():
        sources[key] = {
            **download(feed["url"], snapshot / f"{key}.zip"),
            "dataset": f"{feed['name']} static GTFS",
            "catalog_url": feed["catalog"],
        }
    for key, layer_id, title in (
        ("path_centerlines", 7, "Path Rail Line"),
        ("njt_centerlines", 10, "Rail Lines"),
    ):
        layer_url = f"{RAIL_NETWORK}/{layer_id}"
        with request(layer_url + "?f=json") as response:
            layer = json.load(response)
        record = download(layer_url + "/query?where=1%3D1&outFields=*&outSR=4326&f=geojson",
                          snapshot / f"{key}.geojson")
        stamp = layer.get("editingInfo", {}).get("lastEditDate")
        sources[key] = {
            **record, "dataset": f"NJ TRANSIT {title} (NJ Rail Road Network Open Data)",
            "catalog_url": layer_url,
            "publisher_data_updated_utc": datetime.fromtimestamp(stamp / 1000, timezone.utc).isoformat() if stamp else None,
        }
    sources["mta_stations"] = download_open_data(snapshot, "mta-stations", "wxmd-5cpm", "MTA Rail Stations")
    sources["mta_colors"] = download_open_data(snapshot, "mta-colors", "3uhz-sej2", "MTA Colors")
    return sources


def acquire(refresh=False):
    return acquire_snapshot(CACHE, refresh, collect)


if __name__ == "__main__":
    print(acquire())
