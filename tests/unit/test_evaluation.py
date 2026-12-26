"""
Unit tests for geoparser/evaluation.py
"""

import pytest
from shapely.geometry import Point, box

from geoparser import Document, Feature, Toponym
from geoparser.evaluation import evaluate_recognition, evaluate_resolution

PARIS, FRANCE = Toponym("Paris", 0, 5), Toponym("France", 24, 30)
CAPITAL = Toponym("capital", 13, 20)


@pytest.mark.unit
class TestEvaluateRecognition:
    """Test evaluate_recognition()."""

    def test_perfect_prediction(self):
        """All scores are 1 if everything was found and nothing else."""
        scores = evaluate_recognition([[PARIS, FRANCE], []], [[PARIS, FRANCE], []])

        assert (scores.precision, scores.recall, scores.f1) == (1, 1, 1)

    def test_scores_over_all_texts(self):
        """Counts are summed over the texts before the scores are computed."""
        gold = [[PARIS, FRANCE], [PARIS], []]
        predicted = [[PARIS, CAPITAL], [], [CAPITAL]]

        scores = evaluate_recognition(gold, predicted)

        assert scores.true_positives == 1
        assert scores.false_positives == 2
        assert scores.false_negatives == 2
        assert scores.precision == pytest.approx(1 / 3)
        assert scores.recall == pytest.approx(1 / 3)
        assert scores.f1 == pytest.approx(1 / 3)

    def test_f1_is_the_harmonic_mean(self):
        """F1 is computed from precision and recall."""
        scores = evaluate_recognition([[PARIS, FRANCE]], [[PARIS]])

        assert (scores.precision, scores.recall) == (1, 0.5)
        assert scores.f1 == pytest.approx(2 * 1 * 0.5 / 1.5)

    def test_position_must_match_exactly(self):
        """A toponym that is only partly found counts as missed and as wrong."""
        gold, predicted = Toponym("New York City", 0, 13), Toponym("New York", 0, 8)

        scores = evaluate_recognition([[gold]], [[predicted]])

        assert scores.f1 == 0
        assert (scores.false_positives, scores.false_negatives) == (1, 1)

    def test_nothing_predicted(self):
        """A recognizer that finds nothing gets no credit for its precision."""
        scores = evaluate_recognition([[PARIS]], [[]])

        assert (scores.precision, scores.recall, scores.f1) == (0, 0, 0)

    def test_nothing_to_find(self):
        """Finding nothing where there is nothing is right, anything else wrong."""
        assert evaluate_recognition([[]], [[]]).f1 == 1
        scores = evaluate_recognition([[]], [[PARIS]])
        assert (scores.precision, scores.recall, scores.f1) == (0, 0, 0)

    def test_accepts_toponyms_of_documents(self):
        """The toponyms of a document are a tuple, those of a recognizer a list."""
        document = Document("Paris", [(PARIS, Feature("g", None))])

        assert evaluate_recognition([document.toponyms], [[PARIS]]).f1 == 1

    def test_rejects_different_numbers_of_texts(self):
        """Both sides must cover the same texts."""
        with pytest.raises(ValueError, match="2 texts, but .* for 1"):
            evaluate_recognition([[PARIS], []], [[PARIS]])

    def test_rejects_toponyms_from_different_texts(self):
        """The same position with another name gives a mix-up away."""
        with pytest.raises(ValueError, match="index 1 .* 'Paris' .* 'Spain'"):
            evaluate_recognition([[], [PARIS]], [[], [Toponym("Spain", 0, 5)]])

    def test_rejects_annotations(self):
        """Annotations contain the features as well, which are not compared."""
        document = Document("Paris", [(PARIS, Feature("g", None))])

        with pytest.raises(TypeError, match="Toponym objects .* got Annotation"):
            evaluate_recognition([document.annotations], [document.annotations])

    def test_rejects_documents(self):
        """Documents have to be taken apart first."""
        document = Document("Paris", [(PARIS, Feature("g", None))])

        with pytest.raises(TypeError, match="not iterable"):
            evaluate_recognition([document], [document])


def feature(identifier):
    """A feature of the gazetteer below."""
    return Feature("testgaz", identifier)


@pytest.fixture(autouse=True)
def gazetteer(make_artifact):
    """Four places on the equator, where a degree is 111.32 km, one without."""
    make_artifact(
        features=[
            {"identifier": "0", "geometry": Point(0, 0).wkb},
            {"identifier": "1", "geometry": Point(1, 0).wkb},
            {"identifier": "10", "geometry": Point(10, 0).wkb},
            {"identifier": "area", "geometry": box(1, -1, 3, 1).wkb},
            {"identifier": "unknown"},
        ]
    )


