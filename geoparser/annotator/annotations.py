"""
Reading the annotations exported from the annotator.
"""

import json
import os
import typing as t
import warnings
from pathlib import Path

from geoparser.document import Document
from geoparser.gazetteer.feature import Feature
from geoparser.toponym import Toponym


def read_annotations(path: t.Union[str, "os.PathLike[str]"]) -> t.List[Document]:
    """
    Read a file downloaded from the annotator.

    Texts that were never opened in the annotator are left out, because nobody has
    looked for toponyms in them. There is a warning about it.

    A toponym marked as having no suitable location gets an absent feature. So
    does a toponym that was not annotated with a location at all. Because that
    is not the same, there is a warning about the latter.

    Args:
        path: Path of the file

    Returns:
        One document per annotated text

    Warns:
        UserWarning: If texts were not opened, or toponyms not annotated

    Raises:
        ValueError: If the position of a toponym does not match its text
    """
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    gazetteer = data["gazetteer"]

    documents = []
    unopened = unannotated = total = 0
    for index, entry in enumerate(data["documents"]):
        text = entry["text"]
        if entry.get("spacy_applied") is False and not entry["toponyms"]:
            unopened += 1
            continue
        annotations = []
        for toponym in sorted(entry["toponyms"], key=lambda item: item["start"]):
            start, end = toponym["start"], toponym["end"]
            identifier = toponym.get("loc_id", "")
            total += 1
            unannotated += identifier == ""
            annotations.append(
                (
                    Toponym(toponym.get("text", text[start:end]), start, end),
                    Feature(gazetteer, identifier or None),
                )
            )
        try:
            document = Document(text, tuple(annotations))
        except ValueError as error:
            raise ValueError(f"Document {index} in {path}: {error}") from error
        documents.append(document)

    if unopened:
        warnings.warn(
            f"{unopened} of {len(data['documents'])} texts in {path} were never opened "
            "in the annotator. They are left out, since they would otherwise count as "
            "texts without any toponyms.",
            stacklevel=2,
        )
    if unannotated:
        warnings.warn(
            f"{unannotated} of {total} toponyms in {path} have not been annotated with "
            "a location. They are read as if the gazetteer had no entry for them, "
            "which makes no difference to training but does to evaluating a resolver.",
            stacklevel=2,
        )
    return documents
