"""Estimate population and land within straight-line distance of published boarding points."""

import argparse
from pathlib import Path

import numpy as np
import rasterio
from pyproj import Transformer
from rasterio.enums import Resampling
from rasterio.features import rasterize
from rasterio.transform import Affine, array_bounds
from rasterio.warp import calculate_default_transform, reproject
from rasterio.windows import Window, from_bounds
from shapely import buffer, points, transform
from shapely.geometry import shape

from extract_bus import CITIES, DATA, acquire
from extract_subway import write_json
from subway_sources import sha256
from summarize_rail import read_json

MANIFEST = DATA / "cities" / "accessibility-sources.json"
MODES = ("subway", "commuter-rail", "bus", "tram", "ferry")
DISTANCES = (400, 800, 1000)
RASTER_CRS = "ESRI:54009"
DISPLAY_CRS = "EPSG:3857"
SUBDIVISIONS = 5


def project(geometry, source, destination):
    converter = Transformer.from_crs(source, destination, always_xy=True)
    return transform(geometry, converter.transform, interleaved=False)


def coverage(city, mode, directory):
    if mode in ("tram", "ferry"):
        source = read_json(directory / mode / "analysis.json")["coverage"]
        return source["status"], source["note"]
    if city == "chennai":
        return "partial", ("Community MTC boarding points cover the published bus feed." if mode == "bus"
                           else "Community-mapped rail stations cover the published rail snapshot.")
    if city == "new-york" and mode == "bus":
        return "partial", "Some smaller services and private operators are outside the published bus snapshots."
    return "available", ""


def boarding_points(directory, mode, boundary):
    if mode in ("subway", "commuter-rail"):
        filename = directory / mode / "network.json"
        # Station coordinates represent rail boarding sites. Display-only complex and gateway markers are excluded.
        stations = read_json(filename)["stations"]
        unique = {}
        for station in sorted(stations, key=lambda row: row["id"]):
            if station["route_ids"]:
                key = station.get("physical_station_id", station["id"])
                unique.setdefault(key, station["coordinates"])
        coordinates = list(unique.values())
    else:
        filename = directory / mode / "stops.geojson"
        coordinates = [row["geometry"]["coordinates"] for row in read_json(filename)["features"]
                       if row["properties"]["kind"] == "stop"]
    # Exact/co-located points add no independent catchment. Near but distinct boarding points remain eligible.
    candidates = sorted({tuple(round(value, 7) for value in position) for position in coordinates})
    return [point for point in candidates if boundary.covers(points(*point))], filename


def read_tile(record, snapshot, bounds):
    archive = acquire(record, snapshot, "accessibility")
    with rasterio.open(f"zip://{archive.resolve()}!{record['member']}") as dataset:
        if dataset.crs != rasterio.crs.CRS.from_string(RASTER_CRS) or dataset.res != (100.0, 100.0):
            raise ValueError(f"Unexpected raster grid for {archive.name}.")
        if not (dataset.bounds.left <= bounds[0] < bounds[2] <= dataset.bounds.right
                and dataset.bounds.bottom <= bounds[1] < bounds[3] <= dataset.bounds.top):
            raise ValueError(f"Tile {archive.name} does not cover this urban centre.")
        window = from_bounds(*bounds, transform=dataset.transform)
        left, top = np.floor((window.col_off, window.row_off)).astype(int)
        right, bottom = np.ceil((window.col_off + window.width, window.row_off + window.height)).astype(int)
        aligned = Window(left, top, right - left, bottom - top)
        values = dataset.read(1, window=aligned, masked=True).astype("float64")
        return values, dataset.window_transform(aligned)


def population_and_land_by_mask(masks, population, land, subdivisions):
    """Accumulate disjoint coverage bit masks. 255 means outside the clipping boundary."""
    size = 2 ** len(MODES)
    people = np.zeros(size)
    area = np.zeros(size)
    factor = subdivisions ** 2
    for start in range(0, population.shape[0], 40):
        stop = start + 40
        mask = masks[start * subdivisions:stop * subdivisions]
        valid = mask != 255
        for weights, output in ((population, people), (land, area)):
            repeated = np.repeat(np.repeat(weights[start:stop] / factor, subdivisions, axis=0), subdivisions, axis=1)
            output += np.bincount(mask[valid], weights=repeated[valid], minlength=size)
    return people, area


