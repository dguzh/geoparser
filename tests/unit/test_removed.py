"""
Unit tests for geoparser/removed.py

Tests that uses documented for earlier versions say what replaces them.
"""

import inspect
from unittest.mock import Mock

import pytest

import geoparser
from geoparser import Geoparser, Toponym
from geoparser.modules import SentenceTransformerResolver, SpacyRecognizer

PAGE = "https://docs.geoparser.app/en/latest/migration.html"


@pytest.mark.unit
class TestRemoved:
    """Test the errors for what was removed since version 0.7."""

    def test_project(self):
        """Importing Project fails with an explanation."""
        with pytest.raises(ImportError, match=f"Project was removed .* {PAGE}"):
            from geoparser import Project  # noqa: F401

    def test_other_missing_names_are_not_affected(self):
        """Names that never existed give the usual errors."""
        assert not hasattr(geoparser, "Projects")
        with pytest.raises(ImportError, match="cannot import name 'Projects'"):
            from geoparser import Projects  # noqa: F401

    def test_location(self):
        """Toponyms do not know their feature."""
        toponym = Toponym("Paris", 0, 5)

        with pytest.raises(AttributeError, match=f"for toponym, feature .* {PAGE}"):
            toponym.location
        assert not hasattr(toponym, "location")

    def test_save(self):
        """Saving is a step of its own."""
        geoparser = Geoparser(Mock(), Mock())

        with pytest.raises(
            TypeError, match=f"'save' was removed .*save_documents.*{PAGE}"
        ):
            geoparser.parse("Paris", save=True)

    @pytest.mark.parametrize("modules", [(None, Mock()), (Mock(), None)])
    def test_none_as_a_module(self, modules):
        """A single stage does not need a geoparser."""
        with pytest.raises(TypeError, match=f"recognizer.predict.* {PAGE}"):
            Geoparser(*modules)

    def test_gazetteer_name(self):
        """Resolvers are given the gazetteer, not its name."""
        with pytest.raises(
            TypeError,
            match=rf"'gazetteer_name' .*Gazetteer\('swissnames3d'\).* {PAGE}",
        ):
            SentenceTransformerResolver(gazetteer_name="swissnames3d")

    def test_min_similarity(self):
        """The threshold has another name, because it applies to something else."""
        with pytest.raises(
            TypeError,
            match=rf"'min_similarity' was removed in geoparser 0\.8\. Pass min_score=0\.7\..* {PAGE}",
        ):
            SentenceTransformerResolver(min_similarity=0.7)

    @pytest.mark.parametrize("module", [SpacyRecognizer, SentenceTransformerResolver])
    def test_model_name(self, module):
        """The message shows the new form with the value that was passed."""
        with pytest.raises(
            TypeError, match=f"'model_name' .*model='models/mine'.* {PAGE}"
        ):
            module(model_name="models/mine")

    def test_name_instead_of_a_gazetteer(self):
        """A name is not a gazetteer."""
        with pytest.raises(TypeError, match=r"Pass Gazetteer\('swissnames3d'\)"):
            SentenceTransformerResolver(gazetteer="swissnames3d")

    def test_signatures_do_not_show_removed_arguments(self):
        """The documentation of a function only lists what it accepts."""
        parameters = inspect.signature(SentenceTransformerResolver).parameters

        assert "gazetteer" in parameters
        assert "gazetteer_name" not in parameters
        assert "model_name" not in parameters
