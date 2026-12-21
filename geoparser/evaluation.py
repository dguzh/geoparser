"""
Evaluation of recognizers and resolvers.

Each stage is evaluated on its own. A recognizer is compared to the toponyms of
a gold standard. A resolver is given the toponyms of the gold standard, and
compared to its features.
"""

import typing as t
from dataclasses import dataclass
from itertools import chain
from statistics import fmean, median

from pyproj import Geod

from geoparser.gazetteer.feature import Feature
from geoparser.gazetteer.projection import to_wgs84
from geoparser.toponym import Toponym

_EARTH = Geod(ellps="WGS84")


@dataclass(frozen=True)
class RecognitionScores:
    """
    How well predicted toponyms match those of a gold standard.

    Attributes:
        precision: Share of the predicted toponyms that are correct
        recall: Share of the toponyms in the gold standard that were found
        f1: Harmonic mean of precision and recall
        true_positives: Number of toponyms that were found
        false_positives: Number of predicted toponyms that are not in the gold
            standard
        false_negatives: Number of toponyms in the gold standard that were not
            found
    """

    precision: float
    recall: float
    f1: float
    true_positives: int
    false_positives: int
    false_negatives: int


@dataclass(frozen=True)
class ResolutionScores:
    """
    How well predicted features match those of a gold standard.

    Scores are None where there is nothing to compute them from.

    Attributes:
        accuracy: Share of all toponyms with the correct feature. If the gold
            standard says that the gazetteer has no entry, that is the correct
            answer.
        accuracy_within_distance: Share of the located toponyms that were
            resolved to a place within ``distance_km`` of the correct one. A
            toponym that was not resolved counts as wrong.
        mean_error_km: Mean distance between predicted and correct place, over
            the measured toponyms
        median_error_km: Median of the same distances
        distance_km: The distance ``accuracy_within_distance`` refers to
        toponyms: Number of toponyms
        located: Number of toponyms whose correct feature has a geometry
        measured: Number of located toponyms whose predicted feature has a
            geometry, too. If this is much smaller than ``located``, the mean and
            median error describe only a part of the toponyms.
    """

    accuracy: t.Optional[float]
    accuracy_within_distance: t.Optional[float]
    mean_error_km: t.Optional[float]
    median_error_km: t.Optional[float]
    distance_km: float
    toponyms: int
    located: int
    measured: int


def evaluate_recognition(
    gold: t.Sequence[t.Sequence[Toponym]],
    predicted: t.Sequence[t.Sequence[Toponym]],
) -> RecognitionScores:
    """
    Compare predicted toponyms to those of a gold standard.

    A predicted toponym is correct if there is one at exactly the same position
    in the gold standard. If there are no toponyms on either side, all scores
    are 1.

    Args:
        gold: The correct toponyms of each text
        predicted: The predicted toponyms of each text, as a recognizer returns
            them

    Returns:
        The scores over all toponyms

    Raises:
        TypeError: If something else than toponyms is passed
        ValueError: If gold and predicted toponyms are not from the same texts
    """
    _check_shape(gold, predicted, Toponym)

    true_positives = false_positives = false_negatives = 0
    for index, (gold_toponyms, predicted_toponyms) in enumerate(zip(gold, predicted)):
        gold_spans = {(x.start, x.end): x.text for x in gold_toponyms}
        predicted_spans = {(x.start, x.end): x.text for x in predicted_toponyms}
        found = gold_spans.keys() & predicted_spans.keys()
        for span in found:
            if gold_spans[span] != predicted_spans[span]:
                raise ValueError(
                    f"The toponyms at index {index} are from different texts: at "
                    f"position {span[0]}, one has {gold_spans[span]!r} and the other "
                    f"{predicted_spans[span]!r}"
                )
        true_positives += len(found)
        false_positives += len(predicted_spans) - len(found)
        false_negatives += len(gold_spans) - len(found)

    errors = false_positives + false_negatives
    return RecognitionScores(
        precision=_share(true_positives, false_positives, errors),
        recall=_share(true_positives, false_negatives, errors),
        f1=_share(2 * true_positives, errors, errors),
        true_positives=true_positives,
        false_positives=false_positives,
        false_negatives=false_negatives,
    )


def evaluate_resolution(
    gold: t.Sequence[t.Sequence[Feature]],
    predicted: t.Sequence[t.Sequence[Feature]],
    *,
    distance_km: float = 161,
) -> ResolutionScores:
    """
    Compare predicted features to those of a gold standard.

    Both must refer to the same toponyms, so the resolver has to be given the
    toponyms of the gold standard. Passing the features of two resolvers
    measures how much they agree.

    Distances are measured between the centers of the geometries.

    Args:
        gold: The correct features, one per toponym of each text
        predicted: The predicted features, as a resolver returns them
        distance_km: Distance within which a predicted place counts as correct
            for ``accuracy_within_distance``. 161 km, or 100 miles, is common in
            the literature.

    Returns:
        The scores over all toponyms

    Raises:
        TypeError: If something else than features is passed
        ValueError: If gold and predicted features do not refer to the same
            toponyms, or if a gazetteer needed for the distances is not
            installed
    """
    _check_shape(gold, predicted, Feature)
    for index, (gold_features, predicted_features) in enumerate(zip(gold, predicted)):
        if len(gold_features) != len(predicted_features):
            raise ValueError(
                f"The features at index {index} do not refer to the same toponyms: "
                f"there are {len(gold_features)} in the gold standard and "
                f"{len(predicted_features)} predicted. A resolver is evaluated on the "
                "toponyms of the gold standard."
            )

    pairs = list(zip(chain.from_iterable(gold), chain.from_iterable(predicted)))
    located = [(g, p) for g, p in pairs if g.geometry is not None]
    distances = [_distance_km(g, p) for g, p in located if p.geometry is not None]

    return ResolutionScores(
        accuracy=sum(g == p for g, p in pairs) / len(pairs) if pairs else None,
        accuracy_within_distance=(
            sum(distance <= distance_km for distance in distances) / len(located)
            if located
            else None
        ),
        mean_error_km=fmean(distances) if distances else None,
        median_error_km=median(distances) if distances else None,
        distance_km=distance_km,
        toponyms=len(pairs),
        located=len(located),
        measured=len(distances),
    )


def _check_shape(gold: t.Sequence, predicted: t.Sequence, expected: type) -> None:
    """Check that both sides cover the same number of texts, and their type."""
    if len(gold) != len(predicted):
        raise ValueError(
            f"The gold standard covers {len(gold)} texts, but there are predictions "
            f"for {len(predicted)}"
        )
    for item in chain(chain.from_iterable(gold), chain.from_iterable(predicted)):
        if not isinstance(item, expected):
            raise TypeError(
                f"Expected a list of {expected.__name__} objects for each text, "
                f"got {type(item).__name__}"
            )


def _share(correct: int, wrong: int, errors: int) -> float:
    """Return the share of correct ones, which is 1 if there was nothing to find."""
    if correct + wrong == 0:
        return 0.0 if errors else 1.0
    return correct / (correct + wrong)


def _distance_km(a: Feature, b: Feature) -> float:
    """Return the distance between two features on the earth's surface."""
    start = to_wgs84(a.geometry.centroid, a.crs)
    end = to_wgs84(b.geometry.centroid, b.crs)
    _, _, meters = _EARTH.inv(start.x, start.y, end.x, end.y)
    return meters / 1000
