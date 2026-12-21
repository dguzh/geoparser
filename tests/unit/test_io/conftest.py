"""
Fixtures for the I/O tests.
"""

import pytest
from shapely.geometry import Point, Polygon

from geoparser import Document, Feature, Toponym


@pytest.fixture
def documents(make_artifact):
    """Documents with a point, an area, an entry without geometry and no entry."""
    make_artifact(
        features=[
            {
                "identifier": "1",
                "data": {"name": "Paris", "population": 2100000},
                "geometry": Point(2.35, 48.85).wkb,
            },
            {
                "identifier": "2",
                "data": {"name": "Zürich"},
                "geometry": Polygon([(8, 47, 5), (9, 47, 5), (9, 48, 5)]).wkb,
            },
            {"identifier": "3", "data": {"name": "Bern"}},
        ]
    )
    return [
        Document(
            "Paris\r\nand Zürich",
            [Toponym("Paris", 0, 5, {"label": "GPE"}), Toponym("Zürich", 11, 17)],
            [Feature("testgaz", "1", {"score": 0.7}), Feature("testgaz", "2")],
        ),
        Document("Nothing here."),
        Document(
            "Bern and Atlantis",
            [Toponym("Bern", 0, 4), Toponym("Atlantis", 9, 17)],
            [Feature("testgaz", "3"), Feature("testgaz", None, {"reason": "sunk"})],
        ),
    ]
