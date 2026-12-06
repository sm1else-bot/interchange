"""Extract a configured urban centre from the official fixed-boundary UCDB R2024A v1.2."""

import argparse
import hashlib
import json
import math
import re
import shutil
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import urlparse
from urllib.request import urlopen
from zipfile import BadZipFile, ZipFile

import geopandas as gpd
import shapely
from shapely.geometry import Point, mapping

HERE = Path(__file__).resolve().parent
CATALOG = "https://human-settlement.emergency.copernicus.eu/download.php?ds=ucdb"
GENERAL = "GHSL_UCDB_THEME_GENERAL_CHARACTERISTICS_GLOBE_R2024A"
GHSL = "GHSL_UCDB_THEME_GHSL_GLOBE_R2024A"
CENTROIDS = "UC_centroids"
ID = "ID_UC_G0"
EPOCH = 2025


def verify_file(path, expected):
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    if digest != expected:
        raise ValueError(f"SHA-256 mismatch in {path}. Use the configured official file.")


def cache_file(path, expected, open_source):
    if path.is_file():
        verify_file(path, expected)
        return path

    with NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)

    try:
        with temporary.open("wb") as stream, open_source() as source:
            shutil.copyfileobj(source, stream)
        verify_file(temporary, expected)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)
    return path


def acquire(config, supplied):
    if supplied and supplied.suffix.lower() == ".gpkg":
        verify_file(supplied, config["geopackage_sha256"])
        return supplied

    # The archive version scopes the cache since GPKG names are shared across releases.
    archive_name = Path(urlparse(config["archive_url"]).path).name
    cache = HERE / ".cache" / archive_name.removesuffix(".zip")
    cache.mkdir(parents=True, exist_ok=True)
    if supplied:
        verify_file(supplied, config["archive_sha256"])
        archive = supplied
    else:
        archive = cache_file(
            cache / archive_name,
            config["archive_sha256"],
            lambda: urlopen(config["archive_url"], timeout=60),
        )
    with ZipFile(archive) as bundle:
        member = config["geopackage"]
        return cache_file(
            cache / member, config["geopackage_sha256"], lambda: bundle.open(member)
        )


def select_record(package, layer, record_id, read_geometry=True):
    rows = gpd.read_file(
        package,
        layer=layer,
        where=f"{ID} = {record_id}",
        fid_as_index=True,
        read_geometry=read_geometry,
    )
    if len(rows) != 1:
        raise ValueError(f"Expected one {layer} record for {ID}={record_id}; found {len(rows)}.")
    return rows


def geometry_counts(polygon):
    parts = shapely.get_parts(polygon)
    return {
        "parts": len(parts),
        "interior_rings": sum(len(part.interiors) for part in parts),
    }


def validate_boundary(source):
    if source is None or source.is_empty or source.geom_type not in {"MultiPolygon", "Polygon"}:
        raise ValueError("The source record must have a nonempty polygonal geometry.")

    reason = shapely.is_valid_reason(source)
    report = {
        "source_valid": bool(source.is_valid),
        "source_validity_reason": reason,
        "source_geometry": geometry_counts(source),
    }
    if source.is_valid:
        report["repair"] = None
        return source, report

    repaired = shapely.make_valid(source, method="linework")
    same_linework = shapely.node(source.boundary).equals(shapely.node(repaired.boundary))
    if (
        repaired.geom_type not in {"Polygon", "MultiPolygon"}
        or repaired.is_empty
        or not repaired.is_valid
        or not same_linework
        or repaired.bounds != source.bounds
        or not math.isclose(repaired.area, source.area, rel_tol=1e-12, abs_tol=1e-6)
    ):
        raise ValueError(f"Source geometry fails validation ({reason}). Repair changes its extent, area or linework.")
    report["repair"] = "Shapely make_valid (linework) in source CRS"
    report["repair_preserved_linework"] = same_linework
    report["repair_area_delta_m2"] = repaired.area - source.area
    return repaired, report


def population_series(general, ghsl):
    values = {}
    for field in ghsl.index:
        if re.fullmatch(r"GH_POP_TOT_\d{4}", field):
            value = ghsl[field]
            if value is not None and math.isfinite(value) and value >= 0:
                values[int(field[-4:])] = {"value": float(value), "field": field}
    population = float(general["GC_POP_TOT_2025"])
    if EPOCH not in values or values[EPOCH]["value"] != population:
        raise ValueError("The 2025 population disagrees between the General Characteristics and GHSL layers.")
    return [{"year": year, **values[year]} for year in sorted(values)]


