"""
End-to-end tests for parsing.

Tests complete workflows with real recognizers and resolvers.
"""

import pytest

from geoparser import Document, Geoparser

TEXTS = [
    "Andorra la Vella is the capital of Andorra.",
    "Encamp is a beautiful parish in Andorra.",
    "The number is 42.",
    "",
]


@pytest.fixture
def geoparser(real_spacy_recognizer, real_sentencetransformer_resolver):
    """A geoparser with real models and the Andorra gazetteer."""
    return Geoparser(
        recognizer=real_spacy_recognizer, resolver=real_sentencetransformer_resolver
    )


@pytest.mark.e2e
class TestParsing:
    """End-to-end tests for complete parsing workflows with real models."""

    def test_recognizes_and_resolves_toponyms(self, geoparser):
        """Test that texts become documents with toponyms and features."""
        documents = geoparser.parse(TEXTS)

        assert [document.text for document in documents] == TEXTS
        resolved = [feature for document in documents for feature in document.features]
        assert any(resolved)
        for feature in filter(None, resolved):
            assert feature.gazetteer == "andorranames"
            assert feature.data["country_name"] == "Andorra"
            assert feature.geometry is not None
            assert 0.5 <= feature.metadata["similarity"] <= 1

    def test_batches_give_the_same_documents(self, geoparser):
        """Test that pipe and parse agree."""
        assert list(geoparser.pipe(TEXTS, batch_size=3)) == geoparser.parse(TEXTS)

    def test_stages_can_be_run_separately(self, geoparser):
        """Test that calling the modules directly gives the same results."""
        toponyms = geoparser.recognizer.predict(TEXTS)
        features = geoparser.resolver.predict(TEXTS, toponyms)

        assert geoparser.parse(TEXTS) == [
            Document(text, zip(found, resolved))
            for text, found, resolved in zip(TEXTS, toponyms, features)
        ]

    def test_line_endings_make_no_difference(self, geoparser):
        """Test that Windows line endings give the same features."""
        text = "He lives in Andorra\nla Vella.\nThat is the capital\nof Andorra."

        document, windows_document = geoparser.parse([text, text.replace("\n", "\r\n")])

        assert document.toponyms
        assert windows_document.features == document.features

    def test_documents_survive_a_round_trip(self, geoparser):
        """Test that documents with real metadata can be saved."""
        for document in geoparser.parse(TEXTS):
            assert Document.from_dict(document.to_dict()) == document
