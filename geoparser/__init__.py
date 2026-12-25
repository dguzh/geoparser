from geoparser.annotation import Annotation
from geoparser.document import Document
from geoparser.gazetteer import Feature, Gazetteer
from geoparser.geoparser import Geoparser
from geoparser.removed import removed as _removed
from geoparser.toponym import Toponym


def __getattr__(name):
    """Say what replaces projects when they are imported."""
    if name == "Project":
        raise ImportError(
            _removed(
                "Project",
                "Geoparser.parse() returns documents that can be saved to a file.",
            )
        )
    raise AttributeError(f"module 'geoparser' has no attribute '{name}'")
