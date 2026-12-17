# Interchange

Interchange maps the standardized 2025 urban centres and scheduled subway, commuter rail, bus, tram and ferry services of New York City, Paris and Chennai. Use **City** to switch locations, **Boundary** to toggle GHSL, and **Fit boundary** to frame its full extent. Use **Subway**, **Routes**, **Commuter Rail** and **Rail lines** to control transit layers and individual networks. Click a station marker or label to see its official name and serving routes. Amber arrows mark rail service continuing outside the urban centre.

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

Deploy `dist/` to a static host. Svelte 5 keeps interaction state in runes, MapLibre renders the map, and D3 renders the comparative rail charts. The app source is JavaScript. Svelte Check uses the TypeScript compiler to check JavaScript and Svelte types.

## Compare cities

Choose **Compare** in the title bar to open New York on the left and Paris on the right. Choose any of the three cities in either pane. Route pickers, network controls, and station details are local to each pane. Drag the divider to resize both maps, or focus it and use the left and right arrow keys. Use **Single City** to return to the full-width map.

- **Fit to boundaries** frames both GHSL extents independently. The maps can show different physical scales.
- **Equal physical scale** starts with the left pane's scale. Zooming on either map updates the other map's zoom and keeps its geographic center. Panning stays local. After a north–south pan, the moved pane adjusts its zoom to preserve the shared scale.
- **Shared layers** control the boundary, five transit modes, stop and station markers, gateways, and labels on both maps. Each pane shows its own metric scale bar.

Equal scale matches ground distance per CSS pixel at the center of each flat Web Mercator map. At latitude `φ` and zoom `z`, the resolution is `2πR × cos(φ) / (512 × 2^z)`, with Earth's mean radius `R = 6,371,008.8 m`. Scale varies across the map with latitude, so equal scale applies at the pane centers. Each information strip reads the GHSL name, reference year, population and area from the generated metadata. Density uses the source population divided by the source area, then rounds the result to a whole person per square kilometre.

Run the comparison controller tests with:

```sh
node --test tests/comparison.test.js
```

## Analysis workspace

Choose **Analysis** beside **Single City** and **Compare** to compare New York City, Paris and Chennai simultaneously. The transit mode filters apply to all three chart views, with Metro, commuter rail, bus, tram / light rail and ferry in a fixed order.

- **Modal composition** shows aligned 100% horizontal bars for mapped route length and station / boarding-point shares. Each percentage uses the available values for the selected modes in that city. Open **Shares and values** for an accessible table with the measured values and percentages.
- **Absolute metrics** compares mapped routes and lines, stations and boarding points, mapped distance, and boundary gateways. **Normalized metrics** uses the full GHSL population or area to show how distance and boarding provision vary with city size. **Shared scale** uses one zero-based axis across all cities and visible modes. **Scale by mode** keeps each city comparison on a common axis within its mode, so smaller networks remain readable.
- A **zero** is a known value. **Unavailable** means the source did not supply a usable value. Stripes and a **Partial** label identify reported values that cover an incomplete network. **Data coverage and snapshot dates** records the available sources and limitations.

Rail station counts use physical station IDs. Bus, tram and ferry boarding counts use the published stop IDs, which can represent opposite directions or separate operators at a shared facility. The charts use the existing snapshots, whose dates differ by mode. Length describes mapped service geometry. Mode totals can include shared right-of-way or interchanges in more than one mode. The compact analysis tray in Compare remains available for map-linked inspection.

## Network connectivity

Open **Analysis → Network connectivity**. The mode filters apply to both the comparison chart and the sampled transfer distribution. **Same-site and documented** uses shared boarding sites, published complexes, explicit GTFS transfer records and curated interchange references. **Include inferred walking · 250 m** adds two-way straight-line links between different boarding sites where the endpoints offer distinct routes. The toggle keeps the sampled origins and destinations fixed.

### Graph construction and counting

- **Boarding sites and rides.** The graph uses the pinned normalized rail networks and ordered bus, tram and ferry pattern exports. Physical rail aliases use their published physical station IDs. Surface sites use normalized feed-scoped IDs. Consecutive boarding calls on each retained pattern form directed ride edges. Same-ID and repeated consecutive calls collapse to one location. Boundary gateways and exterior boarding locations are excluded. A through ride may connect inside calls on either side of an exterior segment. Unknown calls in surface patterns break the ride, and the model does not connect stops from crossing lines on a map.
- **Transfer evidence.** Shared sites allow a change between services serving that point. NYC subway complexes, the seven curated New York rail interchanges, IDFM rail interchange zones and published directed GTFS links, and the named Chennai rail interchanges provide documented cross-site links. Same-site and documented interchange location counts group places connected by that evidence. An interchange must offer distinct routes. A multimodal interchange must offer distinct mode categories. The documented-only baseline cannot capture connections missing from these published relationships, especially surface and cross-mode ones.
- **Optional walking.** Inferred links use WGS84 ellipsoid distance at or below 250 m, with UTM used to shortlist candidates. Documented pairs and prohibited pairs cannot become inferred links. The distance is an analyst-selected scenario. Crossing a barrier or passing through a station entrance is outside the inference. Unique route-pair opportunities count each distinct pair once across shared sites and enabled cross-site links. Directed documented links and two-way inferred links are reported separately.
- **Components and sampled transfers.** Components use the undirected view of all enabled ride and transfer edges, with isolated boarding sites counted. The transfer search uses the order of each ride pattern. It starts and ends aboard a ride and permits at most one transfer link between rides. Each boarding after the first counts as one transfer, including reboarding a different pattern of the same route. A fixed seed selects up to 16 origins with up to 24 distinct destinations each for every city and mode selection. Distributions include unreachable pairs, and the median includes only reachable pairs. A weakly connected graph can still contain unreachable directed journeys under these rules.
- **Scope.** The topology combines all published patterns in the existing snapshots, including ordered calls for stop-only services such as Soir Brétigny. It does not require an overlapping timetable, model fare rules, enforce pickup/alighting restrictions beyond those retained by the pattern exports, or imply continuous service. Reported transfers describe this topology model and sample. They do not measure passenger travel time or operational reliability.

### Results across all included modes

| City | Transfer model | Boarding sites | Components | Largest component | Interchanges (multimodal) | Route pairs | Sample reached | Median transfers |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| New York, partial | Documented | 27,538 | 26 | 49.49% | 11,000 (5) | 7,711 | 76/384 | 5 |
| New York, partial | + 250 m | 27,538 | 1 | 100% | 11,000 (5) | 20,826 | 373/384 | 3 |
| Paris | Documented | 19,897 | 39 | 94.07% | 9,440 (27) | 8,038 | 350/384 | 5 |
| Paris | + 250 m | 19,897 | 1 | 100% | 9,440 (27) | 18,566 | 378/384 | 3 |
| Chennai, partial | Documented | 2,723 | 2 | 95.45% | 2,230 (3) | 170,218 | 337/384 | 1 |
| Chennai, partial | + 250 m | 2,723 | 1 | 100% | 2,230 (3) | 180,423 | 357/384 | 1 |

