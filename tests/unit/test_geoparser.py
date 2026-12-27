"""
Unit tests for geoparser/geoparser.py

Tests the Geoparser with small modules written the way a user would write them.
"""

import json
import re
from unittest.mock import Mock

import pytest

from geoparser import Document, Feature, Gazetteer, Geoparser, Toponym
from geoparser.modules import Recognizer, Resolver


class RegexRecognizer(Recognizer):
    """Find toponyms with regular expressions."""

    def __init__(self, patterns):
        super().__init__(patterns=patterns)
        self.pattern = re.compile("|".join(f"(?:{p})" for p in patterns), re.IGNORECASE)

    def predict(self, texts):
        return [
            [Toponym(m.group(), m.start(), m.end()) for m in self.pattern.finditer(t)]
            for t in texts
        ]


class PopulationResolver(Resolver):
    """Pick the most populous feature with exactly this name."""

    def __init__(self, gazetteer):
        super().__init__(gazetteer=gazetteer)
        self.gazetteer = gazetteer

    def predict(self, texts, toponyms):
        return [[self._pick(toponym.text) for toponym in found] for found in toponyms]

    def _pick(self, name):
        candidates = self.gazetteer.search(name)
        if not candidates:
            return Feature(self.gazetteer.name, None)
        best = max(candidates, key=lambda f: f.data.get("population") or 0)
        return best.with_metadata({"candidates": len(candidates)})


@pytest.fixture
def geoparser(make_artifact):
    """A geoparser that knows Paris, Berlin and Atlantis, of which two exist."""
    make_artifact()
    return Geoparser(
        recognizer=RegexRecognizer(["paris", "berlin", "atlantis"]),
        resolver=PopulationResolver(Gazetteer("testgaz")),
    )


def fixed(recognized=None, resolved=None):
    """A geoparser whose modules return fixed values."""
    recognizer, resolver = Mock(spec=Recognizer), Mock(spec=Resolver)
    recognizer.predict.return_value = recognized
    resolver.predict.return_value = resolved
    return Geoparser(recognizer, resolver)


@pytest.mark.unit
class TestParse:
    """Test Geoparser.parse()."""

    def test_pairs_toponyms_with_features(self, geoparser):
        """Each toponym comes with the feature the resolver found for it."""
        document = geoparser.parse("From Berlin to Atlantis.")

        (berlin, berlin_feature), (atlantis, atlantis_feature) = document.annotations
        assert berlin == Toponym("Berlin", 5, 11)
        assert berlin_feature == Feature("testgaz", "2")
        assert atlantis.text == "Atlantis"
        assert not atlantis_feature
        assert atlantis_feature.gazetteer == "testgaz"

    def test_keeps_metadata_of_modules(self, geoparser):
        """What a module says beyond its answer is carried along."""
        document = geoparser.parse("Berlin")

        assert document.features[0].metadata == {"candidates": 1}

    def test_one_text_gives_one_document(self, geoparser):
        """A single text is not wrapped in a list."""
        document = geoparser.parse("Berlin")

        assert isinstance(document, Document)
        assert document.text == "Berlin"

    def test_several_texts_give_a_list_in_order(self, geoparser):
        """A sequence gives one document per text, in the same order."""
        texts = ["Berlin", "nothing", "Paris"]

        documents = geoparser.parse(texts)

        assert [document.text for document in documents] == texts
        assert [len(document.toponyms) for document in documents] == [1, 0, 1]

    def test_a_list_of_one_text_gives_a_list(self, geoparser):
        """The shape follows the input, not the number of texts."""
        assert isinstance(geoparser.parse(["Berlin"]), list)

    def test_accepts_other_sequences(self, geoparser):
        """A tuple of texts works like a list."""
        assert len(geoparser.parse(("Berlin", "Paris"))) == 2

    def test_empty_list_runs_no_module(self):
        """Without texts there is nothing to do."""
        geoparser = fixed()

        assert geoparser.parse([]) == []
        geoparser.recognizer.predict.assert_not_called()

    def test_text_is_kept_exactly(self, geoparser):
        """Windows line endings are not converted, so positions fit the original."""
        text = "One\r\nTwo\r\nBerlin"

        document = geoparser.parse(text)

        assert document.text == text
        assert document.toponyms[0].start == text.index("Berlin")

    def test_requires_both_modules(self):
        """There are no default modules."""
        with pytest.raises(TypeError):
            Geoparser(Mock())


