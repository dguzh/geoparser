from importlib import import_module

from geoparser.modules.recognizers import Recognizer
from geoparser.modules.resolvers import Resolver

__all__ = ["Recognizer", "Resolver", "SentenceTransformerResolver", "SpacyRecognizer"]

# The built-in modules are imported when they are first accessed, because the
# machine learning libraries behind them take seconds to load
_MODULE_PATHS = {
    "SpacyRecognizer": "geoparser.modules.recognizers.spacy",
    "SentenceTransformerResolver": "geoparser.modules.resolvers.sentencetransformer",
}


def __getattr__(name):
    """Import a built-in module when it is first accessed."""
    if name in _MODULE_PATHS:
        module = import_module(_MODULE_PATHS[name])
        return getattr(module, name)
    raise AttributeError(f"module 'geoparser.modules' has no attribute '{name}'")
