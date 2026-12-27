"""
Conversion of geometries between coordinate reference systems.
"""

from functools import lru_cache

import shapely
from pyproj import Transformer
from shapely.geometry.base import BaseGeometry

WGS84 = "EPSG:4326"


@lru_cache(maxsize=None)
def _transformer(crs: str) -> Transformer:
    """Return the transformation from a coordinate reference system to WGS84."""
    return Transformer.from_crs(crs, WGS84, always_xy=True)


def to_wgs84(geometry: BaseGeometry, crs: str) -> BaseGeometry:
    """
    Convert a geometry to longitude and latitude in WGS84.

    Args:
        geometry: The geometry, with x pointing east and y north
        crs: Its coordinate reference system, as in ``Feature.crs``

    Returns:
        The converted geometry
    """
    if crs == WGS84:
        return geometry
    return shapely.transform(geometry, _transformer(crs).transform, interleaved=False)
