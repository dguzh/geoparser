"""
Unit tests for geoparser/io/records.py
"""

import pytest

from geoparser import io


@pytest.mark.unit
class TestToRecords:
    """Test to_records()."""

    def test_columns_are_named_after_their_origin(self, documents):
        """A row has the toponym, the feature and what the gazetteer records."""
        assert io.to_records(documents)[0] == {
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

    def test_one_row_per_toponym(self, documents):
        """Rows refer to their document by its position in the input."""
        records = io.to_records(documents)

        assert [record["document"] for record in records] == [0, 0, 2, 2]

    def test_includes_toponyms_that_were_not_resolved(self, documents):
        """An absent feature has no identifier and no data."""
        assert io.to_records(documents)[3] == {
            "document": 2,
            "toponym.text": "Atlantis",
            "toponym.start": 9,
            "toponym.end": 17,
            "feature.gazetteer": "testgaz",
            "feature.identifier": None,
            "feature.metadata.reason": "sunk",
        }

    def test_rejects_a_single_document(self, documents):
        """parse() returns a single document for a single text."""
        with pytest.raises(TypeError, match="not iterable"):
            io.to_records(documents[0])