def catchment_mask(projected_stops, metric_crs, distance, inside, fine_transform):
    masks = np.zeros(inside.shape, dtype="uint8")
    for index, mode in enumerate(MODES):
        stops = projected_stops[mode]
        if not len(stops):
            continue
        circles = project(buffer(stops, distance, quad_segs=16), metric_crs, RASTER_CRS)
        covered = rasterize(circles, out_shape=inside.shape, transform=fine_transform, dtype="uint8")
        masks |= covered << index
    masks[~inside] = 255
    return masks


def render_images(target, boundary, coarse_population, coarse_transform, fine_masks, fine_transform):
    bounds = array_bounds(*coarse_population.shape, coarse_transform)
    dest, width, height = calculate_default_transform(RASTER_CRS, DISPLAY_CRS,
                                                     coarse_population.shape[1], coarse_population.shape[0],
                                                     *bounds, resolution=100)
    clip = rasterize([project(boundary, "EPSG:4326", DISPLAY_CRS)], out_shape=(height, width), transform=dest)

    def warp(values, src):
        image = np.zeros((height, width), dtype=values.dtype)
        reproject(values, image, src_transform=src, src_crs=RASTER_CRS, dst_transform=dest,
                  dst_crs=DISPLAY_CRS, resampling=Resampling.nearest)
        return image

    def save(name, color, alpha):
        rgba = np.zeros((4, height, width), dtype="uint8")
        rgba[:3] = np.array(color).reshape((3, 1, 1))
        rgba[3] = np.where(clip, alpha, 0)
        with rasterio.Env(GDAL_PAM_ENABLED="NO"):
            with rasterio.open(target / f"{name}.png", "w", driver="PNG", width=width, height=height,
                               count=4, dtype="uint8", transform=dest, crs=DISPLAY_CRS) as image:
                image.write(rgba)

    display_population = warp(coarse_population.astype("float32"), coarse_transform)
    density_level = np.digitize(display_population, [0.1, 10, 50, 150, 300])
    save("population", (245, 185, 91), np.array([0, 24, 42, 66, 103, 157])[density_level])
    for distance, mask in fine_masks.items():
        coverage = warp(((mask > 0) & (mask != 255)).astype("uint8"), fine_transform).astype(bool)
        coverage &= clip.astype(bool)
        padded = np.pad(coverage, 1)
        core = padded[2:, 1:-1] & padded[:-2, 1:-1] & padded[1:-1, 2:] & padded[1:-1, :-2]
        save(f"catchment-{distance}", (93, 209, 238), np.where(coverage, np.where(core, 38, 132), 0))
    west, south, east, north = array_bounds(height, width, dest)
    to_lonlat = Transformer.from_crs(DISPLAY_CRS, "EPSG:4326", always_xy=True)
    return [list(to_lonlat.transform(x, y)) for x, y in ((west, north), (east, north), (east, south), (west, south))]


