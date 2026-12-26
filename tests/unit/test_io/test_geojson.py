"""
Unit tests for geoparser/io/geojson.py
"""

import json

import numpy as np
import pytest
from shapely.geometry import Point

from geoparser import Document, Feature, Toponym
from geoparser.io import to_dataframe, to_geojson


@pytest.fixture
def path(tmp_path):
    """Path of a file that does not exist yet."""
    return tmp_path / "places.geojson"


def export(documents, path):
    """Export documents and read the file back as other programs do."""
    to_geojson(documents, path)
    return json.loads(path.read_text(encoding="utf-8"), parse_constant=pytest.fail)


@pytest.mark.unit
class TestToGeojson:
    """Test to_geojson()."""

    def test_one_feature_per_resolved_toponym(self, documents, path):
        """Toponyms without an entry are not on the map."""
        collection = export(documents, path)

        assert collection["type"] == "FeatureCollection"
        assert [f["type"] for f in collection["features"]] == ["Feature"] * 3
        names = [f["properties"]["toponym.text"] for f in collection["features"]]
        assert names == ["Paris", "Zürich", "Bern"]

    def test_properties_are_the_columns_of_the_table(self, documents, path):
        """Both exports use the same names."""
        features = export(documents, path)["features"]

        rows = to_dataframe(documents).iloc[:3]
        assert [f["properties"] for f in features] == [
            row.dropna().to_dict() for _, row in rows.iterrows()
        ]

    def test_geometries(self, documents, path):
        """Any type of geometry is exported, without elevation."""
        point, area, none = (
            feature["geometry"] for feature in export(documents, path)["features"]
        )

        assert point == {"type": "Point", "coordinates": [2.35, 48.85]}
        assert area["type"] == "Polygon"
        assert area["coordinates"][0][0] == [8, 47]
        assert none is None

    def test_coordinates_are_converted(self, make_artifact, path):
        """The old observatory in Bern is the origin of the Swiss coordinates."""
        make_artifact(
            crs="EPSG:2056",
            features=[{"identifier": "1", "geometry": Point(2600000, 1200000).wkb}],
        )
        document = Document("Bern", [(Toponym("Bern", 0, 4), Feature("testgaz", "1"))])

        (feature,) = export(document, path)["features"]

        assert feature["geometry"]["coordinates"] == pytest.approx(
            (7.4386, 46.9511), abs=1e-3
        )

    def test_numbers_json_does_not_have_are_empty(self, make_artifact, path):
        """A gazetteer can hold NaN, but a valid GeoJSON file cannot."""
        make_artifact(
            features=[{"identifier": "1", "data": {"area": float("nan"), "level": 1.5}}]
        )
        document = Document("Bern", [(Toponym("Bern", 0, 4), Feature("testgaz", "1"))])

        (feature,) = export(document, path)["features"]

        assert feature["properties"]["feature.data.area"] is None
        assert feature["properties"]["feature.data.level"] == 1.5

    def test_converts_numbers_from_numpy(self, documents, path):
        """What is no number for JSON is empty here as well."""
        metadata = {"score": np.float32(0.5), "other": np.float32("nan")}
        toponym = Toponym("Bern", 0, 4, metadata)

        (feature,) = export(
            Document("Bern", [(toponym, Feature("testgaz", "3"))]), path
        )["features"]

        assert feature["properties"]["toponym.metadata.score"] == 0.5
        assert feature["properties"]["toponym.metadata.other"] is None

    def test_creates_the_folder(self, documents, tmp_path):
        """A missing folder is created, as it is for documents."""
        path = tmp_path / "maps" / "places.geojson"

        assert len(export(documents, path)["features"]) == 3

    def test_missing_entry_does_not_prevent_the_export(self, documents, path):
        """It is in the file, without a geometry."""
        document = Document(
            "Old Town", [(Toponym("Old Town", 0, 8), Feature("testgaz", "gone"))]
        )

        with pytest.warns(UserWarning, match="1 of 5 toponyms") as caught:
            features = export([*documents, document], path)["features"]

        assert caught[0].filename == __file__
        assert features[3]["geometry"] is None
        assert features[3]["properties"]["feature.identifier"] == "gone"

    def test_an_error_keeps_the_file(self, documents, path):
        """An existing file is only replaced by a complete one."""
        path.write_text("before")
        toponym = Toponym("Bern", 0, 4, {"scores": [float("nan")]})

        with pytest.raises(ValueError, match="JSON"):
            to_geojson(Document("Bern", [(toponym, Feature("testgaz", "3"))]), path)
        assert path.read_text() == "before"
