"""
Unit tests for geoparser/modules/resolvers/sentencetransformer.py

Tests the resolver with a small gazetteer and stand-ins for the language models:
the embedding of a text counts its words, so texts sharing words are similar.
"""

import re
import zlib
from pathlib import Path
from unittest.mock import Mock, call

import pytest
import spacy
import torch

from geoparser.gazetteer import Feature, Gazetteer
from geoparser.modules.resolvers import sentencetransformer as module
from geoparser.modules.resolvers.sentencetransformer import (
    SentenceTransformerResolver,
)
from geoparser.toponym import Toponym

FEATURES = [
    {
        "identifier": "1",
        "data": {
            "name": "Paris",
            "feature_name": "capital",
            "country_name": "France",
            "admin1_name": "Ile-de-France",
        },
        "names": ["Paris", "Lutetia"],
    },
    {
        "identifier": "2",
        "data": {"name": "Paris", "feature_name": "city", "country_name": "Texas"},
        "names": ["Paris"],
    },
    {
        "identifier": "3",
        "data": {"name": "New York City", "feature_name": "city"},
        "names": ["New York City"],
    },
]


class StandInTransformer:
    """Embeds texts by counting their words."""

    max_seq_length = 256

    def __init__(self, model_name):
        self.model_name = model_name
        self.encoded = []

    def get_max_seq_length(self):
        return self.max_seq_length

    def encode(self, texts, **kwargs):
        self.encoded.extend(texts)
        embeddings = torch.zeros(len(texts), 512)
        for row, text in enumerate(texts):
            for word in re.findall(r"\w+", text.lower()):
                embeddings[row, zlib.crc32(word.encode()) % 512] += 1
        return embeddings


@pytest.fixture
def make_resolver(make_artifact, monkeypatch):
    """Factory for resolvers that load stand-ins instead of models."""
    sentence_splitter = spacy.blank("en")
    sentence_splitter.add_pipe("sentencizer")
    tokenizer = Mock()
    tokenizer.tokenize.side_effect = str.split
    tokenizers = Mock()
    tokenizers.from_pretrained.return_value = tokenizer
    monkeypatch.setattr(module, "SentenceTransformer", StandInTransformer)
    monkeypatch.setattr(module, "AutoTokenizer", tokenizers)
    monkeypatch.setattr(module.spacy, "load", Mock(return_value=sentence_splitter))
    make_artifact(name="geonames", features=FEATURES)

    def _make(**kwargs):
        kwargs.setdefault("min_similarity", 0.1)
        return SentenceTransformerResolver(**kwargs)

    return _make


def find(text, *names):
    """The toponyms with these names in a text."""
    return [Toponym(n, text.index(n), text.index(n) + len(n)) for n in names]


@pytest.mark.unit
class TestInitialization:
    """Test the creation of resolvers."""

    def test_uses_geonames_by_default(self, make_resolver):
        """The default model was fine-tuned on GeoNames."""
        assert make_resolver().gazetteer.name == "geonames"

    def test_uses_the_given_gazetteer(self, make_resolver, make_artifact):
        """The gazetteer is passed as an object."""
        make_artifact(name="other")
        gazetteer = Gazetteer("other")

        resolver = make_resolver(gazetteer=gazetteer, attribute_map={"name": "name"})

        assert resolver.gazetteer is gazetteer

    def test_records_its_configuration(self, make_resolver):
        """The configuration names the gazetteer and when it was built."""
        assert make_resolver(max_tiers=2).config == {
            "model": "dguzh/geo-all-MiniLM-L6-v2",
            "gazetteer": {
                "name": "geonames",
                "created_at": "2026-01-01T00:00:00+00:00",
            },
            "min_similarity": 0.1,
            "max_tiers": 2,
            "population_weight": 0.02,
            "region_weight": 0.2,
            "attribute_map": None,
        }

    def test_parameters_are_given_by_name(self, make_resolver):
        """Otherwise a gazetteer in first place would be taken for the model."""
        with pytest.raises(TypeError, match="positional"):
            SentenceTransformerResolver(Gazetteer("geonames"))

    def test_accepts_the_path_of_a_model(self, make_resolver):
        """A trained model is given by its path."""
        resolver = make_resolver(model=Path("models/resolver"))

        assert resolver.config["model"] == str(Path("models/resolver"))

    def test_reports_a_missing_gazetteer_before_loading_models(
        self, make_artifact, monkeypatch
    ):
        """No time is spent on models if GeoNames is not installed."""
        transformer = Mock()
        monkeypatch.setattr(module, "SentenceTransformer", transformer)

        with pytest.raises(ValueError, match="'geonames' is not installed"):
            SentenceTransformerResolver()
        transformer.assert_not_called()

    def test_requires_an_attribute_map_for_other_gazetteers(
        self, make_resolver, make_artifact
    ):
        """The resolver cannot guess what the attributes of a gazetteer mean."""
        make_artifact(name="other")

        with pytest.raises(ValueError, match="Gazetteer 'other' is not configured"):
            make_resolver(gazetteer=Gazetteer("other"))

    def test_downloads_the_sentence_splitter_if_missing(
        self, make_resolver, monkeypatch
    ):
        """The spaCy model is downloaded on first use."""
        nlp, download = spacy.blank("en"), Mock()
        monkeypatch.setattr(
            module.spacy, "load", Mock(side_effect=[OSError("missing"), nlp])
        )
        monkeypatch.setattr(module.spacy.cli, "download", download)

        assert make_resolver().nlp is nlp
        download.assert_called_once_with("xx_sent_ud_sm")


