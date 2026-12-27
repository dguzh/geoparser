import re
from bisect import bisect_left


class NormalizedText:
    """
    A text with its line endings converted to a single newline character.

    Language models and name lookup treat Windows line endings differently from
    others. A module can work on the converted text and translate positions to
    and from the original.
    """

    def __init__(self, original: str):
        """
        Convert the line endings of a text.

        Args:
            original: The text as the user gave it
        """
        self.text = original.replace("\r\n", "\n").replace("\r", "\n")
        # Only "\r\n" shifts positions, by one character each
        self._breaks = [match.start() for match in re.finditer("\r\n", original)]
        self._normalized_breaks = [
            position - index for index, position in enumerate(self._breaks)
        ]

    def to_original(self, position: int) -> int:
        """Translate a position in the converted text to the original."""
        return position + bisect_left(self._normalized_breaks, position)

    def from_original(self, position: int) -> int:
        """Translate a position in the original to the converted text."""
        return position - bisect_left(self._breaks, position)
