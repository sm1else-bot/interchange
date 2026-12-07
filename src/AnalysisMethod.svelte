<details class="analysis-method">
  <summary>Methodology and limitations</summary>
  <dl>
    <div><dt>Urban centres</dt><dd>GHSL uses a common population and built-up-area framework across countries. Municipal limits would describe different administrative units.</dd></div>
    <div><dt>Normalized metrics</dt><dd>Area measures geographic concentration. Population measures infrastructure relative to the number of residents. Both use whole-urban-centre GHSL totals.</dd></div>
    <div><dt>Stations and lines</dt><dd>Station records are deduplicated by normalized physical ID. New York uses official subway station IDs and rail facility IDs scoped to their operator. Paris uses official stop areas and merges RER and Transilien records sharing an area. Transfer complexes can contain several physical station identities. A line counts once when it has mapped geometry inside GHSL.</dd></div>
    <div><dt>Mapped route length</dt><dd>Clipped service geometries are unioned to remove exact overlaps and measured geodesically on WGS84. Close alignments and differently digitized segments can remain. The data do not resolve physical track kilometres, and a shared route alignment can represent multiple tracks.</dd></div>
    <div><dt>Gateways</dt><dd>Gateways mark transitions across the GHSL edge, including holes. Repeated crossings near the same point are grouped. Gateways contribute zero to the station count.</dd></div>
    <div><dt>Coverage</dt><dd>This is a rail-only comparison of scheduled snapshots. In this study, New York commuter rail includes PATH and subway includes Staten Island Railway. Paris includes Métro, RER and Transilien. Chennai includes Metro, Southern Railway suburban and MRTS. Agencies group lines and service variants differently. Chennai groups suburban train numbers into corridors and uses community-mapped, OpenStreetMap-derived geometry. New York PATH alignments were reconstructed from official centerlines.</dd></div>
    <div><dt>Interpretation</dt><dd>Infrastructure density does not directly measure accessibility, ridership, service frequency or transportation quality.</dd></div>
  </dl>
</details>
