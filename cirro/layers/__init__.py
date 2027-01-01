"""Map layers from DWD's GeoServer (docs/map-layers.md).

The requests themselves are in `cirro.geoserver`. GTK-free parts: the
catalogue, the image cache, map geometry, legends and tap values. GTK
parts: one view per shown layer, the manager that owns them, the picker
and the legend widget."""