def extract(config, package):
    record_id = int(config["urban_centre_id"])
    rows = select_record(package, GENERAL, record_id)
    record = rows.iloc[0]
    name, country = record["GC_UCN_MAI_2025"], record["GC_CNT_GAD_2025"]
    if (name, country) != (config["expected_name"], config["expected_country"]):
        raise ValueError(f"Source record {record_id} is {name}, {country} and fails the configured identity check.")
    if rows.crs is None or rows.crs.to_authority() != ("ESRI", "54009"):
        raise ValueError(f"Expected the official World Mollweide CRS (ESRI:54009), found {rows.crs}.")

    source, validation = validate_boundary(record.geometry)
    web = gpd.GeoSeries([source], crs=rows.crs).to_crs(4326).iloc[0]
    web = shapely.orient_polygons(web)
    if not web.is_valid or geometry_counts(web) != geometry_counts(source):
        raise ValueError(f"EPSG:4326 reprojection failed topology validation: {shapely.is_valid_reason(web)}")
    if not web.covers(Point(config["reference_point"])):
        raise ValueError("The configured city reference point is outside the extracted urban centre.")

    centroid_rows = select_record(package, CENTROIDS, record_id)
    centroid = centroid_rows.to_crs(4326).geometry.iloc[0]
    if not centroid.is_valid or centroid.is_empty:
        raise ValueError("The official centroid geometry is invalid or empty.")

    ghsl = select_record(package, GHSL, record_id, read_geometry=False).iloc[0]
    area_field, population_field = "GC_UCA_KM2_2025", "GC_POP_TOT_2025"
    area = float(record[area_field])
    if area != ghsl[area_field] or not math.isfinite(area) or area <= 0:
        raise ValueError("The 2025 area is invalid or disagrees between the General Characteristics and GHSL layers.")

    city_id = config["city_id"]
    bounds = list(web.bounds)
    metadata = {
        "city_id": city_id,
        "name": name,
        "country": country,
        "urban_centre_id": record_id,
        "boundary_year": EPOCH,
        "bounds": bounds,
        "centroid": list(centroid.coords[0]),
        "reference_point": config["reference_point"],
        "population": {"value": float(record[population_field]), "year": EPOCH, "field": population_field},
        "area_km2": {"value": area, "year": EPOCH, "field": area_field},
        "population_series_fixed_boundary": population_series(record, ghsl),
        "source": {
            "dataset": "GHS-UCDB",
            "release": "R2024A",
            "version": "1.2",
            "catalog_url": CATALOG,
            "doi": "10.2905/1a338be6-7eaf-480c-9664-3a8ade88cbcd",
            **config["source"],
            "boundary_layer": GENERAL,
            "population_series_layer": GHSL,
            "centroid_layer": CENTROIDS,
            "record_id_field": ID,
            "boundary_fid": int(rows.index[0]),
            "centroid_fid": int(centroid_rows.index[0]),
            "crs": "ESRI:54009",
            "license": "CC BY 4.0",
            "credit": "European Commission, Joint Research Centre",
        },
        "methodology": (
            "Select the fixed 2025 boundary by ID_UC_G0. Verify name, country and city reference point. "
            "Validate source geometry and, if needed, repair only when boundary linework, area and bounds "
            "are preserved. Reproject to EPSG:4326 and normalize GeoJSON ring winding without "
            "simplification. Read population and area from the official attributes and reproject "
            "the matching source centroid geometry."
        ),
        "validation": {
            **validation,
            "reference_point_covered": True,
            "official_centroid_covered": bool(web.covers(centroid)),
            "centroid_attribute_coordinates_match_source_geometry": bool(
                shapely.distance(
                    centroid_rows.geometry.iloc[0],
                    Point(centroid_rows.iloc[0]["GC_UCC_LON_2025"], centroid_rows.iloc[0]["GC_UCC_LAT_2025"]),
                ) < 0.01
            ),
            "source_area_km2": record.geometry.area / 1_000_000,
            "export_crs": "EPSG:4326",
            "export_geometry": web.geom_type,
            "export_valid": True,
            **geometry_counts(web),
        },
    }
    boundary = {
        "type": "Feature",
        "id": record_id,
        "bbox": bounds,
        "properties": {"city_id": city_id, "urban_centre_id": record_id},
        "geometry": mapping(web),
    }
    return boundary, metadata


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--city", required=True, type=Path, help="Path to a city configuration JSON file")
    parser.add_argument("--source", type=Path, help="Official ZIP or extracted GeoPackage matching the configuration")
    parser.add_argument("--output", type=Path, default=HERE.parent / "public" / "data")
    args = parser.parse_args()

    try:
        config = json.loads(args.city.read_text(encoding="utf-8"))
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", config["city_id"]):
            raise ValueError("city_id must be a lowercase slug.")
        package = acquire(config["source"], args.source)
        boundary, metadata = extract(config, package)
        destination = args.output / config["city_id"]
        destination.mkdir(parents=True, exist_ok=True)
        (destination / "boundary.geojson").write_text(
            json.dumps(boundary, separators=(",", ":"), allow_nan=False) + "\n", encoding="utf-8"
        )
        (destination / "metadata.json").write_text(
            json.dumps(metadata, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8"
        )
    except (OSError, ValueError, KeyError, BadZipFile) as error:
        parser.exit(1, f"Extraction failed: {error}\n")

    print(f"Exported {metadata['name']} ({metadata['urban_centre_id']}) to {destination}")
    if metadata["validation"]["repair"]:
        print(f"Source geometry repaired: {metadata['validation']['source_validity_reason']}", file=sys.stderr)


if __name__ == "__main__":
    main()
