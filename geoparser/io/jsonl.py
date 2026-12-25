"""
Reading and writing documents.

Documents are stored as JSON lines: one document per line, as
``Document.to_dict()`` represents it. Such a file can be read one document at a
time and appended to, which lets a long run be saved along the way and continued
after an interruption.

What produced the documents can be described in a second file next to it.
"""

import json
import os
import typing as t
from pathlib import Path

from geoparser.document import Document

PathLike = t.Union[str, "os.PathLike[str]"]


def write_jsonl(
    documents: t.Iterable[Document],
    path: PathLike,
    *,
    append: bool = False,
    description: t.Optional[t.Mapping[str, t.Any]] = None,
) -> None:
    """
    Write documents to a file.

    Each document is written as soon as it is available, so when the documents
    come from ``Geoparser.pipe()``, an interrupted run keeps what was finished.

    Args:
        documents: The documents
        path: Path of the file, conventionally ending in ``.jsonl``
        append: If True, add the documents to the file if it exists. If False,
            replace the file and its description.
        description: What produced the documents, usually from
            ``Geoparser.describe()``. Written next to the file:
            ``results.jsonl`` gets ``results.meta.json``.

    Raises:
        TypeError: If a single document is passed instead of several
        ValueError: If the documents to append were produced differently from
            those in the file, or if that cannot be told because the file has no
            description
    """
    # Fails for a single document, before the file is touched
    documents = iter(documents)
    path = Path(path)
    continues = append and path.exists() and path.stat().st_size > 0
    if continues and description is not None:
        _check_description(path, description)

    with open(
        path, "a" if append else "w", encoding="utf-8", newline="\n", buffering=1
    ) as file:
        if not continues:
            _write_description(path, description)
        elif not _ends_with_newline(path):
            file.write("\n")
        for document in documents:
            file.write(_dumps(document.to_dict()) + "\n")


def read_jsonl(path: PathLike) -> t.List[Document]:
    """
    Read all documents from a file.

    Args:
        path: Path of the file

    Returns:
        The documents, in the order of the file

    Raises:
        ValueError: If a line is not a document
    """
    return list(iter_jsonl(path))


def iter_jsonl(path: PathLike) -> t.Iterator[Document]:
    """
    Read documents from a file one at a time.

    Args:
        path: Path of the file

    Yields:
        The documents, in the order of the file

    Raises:
        ValueError: If a line is not a document
    """
    with open(path, "rb") as file:
        for number, line in enumerate(file, start=1):
            if not line.strip():
                continue
            try:
                data = json.loads(line)
            except ValueError as error:
                raise ValueError(
                    f"Line {number} of {path} is not valid JSON. If writing the file "
                    "was interrupted, the line is incomplete and can be deleted."
                ) from error
            try:
                document = Document.from_dict(data)
            except (KeyError, TypeError, ValueError) as error:
                raise ValueError(
                    f"Line {number} of {path} is not a document: {error!r}"
                ) from error
            yield document


def read_description(path: PathLike) -> t.Optional[t.Dict[str, t.Any]]:
    """
    Read the description of what produced the documents in a file.

    Args:
        path: Path of the file with the documents

    Returns:
        The description, or None if there is none
    """
    description_path = _description_path(Path(path))
    if not description_path.exists():
        return None
    return json.loads(description_path.read_text(encoding="utf-8"))


def _description_path(path: Path) -> Path:
    """Return the path of the description of a file."""
    return path.with_suffix(".meta.json")


def _write_description(
    path: Path, description: t.Optional[t.Mapping[str, t.Any]]
) -> None:
    """Write the description of a new file, or remove that of the file it replaces."""
    description_path = _description_path(path)
    if description is None:
        description_path.unlink(missing_ok=True)
    else:
        description_path.write_text(
            _dumps(description, indent=2) + "\n", encoding="utf-8"
        )


def _check_description(path: Path, description: t.Mapping[str, t.Any]) -> None:
    """Check that documents to append were produced like those in a file."""
    existing = read_description(path)
    if existing is None:
        raise ValueError(
            f"{path} has no description, so it is unknown whether its documents were "
            "produced in the same way as those to append"
        )
    differences = list(_differences(existing, json.loads(_dumps(description))))
    if differences:
        raise ValueError(
            f"The documents in {path} were produced differently from those to append: "
            + "; ".join(differences)
        )


def _differences(old: t.Any, new: t.Any, name: str = "") -> t.Iterator[str]:
    """Yield what differs between two descriptions, by the path of its keys."""
    if isinstance(old, dict) and isinstance(new, dict):
        for key in sorted({*old, *new}):
            yield from _differences(old.get(key), new.get(key), f"{name}.{key}")
    elif old != new:
        yield f"{name.lstrip('.')} was {old!r} and is now {new!r}"


def _ends_with_newline(path: Path) -> bool:
    """Tell whether the last line of a file is terminated."""
    with open(path, "rb") as file:
        file.seek(-1, os.SEEK_END)
        return file.read() == b"\n"


def _dumps(data: t.Any, **options: t.Any) -> str:
    """Convert data to JSON that other programs can read, too."""
    return json.dumps(data, ensure_ascii=False, allow_nan=False, **options)
