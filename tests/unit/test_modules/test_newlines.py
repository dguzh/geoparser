"""
Unit tests for geoparser/modules/newlines.py
"""

import pytest

from geoparser.modules.newlines import NormalizedText

TEXT = "One\r\nTwo\nThree\rFour\r\n\r\nFive"


@pytest.mark.unit
class TestNormalizedText:
    """Test the conversion of line endings."""

    def test_converts_all_kinds_of_line_endings(self):
        """Every line ending becomes a single newline character."""
        assert NormalizedText(TEXT).text == "One\nTwo\nThree\nFour\n\nFive"

    @pytest.mark.parametrize("word", ["One", "Two", "Three", "Four", "Five"])
    def test_translates_positions_in_both_directions(self, word):
        """The same word is found in both texts."""
        normalized = NormalizedText(TEXT)
        start = normalized.text.index(word)
        end = start + len(word)

        assert normalized.to_original(start) == TEXT.index(word)
        assert TEXT[normalized.to_original(start) : normalized.to_original(end)] == word
        assert normalized.from_original(TEXT.index(word)) == start
        assert normalized.from_original(TEXT.index(word) + len(word)) == end

    def test_translates_a_span_across_a_line_ending(self):
        """A name broken across lines keeps its line ending in the original."""
        original = "in New\r\nYork City"
        normalized = NormalizedText(original)
        start = normalized.text.index("New")
        end = len(normalized.text)

        span = original[normalized.to_original(start) : normalized.to_original(end)]
        assert span == "New\r\nYork City"

    def test_leaves_other_texts_alone(self):
        """Without Windows line endings, positions do not change."""
        normalized = NormalizedText("One\nTwo")

        assert normalized.text == "One\nTwo"
        assert [normalized.to_original(p) for p in range(8)] == list(range(8))
        assert [normalized.from_original(p) for p in range(8)] == list(range(8))
