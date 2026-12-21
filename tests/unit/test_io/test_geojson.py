"""
Unit tests for geoparser/io/geojson.py
"""

import json

import pytest
from shapely.geometry import Point

from geoparser import Document, Feature, Toponym, io


@pytest.mark.unit
class TestToGeojson:
    """Test to_geojson()."""

    def test_one_feature_per_resolved_toponym(self, documents):
        """Toponyms without an entry are not on the map."""
        collection = io.to_geojson(documents)

        assert collection["type"] == "FeatureCollection"
        assert [f["type"] for f in collection["features"]] == ["Feature"] * 3
        names = [f["properties"]["toponym.text"] for f in collection["features"]]
        assert names == ["Paris", "Zürich", "Bern"]

    def test_properties_are_the_columns_of_the_table(self, documents):
        """Both exports use the same names."""
        features = io.to_geojson(documents)["features"]

        assert [f["properties"] for f in features] == io.to_records(documents)[:3]

    def test_geometries(self, documents):
        """Any type of geometry is exported, without elevation."""
        point, area, none = (
            json.loads(json.dumps(feature["geometry"]))
            for feature in io.to_geojson(documents)["features"]
        )

        assert point == {"type": "Point", "coordinates": [2.35, 48.85]}
        assert area["type"] == "Polygon"
        assert area["coordinates"][0][0] == [8, 47]
        assert none is None

    def test_coordinates_are_converted(self, make_artifact):
        """The old observatory in Bern is the origin of the Swiss coordinates."""
        make_artifact(
            crs="EPSG:2056",
            features=[{"identifier": "1", "geometry": Point(2600000, 1200000).wkb}],
        )
        document = Document("Bern", [Toponym("Bern", 0, 4)], [Feature("testgaz", "1")])

        (feature,) = io.to_geojson([document])["features"]

        assert feature["geometry"]["coordinates"] == pytest.approx(
            (7.4386, 46.9511), abs=1e-3
        )

    def test_rejects_a_single_document(self, documents):
        """parse() returns a single document for a single text."""
        with pytest.raises(TypeError, match="Pass it in a list"):
            io.to_geojson(documents[0])
