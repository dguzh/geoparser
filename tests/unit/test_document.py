"""
Unit tests for geoparser/document.py

Tests the Toponym and Document classes and the checks that keep them consistent.
"""

import dataclasses
import json
import pickle

import pytest

from geoparser.document import Document, Toponym
from geoparser.gazetteer.feature import Feature

TEXT = "Paris is the capital of France."
PARIS = Toponym("Paris", 0, 5)
FRANCE = Toponym("France", 24, 30)


@pytest.mark.unit
class TestToponym:
    """Test the Toponym class."""

    def test_metadata_is_empty_by_default(self):
        """Without metadata, the mapping is empty and not shared."""
        assert PARIS.metadata == {}
        assert PARIS.metadata is not FRANCE.metadata

    def test_metadata_is_not_compared(self):
        """Metadata makes no difference to equality and hashing."""
        with_label = Toponym("Paris", 0, 5, metadata={"label": "GPE"})

        assert with_label == PARIS
        assert hash(with_label) == hash(PARIS)

    def test_position_is_compared(self):
        """The same name at another position is another toponym."""
        assert Toponym("Paris", 40, 45) != PARIS

    def test_is_immutable(self):
        """Attributes cannot be reassigned."""
        with pytest.raises(dataclasses.FrozenInstanceError):
            PARIS.start = 3


@pytest.mark.unit
class TestDocument:
    """Test the Document class."""

    def test_iterates_over_pairs(self):
        """Iterating yields each toponym with its feature."""
        paris, france = Feature("geonames", "2988507"), Feature("geonames", None)

        document = Document(TEXT, (PARIS, FRANCE), (paris, france))

        assert list(document) == [(PARIS, paris), (FRANCE, france)]

    def test_can_be_without_toponyms(self):
        """A text without toponyms gives an empty document."""
        document = Document("No places here.")

        assert document.toponyms == ()
        assert document.features == ()
        assert list(document) == []

    def test_accepts_lists(self):
        """Lists are accepted and stored as tuples."""
        document = Document(TEXT, [PARIS], [Feature("geonames", None)])

        assert document.toponyms == (PARIS,)
        assert isinstance(document.features, tuple)

    def test_equality_is_by_content(self):
        """Documents with the same content are equal."""
        first = Document(TEXT, [PARIS], [Feature("geonames", "1")])

        assert first == Document(TEXT, [PARIS], [Feature("geonames", "1")])
        assert first != Document(TEXT, [PARIS], [Feature("geonames", "2")])

    def test_survives_pickling(self):
        """Documents can be sent to another process."""
        document = Document(TEXT, [PARIS], [Feature("geonames", "1")])

        assert pickle.loads(pickle.dumps(document)) == document


@pytest.mark.unit
class TestDocumentChecks:
    """Test that inconsistent documents are rejected."""

    def test_rejects_missing_features(self):
        """Every toponym needs a feature."""
        with pytest.raises(ValueError, match="1 features for 2 toponyms"):
            Document(TEXT, [PARIS, FRANCE], [Feature("geonames", "1")])

    @pytest.mark.parametrize(
        "toponym",
        [
            Toponym("France", 27, 33),
            Toponym("Paris", -5, 0),
            Toponym("", 3, 3),
            Toponym("Paris", 5, 0),
        ],
    )
    def test_rejects_positions_outside_the_text(self, toponym):
        """Toponyms must lie inside the text and not be empty."""
        with pytest.raises(ValueError, match="lies outside the text"):
            Document(TEXT, [toponym], [Feature("geonames", None)])

    def test_rejects_text_that_does_not_match(self):
        """A position that is off by one is reported with what the text says."""
        with pytest.raises(ValueError, match="which reads ' Franc' there"):
            Document(TEXT, [Toponym("France", 23, 29)], [Feature("geonames", None)])

    def test_rejects_toponyms_out_of_order(self):
        """Toponyms must be in the order of the text."""
        with pytest.raises(ValueError, match="'Paris'.*out of order.*'France'"):
            Document(TEXT, [FRANCE, PARIS], [Feature("geonames", None)] * 2)

    def test_rejects_overlapping_toponyms(self):
        """Each part of a text belongs to at most one toponym."""
        text = "University of Zurich"
        toponyms = [Toponym(text, 0, 20), Toponym("Zurich", 14, 20)]

        with pytest.raises(ValueError, match="'Zurich'.*overlaps.*'University"):
            Document(text, toponyms, [Feature("geonames", None)] * 2)

    def test_rejects_duplicates(self):
        """The same toponym twice is an overlap."""
        with pytest.raises(ValueError, match="overlaps"):
            Document(TEXT, [PARIS, PARIS], [Feature("geonames", None)] * 2)

    def test_accepts_adjacent_toponyms(self):
        """Toponyms may touch."""
        text = "巴黎法国"
        toponyms = [Toponym("巴黎", 0, 2), Toponym("法国", 2, 4)]

        assert len(Document(text, toponyms, [Feature("g", None)] * 2).toponyms) == 2

    def test_rejects_positions_given_as_tuples(self):
        """Tuples, as earlier versions used them, are not toponyms."""
        with pytest.raises(TypeError, match="Expected a Toponym, got tuple"):
            Document(TEXT, [(0, 5)], [Feature("geonames", None)])

    def test_rejects_none_as_a_feature(self):
        """A toponym without an entry has an absent feature, not None."""
        with pytest.raises(TypeError, match="identifier None"):
            Document(TEXT, [PARIS], [None])


@pytest.mark.unit
class TestDocumentDict:
    """Test conversion to and from dictionaries."""

    DOCUMENT = Document(
        TEXT,
        [Toponym("Paris", 0, 5, metadata={"label": "GPE"}), FRANCE],
        [Feature("geonames", "2988507", {"score": 0.7}), Feature("geonames", None)],
    )

    def test_mirrors_the_model(self):
        """The dictionary has two parallel lists, like the document."""
        assert self.DOCUMENT.to_dict() == {
            "text": TEXT,
            "toponyms": [
                {"text": "Paris", "start": 0, "end": 5, "metadata": {"label": "GPE"}},
                {"text": "France", "start": 24, "end": 30, "metadata": {}},
            ],
            "features": [
                {
                    "gazetteer": "geonames",
                    "identifier": "2988507",
                    "metadata": {"score": 0.7},
                },
                {"gazetteer": "geonames", "identifier": None, "metadata": {}},
            ],
        }

    def test_survives_a_round_trip_through_json(self):
        """Nothing is lost, including metadata."""
        restored = Document.from_dict(json.loads(json.dumps(self.DOCUMENT.to_dict())))

        assert restored == self.DOCUMENT
        assert restored.toponyms[0].metadata == {"label": "GPE"}
        assert restored.features[0].metadata == {"score": 0.7}

    def test_metadata_may_be_left_out(self):
        """Documents written by hand need no metadata."""
        document = Document.from_dict(
            {
                "text": TEXT,
                "toponyms": [{"text": "Paris", "start": 0, "end": 5}],
                "features": [{"gazetteer": "geonames", "identifier": "2988507"}],
            }
        )

        assert document.toponyms[0].metadata == {}
        assert document.features[0].metadata == {}

    def test_checks_what_it_reads(self):
        """A file with inconsistent offsets is rejected."""
        data = self.DOCUMENT.to_dict()
        data["toponyms"][0]["end"] = 4

        with pytest.raises(ValueError, match="does not match the text"):
            Document.from_dict(data)