def build(city, manifest, snapshot=None, output=None, subdivisions=SUBDIVISIONS):
    directory = CITIES / city
    boundary_source = directory / "boundary.geojson"
    boundary_feature = read_json(boundary_source)
    boundary = shape(boundary_feature["geometry"])
    if not boundary.is_valid or boundary_feature["id"] != read_json(directory / "metadata.json")["urban_centre_id"]:
        raise ValueError(f"Invalid boundary for {city}.")
    centre = boundary.centroid
    metric_crs = f"EPSG:{(32600 if centre.y >= 0 else 32700) + int((centre.x + 180) // 6) + 1}"
    mollweide = project(boundary, "EPSG:4326", RASTER_CRS)
    projected_stops, status = {}, {}
    for mode in MODES:
        try:
            mode_status, note = coverage(city, mode, directory)
            locations, source = boarding_points(directory, mode, boundary)
            if not locations and mode_status != "no-service":
                mode_status, note = "unavailable", "No usable boarding points in the published data."
            elif locations and mode_status == "no-service":
                raise ValueError(f"{city} / {mode}: no-service status conflicts with boarding points.")
            provenance = {"file": str(source.relative_to(directory)), "sha256": sha256(source)}
        except FileNotFoundError:
            mode_status, note, locations, provenance = "unavailable", "Boarding-point source is missing.", [], None
        if not locations:
            projected_stops[mode] = []
        else:
            projected_stops[mode] = project(points(locations), "EPSG:4326", metric_crs)
        status[mode] = {"status": mode_status, "note": note, "points": len(locations), "source": provenance}

    records = manifest["cities"][city]
    population, coarse = read_tile(records["population"], snapshot, mollweide.bounds)
    land, land_grid = read_tile(records["land"], snapshot, mollweide.bounds)
    if coarse != land_grid or population.shape != land.shape:
        raise ValueError(f"Population and land rasters do not align for {city}.")
    if np.any(population.compressed() < 0) or np.any((land.compressed() < 0) | (land.compressed() > 10000)):
        raise ValueError("Unexpected population or land-fraction values.")
    fine = coarse * Affine.scale(1 / subdivisions)
    inside = rasterize([mollweide], out_shape=tuple(n * subdivisions for n in population.shape),
                       transform=fine, dtype="uint8").astype(bool)
    fine_masks = {}
    results = {}
    pop_weights = population.filled(0)
    land_weights = land.filled(0) / 1_000_000  # GHS-LAND values are square metres of land per cell.
    for distance in DISTANCES:
        mask = catchment_mask(projected_stops, metric_crs, distance, inside, fine)
        fine_masks[distance] = mask
        people, area = population_and_land_by_mask(mask, pop_weights, land_weights, subdivisions)
        results[str(distance)] = {"population": people.round(6).tolist(), "land_km2": area.round(8).tolist()}
    first = results[str(DISTANCES[0])]
    subdivisions_area = inside.sum() * (100 / subdivisions) ** 2 / 1_000_000
    boundary_fractions = inside.reshape(population.shape[0], subdivisions, population.shape[1], subdivisions).mean(axis=(1, 3))
    missing_population_land = float(np.sum(land_weights * boundary_fractions * np.ma.getmaskarray(population)))
    missing_land_grid = float(np.sum(boundary_fractions * np.ma.getmaskarray(land)) * 0.01)
    raster_totals = {"population": round(sum(first["population"]), 6), "land_km2": round(sum(first["land_km2"]), 8)}
    if any(total <= 0 for total in raster_totals.values()):
        raise ValueError(f"No usable population or land denominator for {city}.")

    target = (output / city if output else directory) / "accessibility"
    target.mkdir(parents=True, exist_ok=True)
    image_bounds = render_images(target, boundary, pop_weights, coarse, fine_masks, fine)
    write_json(target / "analysis.json", {
        "city_id": city, "boundary_id": boundary_feature["id"], "boundary_sha256": sha256(boundary_source),
        "metric_crs": metric_crs, "sample_m": 100 / subdivisions, "raster": manifest["products"],
        "tiles": records, "modes": status, "mode_order": MODES, "distances": DISTANCES, "totals": raster_totals,
        "coverage_masks": results, "image_coordinates": image_bounds,
        "boundary_area_km2": round(float(subdivisions_area), 6),
        "missing_population_on_land_km2": round(missing_population_land, 7),
        "missing_land_grid_km2": round(missing_land_grid, 7),
    }, pretty=True)
    print(city, raster_totals, f"population missing on {missing_population_land:.4f} km² of land", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cities", nargs="+", choices=("new-york", "paris", "chennai"))
    parser.add_argument("--snapshot", type=Path, help="Flat directory containing the pinned source ZIPs.")
    parser.add_argument("--output", type=Path, help="Alternate output root for generated city folders.")
    parser.add_argument("--sample-m", type=int, choices=(10, 20), default=20, help="Equal-area subcell sampling step.")
    args = parser.parse_args()
    manifest = read_json(MANIFEST)
    for city in args.cities:
        build(city, manifest, args.snapshot, args.output, 100 // args.sample_m)


if __name__ == "__main__":
    main()