@pytest.mark.unit
class TestPredict:
    """Test the resolution of toponyms."""

    def test_context_decides_between_candidates(self, make_resolver):
        """The same name resolves differently in different contexts."""
        texts = ["Paris is the capital of France", "Paris is a city in Texas"]

        features = make_resolver().predict(texts, [find(t, "Paris") for t in texts])

        assert features == [[Feature("geonames", "1")], [Feature("geonames", "2")]]

    def test_similarity_is_in_the_metadata(self, make_resolver):
        """The metadata tells how close the context was to the description."""
        text = "Paris is the capital of France"

        feature = make_resolver().predict([text], [find(text, "Paris")])[0][0]

        assert 0.1 <= feature.metadata["similarity"] <= 1
        assert feature.metadata["score"] == feature.metadata["similarity"]

    def test_mirrors_the_shape_of_the_toponyms(self, make_resolver):
        """There is one list per text and one feature per toponym."""
        texts = ["Paris and Lutetia", "nothing", "New York City"]
        toponyms = [find(texts[0], "Paris", "Lutetia"), [], find(texts[2], texts[2])]

        features = make_resolver().predict(texts, toponyms)

        assert [len(found) for found in features] == [2, 0, 1]

    def test_rejects_toponyms_for_other_texts(self, make_resolver):
        """Every text needs a list of toponyms, even if it is empty."""
        with pytest.raises(ValueError, match="got 1 for 2 texts"):
            make_resolver().predict(["Paris", "nothing"], [find("Paris", "Paris")])

    def test_rejects_toponyms_that_do_not_fit(self, make_resolver):
        """Toponyms of another text would resolve whatever is at their position."""
        with pytest.raises(ValueError, match="does not match the text"):
            make_resolver().predict(["Berlin"], [find("Paris", "Paris")])

    def test_no_texts(self, make_resolver):
        """Without texts there is nothing to resolve."""
        assert make_resolver().predict([], []) == []

    def test_unknown_name_gives_an_absent_feature(self, make_resolver):
        """A toponym without candidates is not None, and names the gazetteer."""
        feature = make_resolver().predict(["Qqq"], [find("Qqq", "Qqq")])[0][0]

        assert feature == Feature("geonames", None)

    def test_absent_features_do_not_share_metadata(self, make_resolver):
        """A note on one toponym does not appear on another."""
        features = make_resolver().predict(["Qqq"] * 2, [find("Qqq", "Qqq")] * 2)

        features[0][0].metadata["note"] = "fictional"

        assert features[1][0].metadata == {}

    def test_rejects_a_single_text(self, make_resolver):
        """A string would be read character by character."""
        with pytest.raises(TypeError, match="Expected several texts"):
            make_resolver().predict("Paris", [find("Paris", "Paris")])

    def test_candidates_below_the_threshold_give_an_absent_feature(self, make_resolver):
        """A candidate that is not similar enough is not chosen."""
        text = "Paris is the capital of France"

        features = make_resolver(min_similarity=0.99).predict(
            [text], [find(text, "Paris")]
        )

        assert not features[0][0]

    def test_expands_the_search_until_something_is_found(self, make_resolver):
        """A misspelled name is found with a less restrictive search."""
        text = "Pariss is the capital of France"

        features = make_resolver().predict([text], [find(text, "Pariss")])

        assert features[0][0] == Feature("geonames", "1")

    def test_further_tiers_are_searched_last(self, make_resolver, monkeypatch):
        """All methods are tried before any of them goes on to the next tier."""
        resolver = make_resolver(min_similarity=2, max_tiers=2)
        search = Mock(side_effect=resolver.gazetteer.search)
        monkeypatch.setattr(resolver.gazetteer, "search", search)

        resolver.predict(["Paris"], [find("Paris", "Paris")])

        assert [(c.args[1], c.kwargs["tiers"]) for c in search.call_args_list] == [
            ("exact", 1),
            ("phrase", 1),
            ("partial", 1),
            ("fuzzy", 1),
            ("phrase", 2),
            ("partial", 2),
            ("fuzzy", 2),
        ]

    @pytest.mark.parametrize("newline", ["\n", "\r\n", "\r"])
    def test_line_endings_make_no_difference(self, make_resolver, newline):
        """A name broken across lines is found with any kind of line ending."""
        text = f"One{newline}Two{newline}New{newline}York City"
        resolver = make_resolver()

        features = resolver.predict([text], [find(text, f"New{newline}York City")])

        assert features[0][0] == Feature("geonames", "3")
        assert "One\nTwo\nNew\nYork City" in resolver.transformer.encoded


