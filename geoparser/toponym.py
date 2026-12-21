"""
A place name found in a text.
"""

from __future__ import annotations

import typing as t
from dataclasses import dataclass, field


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
