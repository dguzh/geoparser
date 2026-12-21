import typing as t
from abc import abstractmethod

from geoparser.document import Toponym
from geoparser.modules.module import Module


class Recognizer(Module):
    """
    Abstract base class of modules that find toponyms in texts.

    Subclasses implement ``predict``. Implementing ``fit`` is optional.
    """

    @abstractmethod
    def predict(self, texts: t.Sequence[str]) -> t.List[t.List[Toponym]]:
        """
        Find the toponyms in each text.

        Args:
            texts: The texts, exactly as the user gave them

        Returns:
            One list of toponyms per text, in the order of the texts. The list
            is empty for a text without toponyms. Toponyms are in the order of
            the text and do not overlap.
        """

    def fit(
        self,
        texts: t.Sequence[str],
        toponyms: t.Sequence[t.Sequence[Toponym]],
        **options: t.Any,
    ) -> None:
        """
        Train the recognizer.

        Args:
            texts: The texts to train on
            toponyms: The toponyms in each text
            **options: Options of the training

        Raises:
            NotImplementedError: If the recognizer cannot be trained
        """
        raise NotImplementedError(f"{type(self).__name__} cannot be trained")
