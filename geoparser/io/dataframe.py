"""
Export of documents as a table.
"""

import typing as t
import warnings

import pandas as pd

from geoparser.gazetteer.feature import EntryNotFoundError, Feature
from geoparser.io.documents import Documents, each_document
from geoparser.toponym import Toponym

# Where columns come from, in the order of the table. True for a column that every
# table has, False for one or more that depend on the modules and the gazetteer.
_COLUMNS = {
    "document": True,
    "toponym.text": True,
    "toponym.start": True,
    "toponym.end": True,
    "toponym.metadata": False,
    "feature.gazetteer": True,
    "feature.identifier": True,
    "feature.metadata": False,
    "feature.data": False,
}


def to_dataframe(documents: Documents) -> pd.DataFrame:
    """
    Convert documents to a pandas DataFrame with one row per toponym.

    Columns are named after where a value comes from, for example
    ``toponym.text``, ``feature.identifier``, ``feature.data.name`` or
    ``feature.metadata.similarity``. The column ``document`` is the position of
    the document in the input, starting at 0.

    Cells without a value are empty. That is the case for everything the
    gazetteer would record about a toponym that was not resolved.

    Args:
        documents: One or more documents

    Returns:
        The table

    Warns:
        UserWarning: If the installed gazetteer does not have an entry that the
            documents refer to. What it would record is left empty.

    Raises:
        TypeError: If something else than documents is passed
        ValueError: If a gazetteer the documents refer to is not installed
    """
    rows = [row for _, row in create_rows(documents)]
    always = [column for column, fixed in _COLUMNS.items() if fixed]
    found = dict.fromkeys([*always, *(column for row in rows for column in row)])
    return pd.DataFrame(rows, columns=sorted(found, key=_position))


def create_rows(documents: Documents) -> t.List[t.Tuple[Feature, t.Dict[str, t.Any]]]:
    """
    Create one row per toponym, as both exports use it.

    Args:
        documents: One or more documents

    Returns:
        The feature of each toponym, with its row as a dictionary of column names
        to values
    """
    rows, missing = [], []
    for index, document in enumerate(each_document(documents)):
        for toponym, feature in document.annotations:
            try:
                data = feature.data
            except EntryNotFoundError:
                data = {}
                missing.append(feature)
            rows.append((feature, _create_row(index, toponym, feature, data)))
    if missing:
        warnings.warn(
            "What the gazetteer records is left out for "
            f"{len(missing)} of {len(rows)} toponyms, because they refer to entries "
            f"the installed gazetteer does not have, such as {missing[0]}. It may be "
            "older or newer than the one the documents were made with.",
            stacklevel=3,
        )
    return rows


def _create_row(
    index: int, toponym: Toponym, feature: Feature, data: t.Mapping[str, t.Any]
) -> t.Dict[str, t.Any]:
    """Create the row of a toponym."""
    return {
        "document": index,
        "toponym.text": toponym.text,
        "toponym.start": toponym.start,
        "toponym.end": toponym.end,
        **_prefix("toponym.metadata", toponym.metadata),
        "feature.gazetteer": feature.gazetteer,
        "feature.identifier": feature.identifier,
        **_prefix("feature.metadata", feature.metadata),
        **_prefix("feature.data", data),
    }


def _prefix(prefix: str, values: t.Mapping[str, t.Any]) -> t.Dict[str, t.Any]:
    """Name the entries of a mapping after where they come from."""
    return {f"{prefix}.{key}": value for key, value in values.items()}


def _position(column: str) -> int:
    """Return where a column belongs, so that related ones are next to each other."""
    origin = ".".join(column.split(".")[:2])
    return list(_COLUMNS).index(origin)