The documented model includes 244, 119 and 10 directional links between different boarding sites for New York, Paris and Chennai, respectively. The 250 m scenario adds 59,041, 40,976 and 1,568 two-way links, respectively. The New York bus and ferry footprints are partial. Chennai’s rail and bus use community-published patterns, and no operating tram or ferry was identified in scope. Paris’s Batobus contributes its published boarding order independently of dated timetable availability. Rail and surface patterns use different snapshots as documented in their source sections.

```sh
uv run --locked python data/extract_connectivity.py new-york paris chennai
```

The extractor reads the existing published transit files and records the SHA-256 of each input. Use `--output /path/to/exports` for a parallel rebuild. Outputs contain both transfer models and all mode selections. [New York connectivity](public/data/new-york/connectivity.json) · [Paris connectivity](public/data/paris/connectivity.json) · [Chennai connectivity](public/data/chennai/connectivity.json)

## Population proximity to transit

Choose **Analysis → Population proximity** to compare estimated residents, percentage of residents or percentage of urban-centre land within **400 m, 800 m or 1,000 m**. The combined row follows the mode filters and counts shared catchments once. Partial coverage is labeled and striped. Confirmed non-operation reports zero. Unavailable sources have no numeric value.

In **Single City** or **Compare**, turn on **Population overlay** to see 2025 population distribution in amber and all mapped transit catchments in cyan. Brighter amber shows more estimated residents per source cell. The straight-line catchment distance is shared between the Compare panes. The overlay uses all published boarding locations independently of which route layers are visible.

### Source and spatial method

