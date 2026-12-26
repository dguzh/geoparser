"""
Unit tests for geoparser/io/dataframe.py
"""

import warnings

import pandas as pd
import pytest

from geoparser import Document, Feature, Toponym
from geoparser.io import to_dataframe

ALWAYS = [
    "document",
    "toponym.text",
    "toponym.start",
    "toponym.end",
    "feature.gazetteer",
    "feature.identifier",
]


@pytest.mark.unit
class TestToDataframe:
    """Test to_dataframe()."""

    def test_columns_are_named_after_their_origin(self, documents):
        """A row has the toponym, the feature and what the gazetteer records."""
        row = to_dataframe(documents).iloc[0].dropna().to_dict()

        assert row == {
            "document": 0,
            "toponym.text": "Paris",
            "toponym.start": 0,
            "toponym.end": 5,
            "toponym.metadata.entity_type": "GPE",
            "feature.gazetteer": "testgaz",
            "feature.identifier": "1",
            "feature.metadata.similarity": 0.7,
            "feature.data.name": "Paris",
            "feature.data.population": 2100000,
        }

    def test_related_columns_are_next_to_each_other(self, documents):
        """The order does not depend on which row has a value first."""
        frame = to_dataframe(reversed(documents))

        assert list(frame.columns) == [
            "document",
            "toponym.text",
            "toponym.start",
            "toponym.end",
            "toponym.metadata.entity_type",
            "feature.gazetteer",
            "feature.identifier",
            "feature.metadata.reason",
            "feature.metadata.similarity",
            "feature.data.name",
            "feature.data.population",
        ]

    def test_one_row_per_toponym(self, documents):
        """Rows refer to their document by its position in the input."""
        assert to_dataframe(documents)["document"].tolist() == [0, 0, 2, 2]

    def test_includes_toponyms_that_were_not_resolved(self, documents):
        """An absent feature has no identifier and no data."""
        row = to_dataframe(documents).iloc[3]

        assert row["toponym.text"] == "Atlantis"
        assert row["feature.metadata.reason"] == "sunk"
        assert pd.isna(row["feature.identifier"])
        assert pd.isna(row["feature.data.name"])

    def test_accepts_a_single_document(self, documents):
        """parse() returns a single document for a single text."""
        assert len(to_dataframe(documents[0])) == 2

    @pytest.mark.parametrize("documents", [[], Document("Nothing here.")])
    def test_columns_exist_without_toponyms(self, documents):
        """Code that reads a column does not depend on something being found."""
        frame = to_dataframe(documents)

        assert len(frame) == 0
        assert list(frame.columns) == ALWAYS

    def test_rejects_something_else(self):
        """Texts are not documents."""
        with pytest.raises(TypeError, match="Expected documents, got str"):
            to_dataframe(["Paris"])


@pytest.mark.unit
class TestMissingEntries:
    """Test entries that the installed gazetteer does not have."""

    @pytest.fixture
    def document(self, documents):
        """A document that was made with another version of the gazetteer."""
        return Document(
            "Paris and Old Town",
            [
                (Toponym("Paris", 0, 5), Feature("testgaz", "1")),
                (Toponym("Old Town", 10, 18), Feature("testgaz", "gone")),
            ],
        )

    def test_does_not_prevent_the_export(self, document):
        """The identifier is kept, and what is not known is left empty."""
        with pytest.warns(UserWarning):
            frame = to_dataframe(document)

        assert frame["feature.identifier"].tolist() == ["1", "gone"]
        assert frame["feature.data.name"].isna().tolist() == [False, True]

    def test_is_reported_once(self, document):
        """The warning has the number, an example and the user's line of code."""
        with pytest.warns(UserWarning) as caught:
            to_dataframe([document, document])

        (warning,) = caught
        assert "2 of 4 toponyms" in str(warning.message)
        assert "testgaz:gone" in str(warning.message)
        assert warning.filename == __file__

    def test_is_not_reported_for_unresolved_toponyms(self, documents):
        """Having no entry is an ordinary result."""
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            to_dataframe(documents)

    def test_needs_the_gazetteer(self):
        """Without the gazetteer, there would be nothing to export."""
        document = Document(
            "Paris", [(Toponym("Paris", 0, 5), Feature("not-installed", "1"))]
        )

        with pytest.raises(ValueError, match="not-installed"):
            to_dataframe(document)
