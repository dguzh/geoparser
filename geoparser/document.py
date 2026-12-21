"""
The result of geoparsing a text.

A document is a text together with the toponyms found in it and the gazetteer
features they refer to.
"""

from __future__ import annotations

import typing as t
from dataclasses import dataclass, field

from geoparser.gazetteer.feature import Feature


@dataclass(frozen=True, slots=True)
class Toponym:
    """
    A place name as written in a text.

    Attributes:
        text: The name as written
        start: Position of the first character in the text it was found in
        end: Position after the last character
        metadata: Anything a module or annotator wants to say beyond the
            toponym itself, such as a label or a score. Must be
            JSON-serialisable. Not compared.
    """

    text: str
    start: int
    end: int
    metadata: t.Mapping[str, t.Any] = field(default_factory=dict, compare=False)


@dataclass(frozen=True, slots=True)
class Document:
    """
    A text and what was found in it.

    Iterating over a document yields pairs of a toponym and its feature.

    Attributes:
        text: The text
        toponyms: The toponyms in the text, in order and without overlaps
        features: The feature each toponym refers to, one per toponym
    """

    text: str
    toponyms: t.Tuple[Toponym, ...] = ()
    features: t.Tuple[Feature, ...] = ()

    def __post_init__(self):
        """
        Check that text, toponyms and features belong together.

        Raises:
            TypeError: If toponyms or features are of another type
            ValueError: If they do not fit the text or each other
        """
        object.__setattr__(self, "toponyms", tuple(self.toponyms))
        object.__setattr__(self, "features", tuple(self.features))
        check_toponyms(self.text, self.toponyms)
        check_features(self.toponyms, self.features)

    def __iter__(self) -> t.Iterator[t.Tuple[Toponym, Feature]]:
        """Iterate over pairs of a toponym and its feature."""
        return zip(self.toponyms, self.features)

    def to_dict(self) -> t.Dict[str, t.Any]:
        """
        Return the document as JSON-serialisable dictionaries and lists.

        Features are represented by gazetteer and identifier. What the
        gazetteer records about them is not included.
        """
        return {
            "text": self.text,
            "toponyms": [
                {
                    "text": toponym.text,
                    "start": toponym.start,
                    "end": toponym.end,
                    "metadata": dict(toponym.metadata),
                }
                for toponym in self.toponyms
            ],
            "features": [
                {
                    "gazetteer": feature.gazetteer,
                    "identifier": feature.identifier,
                    "metadata": dict(feature.metadata),
                }
                for feature in self.features
            ],
        }

    @classmethod
    def from_dict(cls, data: t.Mapping[str, t.Any]) -> "Document":
        """
        Create a document from what ``to_dict`` returned.

        Args:
            data: Dictionary with text, toponyms and features. Metadata may be
                left out.

        Returns:
            The document
        """
        return cls(
            text=data["text"],
            toponyms=tuple(
                Toponym(
                    text=toponym["text"],
                    start=toponym["start"],
                    end=toponym["end"],
                    metadata=toponym.get("metadata") or {},
                )
                for toponym in data["toponyms"]
            ),
            features=tuple(
                Feature(
                    gazetteer=feature["gazetteer"],
                    identifier=feature["identifier"],
                    metadata=feature.get("metadata"),
                )
                for feature in data["features"]
            ),
        )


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
