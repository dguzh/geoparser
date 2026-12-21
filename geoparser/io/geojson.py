"""
Export of documents for maps.
"""

import typing as t

from shapely import force_2d
from shapely.geometry import mapping

from geoparser.document import Document, check_documents
from geoparser.gazetteer.projection import to_wgs84
from geoparser.io.records import create_record


def to_geojson(documents: t.Iterable[Document]) -> t.Dict[str, t.Any]:
    """
    Convert documents to a GeoJSON feature collection.

    There is one GeoJSON feature per resolved toponym, so a place that is
    mentioned several times occurs several times. Its properties are the columns
    of ``to_records()``. Coordinates are longitude and latitude in WGS84, as
    GeoJSON requires, whatever the coordinate reference system of the gazetteer.
    The geometry is null if the gazetteer records none.

    Args:
        documents: The documents

    Returns:
        Dictionary that can be written with ``json.dump()``

    Raises:
        TypeError: If a single document is passed instead of several
    """
    check_documents(documents)
    return {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "geometry": _convert_geometry(feature),
                "properties": create_record(index, toponym, feature),
            }
            for index, document in enumerate(documents)
            for toponym, feature in document
            if feature
        ],
    }


def _convert_geometry(feature) -> t.Optional[t.Dict[str, t.Any]]:
    """Convert the geometry of a feature to GeoJSON."""
    if feature.geometry is None:
        return None
    return mapping(to_wgs84(force_2d(feature.geometry), feature.crs))