@pytest.mark.unit
class TestParseChecks:
    """Test that mistakes in modules are reported."""

    def test_reports_wrong_positions_before_resolving(self):
        """A mistake in a recognizer costs no time in the resolver."""
        geoparser = fixed(recognized=[[Toponym("Berlin", 1, 7)]])

        with pytest.raises(ValueError, match="does not match the text"):
            geoparser.parse("In Berlin")
        geoparser.resolver.predict.assert_not_called()

    def test_reports_tuples_from_a_recognizer(self):
        """Recognizers written for earlier versions return tuples."""
        with pytest.raises(TypeError, match="Expected a Toponym, got tuple"):
            fixed(recognized=[[(0, 6)]]).parse("Berlin")

    def test_reports_none_from_a_resolver(self):
        """Resolvers written for earlier versions return None."""
        geoparser = fixed([[Toponym("Berlin", 0, 6)]], [[None]])

        with pytest.raises(TypeError, match="Expected a Feature, got NoneType"):
            geoparser.parse("Berlin")

    def test_reports_a_wrong_number_of_texts(self):
        """Every text needs a result."""
        with pytest.raises(ValueError, match="results for 1 texts, but was given 2"):
            fixed(recognized=[[]]).parse(["one", "two"])

        with pytest.raises(ValueError, match="results for 0 texts, but was given 1"):
            fixed(recognized=[[]], resolved=[]).parse(["one"])

    def test_reports_a_wrong_number_of_features(self):
        """Every toponym needs a feature."""
        geoparser = fixed([[Toponym("Berlin", 0, 6)]], [[]])

        with pytest.raises(ValueError, match="0 features for 1 toponyms"):
            geoparser.parse("Berlin")

    def test_reports_none_instead_of_an_empty_list(self):
        """Recognizers written for earlier versions return None for some texts."""
        with pytest.raises(TypeError, match="returned None for a text.* empty list"):
            fixed(recognized=[[], None]).parse(["one", "two"])

    def test_reports_a_missing_return(self):
        """A function without a return statement returns None."""
        with pytest.raises(TypeError, match=r"predict\(\) returned None"):
            fixed(recognized=None).parse("one")

    def test_accepts_generators_from_modules(self):
        """A module may use yield, for each text and for each result."""
        feature = Feature("geonames", None)
        geoparser = fixed(
            recognized=(iter([Toponym("Berlin", 0, 6)]) for _ in range(2)),
            resolved=(iter([feature]) for _ in range(2)),
        )

        documents = geoparser.parse(["Berlin", "Berlin"])

        assert [document.features for document in documents] == [(feature,)] * 2

    @pytest.mark.parametrize("missing", [None, float("nan"), 5])
    def test_reports_missing_texts(self, geoparser, missing):
        """Tables often have cells without a text."""
        with pytest.raises(TypeError, match=f"Expected a text, got {missing}"):
            geoparser.parse(["In Berlin", missing])
        with pytest.raises(TypeError, match=f"Expected a text, got {missing}"):
            list(geoparser.pipe(["In Berlin", missing]))

    def test_reports_a_dictionary(self, geoparser):
        """Its keys would otherwise be taken for the texts."""
        with pytest.raises(TypeError, match=r"list\(texts.values\(\)\)"):
            geoparser.parse({"a17": "In Berlin"})


@pytest.mark.unit
class TestPipe:
    """Test Geoparser.pipe()."""

    def test_yields_the_same_documents_as_parse(self, geoparser):
        """Batching makes no difference to the result."""
        texts = ["Berlin", "nothing", "Paris", "Atlantis", "Berlin"]

        assert list(geoparser.pipe(texts, batch_size=2)) == geoparser.parse(texts)

    def test_reads_only_as_many_texts_as_needed(self, geoparser):
        """Texts are read one batch at a time."""
        read = []

        def texts():
            for number in range(10):
                read.append(number)
                yield "Berlin"

        documents = geoparser.pipe(texts(), batch_size=3)

        assert read == []
        next(documents)
        assert read == [0, 1, 2]

    def test_rejects_a_single_text(self, geoparser):
        """A string would otherwise be read character by character."""
        with pytest.raises(TypeError, match="use parse"):
            geoparser.pipe("Berlin")

    def test_rejects_a_batch_size_below_one(self, geoparser):
        """A batch size of zero would silently yield nothing."""
        with pytest.raises(ValueError, match="must be positive"):
            geoparser.pipe(["Berlin"], batch_size=0)


@pytest.mark.unit
class TestDescribe:
    """Test Geoparser.describe()."""

    def test_records_version_modules_and_gazetteer(self, geoparser):
        """The description says what produced the results."""
        description = geoparser.describe()

        assert description["geoparser"]
        assert description["recognizer"] == {
            "name": "RegexRecognizer",
            "config": {"patterns": ["paris", "berlin", "atlantis"]},
        }
        assert description["resolver"] == {
            "name": "PopulationResolver",
            "config": {
                "gazetteer": {
                    "name": "testgaz",
                    "created_at": "2026-01-01T00:00:00+00:00",
                }
            },
        }

    def test_is_json_serialisable(self, geoparser):
        """The description can be written to a file."""
        description = geoparser.describe()

        assert json.loads(json.dumps(description)) == description
