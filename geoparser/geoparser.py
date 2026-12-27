from importlib import metadata
from itertools import islice
from typing import Any, Dict, Iterable, Iterator, List, Sequence, Union, overload

from geoparser.document import (
    Document,
    check_features,
    check_texts,
    check_toponyms,
)
from geoparser.modules.recognizers import Recognizer
from geoparser.modules.resolvers import Resolver
from geoparser.removed import removed, removed_argument


class Geoparser:
    """
    A recognizer and a resolver, combined to turn texts into documents.

    Both have to be provided explicitly, so that it is always clear which
    modules a pipeline is built from::

        from geoparser import Gazetteer, Geoparser
        from geoparser.modules import SentenceTransformerResolver, SpacyRecognizer

        geoparser = Geoparser(
            recognizer=SpacyRecognizer(),
            resolver=SentenceTransformerResolver(gazetteer=Gazetteer("geonames")),
        )
    """

    def __init__(self, recognizer: Recognizer, resolver: Resolver):
        """
        Initialize a geoparser.

        Args:
            recognizer: The module that finds toponyms in texts
            resolver: The module that finds the feature each toponym refers to

        Raises:
            TypeError: If a module is None
        """
        if recognizer is None or resolver is None:
            raise TypeError(
                removed(
                    "Skipping a stage with None",
                    "To run a single stage, call the module: "
                    "recognizer.predict(texts) or resolver.predict(texts, toponyms).",
                )
            )
        self.recognizer = recognizer
        self.resolver = resolver

    @overload
    def parse(self, texts: str) -> Document: ...

    @overload
    def parse(self, texts: Sequence[str]) -> List[Document]: ...

    @removed_argument(
        "save",
        "Save the documents with geoparser.io.save_documents(documents, path).",
    )
    def parse(
        self, texts: Union[str, Sequence[str]]
    ) -> Union[Document, List[Document]]:
        """
        Parse one or more texts.

        The result mirrors the input: a single text gives a single document,
        while a sequence of texts gives a list of documents in the same order.

        Args:
            texts: Either a single text or a sequence of texts

        Returns:
            A document if a single text was passed, or a list of documents if a
            sequence of texts was passed

        Raises:
            TypeError: If something else than texts is passed
        """
        if isinstance(texts, str):
            return self._parse([texts])[0]
        return self._parse(check_texts(texts))

    def pipe(self, texts: Iterable[str], batch_size: int = 32) -> Iterator[Document]:
        """
        Parse texts one batch at a time.

        Texts are only read, and documents only created, as they are needed.
        This keeps memory use low for a large corpus and lets results be saved
        along the way.

        Args:
            texts: The texts, for example a list or a generator
            batch_size: Number of texts to process together

        Yields:
            One document per text, in the order of the texts

        Raises:
            TypeError: If a single text is passed instead of several
            ValueError: If the batch size is not positive
        """
        if isinstance(texts, str):
            raise TypeError("pipe() takes several texts, use parse() for a single one")
        if batch_size < 1:
            raise ValueError(f"batch_size must be positive, got {batch_size}")
        return self._pipe(iter(texts), batch_size)

    def _pipe(self, texts: Iterator[str], batch_size: int) -> Iterator[Document]:
        """Yield the documents of one batch after the other."""
        while batch := list(islice(texts, batch_size)):
            yield from self._parse(check_texts(batch))

    def _parse(self, texts: List[str]) -> List[Document]:
        """
        Run both modules on texts and assemble the documents.

        Args:
            texts: The texts

        Returns:
            One document per text

        Raises:
            TypeError: If a module returns something else than it should
            ValueError: If what a module returns does not fit its input
        """
        if not texts:
            return []

        # Toponyms are checked before any time is spent resolving them
        toponyms = self._predict(self.recognizer, texts)
        for text, text_toponyms in zip(texts, toponyms):
            check_toponyms(text, text_toponyms)

        features = self._predict(self.resolver, texts, toponyms)
        for text_toponyms, text_features in zip(toponyms, features):
            check_features(text_toponyms, text_features)

        return [
            Document(text, tuple(zip(text_toponyms, text_features)))
            for text, text_toponyms, text_features in zip(texts, toponyms, features)
        ]

    @staticmethod
    def _predict(module, texts: List[str], *inputs: Any) -> List[List[Any]]:
        """Run a module and check that it returned one list of results per text."""
        name = type(module).__name__
        results = module.predict(texts, *inputs)
        if results is None:
            raise TypeError(f"{name}.predict() returned None instead of its results")
        results = list(results)
        if len(results) != len(texts):
            raise ValueError(
                f"{name} returned results for {len(results)} texts, but was given "
                f"{len(texts)}"
            )
        if any(result is None for result in results):
            raise TypeError(
                f"{name} returned None for a text. If there is nothing to return, it "
                "has to be an empty list."
            )
        return [list(result) for result in results]

    def describe(self) -> Dict[str, Any]:
        """
        Describe what produces the results of this geoparser.

        Returns:
            JSON-serialisable dictionary with the version of the library and
            the class name and configuration of each module
        """
        return {
            "geoparser": metadata.version("geoparser"),
            "recognizer": self._describe_module(self.recognizer),
            "resolver": self._describe_module(self.resolver),
        }

    @staticmethod
    def _describe_module(module) -> Dict[str, Any]:
        """Describe a module by its class name and configuration."""
        return {"name": type(module).__name__, "config": module.config}
