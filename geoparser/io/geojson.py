"""
Export of documents for maps.
"""

import math
import typing as t
from pathlib import Path

from shapely import force_2d
from shapely.geometry import mapping

from geoparser.gazetteer.feature import EntryNotFoundError, Feature
from geoparser.gazetteer.projection import to_wgs84
from geoparser.io.dataframe import create_rows
from geoparser.io.documents import Documents, PathLike, dump_json


def to_geojson(documents: Documents, path: PathLike) -> None:
    """
    Write the resolved toponyms of documents to a GeoJSON file.

    There is one GeoJSON feature per resolved toponym, so a place that is
    mentioned several times occurs several times. Its properties are the columns
    of ``to_dataframe()``. Coordinates are longitude and latitude in WGS84, as
    GeoJSON requires, whatever the coordinate reference system of the gazetteer.
    The geometry is null if the gazetteer records none.

    Args:
        documents: One or more documents
        path: Path of the file, conventionally ending in ``.geojson``. An
            existing file is replaced, and its folder is created if it does not
            exist.

    Warns:
        UserWarning: If the installed gazetteer does not have an entry that the
            documents refer to. What it would record is left out.

    Raises:
        TypeError: If something else than documents is passed
        ValueError: If a gazetteer the documents refer to is not installed
    """
    collection = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "geometry": _convert_geometry(feature),
                "properties": {key: _convert_value(row[key]) for key in row},
            }
            for feature, row in create_rows(documents)
            if feature
        ],
    }
    # Converted before the file is opened, so that an error leaves it as it is
    content = dump_json(collection)
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as file:
        file.write(content)


def _convert_geometry(feature: Feature) -> t.Optional[t.Dict[str, t.Any]]:
    """Convert the geometry of a feature to GeoJSON."""
    try:
        geometry = feature.geometry
    except EntryNotFoundError:
        return None
    if geometry is None:
        return None
    return mapping(to_wgs84(force_2d(geometry), feature.crs))


def _convert_value(value: t.Any) -> t.Any:
    """Replace the numbers a gazetteer may hold but JSON does not have."""
    if hasattr(value, "tolist"):
        value = value.tolist()
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value
