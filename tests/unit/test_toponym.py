"""
Unit tests for geoparser/toponym.py
"""

import dataclasses

import pytest

from geoparser.toponym import Toponym

PARIS = Toponym("Paris", 0, 5)
FRANCE = Toponym("France", 24, 30)


@pytest.mark.unit
class TestToponym:
    """Test the Toponym class."""

    def test_metadata_is_empty_by_default(self):
        """Without metadata, the mapping is empty and not shared."""
        assert PARIS.metadata == {}
        assert PARIS.metadata is not FRANCE.metadata

    def test_metadata_is_not_compared(self):
        """Metadata makes no difference to equality and hashing."""
        with_label = Toponym("Paris", 0, 5, metadata={"label": "GPE"})

        assert with_label == PARIS
        assert hash(with_label) == hash(PARIS)

    def test_position_is_compared(self):
        """The same name at another position is another toponym."""
        assert Toponym("Paris", 40, 45) != PARIS

    def test_is_immutable(self):
        """Attributes cannot be reassigned."""
        with pytest.raises(dataclasses.FrozenInstanceError):
            PARIS.start = 3

    def test_metadata_is_copied(self):
        """Changing the metadata of one toponym does not affect another."""
        metadata = {"label": "GPE"}
        first, second = (Toponym("Paris", 0, 5, metadata) for _ in range(2))

        first.metadata["note"] = "checked"

        assert second.metadata == metadata == {"label": "GPE"}

    def test_metadata_may_be_none(self):
        """None means the same as no metadata, as it does for features."""
        assert Toponym("Paris", 0, 5, None).metadata == {}
