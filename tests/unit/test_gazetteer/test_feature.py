"""
Unit tests for geoparser/gazetteer/feature.py

Tests the runtime Feature class against small hand-crafted artifacts.
"""

import copy
import pickle

import pytest
from shapely.geometry import Point

from geoparser.gazetteer.feature import Feature
from geoparser.gazetteer.gazetteer import Gazetteer


@pytest.mark.unit
class TestFeature:
    """Test the runtime Feature class."""

    def test_names_are_loaded_from_artifact(self, make_artifact):
        """Feature.names returns all searchable names."""
        make_artifact()

        feature = Gazetteer("testgaz").find("1")

        assert feature.names == ["Paris", "Lutetia"]

    def test_geometry_is_none_when_absent(self, make_artifact):
        """Features without geometry return None."""
        make_artifact()

        feature = Gazetteer("testgaz").find("1")

        assert feature.geometry is None

    def test_geometry_is_parsed_from_wkb(self, make_artifact):
        """WKB geometry is parsed into a Shapely object."""
        point = Point(1.5, 42.5)
        make_artifact(
            features=[
                {"identifier": "1", "names": ["Somewhere"], "geometry": point.wkb}
            ]
        )

        feature = Gazetteer("testgaz").find("1")

        assert feature.geometry.equals(point)
        assert feature.crs == "EPSG:4326"

    def test_equality_is_by_gazetteer_and_identifier(self, make_artifact):
        """Two lookups of the same feature compare equal."""
        make_artifact()
        gazetteer = Gazetteer("testgaz")

        assert gazetteer.find("1") == gazetteer.find("1")
        assert gazetteer.find("1") != gazetteer.find("2")

    def test_equality_with_non_feature_is_not_equal(self, make_artifact):
        """Comparing a feature to a non-feature object is never equal."""
        make_artifact()

        assert Gazetteer("testgaz").find("1") != "not-a-feature"

    def test_hash_is_by_gazetteer_and_identifier(self, make_artifact):
        """Features with the same gazetteer and identifier hash equally."""
        make_artifact()
        gazetteer = Gazetteer("testgaz")

        assert hash(gazetteer.find("1")) == hash(gazetteer.find("1"))
        assert hash(gazetteer.find("1")) != hash(gazetteer.find("2"))

    def test_string_representation(self, make_artifact):
        """Features render as Feature(gazetteer:identifier)."""
        make_artifact()

        assert str(Gazetteer("testgaz").find("1")) == "Feature(testgaz:1)"

    def test_repr_matches_string_representation(self, make_artifact):
        """repr() renders the same as str()."""
        make_artifact()

        feature = Gazetteer("testgaz").find("1")

        assert repr(feature) == str(feature) == "Feature(testgaz:1)"


@pytest.mark.unit
class TestFeatureLookup:
    """Test features that were created without a gazetteer lookup."""

    def test_loads_content_from_the_installed_gazetteer(self, make_artifact):
        """A feature created from its identifier reads its content on access."""
        point = Point(2.35, 48.85)
        make_artifact(
            features=[
                {
                    "identifier": "1",
                    "source": "city",
                    "data": {"name": "Paris"},
                    "names": ["Paris", "Lutetia"],
                    "geometry": point.wkb,
                }
            ]
        )

        feature = Feature("testgaz", "1")

        assert feature.data == {"name": "Paris"}
        assert feature.geometry.equals(point)
        assert feature.names == ["Paris", "Lutetia"]
        assert feature.source == "city"
        assert feature.crs == "EPSG:4326"

    def test_can_be_created_without_the_gazetteer(self, make_artifact):
        """Creating and comparing features needs no installed gazetteer."""
        feature = Feature("missing", "1")

        assert feature
        assert feature == Feature("missing", "1")

    def test_raises_when_the_gazetteer_is_not_installed(self, make_artifact):
        """Reading a feature of an uninstalled gazetteer raises."""
        with pytest.raises(ValueError, match="'missing' is not installed"):
            Feature("missing", "1").data

    @pytest.mark.parametrize("attribute", ["data", "geometry", "names", "source"])
    def test_raises_for_an_unknown_identifier(self, make_artifact, attribute):
        """An identifier the gazetteer does not have never reads as empty."""
        make_artifact()

        with pytest.raises(ValueError, match="no entry with identifier '999'"):
            getattr(Feature("testgaz", "999"), attribute)

    def test_equals_the_same_feature_from_a_search(self, make_artifact):
        """How a feature was obtained makes no difference to equality."""
        make_artifact()

        assert Feature("testgaz", "2") == Gazetteer("testgaz").search("Berlin")[0]

    def test_rejects_a_numeric_identifier(self):
        """Identifiers are strings, also where they look like numbers."""
        with pytest.raises(TypeError, match="identifier of a feature is a string"):
            Feature("geonames", 2988507)

    def test_rejects_a_gazetteer_object(self, make_artifact):
        """The gazetteer is given by name."""
        make_artifact()

        with pytest.raises(TypeError, match="given by its name"):
            Feature(Gazetteer("testgaz"), "1")


