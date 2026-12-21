"""
Unit tests for geoparser/modules/module.py and the base classes built on it.
"""

import pytest

from geoparser.document import Toponym
from geoparser.gazetteer import Feature, Gazetteer
from geoparser.modules import Recognizer, Resolver


class NoRecognizer(Recognizer):
    """A recognizer that finds nothing."""

    def predict(self, texts):
        return [[] for _ in texts]


class NoResolver(Resolver):
    """A resolver that resolves nothing."""

    def predict(self, texts, toponyms):
        return [[Feature("testgaz", None) for _ in found] for found in toponyms]


@pytest.mark.unit
class TestModuleConfig:
    """Test the configuration of a module."""

    def test_records_parameters(self):
        """The parameters are available as a dictionary."""
        module = NoRecognizer(model_name="x", threshold=0.5)

        assert module.config == {"model_name": "x", "threshold": 0.5}

    def test_is_a_copy(self):
        """Changing a parameter later does not change the configuration."""
        types = ["GPE"]
        module = NoRecognizer(types=types)
        types.append("LOC")

        assert module.config == {"types": ["GPE"]}

    def test_records_a_gazetteer_by_name_and_build_date(self, make_artifact):
        """A gazetteer is described, not stored."""
        make_artifact(created_at="2026-07-26T17:56:57+00:00")

        module = NoResolver(gazetteer=Gazetteer("testgaz"))

        assert module.config == {
            "gazetteer": {
                "name": "testgaz",
                "created_at": "2026-07-26T17:56:57+00:00",
            }
        }

    def test_rejects_what_cannot_be_written_to_a_file(self):
        """The configuration has to be JSON-serialisable."""
        with pytest.raises(TypeError, match="JSON-serialisable, got set"):
            NoRecognizer(types={"GPE"})

    def test_representation_shows_class_and_config(self):
        """The class name identifies the module."""
        assert repr(NoRecognizer(a=1, b="x")) == "NoRecognizer(a=1, b='x')"
        assert repr(NoRecognizer()) == "NoRecognizer()"


@pytest.mark.unit
class TestBaseClasses:
    """Test what recognizers and resolvers have to implement."""

    @pytest.mark.parametrize("base", [Recognizer, Resolver])
    def test_predict_is_required(self, base):
        """A module without predict cannot be created."""
        with pytest.raises(TypeError, match="abstract"):
            type("Incomplete", (base,), {})()

    def test_fit_is_optional(self):
        """Training a module that does not support it says so."""
        toponyms = [[Toponym("Berlin", 0, 6)]]

        with pytest.raises(NotImplementedError, match="NoRecognizer cannot be trained"):
            NoRecognizer().fit(["Berlin"], toponyms)
        with pytest.raises(NotImplementedError, match="NoResolver cannot be trained"):
            NoResolver().fit(["Berlin"], toponyms, [[Feature("testgaz", "2")]])
