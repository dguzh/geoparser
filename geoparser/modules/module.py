import json
import typing as t
from abc import ABC

from geoparser.gazetteer import Gazetteer


class Module(ABC):
    """
    Abstract base class of recognizers and resolvers.

    A module takes texts and returns what it found. It never modifies what it
    is given.
    """

    def __init__(self, **config: t.Any):
        """
        Initialize a module.

        Args:
            **config: The parameters the module was configured with. They
                describe the module in ``Geoparser.describe()`` and must be
                JSON-serialisable. A gazetteer is recorded by its name and the
                date it was built.
        """
        self.config = json.loads(
            json.dumps(config, sort_keys=True, default=_describe_gazetteer)
        )

    def __repr__(self) -> str:
        """Return the module's class name and configuration."""
        config = ", ".join(f"{key}={value!r}" for key, value in self.config.items())
        return f"{type(self).__name__}({config})"


def _describe_gazetteer(value: t.Any) -> t.Dict[str, t.Any]:
    """Represent a gazetteer in a module's configuration."""
    if isinstance(value, Gazetteer):
        return {"name": value.name, "created_at": value.created_at}
    raise TypeError(
        f"The configuration of a module must be JSON-serialisable, got "
        f"{type(value).__name__}"
    )