@pytest.mark.unit
class TestAbsentFeature:
    """Test features stating that the gazetteer has no entry."""

    def test_is_falsy(self):
        """An absent feature is falsy, any other feature is truthy."""
        assert not Feature("testgaz", None)
        assert Feature("testgaz", "1")

    def test_has_no_content(self, make_artifact):
        """An absent feature has nothing to load."""
        feature = Feature("missing", None)

        assert feature.data == {}
        assert feature.geometry is None
        assert feature.names == []
        assert feature.source is None

    def test_equality_is_by_gazetteer(self):
        """Absent features are equal within a gazetteer, not across."""
        assert Feature("a", None) == Feature("a", None)
        assert Feature("a", None) != Feature("b", None)
        assert Feature("a", None) != Feature("a", "1")

    def test_can_carry_metadata(self):
        """A resolver can say why it did not resolve a toponym."""
        feature = Feature("testgaz", None, metadata={"reason": "below threshold"})

        assert feature.metadata == {"reason": "below threshold"}


@pytest.mark.unit
class TestFeatureMetadata:
    """Test the metadata of features."""

    def test_is_empty_by_default(self):
        """Without metadata, the mapping is empty."""
        assert Feature("testgaz", "1").metadata == {}

    def test_is_not_compared(self):
        """Metadata makes no difference to equality and hashing."""
        with_score = Feature("testgaz", "1", metadata={"score": 0.7})

        assert with_score == Feature("testgaz", "1")
        assert hash(with_score) == hash(Feature("testgaz", "1"))

    def test_with_metadata_leaves_the_original_unchanged(self, make_artifact):
        """with_metadata returns a copy."""
        make_artifact()
        feature = Gazetteer("testgaz").find("1")

        copied = feature.with_metadata({"score": 0.7})

        assert copied == feature
        assert copied.metadata == {"score": 0.7}
        assert feature.metadata == {}

    def test_with_metadata_keeps_loaded_content(self, make_artifact):
        """The copy does not need another lookup."""
        path = make_artifact()
        feature = Gazetteer("testgaz").find("1")
        feature._artifact.close()
        path.unlink()

        assert feature.with_metadata({"score": 0.7}).data["name"] == "Paris"


@pytest.mark.unit
class TestFeatureCopies:
    """Test pickling and copying."""

    def test_survives_pickling(self, make_artifact):
        """A pickled feature can be read again, for example in another process."""
        make_artifact()
        feature = Gazetteer("testgaz").find("1").with_metadata({"score": 0.7})

        restored = pickle.loads(pickle.dumps(feature))

        assert restored == feature
        assert restored.metadata == {"score": 0.7}
        assert restored.data["name"] == "Paris"

    def test_can_be_deep_copied(self, make_artifact):
        """Deep copies work although the artifact holds open files."""
        make_artifact()
        feature = Gazetteer("testgaz").find("1")

        assert copy.deepcopy(feature) == feature
