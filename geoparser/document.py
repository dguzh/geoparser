"""
The result of geoparsing a text.

A document is a text together with its annotations: the toponyms found in it,
each with the gazetteer feature it refers to.
"""

from __future__ import annotations

import typing as t
from dataclasses import dataclass

from geoparser.annotation import Annotation
from geoparser.gazetteer.feature import Feature
from geoparser.toponym import Toponym


@dataclass(frozen=True, slots=True)
class Document:
    """
    A text and its annotations.

    Attributes:
        text: The text
        annotations: The toponyms in the text, each with the feature it refers
            to, in order and without overlaps. Plain pairs of a toponym and a
            feature are accepted when creating a document.
    """

    text: str
    annotations: t.Tuple[Annotation, ...] = ()

    def __post_init__(self):
        """
        Check that the annotations fit the text.

        Raises:
            TypeError: If the text is not a string, or if an annotation is not a
                pair of a toponym and a feature
            ValueError: If a toponym does not fit the text or overlaps another
        """
        if not isinstance(self.text, str):
            raise TypeError(f"Expected a text, got {self.text!r}")
        annotations = tuple(_to_annotation(item) for item in self.annotations)
        object.__setattr__(self, "annotations", annotations)
        check_toponyms(self.text, self.toponyms)
        check_features(self.toponyms, self.features)

    @property
    def toponyms(self) -> t.Tuple[Toponym, ...]:
        """The toponyms of the annotations, for example to train a recognizer."""
        return tuple(annotation.toponym for annotation in self.annotations)

    @property
    def features(self) -> t.Tuple[Feature, ...]:
        """The features of the annotations, one per toponym."""
        return tuple(annotation.feature for annotation in self.annotations)

    def to_dict(self) -> t.Dict[str, t.Any]:
        """
        Return the document as JSON-serialisable dictionaries and lists.

        Features are represented by gazetteer and identifier. What the gazetteer
        records about them is not included.
        """
        return {
            "text": self.text,
            "annotations": [
                {
                    "toponym": {
                        "text": toponym.text,
                        "start": toponym.start,
                        "end": toponym.end,
                        "metadata": dict(toponym.metadata),
                    },
                    "feature": {
                        "gazetteer": feature.gazetteer,
                        "identifier": feature.identifier,
                        "metadata": dict(feature.metadata),
                    },
                }
                for toponym, feature in self.annotations
            ],
        }

    @classmethod
    def from_dict(cls, data: t.Mapping[str, t.Any]) -> "Document":
        """
        Create a document from what ``to_dict`` returned.

        Args:
            data: Dictionary with a text and its annotations. Metadata may be
                left out.

        Returns:
            The document
        """
        return cls(
            text=data["text"],
            annotations=tuple(
                _annotation_from_dict(annotation) for annotation in data["annotations"]
            ),
        )


def _annotation_from_dict(data: t.Mapping[str, t.Any]) -> Annotation:
    """Create an annotation from its representation in ``Document.to_dict``."""
    toponym, feature = data["toponym"], data["feature"]
    return Annotation(
        Toponym(
            text=toponym["text"],
            start=toponym["start"],
            end=toponym["end"],
            metadata=toponym.get("metadata") or {},
        ),
        Feature(
            gazetteer=feature["gazetteer"],
            identifier=feature["identifier"],
            metadata=feature.get("metadata"),
        ),
    )


def _to_annotation(item: t.Any) -> Annotation:
    """Convert a pair of a toponym and a feature to an annotation."""
    if isinstance(item, Annotation):
        return item
    try:
        toponym, feature = item
    except (TypeError, ValueError):
        raise TypeError(
            "An annotation is a pair of a toponym and the feature it refers to, "
            f"got {item!r}"
        ) from None
    return Annotation(toponym, feature)


def check_texts(texts: t.Iterable[str]) -> t.List[str]:
    """
    Check that several texts are what was passed, and return them as a list.

    Args:
        texts: The texts

    Returns:
        The texts

    Raises:
        TypeError: If a single text or something else than texts is passed
    """
    if isinstance(texts, str):
        raise TypeError("Expected several texts, got a single one. Pass a list.")
    if isinstance(texts, t.Mapping):
        raise TypeError(
            "Expected a list of texts, got a dictionary. Pass list(texts.values())."
        )
    texts = list(texts)
    for text in texts:
        if not isinstance(text, str):
            raise TypeError(
                f"Expected a text, got {text!r}. Where a text is missing, use an "
                "empty string."
            )
    return texts


def check_toponyms(text: str, toponyms: t.Sequence[Toponym]) -> None:
    """
    Check that toponyms fit the text they were found in.

    Args:
        text: The text
        toponyms: The toponyms found in it

    Raises:
        TypeError: If an element is not a toponym
        ValueError: If a toponym lies outside the text or does not match it, or
            if toponyms are out of order or overlap
    """
    previous = None
    for toponym in toponyms:
        if not isinstance(toponym, Toponym):
            raise TypeError(f"Expected a Toponym, got {type(toponym).__name__}")
        if not 0 <= toponym.start < toponym.end <= len(text):
            raise ValueError(
                f"{toponym} lies outside the text, which has {len(text)} characters"
            )
        found = text[toponym.start : toponym.end]
        if found != toponym.text:
            raise ValueError(
                f"{toponym} does not match the text, which reads {found!r} there"
            )
        if previous is not None:
            if toponym.start < previous.start:
                raise ValueError(f"{toponym} is out of order, it follows {previous}")
            if toponym.start < previous.end:
                raise ValueError(f"{toponym} overlaps {previous}")
        previous = toponym


def check_input(
    texts: t.Iterable[str], toponyms: t.Iterable[t.Iterable[Toponym]]
) -> t.Tuple[t.List[str], t.List[t.List[Toponym]]]:
    """
    Check that toponyms fit the texts they are passed with.

    Args:
        texts: The texts
        toponyms: The toponyms in each text

    Returns:
        The texts and the toponyms, as lists

    Raises:
        TypeError: If something else than texts and toponyms is passed
        ValueError: If there is not one list of toponyms per text, or if a
            toponym does not fit its text
    """
    texts = check_texts(texts)
    toponyms = [list(found) for found in toponyms]
    if len(toponyms) != len(texts):
        raise ValueError(
            f"Expected one list of toponyms per text, got {len(toponyms)} for "
            f"{len(texts)} texts"
        )
    for text, found in zip(texts, toponyms):
        check_toponyms(text, found)
    return texts, toponyms


def check_features(
    toponyms: t.Sequence[Toponym], features: t.Sequence[Feature]
) -> None:
    """
    Check that there is a feature for every toponym.

    Args:
        toponyms: The toponyms
        features: The features they refer to

    Raises:
        TypeError: If an element is not a feature
        ValueError: If the numbers differ
    """
    for feature in features:
        if not isinstance(feature, Feature):
            raise TypeError(
                f"Expected a Feature, got {type(feature).__name__}. A toponym without "
                "an entry in the gazetteer has a feature with the identifier None."
            )
    if len(toponyms) != len(features):
        raise ValueError(
            f"Expected one feature per toponym, got {len(features)} features for "
            f"{len(toponyms)} toponyms"
        )