@pytest.mark.unit
class TestBonuses:
    """Test the bonuses for the population and the region of a candidate."""

    PLACES = [
        ("1", "Springfield", "Illinois", 1000000),
        ("2", "Springfield", "Oregon", 100),
        ("3", "Chicago", "Illinois", 0),
        ("4", "Portland", "Oregon", 0),
        ("5", "Eugene", "Oregon", 0),
        ("6", "Atlantic", None, 0),
        ("7", "Pacific", "", 0),
    ]

    @pytest.fixture
    def resolve(self, make_resolver, make_artifact):
        """Resolves the names in a text that says nothing about where they are."""

        def _resolve(*names, places=self.PLACES, population="population", **kwargs):
            make_artifact(
                name="places",
                features=[
                    {
                        "identifier": identifier,
                        "data": {"name": name, "in": region, "population": number},
                        "names": [name],
                    }
                    for identifier, name, region, number in places
                ],
            )
            attribute_map = {"name": "name", "type": "type", "level1": "in"}
            if population:
                attribute_map["population"] = population
            kwargs = {"population_weight": 0, "region_weight": 0, **kwargs}
            resolver = make_resolver(
                gazetteer=Gazetteer("places"), attribute_map=attribute_map, **kwargs
            )
            text = " ".join(names)
            starts = [len(" ".join(["", *names[:i]])) for i in range(len(names))]
            toponyms = [Toponym(n, s, s + len(n)) for n, s in zip(names, starts)]
            return resolver.predict([text], [toponyms])[0]

        return _resolve

    @staticmethod
    def bonus(feature):
        """The bonuses a feature got in total."""
        return feature.metadata["score"] - feature.metadata["similarity"]

    def test_population_decides_between_similar_candidates(self, resolve):
        """The bonus grows with the order of magnitude of the population."""
        found = resolve("Springfield", population_weight=0.02)[0]

        assert found.identifier == "1"
        assert self.bonus(found) == pytest.approx(0.12, abs=1e-4)

    @pytest.mark.parametrize(
        "population", [None, 0, -9999, "", "unknown", float("nan"), float("inf")]
    )
    def test_unusable_population_gives_no_bonus(self, resolve, population):
        """Gazetteers do not always know a population, or write it differently."""
        places = [("1", "Chicago", "Illinois", population)]

        found = resolve("Chicago", places=places, population_weight=0.02)[0]

        assert found.identifier == "1"
        assert self.bonus(found) == 0

    def test_population_can_be_a_string(self, resolve):
        """Some sources only have strings."""
        places = [("1", "Chicago", "Illinois", "999")]

        found = resolve("Chicago", places=places, population_weight=0.02)[0]

        assert self.bonus(found) == pytest.approx(0.06)

    def test_gazetteer_without_population(self, resolve):
        """The attribute map does not need to name a population."""
        found = resolve("Springfield", population=None, population_weight=0.02)[0]

        assert self.bonus(found) == 0

    @pytest.mark.parametrize(
        "names, expected",
        [
            (("Springfield", "Chicago"), "1"),
            (("Springfield", "Portland", "Eugene"), "2"),
        ],
    )
    def test_other_places_decide_between_regions(self, resolve, names, expected):
        """The same name is a different place next to others."""
        found = resolve(*names, region_weight=0.2)[0]

        assert found.identifier == expected
        assert self.bonus(found) == pytest.approx(0.2)

    def test_region_bonus_is_proportional(self, resolve):
        """Two of the three other places are in Oregon."""
        names = ("Springfield", "Chicago", "Portland", "Eugene")

        found = resolve(*names, region_weight=0.3)

        assert found[0].identifier == "2"
        assert self.bonus(found[0]) == pytest.approx(0.2)

    def test_repeated_names_count_once(self, resolve):
        """A name that is repeated often does not outweigh the others."""
        names = ("Springfield", "Chicago", "CHICAGO", "Chicago", "Portland", "Eugene")

        found = resolve(*names, region_weight=0.3)

        assert found[0].identifier == "2"
        assert self.bonus(found[0]) == pytest.approx(0.2)

    def test_a_name_does_not_confirm_itself(self, resolve):
        """Mentions of the same name are no evidence for its region."""
        found = resolve("Chicago", "Chicago", region_weight=0.2)

        assert [self.bonus(feature) for feature in found] == [0, 0]

    def test_places_without_a_region_get_no_bonus(self, resolve):
        """Two oceans are not in the same region just because both have none."""
        found = resolve("Atlantic", "Pacific", "Chicago", region_weight=0.2)

        assert [feature.identifier for feature in found] == ["6", "7", "3"]
        assert [self.bonus(feature) for feature in found] == [0, 0, 0]

    def test_unresolved_names_do_not_count(self, resolve):
        """The share refers to the places that were found."""
        found = resolve("Portland", "Qqq", "Eugene", region_weight=0.2)

        assert not found[1]
        assert self.bonus(found[0]) == pytest.approx(0.2)

    def test_texts_do_not_influence_each_other(self, make_resolver):
        """The result does not depend on what else is in the same call."""
        texts = ["Paris", "Lutetia and New York City"]
        toponyms = [find(texts[0], "Paris"), find(texts[1], "Lutetia", "New York City")]
        resolver = make_resolver()

        together = resolver.predict(texts, toponyms)
        alone = [resolver.predict([t], [n])[0] for t, n in zip(texts, toponyms)]

        assert together == alone
        assert together[0][0].metadata == alone[0][0].metadata

    @pytest.mark.parametrize("weight, resolved", [(0, False), (0.02, True)])
    def test_bonus_can_lift_a_candidate_over_the_threshold(
        self, resolve, weight, resolved
    ):
        """The threshold applies to the score, not to the similarity of 0.58."""
        places = [("3", "Chicago", "Illinois", 999999)]

        found = resolve(
            "Chicago", places=places, population_weight=weight, min_similarity=0.6
        )

        assert bool(found[0]) == resolved


