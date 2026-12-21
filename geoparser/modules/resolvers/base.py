import typing as t
from abc import abstractmethod

from geoparser.document import Toponym
from geoparser.gazetteer import Feature
from geoparser.modules.module import Module


class Resolver(Module):
    """
    Abstract base class of modules that find the feature a toponym refers to.

    Subclasses implement ``predict``. Implementing ``fit`` is optional.
    """

    @abstractmethod
    def predict(
        self,
        texts: t.Sequence[str],
        toponyms: t.Sequence[t.Sequence[Toponym]],
    ) -> t.List[t.List[Feature]]:
        """
        Find the feature each toponym refers to.

        Args:
            texts: The texts, exactly as the user gave them
            toponyms: The toponyms in each text

        Returns:
            One feature per toponym, in the same shape as the toponyms. For a
            toponym that is not resolved this is a feature with the identifier
            None.
        """

    def fit(
        self,
        texts: t.Sequence[str],
        toponyms: t.Sequence[t.Sequence[Toponym]],
        features: t.Sequence[t.Sequence[Feature]],
        **options: t.Any,
    ) -> None:
        """
        Train the resolver.

        Args:
            texts: The texts to train on
            toponyms: The toponyms in each text
            features: The feature each toponym refers to
            **options: Options of the training

        Raises:
            NotImplementedError: If the resolver cannot be trained
        """
        raise NotImplementedError(f"{type(self).__name__} cannot be trained")
