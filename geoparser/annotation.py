"""
A toponym together with the feature it refers to.
"""

import typing as t

from geoparser.gazetteer.feature import Feature
from geoparser.toponym import Toponym


class Annotation(t.NamedTuple):
    """
    A toponym together with the feature it refers to.

    An annotation can be made by a module or by a human. It can be unpacked like
    any pair: ``toponym, feature = annotation``.

    Attributes:
        toponym: The place name in the text
        feature: The entry in the gazetteer, which is absent if the toponym was
            not resolved
    """

    toponym: Toponym
    feature: Feature