@pytest.mark.unit
class TestCaches:
    """Test what is kept between calls."""

    LONG_TEXT = "Paris is the capital of France. " + "Nothing happens here. " * 100

    def test_candidates_are_embedded_once(self, make_resolver):
        """The same places occur in many texts."""
        text = "Paris is the capital of France"
        resolver = make_resolver()
        resolver.predict([text], [find(text, "Paris")])
        encoded = list(resolver.transformer.encoded)

        resolver.predict([text], [find(text, "Paris")])

        assert len(encoded) == 3
        assert resolver.transformer.encoded == [*encoded, text]

    def test_toponyms_of_a_text_share_their_context(self, make_resolver):
        """The text is only counted and embedded once within a call."""
        text = "Paris is the capital of France"
        resolver = make_resolver()

        resolver.predict([text] * 2, [find(text, "Paris", "France")] * 2)

        assert resolver.transformer.encoded.count(text) == 1
        assert resolver.tokenizer.tokenize.call_args_list.count(call(text)) == 1

    def test_names_are_searched_once(self, make_resolver, monkeypatch):
        """Neither repeated names nor the second pass search the gazetteer again."""
        text = "Paris is the capital of France"
        resolver = make_resolver()
        search = Mock(side_effect=resolver.gazetteer.search)
        monkeypatch.setattr(resolver.gazetteer, "search", search)

        resolver.predict([text] * 2, [find(text, "Paris")] * 2)

        search.assert_called_once_with("Paris", "exact", tiers=1)

    def test_texts_are_not_kept(self, make_resolver):
        """They would add up to the size of a corpus."""
        resolver = make_resolver()
        resolver.nlp = Mock(side_effect=resolver.nlp)

        resolver.predict([self.LONG_TEXT], [find(self.LONG_TEXT, "Paris", "France")])

        assert resolver.nlp.call_count == 1
        assert resolver.doc_objects == {}
        assert resolver.doc_tokens == {}
        assert resolver.context_embeddings == {}
        assert resolver.searches == {}


