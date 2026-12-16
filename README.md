# QGIS Plugin: GMW Colour Layers

QGIS plugin that colours a set of layers from a colour table, for example the
Global Mangrove Watch (GMW) annual gain and loss time series. It works with QGIS 3
(3.28 or later) and QGIS 4.

## Use

1. Open **Plugins > GMW Colour Layers > GMW Layer Colour**.
2. Select the layers to colour (click, then shift-click to select a range, or
   cmd/ctrl-click to add single layers).
3. Optionally sort the selected layers by the year in their names (**Sort Gain**
   puts the earliest year first, **Sort Loss** the latest).
4. Choose a colour table: **GMW gain (1985-2025)** or **GMW loss (1985-2025)**,
   which are built in, or **From a JSON file...** to load your own.
5. Click **Run**.

## Colour tables

A colour table is a JSON object that maps years, or other text found in layer names,
to hex colours:

```json
{
    "1960": "#081d58",
    "1961": "#0c2060"
}
```

Years from 1960 to 2040 are supported. A layer's year is the first year from 1960 to
2040 in its name (the year used for sorting), and a year key matches only that year.
Other keys match any layer whose name contains them; when several keys match, the
longest wins. Layers that match no key are left unchanged.

Vector layers get a single fill colour with no outline; raster layers get a paletted
renderer that colours the value 1. The built-in tables are the v2 GMW v4 gain and
loss tables; more tables are in [colour_luts](colour_luts).

## Building the plugin package

From the `gmw_colour_layers` folder, `make package` writes
`dist/gmw_colour_layers-<version>.zip` for upload to
[plugins.qgis.org](https://plugins.qgis.org), and `make deploy` installs the plugin
into your QGIS profile for testing.

## Licence

Apache License 2.0; see [LICENSE](LICENSE).
