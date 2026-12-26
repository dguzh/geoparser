"""
Unit tests for geoparser/document.py

Tests the Document class and the checks that keep it consistent.
"""

import json
import pickle

import pytest

from geoparser.annotation import Annotation
from geoparser.document import Document
from geoparser.gazetteer.feature import Feature
from geoparser.toponym import Toponym

TEXT = "Paris is the capital of France."
PARIS = Toponym("Paris", 0, 5)
FRANCE = Toponym("France", 24, 30)
ABSENT = Feature("geonames", None)


@pytest.mark.unit
class TestDocument:
    """Test the Document class."""

    def test_annotations_can_be_unpacked(self):
        """Going through the annotations gives each toponym with its feature."""
        paris, france = Feature("geonames", "2988507"), ABSENT

        document = Document(TEXT, [(PARIS, paris), (FRANCE, france)])

        assert [(t, f) for t, f in document.annotations] == [
            (PARIS, paris),
            (FRANCE, france),
        ]

    def test_annotations_have_names(self):
        """Plain pairs become annotations, with the names used in files, too."""
        document = Document(TEXT, [(PARIS, ABSENT)])

        (annotation,) = document.annotations
        assert isinstance(annotation, Annotation)
        assert annotation.toponym == PARIS
        assert annotation.feature == ABSENT

    def test_toponyms_and_features_are_available_separately(self):
        """Modules and evaluation take them separately, in the same order."""
        paris, france = Feature("geonames", "2988507"), ABSENT

        document = Document(
            TEXT, [Annotation(PARIS, paris), Annotation(FRANCE, france)]
        )

        assert document.toponyms == (PARIS, FRANCE)
        assert document.features == (paris, france)

    def test_can_be_without_toponyms(self):
        """A text without toponyms gives an empty document."""
        document = Document("No places here.")

        assert document.annotations == ()
        assert document.toponyms == ()
        assert document.features == ()

    def test_accepts_any_iterable(self):
        """Annotations are stored as a tuple, whatever they are given as."""
        document = Document(TEXT, zip([PARIS, FRANCE], [ABSENT, ABSENT]))

        assert isinstance(document.annotations, tuple)
        assert document == Document(TEXT, [(PARIS, ABSENT), (FRANCE, ABSENT)])

    def test_is_not_iterable(self):
        """A document is not mistaken for a list of documents or annotations."""
        with pytest.raises(TypeError, match="not iterable"):
            iter(Document(TEXT))

    def test_equality_is_by_content(self):
        """Documents with the same content are equal."""
        first = Document(TEXT, [(PARIS, Feature("geonames", "1"))])

        assert first == Document(TEXT, [(PARIS, Feature("geonames", "1"))])
        assert first != Document(TEXT, [(PARIS, Feature("geonames", "2"))])

    def test_survives_pickling(self):
        """Documents can be sent to another process."""
        document = Document(TEXT, [(PARIS, Feature("geonames", "1"))])

        assert pickle.loads(pickle.dumps(document)) == document


@pytest.mark.unit
class TestDocumentChecks:
    """Test that inconsistent documents are rejected."""

    @pytest.mark.parametrize("item", [PARIS, (PARIS,), (PARIS, ABSENT, ABSENT)])
    def test_rejects_what_is_not_a_pair(self, item):
        """Every toponym needs exactly one feature."""
        with pytest.raises(TypeError, match="An annotation is a pair .*Paris"):
            Document(TEXT, [item])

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
            Document(TEXT, [(toponym, ABSENT)])

    def test_rejects_text_that_does_not_match(self):
        """A position that is off by one is reported with what the text says."""
        with pytest.raises(ValueError, match="which reads ' Franc' there"):
            Document(TEXT, [(Toponym("France", 23, 29), ABSENT)])

    def test_rejects_toponyms_out_of_order(self):
        """Toponyms must be in the order of the text."""
        with pytest.raises(ValueError, match="'Paris'.*out of order.*'France'"):
            Document(TEXT, [(FRANCE, ABSENT), (PARIS, ABSENT)])

    def test_rejects_overlapping_toponyms(self):
        """Each part of a text belongs to at most one toponym."""
        text = "University of Zurich"
        name, city = Toponym(text, 0, 20), Toponym("Zurich", 14, 20)

        with pytest.raises(ValueError, match="'Zurich'.*overlaps.*'University"):
            Document(text, [(name, ABSENT), (city, ABSENT)])

    def test_rejects_duplicates(self):
        """The same toponym twice is an overlap."""
        with pytest.raises(ValueError, match="overlaps"):
            Document(TEXT, [(PARIS, ABSENT), (PARIS, ABSENT)])

    def test_accepts_adjacent_toponyms(self):
        """Toponyms may touch."""
        text = "巴黎法国"
        paris, france = Toponym("巴黎", 0, 2), Toponym("法国", 2, 4)

        document = Document(text, [(paris, ABSENT), (france, ABSENT)])

        assert document.toponyms == (paris, france)

    def test_rejects_positions_given_as_tuples(self):
        """Tuples, as earlier versions used them, are not toponyms."""
        with pytest.raises(TypeError, match="Expected a Toponym, got tuple"):
            Document(TEXT, [((0, 5), ABSENT)])

    def test_rejects_none_as_a_feature(self):
        """A toponym without an entry has an absent feature, not None."""
        with pytest.raises(TypeError, match="identifier None"):
            Document(TEXT, [(PARIS, None)])


@pytest.mark.unit
class TestDocumentDict:
    """Test conversion to and from dictionaries."""

    DOCUMENT = Document(
        TEXT,
        [
            (
                Toponym("Paris", 0, 5, metadata={"label": "GPE"}),
                Feature("geonames", "2988507", {"score": 0.7}),
            ),
            (FRANCE, ABSENT),
        ],
    )

    def test_keeps_toponyms_and_features_together(self):
        """The dictionary has the same structure and names as the document."""
        assert self.DOCUMENT.to_dict() == {
            "text": TEXT,
            "annotations": [
                {
                    "toponym": {
                        "text": "Paris",
                        "start": 0,
                        "end": 5,
                        "metadata": {"label": "GPE"},
                    },
                    "feature": {
                        "gazetteer": "geonames",
                        "identifier": "2988507",
                        "metadata": {"score": 0.7},
                    },
                },
                {
                    "toponym": {
                        "text": "France",
                        "start": 24,
                        "end": 30,
                        "metadata": {},
                    },
                    "feature": {
                        "gazetteer": "geonames",
                        "identifier": None,
                        "metadata": {},
                    },
                },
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
                "annotations": [
                    {
                        "toponym": {"text": "Paris", "start": 0, "end": 5},
                        "feature": {"gazetteer": "geonames", "identifier": "2988507"},
                    }
                ],
            }
        )

        assert document.toponyms[0].metadata == {}
        assert document.features[0].metadata == {}

    def test_checks_what_it_reads(self):
        """A file with inconsistent offsets is rejected."""
        data = self.DOCUMENT.to_dict()
        data["annotations"][0]["toponym"]["end"] = 4

        with pytest.raises(ValueError, match="does not match the text"):
            Document.from_dict(data)

    @pytest.mark.parametrize("text", [None, 5, b"Paris"])
    def test_requires_a_text(self, text):
        """Something else than a string is not a text."""
        with pytest.raises(TypeError, match="Expected a text"):
            Document(text)
