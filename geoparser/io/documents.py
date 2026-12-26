"""
Saving and loading of documents.

Documents are stored as JSON lines: one document per line, as
``Document.to_dict()`` represents it. Such a file can be written one document at
a time and appended to, which lets a long run be saved along the way and
continued after an interruption.
"""

import json
import os
import typing as t
from itertools import chain, islice
from pathlib import Path

from geoparser.document import Document

PathLike = t.Union[str, "os.PathLike[str]"]
Documents = t.Union[Document, t.Iterable[Document]]


def save_documents(
    documents: Documents, path: PathLike, *, append: bool = False
) -> None:
    """
    Save documents to a file, from which ``load_documents()`` restores them.

    Each document is written as soon as it is available, so when the documents
    come from ``Geoparser.pipe()``, an interrupted run keeps what was finished.

    Args:
        documents: One or more documents
        path: Path of the file, ending in ``.jsonl``. Its folder is created if it
            does not exist.
        append: If False, an existing file is replaced. If True, the documents
            are added to it.

    Raises:
        TypeError: If something else than documents is passed, or if the metadata
            holds something that cannot be saved
        ValueError: If the path does not end in ``.jsonl``
    """
    path = Path(path)
    if path.suffix.lower() != ".jsonl":
        raise ValueError(
            "Documents are saved as JSON lines, so the name of the file has to end in "
            f".jsonl, got '{path.name}'. Use to_dataframe() to create a table and "
            "to_geojson() to create a map."
        )

    lines = (_create_line(document) for document in each_document(documents))
    # Whatever fails before there is a first line leaves the file as it is
    first = list(islice(lines, 1))
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(
        path, "a" if append else "w", encoding="utf-8", newline="\n", buffering=1
    ) as file:
        if not _ends_with_newline(path):
            file.write("\n")
        for line in chain(first, lines):
            file.write(line)


def load_documents(path: PathLike) -> t.List[Document]:
    """
    Load the documents from a file that ``save_documents()`` wrote.

    Args:
        path: Path of the file

    Returns:
        The documents, in the order of the file

    Raises:
        ValueError: If a line is not a document
    """
    documents = []
    with open(path, "rb") as file:
        for number, line in enumerate(file, start=1):
            if line.strip():
                documents.append(_parse_line(line, number, path))
    return documents


def each_document(documents: Documents) -> t.Iterator[Document]:
    """
    Go through documents, of which there may be only one.

    Args:
        documents: One or more documents

    Yields:
        The documents

    Raises:
        TypeError: If something else than documents is passed
    """
    if isinstance(documents, Document):
        documents = [documents]
    for document in documents:
        if not isinstance(document, Document):
            raise TypeError(f"Expected documents, got {type(document).__name__}")
        yield document


def dump_json(data: t.Any) -> str:
    """
    Convert data to a line of JSON that other programs can read, too.

    Numbers and arrays of numpy and similar libraries, which models often return,
    become ordinary numbers and lists.

    Args:
        data: Dictionaries, lists and values

    Returns:
        The JSON, ending with a newline character

    Raises:
        TypeError: If a value cannot be represented in JSON
        ValueError: If a number is infinite or not a number
    """
    line = json.dumps(data, ensure_ascii=False, allow_nan=False, default=_convert_value)
    return line + "\n"


def _convert_value(value: t.Any) -> t.Any:
    """Convert a value that JSON does not know."""
    if hasattr(value, "tolist"):
        return value.tolist()
    raise TypeError(
        f"{value!r} cannot be saved. Metadata can hold texts, numbers, lists and "
        "dictionaries."
    )


def _create_line(document: Document) -> str:
    """Create the line of a file that holds a document."""
    return dump_json(document.to_dict())


def _parse_line(line: bytes, number: int, path: PathLike) -> Document:
    """Create the document that a line of a file holds."""
    try:
        data = json.loads(line)
    except ValueError as error:
        raise ValueError(
            f"Line {number} of {path} is not valid JSON. If saving was interrupted, "
            "the line is incomplete and can be deleted."
        ) from error
    try:
        return Document.from_dict(data)
    except (KeyError, TypeError, ValueError) as error:
        raise ValueError(
            f"Line {number} of {path} is not a document: {error!r}"
        ) from error


def _ends_with_newline(path: Path) -> bool:
    """Tell whether the last line of a file is terminated, if there is one."""
    if path.stat().st_size == 0:
        return True
    with open(path, "rb") as file:
        file.seek(-1, os.SEEK_END)
        return file.read() == b"\n"