- **Population.** European Commission JRC GHS-POP R2023A v1.0, 2025 modeled residents on the native 100 m World Mollweide grid (ESRI:54009). The existing GHS-UCDB R2024A v1.2 urban boundaries define the denominator. The clipped raster totals round to 14,197,659 residents in New York, 9,328,385 in Paris, and 11,466,400 in Chennai. [JRC GHS-POP release](https://human-settlement.emergency.copernicus.eu/ghs_pop2023.php)
- **Land.** JRC GHS-LAND R2022A v1.0 uses 2018 100 m land fractions on the same grid. Weighting by reported land within each cell excludes modeled water, including water inside the urban polygons. The land denominators are 2,778.21 km² in New York, 1,398.94 km² in Paris, and 974.46 km² in Chennai. [JRC GHS-LAND release](https://registry.opendata.aws/ghs-land/)
- **Boarding locations.** Rail uses published physical station coordinates, with shared station identities deduplicated. Bus, tram and ferry use published boarding points. Co-located points are collapsed and geographically distinct stops remain. Gateways and display-only interchange markers are excluded. Boarding locations must lie within the GHSL urban boundary, so stops outside it are absent even if their circles could reach residents inside it.
- **Distance and overlap.** Circles use local WGS84 UTM zones 18N, 31N and 44N for New York, Paris and Chennai. The extractor projects the catchments to the equal-area source grid, clips them with 20 m samples, and allocates population and land uniformly within each native 100 m cell. Each sample records the set of modes covering it. The combined total counts each matching sample once. A 10 m rerun changed population and land shares by at most 0.012 and 0.004 percentage points, respectively, across all cities, distances and mode selections.
- **Interpretation.** These straight-line estimates ignore street routing, station entrances, physical barriers and service levels. They do not measure walking time, service quality or accessibility for people with disabilities. Coverage reflects the published station and stop snapshots and does not require a departure at a particular time. New York bus and ferry coverage is partial. Chennai uses community-mapped bus and rail, with no operating public ferry or tram identified in scope. Batobus boarding points can contribute to proximity even though its dated timetable is unavailable.

| City | Distance | Estimated residents | Population | Land area |
| --- | ---: | ---: | ---: | ---: |
| New York, partial | 400 m | 12,519,779 | 88.18% | 64.04% |
| New York, partial | 800 m | 13,662,081 | 96.23% | 85.81% |
| New York, partial | 1,000 m | 13,874,013 | 97.72% | 90.77% |
| Paris | 400 m | 9,186,366 | 98.48% | 87.40% |
| Paris | 800 m | 9,323,157 | 99.94% | 98.47% |
| Paris | 1,000 m | 9,326,725 | 99.98% | 99.56% |
| Chennai, partial | 400 m | 8,862,382 | 77.29% | 55.23% |
| Chennai, partial | 800 m | 11,043,575 | 96.31% | 86.50% |
| Chennai, partial | 1,000 m | 11,265,950 | 98.25% | 92.77% |

The table above combines all mapped modes. The table below shows the percentage of residents within 800 m by mode. Shares overlap between modes.

| City | Metro | Commuter rail | Bus | Tram / light rail | Ferry |
| --- | ---: | ---: | ---: | ---: | ---: |
| New York | 42.95% | 15.44% | 95.80% † | 2.55% | 3.00% † |
| Paris | 39.89% | 38.15% | 99.94% | 27.72% | 1.95% |
| Chennai | 19.38% † | 21.03% † | 96.15% † | 0% | 0% |

† Partial coverage.

```sh
uv sync --locked
uv run --locked python data/extract_accessibility.py new-york paris chennai
```

The [raster manifest](data/cities/accessibility-sources.json) pins the official ZIPs and SHA-256 hashes for tiles R5_C12, R4_C19 and R8_C26. Downloads are cached in `data/.cache/accessibility/`. For offline work, `--snapshot` accepts a directory with all six pinned files. `--output` writes exports elsewhere, and `--sample-m 10` reruns the sensitivity check. Generated JSON records the denominators, disjoint mode masks and input provenance. Map PNGs show all mapped modes. [New York results](public/data/new-york/accessibility/analysis.json) · [Paris results](public/data/paris/accessibility/analysis.json) · [Chennai results](public/data/chennai/accessibility/analysis.json)

## Scheduled service frequency

Open **Analysis → Scheduled frequency** to compare timed trips, trips per 100,000 residents, median peak and off-peak headways, and daily service span. The route table lists the same fixed route and mode classifications used on the maps. Search the route name or operator for route-level metrics. Results describe published schedules and do not measure on-time performance, actual operations or rider wait times.

All snapshots are evaluated for **Wednesday, December 16, 2026**, a shared midweek service date within their GTFS calendars. Time bands are local to each agency’s service day. Peak covers **07:00–10:00 and 16:00–19:00**. Off-peak covers **10:00–16:00**. GTFS calendar additions and removals override the regular weekday calendar. A departure after midnight encoded as 24:00 or later belongs to that service day and appears with a `+1d` offset. Trips tied to the prior calendar day remain with that prior service day.

- **Departures.** Count each published trip once if there is a timed, regularly boardable stop inside GHSL with a later alighting call. Count directions separately. Trips that pass through or only terminate inside the boundary without boarding there contribute zero. The route catalog determines which services belong to the published network. Routes that only operate on another day do not enter that Wednesday's route table.
- **Headways.** Use the busiest in-boundary boarding stop for each route and direction. Compare ordered departures at that same stop, with both times inside each contiguous period. Route medians pool intervals across their directions. Mode medians pool those same intervals across routes and directions, so routes with more intervals contribute more observations. Headways describe representative boarding points. Short-turns and branches may differ elsewhere.
- **Span.** Take the earliest and latest eligible boarding times across the selected route or mode. A span can exceed 24 hours when early-morning scheduled service and after-midnight extensions coexist on the same service day. The interval can include gaps in service.
- **GTFS frequencies.** Exact frequency entries expand from the start time up to the exclusive end, with the stop-time offsets of their template. A headway-only window contributes nominal headway intervals and span bounds, without inferred departure times or trip counts. Its timed departure count is unavailable if there are no exact departures. The Chennai Metro archive includes Sunday-only headway templates. None is active on the reference Wednesday.
- **Normalization.** Divide covered timed trips by the same unrounded GHSL population as the infrastructure analysis, then multiply by 100,000.

| City | Mode | Timed departures | Per 100k | Peak / off-peak median (min) | Span (h) |
| --- | --- | ---: | ---: | ---: | ---: |
| New York | Metro | 8,498 | 59.86 | 6 / 7.5 | 28.02 |
| New York | Commuter rail | 2,995 | 21.10 | 8 / 20.5 | 26.43 |
| New York | Bus, partial | 73,416 | 517.10 | 10 / 12 | 30.13 |
| New York | Tram / light rail | 994 | 7.00 | 4 / 10 | 22.37 |
| New York | Ferry, partial | 433 | 3.05 | 17.5 / 44 | 23.83 |
| Paris | Metro | 11,860 | 127.14 | 2 / 3.33 | 19.89 |
| Paris | Commuter rail | 4,744 | 50.86 | 3 / 6 | 25.04 |
| Paris | Bus | 92,051 | 986.78 | 10 / 13 | 31.15 |
| Paris | Tram / light rail | 5,312 | 56.94 | 4.57 / 6 | 25.75 |
| Paris | Ferry | Unavailable | — | — | — |
| Chennai | Metro, partial | 893 | 7.79 | 6.5 / 7 | 19.15 |
| Chennai | Commuter rail, partial | 573 | 5.00 | 6 / 7 | 23.27 |
| Chennai | Bus, partial | 52,450 | 457.42 | 10 / 10 | 25.97 |
| Chennai | Tram / light rail | 0 | 0 | — | — |
| Chennai | Ferry | 0 | 0 | — | — |

New York uses the existing MTA, regional bus, NJ Transit, PATH and ferry archives. The bus snapshot omits some small carriers. The ferry snapshot omits the Trust for Governors Island and Liberty Landing. The pinned NY Waterway feed carries timed trips on only three mapped routes on December 16. Paris uses one pinned regional IDFM feed for metro, RER and Transilien, bus and tram. Batobus’s pinned route source provides only approximate intervals without a complete dated timetable, so its frequency metrics are unavailable.

Chennai uses the pinned India Metro and Chennai One GTFS conversions for Metro, MRTS, suburban rail and MTC buses. Their calendars and trip records are community-maintained and cannot establish every operator working on the selected date. The MTC archive uses a single recurring service calendar. Distinct trip IDs with identical stop times remain distinct published records, so the bus total remains qualified. Chennai has no operating tram or ferry in this project’s scope. [GTFS service-day and frequency rules](https://gtfs.org/documentation/schedule/reference/) · [Reclaim Chennai timetable provenance](https://github.com/reclaimchennai/ChennaiGTFS/blob/bd8fc2bf8bff4d58ba1ebc13e93939c8d1b59874/README.md) · [India Metro methodology](https://github.com/reclaimchennai/India_GTFS/tree/df2f27cbdbf68344bf1379c55a6de05aafd56feb) · [Batobus operator source](https://www.batobus.com/en/route)

```sh
uv run --locked python data/extract_frequency.py new-york paris chennai
```

The extractor verifies the existing archive hashes, reads the pinned cache when available and checks any downloaded archive against its hash. For an offline rebuild, use `--snapshot /path/to/archives` with the file names and source-group folders recorded in each output’s `feeds` array. Use `--output /path/to/exports` to keep reruns alongside the published files. [New York frequency record](public/data/new-york/frequency.json) · [Paris frequency record](public/data/paris/frequency.json) · [Chennai frequency record](public/data/chennai/frequency.json)

## Rail analysis

In **Compare**, open **Transit analysis** below the maps. Drag the horizontal grip or focus it and press the up and down arrow keys to resize the tray. **Overview** compares absolute totals, **Normalized metrics** compares concentrations and per-resident measures, and **Modal composition** compares the two rail modes. The normalized percentage difference is `(right − left) / left`. A zero left value has no percentage difference.

Hover or focus a horizontal composition segment to emphasize that mode on its city's map. Activate the segment to isolate the mode across both maps. **Clear mode isolation** restores the shared layer choices. The shared **Subway** and **Commuter rail** controls update all analytical tabs. Whole-city rail totals use both modes. A mode filter uses its citywide totals and the same whole-city denominators. Camera position, zoom, local route selection and other map layers do not affect the figures.

### Reproduce the rail metrics

```sh
uv run --locked python data/summarize_rail.py public/data/new-york public/data/paris public/data/chennai
uv run --locked python -m unittest discover -s data -q
```

The summary uses each city's committed `metadata.json`, `boundary.geojson`, and the normalized `network.json` and clipped `shapes.geojson` for each mode. The output `rail-analysis.json` records the SHA-256 of each input and retains the GHSL population and area values and their reference year. The analytical build only uses local files.

- **Urban denominators.** GHSL delineates urban centres on a common population and built-up-area basis across countries. Use the source area and unrounded population to calculate population density, then divide stations or mapped kilometres by area/100 or population/100,000. Normalization separates city size from geographic concentration and infrastructure per resident.
- **Lines.** Count normalized line IDs with at least one published geometry inside the urban centre. New York includes MTA scheduled route variants and Staten Island Railway under subway, and PATH under commuter rail. Paris counts published Métro, RER and Transilien lines; line grouping differs between operators.
- **Stations.** Count normalized physical station IDs covered by the boundary. New York uses official subway station and operator-scoped rail facility IDs. Paris uses official stop areas and merges RER and Transilien records that share a physical ID. A transfer complex can contain multiple station identities, and linked New York facilities with separate operator IDs can count individually. Directional stops, platforms, extra display markers and gateways are excluded.
- **Gateways.** Count unique normalized IDs for points where routes transition across the boundary, including holes. Nearby repeated crossings are grouped using the extraction pipeline's one-metre rule. A crossing is a boundary event and carries no station count. The archived NYC subway feed yielded two A-train crossings in the Jamaica Bay area.
- **Mapped route length.** Union the clipped service geometries for each scope and measure the result on the WGS84 ellipsoid. Exact coincident segments count once, including repeats in opposite directions. The combined scope unions both modes from geometry and unions their station, line and gateway IDs. Nearby alignments and segments drawn with slightly different coordinates may still count separately. Conversely, a shared shape can represent multiple tracks. These values measure mapped route geometry rather than inventoried track, and PATH geometry follows reconstructed official GIS centerlines.
- **Composition.** Length shares divide mode-specific mapped kilometres by the sum across shown modes. Station shares divide the mode's distinct physical station count by the sum of those mode counts. Shared features can contribute to both modes' denominators, so these sums can differ from combined totals.
- **Interpretation.** These rail metrics reflect static scheduled snapshots. Infrastructure density does not directly measure accessibility, ridership, service frequency or transportation quality.

### Published results

| GHSL urban centre | Reference year | Population (rounded) | km² | People/km² |
| --- | ---: | ---: | ---: | ---: |
| New York City | 2025 | 14,197,659 | 3,031 | 4,684.15 |
| Paris | 2025 | 9,328,385 | 1,421 | 6,564.66 |
| Chennai | 2025 | 11,466,400 | 1,052 | 10,899.62 |

| City | Scope | Lines | Physical stations | Gateways | Mapped route km |
| --- | --- | ---: | ---: | ---: | ---: |
| New York City | Subway | 29 | 493 | 2 | 392.02 |
| New York City | Commuter rail | 31 | 207 | 35 | 660.31 |
| New York City | Combined rail | 60 | 700 | 37 | 1,052.33 |
| Paris | Subway | 16 | 321 | 0 | 428.19 |
| Paris | Commuter rail | 14 | 238 | 87 | 1,302.79 |
| Paris | Combined rail | 30 | 559 | 87 | 1,730.99 |
| Chennai | Subway | 3 | 51 | 0 | 74.08 |
| Chennai | Commuter rail | 4 | 73 | 8 | 245.30 |
| Chennai | Combined rail | 7 | 124 | 8 | 319.38 |

| City | Scope | Stations / 100 km² | Stations / 100,000 residents | Mapped km / 100 km² | Mapped km / 100,000 residents |
| --- | --- | ---: | ---: | ---: | ---: |
| New York City | Subway | 16.27 | 3.47 | 12.93 | 2.76 |
| New York City | Commuter rail | 6.83 | 1.46 | 21.79 | 4.65 |
| New York City | Combined rail | 23.09 | 4.93 | 34.72 | 7.41 |
| Paris | Subway | 22.59 | 3.44 | 30.13 | 4.59 |
| Paris | Commuter rail | 16.75 | 2.55 | 91.68 | 13.97 |
| Paris | Combined rail | 39.34 | 5.99 | 121.81 | 18.56 |
| Chennai | Subway | 4.85 | 0.44 | 7.04 | 0.65 |
| Chennai | Commuter rail | 6.94 | 0.64 | 23.32 | 2.14 |
| Chennai | Combined rail | 11.79 | 1.08 | 30.36 | 2.79 |

[New York metrics](public/data/new-york/rail-analysis.json) · [Paris metrics](public/data/paris/rail-analysis.json) · [Chennai metrics](public/data/chennai/rail-analysis.json)

## Bus networks

Turn on **Buses** in Single City or in Compare’s shared layers. **Bus lines** searches route numbers, GTFS identifiers, names and operators independently in each pane. Choose a route to highlight its geometry and open its details. The service pattern picker shows GTFS stop order, including repeated calls and stops outside GHSL. The bus layer distinguishes regional alignments, neighborhood boarding markers, and street-level stop names. Selected routes show names from zoom 14. The full network shows names from zoom 15.5.

Bus lines share the application’s boundary gateway symbol. Click a gateway to see the routes associated with that crossing. Compare’s **Bus stops**, **Stop and station labels**, and **Gateways** controls apply to both panes. Single City has the corresponding bus controls inside **Bus lines**. Bus layers load on demand and are off when a map first opens.

In **Compare → Transit analysis → Bus network**, use **Totals** or **Normalized** to compare buses for the selected pair of cities. These figures cover the whole GHSL area represented in the published feeds for December 7–13, 2026. The existing Overview, Normalized metrics and Modal composition tabs cover rail.

```sh
uv run --locked python data/extract_bus.py new-york paris chennai
```

Use `--snapshot /path/to/archives` with the manifest filenames to rebuild offline. The manifest pins the download URLs and SHA-256 digests. Raw GTFS files are cached under `data/.cache/bus/`. Build outputs contain the route catalog, clipped route and boarding-point GeoJSON, gateway coordinates and associations, and source and metric metadata. The on-demand route detail files group ordered calls by source feed, shape, direction and headsign. Each pattern retains its source shape identifier and boarding sequence. [Bus source manifest](data/cities/bus-sources.json)

| GHSL urban centre | Mapped routes | Boarding points | Service patterns | Boundary gateways | Mapped route km |
| --- | ---: | ---: | ---: | ---: | ---: |
| New York | 632 | 26,756 | 4,832 | 319 | 8,381.73 |
| Paris | 1,040 | 18,787 | 3,970 | 547 | 7,651.04 |
| Chennai | 1,118 | 2,599 | 4,620 | 302 | 10,078.96 |

- **New York.** The mapped sources include MTA New York City Transit, MTA Bus Company, NJ Transit, Bee-Line, NICE, Suffolk County Transit and Hudson Rail Link. The audited Transport of Rockland, Hudson Link and CTtransit snapshots had no mapped shapes inside this GHSL extent in the reference week. Smaller services and private carriers without a verified included feed are outside the snapshot. [MTA developer data](https://www.mta.info/developers) · [NY bus data and audit](public/data/new-york/bus/analysis.json)
- **Paris.** IDFM regional GTFS covers the bus operators in the published feed. The Cœur d’Essonne route Soir Brétigny is searchable as a stop-only service. The feed has its calls, and the separately published OSM-based trace covers only about 31 m near the station. It is excluded from mapped-route totals. [IDFM data and license](https://transport.data.gouv.fr/datasets/reseau-urbain-et-interurbain-dile-de-france-mobilites) · [Paris bus data and audit](public/data/paris/bus/analysis.json)
- **Chennai.** The pinned Reclaim Chennai / Chennai One MTC community feed uses road matches derived from OpenStreetMap and is published under ODbL. Its service calendar is an aggregate and does not independently confirm every daily run. [Chennai bus data and audit](public/data/chennai/bus/analysis.json) · [Attribution and ODbL](public/data/chennai/bus/ATTRIBUTION.txt)

The extractor uses calendar rules and date exceptions to select trips operating at least once during the reference week. Bus routes use source IDs, so local and limited-stop services with distinct IDs can count separately. Identified demand-responsive routes and rail replacement routes flagged by GTFS type are excluded. A route is mapped when a published shape intersects the boundary. Boarding points count in-boundary GTFS stop IDs served by mapped routes. Opposite-direction stops and stops with separate operator IDs count independently. MTA IDs shared across feeds are joined when positions agree within 12 m. The snapshot kept 414 conflicting MTA Bus Company positions separately.

Gateways use the same transition detection and one-metre merge as rail. They come from ordered source alignments before clipping, so tangencies do not create gateways and repeated crossings retain separate source associations. A gateway is a boundary event and contributes zero to the boarding-point count.

The geometry audit checks ordered source vertices, segment length, boarding-point resolution, and nearest stop-to-shape distance in a local metric CRS. All published patterns have resolvable boarding points and unambiguous stop sequences. Stops more than 150 m from their associated shapes were found on one New York pattern, 21 Paris patterns and 445 Chennai patterns. Maximum offsets were 305.1 m, 189.5 m and 1,140.0 m respectively. These patterns remain visible with the source discrepancies recorded. The audit also counts backward nearest-point projections, which can occur on loops and overlapping segments. Stop order always comes from GTFS. Four Paris shapes contained segments longer than 3 km and remain traceable in the source audit. [GTFS Schedule Reference](https://gtfs.org/documentation/schedule/reference/)

Mapped route length unions exact overlaps from the original clipped shapes, then measures the result on WGS84. Different directions, road-matching discrepancies and nearby alignments can still inflate the length, particularly for Chennai. These figures describe mapped bus service geometry and should not be read as the length of distinct streets, dedicated bus lanes, or service frequency. Rendering uses simplified copies of the geometries. Normalized metrics use the whole GHSL urban population and area.

## Trams and ferries

In Single City, turn on **Trams** or **Ferries**. In Compare, enable the same modes in **Shared layers**. Each pane has an independent route picker with search, highlighting and ordered service patterns. Click a boarding point or gateway for serving routes. Stop markers appear at neighborhood zooms for trams and at regional zooms for ferries. In Compare, **Stations** controls tram and ferry stops alongside rail stations. **Stop and station labels** and **Gateways** apply to all modes.

The **Tram network** and **Ferry network** analysis tabs show totals and normalized values. **Normalized metrics** also offers both modes directly. The figures describe the December 14–20, 2026 service snapshot and use the full GHSL population and area. Confirmed non-operation displays zeroes. A mode with unresolved source coverage displays “Unavailable” in place of a metric. Partial coverage shows the measured subset and a coverage label.

| GHSL urban centre | Mode | Mapped routes | Boarding points | Service patterns | Gateways |
| --- | --- | ---: | ---: | ---: | ---: |
| New York | Tram / light rail | 2 | 42 | 46 | 0 |
| New York | Ferry, partial coverage | 20 | 40 | 111 | 101 |
| Paris | Tram / tram-train | 14 | 542 | 135 | 10 |
| Paris | Ferry | 1 | 9 | 1 | 0 |
| Chennai | Tram, no operating service | 0 | 0 | 0 | 0 |
| Chennai | Ferry, no operating service identified | 0 | 0 | 0 | 0 |

- **New York trams.** NJ Transit’s rail GTFS contributes Hudson–Bergen and Newark Light Rail. River LINE lies outside the urban centre. The Roosevelt Island Tramway is an aerial cableway and falls outside the tram/light-rail classification. [NJ Transit developer tools](https://www.njtransit.com/developer-tools) · [Light rail schedules](https://www.njtransit.com/light-rail-to)
- **New York ferries.** Official GTFS feeds contribute five NYC Ferry routes, Staten Island Ferry, 13 NY Waterway routes and one Seastreak route. Counts describe the verified operators and trips in this week. The separate Trust for Governors Island and Liberty Landing operations lack an included, verified alignment for this snapshot. The archived Trust GTFS covers 2019. Three Seastreak patterns retain their stop order after two source shapes were excluded for missing a scheduled boarding point by about 7 km. [NYC Ferry](https://www.ferry.nyc/developer-tools/) · [NYC DOT](https://data.cityofnewyork.us/d/b57i-ri22) · [NY Waterway feed](https://www.transit.land/data/feeds/f-dr7-nywaterway~rtt) · [Seastreak feed](https://www.transit.land/data/feeds/f-drk-seastreak) · [Trust feed archive](https://www.transit.land/data/feeds/f-governorsislandferry~ny~us)
- **Paris trams.** The pinned Île-de-France Mobilités GTFS supplies operating commercial T lines, including tram-train. T14 operates outside the GHSL mask. Airport people movers, aerial cableways and services without scheduled trips in the reference week are excluded. [IDFM GTFS and licence](https://transport.data.gouv.fr/datasets/reseau-urbain-et-interurbain-dile-de-france-mobilites) · [T14 operating corridor](https://www.iledefrance-mobilites.fr/actualites/ligne-p-devient-ligne-t14)
- **Paris ferries.** Batobus is an independently ticketed public Seine shuttle. Its operator publishes the nine-stop order and geographic alignment in its route page and map asset. The extractor reads those coordinates and publishes one loop pattern with no inferred trip count. Excursion-only cruises and the discontinued Voguéo service are outside the scope. [Batobus route](https://www.batobus.com/en/route)
- **Chennai.** The former street tram system is discontinued. Chennai Metro and suburban rail remain in their own modes. The proposed Buckingham Canal Water Metro was at feasibility stage, and the review found no regular public urban passenger ferry to include. [Chennai transport planning history](https://indiastaging.itdp.org/wp-content/uploads/2023/04/Chennai-BRT-Feasibility-Report.pdf) · [Water Metro feasibility tender](https://chennaimetrorail.org/nit-project/consultancy/)

Routes count source IDs with an alignment intersecting the GHSL boundary. Boarding points count operator-scoped source stop IDs inside the boundary on mapped routes. Directional platforms and separate operator IDs at shared piers can count individually. Route kilometres use the WGS84 length of the union of clipped source geometry, which removes exact shared segments. Nearby, separately digitized alignments can still count separately. The route lines follow source resolution. Some ferry feeds use sparse open-water vertices, and the exact GHSL mask can divide a water crossing into several pieces. The gateway convention records those boundary crossings separately from boarding points.

### Reproduce tram and ferry exports

```sh
uv sync --locked
uv run --locked python data/extract_surface.py new-york paris chennai
uv run --locked python -m unittest discover -s data -q
node --test tests/*.test.js
```

The [source manifest](data/cities/surface-sources.json) records URLs, retrieval dates, SHA-256 pins and coverage decisions. Raw downloads are cached in `data/.cache/surface/`; the shared IDFM snapshot is reused from `data/.cache/bus/`. If a live URL has rolled forward, use `--snapshot /path/to/pinned-files` with the original filenames and checksums, including both Batobus files. Use `--output /path/to/exports` to rebuild alongside the committed files. Each mode publishes a route catalog, clipped route and stop GeoJSON, gateway records, ordered pattern shards and an analysis JSON with the source audit.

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

The subway extractor clips shapes to the city’s versioned boundary and keeps those shapes linked to their service patterns. Commuter rail gateways identify genuine transitions across that boundary and retain parent geometry and route references separately from station identity.


## NYC subway snapshot

```sh
uv sync --locked
uv run --locked python data/extract_subway.py
uv run --locked python -m unittest discover -s data -v
```

The extractor uses the committed New York GHSL boundary by default. On the first run it downloads and caches the official MTA files in `data/.cache/mta/snapshots/`. Use `--refresh` to fetch updated sources or `--snapshot /path/to/snapshot` to rebuild offline from a specific cached folder. Each snapshot includes a `sources.json` with download URLs, retrieval timestamps, publisher versions or HTTP metadata, and SHA-256 digests. The endpoints roll forward, so keep the cached folder to reproduce the exact published snapshot. Use `--output` to validate a new snapshot before replacing the committed files.

| Source | Published snapshot |
| --- | --- |
| MTA Regular Subway GTFS | `gtfs_subway.zip`, feed version `20261028-fall-2026-pick-with-long-term-supplements`, 2026-11-01 through 2027-05-15 |
| MTA Subway Stations | `39hk-dx4f`, updated 2026-12-06 05:25 UTC |
| MTA Subway Stations and Complexes | `5f5g-n3cz`, updated 2026-12-06 05:31 UTC |
| MTA Colors | `3uhz-sej2`, updated 2026-11-13 16:07 UTC |

All four files were retrieved on 2026-12-06 at 22:20 UTC. The GTFS feed covers the regular schedule and some longer-term adjustments. Station popups show services with passenger calls anywhere in that snapshot, including limited and peak-direction trips. The Open Data daytime route lists are preserved separately. [MTA developer catalog](https://www.mta.info/developers) · [Stations](https://data.ny.gov/d/39hk-dx4f) · [Complexes](https://data.ny.gov/d/5f5g-n3cz) · [Colors](https://data.ny.gov/d/3uhz-sej2)

### Data and rendering

- `network.json` contains city-scoped networks, namespaced route IDs, directional GTFS stops, station and complex MRNs, scheduled station–route associations, and service patterns. A pattern groups trips with the same route, geometry, direction and ordered stop sequence. It records source shape IDs, headsigns and service IDs.
- `shapes.geojson` stores deduplicated geographic shapes referenced by those patterns. Reverse-direction and repeated coordinate sequences share a geometry. Shape coordinates come from GTFS and are clipped to the GHSL boundary.
- `routes.geojson` groups identical GTFS segments by their services for rendering. MapLibre offsets those lanes on screen. Nearby portions with different source vertices can still overlap, and the selector can isolate an individual service. These line geometries describe service coverage and carry no physical track-length measures.
- `stations.geojson` uses official complex coordinates for primary markers and adds constituent station markers at higher zoom. Three physical station MRNs have two official GTFS parents each. The model retains both parents and groups them under the official MRN.

### Validation

The 20,310 trips and 562,943 stop-time rows produce 220 service patterns. All 261 source shape IDs are represented by 105 unique shapes. Seven were trimmed by the boundary. The map draws 104 styled route features across 29 services, including 28 New York City Subway routes and one Staten Island Railway route. All 1,488 GTFS stops resolve through the official parents to 493 physical stations, including 472 subway stations and 21 Staten Island Railway stations. All 493 are within the GHSL boundary. The 445 complex records include 32 multi-station complexes. Map output contains 445 primary markers and 80 constituent markers.

The extractor verified station and complex membership, matched all route colors against both GTFS and MTA Colors, and checked clipped geometries. Browser validation covered the five requested interchanges, route and layer controls, station clicks, zoom and pan. The table lists the scheduled route identifiers shown in those station panels. The app uses the S bullet for the 42 St Shuttle (`GS`) and diamond bullets for express route IDs ending in `X`.

| Official complex | MRN | Scheduled routes |
| --- | --- | --- |
| Times Sq-42 St/Port Authority Bus Terminal | 611 | 1, 2, 3, 7, 7X, A, C, E, GS, N, Q, R, W |
| Atlantic Av-Barclays Ctr | 617 | 2, 3, 4, 5, B, D, N, Q, R, W |
| Broadway Junction | 621 | A, C, J, L, Z |
| Jackson Hts-Roosevelt Av/74 St-Broadway | 616 | 7, 7X, E, F, FX, M, R |
| Coney Island-Stillwell Av | 58 | D, F, FX, N, Q |

For example, the regular GTFS snapshot includes five weekday W trips at Atlantic Av–Barclays Ctr even though W is absent from the complexes dataset's daytime list. The data also retains the A service's Lefferts Boulevard, Far Rockaway, and Rockaway Park branches and the F’s different routings. [Full source and validation metadata](public/data/new-york/subway/metadata.json)


## New York commuter rail snapshot

```sh
uv sync --locked
uv run --locked python data/extract_commuter_rail.py
uv run --locked python -m unittest discover -s data -v
npm run check
npm run build
```

The extractor uses the existing New York GHSL boundary (`8099`) and subway complex identifiers. It caches official inputs under `data/.cache/commuter-rail/snapshots/`. Use `--refresh` for new official files, `--snapshot /path/to/snapshot` for an offline rebuild, and `--output /path/to/directory` to review a new export separately. Keep the snapshot folder when an exact future rebuild is needed. The web app loads the clipped render layers and metadata, while the separate shape and normalized relationship files are available for subsequent analysis.

### Official inputs

All sources were retrieved on 2026-12-06 at about 22:55 UTC. The metadata records exact retrieval timestamps, URLs, version or archive identifiers, HTTP metadata, and full SHA-256 digests. Three feeds omit a publisher version field. Their immutable identifiers are the archive digests.

| Source | Publisher version or archive ID prefix | Service dates |
| --- | --- | --- |
| [Long Island Rail Road GTFS](https://rrgtfsfeeds.s3.amazonaws.com/gtfslirr.zip) | `GO203_26` | 2026-11-30 to 2027-02-28 |
| [Metro-North Railroad GTFS](https://rrgtfsfeeds.s3.amazonaws.com/gtfsmnr.zip) | SHA-256 `eb0128cb3d6e` | 2026-11-30 to 2027-05-23 |
| [NJ Transit Rail GTFS](https://www.njtransit.com/rail_data.zip) | SHA-256 `3ed516914746` | 2026-12-02 to 2027-05-30 |
| [Port Authority PATH GTFS](https://www.panynj.gov/content/dam/path/gtfs/PATH_GTFS.zip) | SHA-256 `fd608cf41165` | 2026-11-19 to 2027-01-01 |

MTA station records supplement GTFS by official station code. The rail station table was last updated on December 6, 2026. The MTA Colors table was last updated on November 13, 2026. Route colors come from each official feed, with MTA Colors used when a feed color is unavailable. All published routes have official colors. For a future missing color, the fallback palette is LIRR `#56A6D8`, Metro-North `#42B89A`, NJ Transit `#B68CE3`, and PATH `#EF695F`. The metadata keeps the difference between the New Haven GTFS color (`#EE0034`) and its MTA Colors entry (`#E00034`). [MTA developer catalog](https://www.mta.info/developers) · [MTA Rail Stations](https://data.ny.gov/d/wxmd-5cpm) · [MTA Colors](https://data.ny.gov/d/3uhz-sej2)

### Network and boundary validation

| Network | Lines | Physical stations | Service patterns | Clipped geometries | Gateways |
| --- | ---: | ---: | ---: | ---: | ---: |
| Long Island Rail Road | 11 | 83 | 445 | 72 | 14 |
| Metro-North Railroad | 5 | 33 | 297 | 26 | 7 |
| NJ Transit commuter rail | 10 | 78 | 345 | 253 | 14 |
| PATH | 5 | 13 | 15 | 5 | 0 |
| **Total** | **31** | **207** | **1,102** | **356** | **35** |

Interchange groups these four networks in its commuter rail category. PATH retains its rapid transit classification and GTFS route type 1. The other networks retain GTFS rail type 2. The NJ Transit archive also contains three light-rail lines, which are filtered by route type. Metro-North marks 2,066 replacement bus trips in stop-time notes. Those trips are excluded. The Port Jervis and Pascack Valley services are represented once under their operator NJ Transit, with Metro-North recorded as a partner. NJ Transit feed variants with separately coded Montclair-Boonton or North Jersey Coast entries retain their source IDs under the respective official line names. [MTA Port Jervis schedule](https://www.mta.info/schedules/metro-north/port-jervis) · [NJ Transit service descriptions](https://www.njtransit.com/getting-new-york-train)

Geometries are deduplicated by ordered coordinates in both directions. Metro-North's source shapes cover full lines, so the extractor trims each to its first and last passenger calls before clipping. PATH's GTFS has blank trip shape IDs and no `shapes.txt`. Its five service lines follow the official NJ Transit GIS centerlines between successive scheduled PATH places. The reconstruction uses a sub-decimetre junction grid and projects station locations onto the lines for routing. Published stations retain their GTFS coordinates. The largest station-to-centerline projection was 114.1 m. The GIS layer was last edited in 2022 and represents centerlines, so precise platform tracks and direction-specific track use are unresolved. [Port Authority schedules and maps](https://www.panynj.gov/path/en/schedules-maps.html) · [NJ Transit PATH centerline layer](https://services.arcgis.com/HggmsDF7UJsNN1FK/arcgis/rest/services/NJRailRoadNetworkOpenData/FeatureServer/7)

The Meadowlands Rail Line GTFS shapes have only two or three points. The extractor replaces those sparse shapes with the official NJ Transit rail centerlines along the scheduled Hoboken–Secaucus–Meadowlands itinerary. The largest Meadowlands station-to-centerline projection was 13.7 m. [NJ Transit rail centerline layer](https://services.arcgis.com/HggmsDF7UJsNN1FK/arcgis/rest/services/NJRailRoadNetworkOpenData/FeatureServer/10)

The exporter retains in-bound physical stations. Directional PATH platforms map to the publisher's `place_*` rows by matching the exact official name and position. Secaucus Upper and Lower are retained as source stops under one physical station. Seven documented interchange relationships link station identities, including links to existing subway complexes. They use official facility documentation with explicit member IDs. Nearby stations retain separate identities.

The 35 gateway points hold 693 route and parent-geometry crossing associations. The algorithm keeps repeated transitions through multipart geometry and holes, ignores tangencies, and places a transition adjacent to a boundary-following section at its inside-facing end. Transitions within one metre share a marker with all source associations retained. Some outside sections re-enter the boundary, so external stop names are context from source patterns. Gateways are kept outside station counts. Static schedules provide service patterns and carry no physical track-length measure.

Browser validation covered Penn Station, both Grand Central facilities, Jamaica, Atlantic Terminal, Newark Penn, Secaucus, Hoboken Terminal, Journal Square, World Trade Center, Yonkers and Hicksville. The map was also checked with every rail network toggled independently, an individual line selected, and several gateways from the same repeatedly crossing LIRR shape. [Full provenance and network counts](public/data/new-york/commuter-rail/metadata.json)


## Paris snapshot

Use the **City** selector in the title bar to switch to Paris. Each city opens with its own central camera, overlays and selections.

```sh
uv sync --locked
uv run --locked python data/extract_boundary.py --city data/cities/paris.json
uv run --locked python data/extract_paris.py
uv run --locked python -m unittest discover -s data -v
npm run check
npm run build
```

The transit extractor caches the GTFS archive and IDFM reference tables under `data/.cache/paris-transit/snapshots/`. Use `--refresh` for new data, `--snapshot /path/to/snapshot` for an exact offline rebuild, or `--output /path/to/directory` to compare an export without replacing the published city files. The Metro and commuter rail directories use the same route, station, geometry and gateway structures as New York. Their normalized files also retain the links between the two Paris categories.

### Boundary and provenance

Paris is `ID_UC_G0 = 2878`, feature `fid = 508`, in the fixed 2025 European subset of **GHS-UCDB R2024A v1.2**. The source MultiPolygon was valid with one part and no interior rings. It covers the Notre-Dame reference point and the official centroid at **2.35719317° E, 48.84756942° N**. The area is **1,421 km²** and the official population estimate is **9,328,384.716**. The WGS84 extent is **2.06005403° E to 2.68131785° E** and **48.55196629° N to 49.05353549° N**. The exporter preserved the source geometry and reprojected it from World Mollweide, ESRI:54009. [GHSL downloads](https://human-settlement.emergency.copernicus.eu/download.php?ds=ucdb) · [Paris boundary metadata](public/data/paris/metadata.json)

The official regional GTFS snapshot was retrieved December 6, 2026 at 23:27 UTC and covers December 3, 2026 through January 4, 2027. It carries no publisher feed version. The pinned archive SHA-256 begins `83a4778ca8e1`. The pipeline also acquired the official line registry, reference stops, stop areas and interchange zones. Full SHA-256 digests, download URLs, timestamps and publisher revisions are in the transit metadata. IDFM publishes the GTFS under Licence Mobilité, the line registry under French ODbL, and the stop reference tables under Licence Ouverte v2.0. Published overlays are filtered and clipped derivatives attributed to Île-de-France Mobilités. [Static GTFS download](https://eu.ftp.opendatasoft.com/stif/GTFS/IDFM-gtfs.zip) · [Official catalog](https://transport.data.gouv.fr/datasets/reseau-urbain-et-interurbain-dile-de-france-mobilites) · [IDFM licenses](https://prim.iledefrance-mobilites.fr/fr/licences)

### Network counts and processing

| Network | Lines | Physical station memberships | Service patterns | Clipped geometries | Gateways |
| --- | ---: | ---: | ---: | ---: | ---: |
| Paris Métro | 16 | 321 | 133 | 132 | 0 |
| RER | 5 | 181 | 398 | 252 | 56 |
| Transilien | 9 | 82 | 214 | 97 | 39 |
| **Total** | **30** | **559 unique stop areas** | **745** | **481** | **87 unique gateways** |

IDFM commercial line identifiers join to GTFS route IDs. The line registry identifies Métro by mode and distinguishes RER and Transilien by the official network field. All 30 scheduled lines in those networks are present, including Transilien V. The registry lists future Métro lines 15 and 18 but the selected feed contains no scheduled service on them. Route badges use the published identifiers and colors, with the Métro 3B and 7B badges displayed as 3bis and 7bis. All published colors match GTFS. Trips for excluded modes are filtered before the stop-time stream is processed. [IDFM line registry](https://data.iledefrance-mobilites.fr/explore/dataset/referentiel-des-lignes/)

All 96,385 selected trips have official GTFS shapes. Ordered shape coordinates deduplicate exact repetitions in either direction, while stop order and trip variants remain in the service patterns. Stops resolve through IDFM stop areas. All 25 stop areas shared by RER and Transilien have one physical identity and one map marker with both sets of serving lines. The 538 official interchange zones include 43 with multiple network-station memberships. The pipeline also retains 139 directed GTFS transfer links, covering connections across separate zones such as Châtelet and Châtelet–Les Halles. [IDFM stop and interchange reference](https://data.iledefrance-mobilites.fr/explore/dataset/referentiel-arret-tc-idf/) · [IDFM documented transfers](https://www.iledefrance-mobilites.fr/correspondance-voie-publique)

Only in-boundary stations and clipped rail shapes are published. The 87 gateway markers preserve 381 route and parent-shape crossing associations, including repeated crossings and eight markers shared by RER and Transilien. Counts describe schedule coverage. Shared corridors can overlap on screen, and selecting a line highlights its geometry. Published stop-area points can sit away from an individual track or platform at large terminals. The static snapshot includes scheduled service variants and does not model turn-by-turn passenger access.

Browser checks covered Châtelet–Les Halles, Gare du Nord, Gare de Lyon, Gare Saint-Lazare, Montparnasse, La Défense, Nation, Saint-Denis Pleyel and Saint-Michel–Notre-Dame, plus a live New York → Paris → New York switch. [Métro provenance](public/data/paris/subway/metadata.json) · [Commuter rail provenance](public/data/paris/commuter-rail/metadata.json)


## Chennai snapshot

```sh
uv sync --locked
uv run --locked python data/extract_boundary.py --city data/cities/chennai.json
uv run --locked python data/extract_chennai.py
uv run --locked python data/summarize_rail.py public/data/chennai
```

Use `--snapshot /path/to/zips` to rebuild Chennai transit offline from ZIPs with the filenames and SHA-256 digests in the source manifest. The default command caches the two pinned feeds locally. [Source manifest](data/cities/chennai-rail-sources.json) · [Rail and boundary attribution](public/data/chennai/ATTRIBUTION.txt)

The official GHS-UCDB R2024A v1.2 Central and Southern Asia archive identifies Chennai as record **10300**. Its 2025 urban centre covers **1,052 km²** with a modelled population of **11,466,400.34**. Its WGS84 bounds are **79.98466–80.35341° E, 12.74608–13.27704° N**. The published geometry has one polygon and zero interior rings. It passed source and export validation without repair. [Chennai boundary metadata](public/data/chennai/metadata.json)

- **Metro.** The December 7 India Metro feed provides OpenStreetMap-derived geometry for Blue, Green and the operating Yellow Line. The Yellow service calls at 11 stops between Poonamallee Bypass and Vadapalani. Open lines can pass future station sites without counting those sites as boarding stops. [CMRL current snapshot timetable](https://chennaimetrorail.org/wp-content/uploads/2026/11/First-and-last-train-timings_terminal_w.e.f.-24.11.2026.pdf) · [India Metro feed](https://github.com/reclaimchennai/India_GTFS)
- **Suburban rail.** The pinned Reclaim Chennai feed provides track-matched geometry for the North, West and South corridors. Train-number families assign individual services to corridors while preserving their patterns, including cross-corridor runs. The standalone Arakkonam–Chengalpattu services in the 44 series stay outside the GHSL boundary. The snapshot does not establish coverage of every subsequent schedule change or working. [Suburban timetable](https://sr.indianrailways.gov.in/offerings/schemes-and-services/preview/757) · [Reclaim Chennai feed methodology](https://github.com/reclaimchennai/ChennaiGTFS/blob/bd8fc2bf8bff4d58ba1ebc13e93939c8d1b59874/README.md)
- **MRTS.** The separately validated India Metro patterns replace the overlapping 41-series suburban feed entries. They include the Chennai Beach–St. Thomas Mount extension through Puzhuthivakkam and count 20 stations. Southern Railway station codes deduplicate shared facilities between MRTS and the suburban lines. Metro and railway station IDs stay separate at interchanges. [Southern Railway MRTS extension notice](https://sr.indianrailways.gov.in/sr-view/HQ/Head%20Quarter/1773409244655-No.PUB-MAS-2026-03-11.pdf)
- **Geometry checks.** The extractor checks that boarding stations project in order to the rail lines using UTM zone 44N. Suburban source sites were at most 115.96 m from the line in the checked patterns. Mapped route kilometres include distinct nearby alignments where the snapshot geometry cannot resolve shared tracks. The eight boundary gateways count mapped crossings, so parallel alignments more than a metre apart can produce separate gateways. The frequency workspace uses those pinned feeds to calculate scheduled service aggregates. [Metro metadata](public/data/chennai/subway/metadata.json) · [Suburban and MRTS metadata](public/data/chennai/commuter-rail/metadata.json)