@pytest.mark.unit
class TestExtractContext:
    """Test the choice of the context of a toponym."""

    def test_short_text_is_used_completely(self, make_resolver):
        """A text the model can process at once is its own context."""
        text = "One. Paris. Two."

        assert make_resolver()._extract_context(text, 5, 10) == text

    def test_long_text_is_cut_to_the_sentences_around(self, make_resolver, monkeypatch):
        """Sentences are added on both sides as long as the model allows."""
        monkeypatch.setattr(StandInTransformer, "max_seq_length", 8)
        text = "It rains. They leave. Paris waits. Trains stop. Night falls."
        paris = text.index("Paris")

        context = make_resolver()._extract_context(text, paris, paris + 5)

        assert context == "They leave. Paris waits. Trains stop."

    @pytest.mark.parametrize(
        "toponym, expected",
        [(" Paris", "Paris waits."), (" ", "Night falls.")],
        ids=["between two sentences", "after the last sentence"],
    )
    def test_toponym_starting_outside_of_a_sentence(
        self, make_resolver, monkeypatch, toponym, expected
    ):
        """Spaces between sentences belong to none of them."""
        monkeypatch.setattr(StandInTransformer, "max_seq_length", 4)
        text = "It rains. They leave. Paris waits. Trains stop. Night falls. "
        start = text.rindex(toponym)

        context = make_resolver()._extract_context(text, start, start + len(toponym))

        assert context == expected


@pytest.mark.unit
class TestGenerateDescription:
    """Test the descriptions candidates are compared by."""

    def test_names_type_and_hierarchy(self, make_resolver):
        """The description goes from the name to the largest area."""
        candidate = Feature("geonames", "1")

        description = make_resolver()._generate_description(candidate)

        assert description == "Paris (capital) in Ile-de-France, France"

    def test_leaves_out_what_is_missing(self, make_resolver):
        """Attributes the gazetteer does not record are skipped."""
        candidate = Feature("geonames", "3")

        description = make_resolver()._generate_description(candidate)

        assert description == "New York City (city)"

    def test_uses_a_custom_attribute_map(self, make_resolver):
        """The attribute map says where to find what."""
        resolver = make_resolver(attribute_map={"name": "country_name", "type": "name"})

        description = resolver._generate_description(Feature("geonames", "1"))

        assert description == "France (Paris)"


@pytest.mark.unit
class TestCalculateSimilarities:
    """Test the comparison of embeddings."""

    def test_is_the_cosine_similarity(self, make_resolver):
        """Direction counts, length does not."""
        similarities = make_resolver()._calculate_similarities(
            torch.tensor([1.0, 0.0]),
            [torch.tensor([3.0, 0.0]), torch.tensor([0.0, 1.0])],
        )

        assert similarities == pytest.approx([1.0, 0.0])

    def test_no_candidates(self, make_resolver):
        """Without candidates there are no similarities."""
        assert make_resolver()._calculate_similarities(torch.tensor([1.0]), []) == []


@pytest.mark.unit
class TestPrepareTrainingData:
    """Test the examples a resolver is trained on."""

    TEXT = "Paris is a city in Texas"

    def test_candidates_become_positive_and_negative_examples(self, make_resolver):
        """The annotated feature is the positive example, others are negative."""
        data = make_resolver()._prepare_training_data(
            [self.TEXT], [find(self.TEXT, "Paris")], [[Feature("geonames", "2")]]
        )

        assert data["sentence1"] == [self.TEXT, self.TEXT]
        assert dict(zip(data["sentence2"], data["label"])) == {
            "Paris (capital) in Ile-de-France, France": 0,
            "Paris (city) in Texas": 1,
        }

    def test_skips_toponyms_without_an_entry(self, make_resolver):
        """There is no correct candidate for a place the gazetteer lacks."""
        data = make_resolver()._prepare_training_data(
            [self.TEXT], [find(self.TEXT, "Paris")], [[Feature("geonames", None)]]
        )

        assert data == {"sentence1": [], "sentence2": [], "label": []}

    @pytest.mark.parametrize(
        "features",
        [[], [[]], [[Feature("geonames", "2"), Feature("geonames", "1")]]],
    )
    def test_rejects_features_that_do_not_line_up(self, make_resolver, features):
        """Training must not silently leave out what has no counterpart."""
        with pytest.raises(ValueError, match="shorter|longer"):
            make_resolver()._prepare_training_data(
                [self.TEXT], [find(self.TEXT, "Paris")], features
            )

    @pytest.mark.parametrize("identifier", ["2", None])
    def test_rejects_features_from_another_gazetteer(self, make_resolver, identifier):
        """Identifiers of another gazetteer would silently match nothing."""
        with pytest.raises(ValueError, match="does not belong to the gazetteer"):
            make_resolver()._prepare_training_data(
                [self.TEXT], [find(self.TEXT, "Paris")], [[Feature("x", identifier)]]
            )
