"""
Export of documents as a table.
"""

import typing as t

from geoparser.document import Document, check_documents
from geoparser.gazetteer.feature import Feature
from geoparser.toponym import Toponym


def to_records(documents: t.Iterable[Document]) -> t.List[t.Dict[str, t.Any]]:
    """
    Convert documents to a table with one row per toponym.

    The result can be passed to ``pandas.DataFrame()``, among others. Columns are
    named after where a value comes from, for example ``toponym.text``,
    ``feature.identifier``, ``feature.data.name`` or ``feature.metadata.score``.
    The column ``document`` is the position of the document in the input.

    A row only has the columns there is a value for. Which attributes a feature
    has depends on the gazetteer, and a toponym that was not resolved has none.

    Args:
        documents: The documents

    Returns:
        One dictionary per toponym

    Raises:
        TypeError: If a single document is passed instead of several
    """
    check_documents(documents)
    return [
        create_record(index, toponym, feature)
        for index, document in enumerate(documents)
        for toponym, feature in document
    ]


def create_record(index: int, toponym: Toponym, feature: Feature) -> t.Dict[str, t.Any]:
    """
    Create the row of a toponym.

    Args:
        index: Position of the document in the input
        toponym: The toponym
        feature: The feature it refers to

    Returns:
        Dictionary of column names to values
    """
    return {
        "document": index,
        "toponym.text": toponym.text,
        "toponym.start": toponym.start,
        "toponym.end": toponym.end,
        **_prefix("toponym.metadata", toponym.metadata),
        "feature.gazetteer": feature.gazetteer,
        "feature.identifier": feature.identifier,
        **_prefix("feature.metadata", feature.metadata),
        **_prefix("feature.data", feature.data),
    }


def _prefix(prefix: str, values: t.Mapping[str, t.Any]) -> t.Dict[str, t.Any]:
    """Name the entries of a mapping after where they come from."""
    return {f"{prefix}.{key}": value for key, value in values.items()}
