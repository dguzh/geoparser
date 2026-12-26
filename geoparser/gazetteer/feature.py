"""
A pointer to an entry in a gazetteer.

A feature is identified by the name of its gazetteer and the identifier of the
entry. What the gazetteer records about the entry is loaded from the installed
gazetteer on first access, so features can be created, compared and saved
without it.
"""

from __future__ import annotations

import json
import typing as t

from shapely import wkb
from shapely.geometry.base import BaseGeometry

if t.TYPE_CHECKING:
    from geoparser.gazetteer.artifact import GazetteerArtifact


class EntryNotFoundError(ValueError):
    """The installed gazetteer has no entry with the identifier of a feature."""


class FeatureRow(t.NamedTuple):
    """The row of a feature in a gazetteer artifact."""

    id: int
    identifier: str
    source: str
    data: str
    geometry: t.Optional[bytes]


class Feature:
    """
    An entry in a gazetteer, or the statement that the gazetteer has none.

    A feature whose identifier is None states that the gazetteer has no entry
    for a toponym. It is falsy, so ``if not feature:`` is the check for a
    toponym that was not resolved.

    Features are immutable. Two features are equal if they have the same
    gazetteer and identifier; metadata is not compared.
    """

    __slots__ = (
        "_gazetteer",
        "_identifier",
        "_metadata",
        "_artifact",
        "_row",
        "_data",
        "_geometry",
        "_names",
    )

    def __init__(
        self,
        gazetteer: str,
        identifier: t.Optional[str],
        metadata: t.Optional[t.Mapping[str, t.Any]] = None,
    ):
        """
        Initialize a feature.

        Args:
            gazetteer: Name of the gazetteer
            identifier: Identifier of the entry within the gazetteer, or None
                if the gazetteer has no entry
            metadata: Anything a module or annotator wants to say beyond the
                feature itself, such as a score. Must be JSON-serialisable.

        Raises:
            TypeError: If the gazetteer or the identifier is not a string.
                Identifiers are strings even where they look like numbers, and
                a feature with a number would never equal one from a gazetteer.
        """
        if not isinstance(gazetteer, str):
            raise TypeError(
                "The gazetteer of a feature is given by its name, "
                f"got {type(gazetteer).__name__}"
            )
        if identifier is not None and not isinstance(identifier, str):
            raise TypeError(
                "The identifier of a feature is a string or None, "
                f"got {type(identifier).__name__}"
            )
        self._gazetteer = gazetteer
        self._identifier = identifier
        self._metadata = dict(metadata or {})
        self._artifact: t.Optional["GazetteerArtifact"] = None
        self._row: t.Optional[FeatureRow] = None
        self._data: t.Optional[t.Dict[str, t.Any]] = None
        self._geometry: t.Optional[BaseGeometry] = None
        self._names: t.Optional[t.List[str]] = None

    @classmethod
    def _from_row(cls, artifact: "GazetteerArtifact", row: FeatureRow) -> "Feature":
        """
        Create a feature that already carries its content.

        Args:
            artifact: The artifact the row was read from
            row: The feature's row

        Returns:
            Feature that needs no further lookup for its data and geometry
        """
        feature = cls(artifact.name, row.identifier)
        feature._artifact = artifact
        feature._row = row
        return feature

    @property
    def gazetteer(self) -> str:
        """Name of the gazetteer."""
        return self._gazetteer

    @property
    def identifier(self) -> t.Optional[str]:
        """Identifier of the entry, or None if the gazetteer has no entry."""
        return self._identifier

    @property
    def metadata(self) -> t.Dict[str, t.Any]:
        """What the module or annotator said beyond the feature itself."""
        return self._metadata

    @property
    def data(self) -> t.Dict[str, t.Any]:
        """
        What the gazetteer records about the entry.

        Which keys exist depends on the gazetteer. Empty if the feature is
        absent.
        """
        if self._data is None:
            self._data = json.loads(self._load().data) if self else {}
        return self._data

    @property
    def geometry(self) -> t.Optional[BaseGeometry]:
        """
        The entry's geometry as a Shapely object.

        The geometry is in the gazetteer's coordinate reference system, see
        ``Feature.crs``. None if the gazetteer records no geometry or the
        feature is absent.
        """
        if self._geometry is None and self:
            geometry = self._load().geometry
            if geometry is not None:
                self._geometry = wkb.loads(bytes(geometry))
        return self._geometry

    @property
    def names(self) -> t.List[str]:
        """All searchable names of the entry. Empty if the feature is absent."""
        if self._names is None:
            self._names = (
                self._open().get_feature_names(self._load().id) if self else []
            )
        return self._names

    @property
    def source(self) -> t.Optional[str]:
        """
        Name of the gazetteer source the entry was built from.

        Tells entries of different kinds apart where their data does not. None
        if the feature is absent.
        """
        return self._load().source if self else None

    @property
    def crs(self) -> str:
        """Coordinate reference system of the gazetteer's geometries."""
        return self._open().crs

    def with_metadata(self, metadata: t.Mapping[str, t.Any]) -> "Feature":
        """
        Return a copy of this feature with other metadata.

        The copy keeps what was already loaded from the gazetteer.

        Args:
            metadata: The metadata of the copy

        Returns:
            Feature with the same gazetteer and identifier
        """
        feature = type(self)(self._gazetteer, self._identifier, metadata)
        feature._artifact = self._artifact
        feature._row = self._row
        feature._data = self._data
        feature._geometry = self._geometry
        feature._names = self._names
        return feature

    def _open(self) -> "GazetteerArtifact":
        """
        Return the artifact of the feature's gazetteer.

        Raises:
            ValueError: If the gazetteer is not installed
        """
        if self._artifact is None:
            from geoparser.gazetteer.artifact import open_artifact

            self._artifact = open_artifact(self._gazetteer)
        return self._artifact

    def _load(self) -> FeatureRow:
        """
        Return the feature's row, reading it from the gazetteer if needed.

        Raises:
            EntryNotFoundError: If the gazetteer has no entry with this identifier
            ValueError: If the gazetteer is not installed
        """
        if self._row is None:
            row = self._open().find_row(self._identifier)
            if row is None:
                raise EntryNotFoundError(
                    f"The installed gazetteer '{self._gazetteer}' has no entry with "
                    f"identifier '{self._identifier}'. The identifier may be wrong, or "
                    "the installed gazetteer may be older or newer than the one the "
                    "feature was taken from."
                )
            self._row = row
        return self._row

    def __bool__(self) -> bool:
        """A feature is falsy if the gazetteer has no entry."""
        return self._identifier is not None

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Feature):
            return NotImplemented
        return (
            self._gazetteer == other._gazetteer
            and self._identifier == other._identifier
        )

    def __hash__(self) -> int:
        return hash((self._gazetteer, self._identifier))

    def __reduce__(self) -> t.Tuple:
        """Pickle and copy only what identifies the feature, not open files."""
        return type(self), (self._gazetteer, self._identifier, self._metadata)

    def __repr__(self) -> str:
        """Return the gazetteer and identifier, or None for an absent feature."""
        return f"Feature({self._gazetteer}:{self._identifier})"
