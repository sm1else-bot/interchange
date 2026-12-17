"""Build reproducible connectivity summaries for every Analysis mode selection."""

import argparse
from pathlib import Path

from connectivity_graph import LIMIT_METRES, MODES, load_graph
from connectivity_metrics import ConnectivityMetrics, SAMPLE_DESTINATIONS, SAMPLE_ORIGINS, SAMPLE_SEED
from extract_bus import CITIES
from extract_subway import write_json
from subway_sources import sha256
from summarize_rail import read_json


def resolve_modes(requested, coverage):
    usable = frozenset(mode for mode in requested if coverage[mode]["status"] in ("available", "partial"))
    if not usable:
        status = "no-service" if all(coverage[mode]["status"] == "no-service" for mode in requested) else "unavailable"
    else:
        status = "partial" if any(coverage[mode]["status"] in ("partial", "unavailable") for mode in requested) else "available"
    return usable, status


def build(city, output):
    directory = CITIES / city
    graph = load_graph(directory)
    boundary_path = directory / "boundary.geojson"
    boundary = read_json(boundary_path)
    model = ConnectivityMetrics(graph)
    definitions, profiles = {}, {}
    for selection in range(1, 1 << len(MODES)):
        requested = {mode for index, mode in enumerate(MODES) if selection & (1 << index)}
        usable, status = resolve_modes(requested, graph.modes)
        key = sum(1 << index for index, mode in enumerate(MODES) if mode in usable)
        definitions[str(selection)] = {"profile": key or None, "status": status}
        if key and str(key) not in profiles:
            profiles[str(key)] = model.results(usable)
    target = (output / city) if output else directory
    target.mkdir(parents=True, exist_ok=True)
    selected = profiles.get(str(definitions[str((1 << len(MODES)) - 1)]["profile"]))
    write_json(target / "connectivity.json", {
        "city_id": city, "boundary_id": boundary["id"], "boundary_sha256": sha256(boundary_path),
        "mode_order": MODES, "modes": graph.modes, "walking_metres": LIMIT_METRES,
        "sampling": {"origins": SAMPLE_ORIGINS, "targets_per_origin": SAMPLE_DESTINATIONS, "seed": SAMPLE_SEED},
        "inputs": graph.inputs, "selections": definitions, "profiles": profiles,
    }, pretty=True)
    print(city, selected, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cities", nargs="+", choices=("new-york", "paris", "chennai"))
    parser.add_argument("--output", type=Path, help="Write a parallel set of city data folders.")
    args = parser.parse_args()
    for city in args.cities:
        build(city, args.output)


if __name__ == "__main__":
    main()