@pytest.mark.unit
class TestEvaluateResolution:
    """Test evaluate_resolution()."""

    def test_perfect_prediction(self):
        """Every feature is correct, including the absent one."""
        features = [[feature("0"), feature(None)], [feature("unknown")]]

        scores = evaluate_resolution(features, features)

        assert scores.accuracy == 1
        assert scores.accuracy_within_distance == 1
        assert scores.toponyms == 3

    def test_nearby_places(self):
        """A place close to the correct one counts for one accuracy only."""
        gold = [[feature("0"), feature("0"), feature("0")]]
        predicted = [[feature("0"), feature("1"), feature("10")]]

        scores = evaluate_resolution(gold, predicted)

        assert scores.accuracy == pytest.approx(1 / 3)
        assert scores.accuracy_within_distance == pytest.approx(2 / 3)
        assert scores.distance_km == 161

    @pytest.mark.parametrize("distance, accuracy", [(111, 0), (112, 1)])
    def test_distance_can_be_chosen(self, distance, accuracy):
        """The two places are 111.32 km apart."""
        scores = evaluate_resolution(
            [[feature("0")]], [[feature("1")]], distance_km=distance
        )

        assert scores.accuracy_within_distance == accuracy
        assert scores.distance_km == distance

    @pytest.mark.parametrize(
        "gold, predicted, accuracy",
        [(None, None, 1), (None, "0", 0), ("0", None, 0)],
    )
    def test_absent_features(self, gold, predicted, accuracy):
        """Only agreeing that there is no entry is correct, in both scores."""
        scores = evaluate_resolution([[feature(gold)]], [[feature(predicted)]])

        assert scores.accuracy == accuracy
        assert scores.accuracy_within_distance == accuracy

    def test_features_without_a_geometry(self):
        """Without a location, only the same feature is correct."""
        gold = [[feature("unknown"), feature("unknown"), feature("0")]]
        predicted = [[feature("unknown"), feature("0"), feature("unknown")]]

        scores = evaluate_resolution(gold, predicted)

        assert scores.accuracy_within_distance == pytest.approx(1 / 3)

    @pytest.mark.parametrize("distance, accuracy", [(111, 0), (112, 1)])
    def test_areas_are_measured_from_their_center(self, distance, accuracy):
        """The area starts at the place, but its center is a degree away."""
        scores = evaluate_resolution(
            [[feature("1")]], [[feature("area")]], distance_km=distance
        )

        assert scores.accuracy_within_distance == accuracy

    def test_coordinates_are_converted(self, make_artifact):
        """Gazetteers can have different coordinate reference systems."""
        make_artifact(
            name="swiss",
            crs="EPSG:2056",
            features=[{"identifier": "1", "geometry": Point(2600000, 1200000).wkb}],
        )
        make_artifact(
            name="world",
            features=[{"identifier": "1", "geometry": Point(7.4386, 46.9511).wkb}],
        )

        scores = evaluate_resolution(
            [[Feature("world", "1")]], [[Feature("swiss", "1")]], distance_km=0.1
        )

        assert scores.accuracy == 0
        assert scores.accuracy_within_distance == 1

    def test_no_toponyms(self):
        """Without toponyms there is nothing to say about a resolver."""
        scores = evaluate_resolution([[]], [[]])

        assert scores.accuracy is None
        assert scores.accuracy_within_distance is None
        assert scores.toponyms == 0

    def test_rejects_features_for_other_toponyms(self):
        """Features for the toponyms a recognizer found do not line up."""
        with pytest.raises(
            ValueError, match="index 0 .* toponyms of the gold standard"
        ):
            evaluate_resolution([[feature("0")]], [[feature("0"), feature("1")]])

    def test_rejects_different_numbers_of_texts(self):
        """Both sides must cover the same texts."""
        with pytest.raises(ValueError, match="1 texts, but .* for 2"):
            evaluate_resolution([[]], [[], []])


@pytest.mark.unit
class TestIterators:
    """Test that iterators are not used up by the checks."""

    def test_recognition(self):
        """A filtered list of toponyms is an iterator."""
        toponym = Toponym("Bern", 0, 4)

        scores = evaluate_recognition([[toponym]], [filter(None, [toponym])])

        assert scores.recall == 1

    def test_resolution(self):
        """A generator of features is one as well."""
        feature = Feature("geonames", "1")

        scores = evaluate_resolution([[feature]], [(f for f in [feature])])

        assert scores.accuracy == 1
