# Interchange

Interchange maps New York City's standardized 2025 urban centre. The app opens over central New York. Use **Boundary** to show or hide the GHSL layer and **Fit boundary** to frame its full extent.

## Run locally

Use Node.js 20.19+, 22.12+, or 24+, within the version ranges in `package.json`.

```sh
npm ci
npm run dev
```

The committed GeoJSON and metadata are served as static files. The OpenFreeMap Dark basemap requires internet access. To check and build the app:

```sh
npm run check
npm run build
npm run preview
```

Deploy `dist/` to a static host. Svelte 5 keeps interaction state in runes, MapLibre renders the map, and D3 is available for later visualization work. The app source is JavaScript. Svelte Check uses the TypeScript compiler to check JavaScript and Svelte types.

## Reproduce the boundary

Install [uv](https://docs.astral.sh/uv/) and use Python 3.11 or newer. From the repository root:

```sh
uv sync --locked
uv run --locked python data/extract_boundary.py --city data/cities/new-york.json
```

The script downloads and verifies the pinned Northern America archive, then caches the ZIP and extracted GeoPackage under `data/.cache/`. You can supply the matching official ZIP or GeoPackage using `--source /path/to/file`. Use `--output /path/to/directory` to write elsewhere. Only the extracted city GeoJSON and metadata are tracked in Git.

A city configuration pins the source URLs and SHA-256 digests, the record ID, expected name and country, and a longitude/latitude point inside the urban centre. The extractor selects by official ID and verifies name, country and point coverage. Another city can use the same extractor with its own configuration and the appropriate official fixed-boundary regional or global GeoPackage.

## New York source and verification

The JRC archive exposes R2024A revisions v1.0, v1.1 and v1.2. It publishes fixed 2025 boundaries in global, regional and thematic packages and a separate multitemporal boundary product. Interchange uses the Northern America **fixed 2025 boundary from v1.2**, dated 10 June 2026 on the distribution page. The downloadable archive contains the GeoPackage, an XLSX, documentation and a version readme. The direct download page and archive identify v1.2, while the product overview and two labels in the archive readme still mention v1.1. The archive filename and SHA-256 pin the exact revision. [JRC download page](https://human-settlement.emergency.copernicus.eu/download.php?ds=ucdb) · [JRC dataset catalog](https://data.jrc.ec.europa.eu/dataset/1a338be6-7eaf-480c-9664-3a8ade88cbcd)

| Field | Official record |
| --- | --- |
| Release | GHS-UCDB R2024A v1.2 |
| Archive | `GHS_UCDB_REGION_NORTHERN_AMERICA_R2024A_V1_2.zip` |
| Source file | `GHS_UCDB_REGION_NORTHERN_AMERICA_R2024A.gpkg` |
| Name and country | New York City, United States |
| Urban centre identifier | `ID_UC_G0 = 8099` (boundary layer `fid = 365`) |
| 2025 population estimate | 14,197,658.75 people (`GC_POP_TOT_2025`, source precision) |
| 2025 area | 3,031 km² (`GC_UCA_KM2_2025`) |
| EPSG:4326 extent | West −74.6560752254°, south 40.4442969254°, east −73.1627471086°, north 41.0192040993° |
| Official centroid | −73.9401708211°, 40.7368977352° after reprojection |
| Output geometry | Valid MultiPolygon with two parts and one interior ring |

The [official Northern America archive](https://jeodpp.jrc.ec.europa.eu/ftp/jrc-opendata/GHSL/GHS_UCDB_GLOBE_R2024A/GHS_UCDB_REGION_R2024A/GHS_UCDB_REGION_NORTHERN_AMERICA_R2024A/V1-2/GHS_UCDB_REGION_NORTHERN_AMERICA_R2024A_V1_2.zip) supplies the polygon and headline statistics in `GHSL_UCDB_THEME_GENERAL_CHARACTERISTICS_GLOBE_R2024A`. The GHSL thematic layer confirms both headline values and supplies five-year population values from 1975 through 2030 on the same fixed boundary. The place-name list includes New York, Newark and Jersey City. The polygon covers both the configured Midtown reference point and the matching official centroid. The centroid's source columns are named longitude and latitude but contain World Mollweide metre coordinates. The extractor uses the point geometry and its declared CRS to obtain WGS84 coordinates.

The source polygon has a ring self-intersection at `(-6238000, 4859000)` in World Mollweide (`ESRI:54009` in the GeoPackage). Shapely's linework repair resolves the crossing into the original main region and a 1 km² part. It preserves the noded boundary lines, bounds, the interior ring and all 3,031 km² of projected area. The extractor reprojects to EPSG:4326, normalizes ring winding and checks the resulting geometry without simplifying it. The source retains its reported crossing, while the exported geometry passes validity checks. The published urban centre follows GHSL's 1 km delineation.

Data from the European Commission Joint Research Centre, GHS-UCDB R2024A v1.2, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Changes consist of selecting one record, repairing the ring crossing, reprojecting and normalizing ring winding. Full extraction provenance and all statistics are in [metadata.json](public/data/new-york/metadata.json).

## Geographic data model

Each city has a stable `city_id` and a versioned analytical boundary identified by the dataset, release, version, epoch and publisher record ID. Camera position and layer visibility are view state. Each city can have multiple networks, with a mode per network. A route belongs to a network and carries line geometry. Stations have their own point geometry and can serve multiple routes through route–station associations.

Future clipping should take a route geometry and a city's versioned boundary and keep the clipped line segments linked to the parent route. A gateway is a derived point on that boundary where a route transitions between inside and outside. Store its boundary and parent-route references separately from station identity. Tangencies and travel along the boundary require a transition check before creating a gateway.
