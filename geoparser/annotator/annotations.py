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

    A toponym marked as having no suitable location gets an absent feature. So
    does a toponym that was not annotated with a location at all. Because that
    is not the same, there is a warning about the latter.

    Args:
        path: Path of the file

    Returns:
        One document per annotated text

    Raises:
        ValueError: If the position of a toponym does not match its text
    """
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    gazetteer = data["gazetteer"]

    documents = []
    unannotated = total = 0
    for index, entry in enumerate(data["documents"]):
        text = entry["text"]
        annotations = sorted(entry["toponyms"], key=lambda toponym: toponym["start"])
        total += len(annotations)
        identifiers = [annotation.get("loc_id", "") for annotation in annotations]
        unannotated += identifiers.count("")
        try:
            document = Document(
                text=text,
                toponyms=tuple(
                    Toponym(
                        annotation.get(
                            "text", text[annotation["start"] : annotation["end"]]
                        ),
                        annotation["start"],
                        annotation["end"],
                    )
                    for annotation in annotations
                ),
                features=tuple(
                    Feature(gazetteer, identifier or None) for identifier in identifiers
                ),
            )
        except ValueError as error:
            raise ValueError(f"Document {index} in {path}: {error}") from error
        documents.append(document)

    if unannotated:
        warnings.warn(
            f"{unannotated} of {total} toponyms in {path} have not been annotated with "
            "a location. They are read as if the gazetteer had no entry for them, "
            "which makes no difference to training but does to evaluating a resolver.",
            stacklevel=2,
        )
    return documents
