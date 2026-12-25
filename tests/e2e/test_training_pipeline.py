"""
End-to-end tests for training.

Tests complete workflows from annotated documents to trained models in use.
"""

import pytest

from geoparser import Document, Feature, Gazetteer, Geoparser, Toponym
from geoparser.modules import SentenceTransformerResolver, SpacyRecognizer


@pytest.mark.e2e
class TestTraining:
    """End-to-end tests for complete training workflows."""

    def test_trains_both_modules_from_documents_and_uses_them(
        self,
        real_spacy_recognizer,
        real_sentencetransformer_resolver,
        tmp_path,
    ):
        """Test the complete workflow: annotate, train, load, parse."""
        # Arrange
        gold = [
            Document(
                "Andorra la Vella is the capital.",
                [
                    (
                        Toponym("Andorra la Vella", 0, 16),
                        Feature("andorranames", "3041563"),
                    )
                ],
            ),
            Document(
                "les Escaldes is nearby.",
                [(Toponym("les Escaldes", 0, 12), Feature("andorranames", "3040051"))],
            ),
        ]
        texts = [document.text for document in gold]
        toponyms = [document.toponyms for document in gold]
        features = [document.features for document in gold]

        # Act
        real_spacy_recognizer.fit(
            texts, toponyms, output_path=tmp_path / "recognizer", epochs=1
        )
        real_sentencetransformer_resolver.fit(
            texts, toponyms, features, output_path=tmp_path / "resolver", epochs=1
        )
        geoparser = Geoparser(
            recognizer=SpacyRecognizer(model_name=str(tmp_path / "recognizer")),
            resolver=SentenceTransformerResolver(
                model_name=str(tmp_path / "resolver"),
                gazetteer=Gazetteer("andorranames"),
                attribute_map=real_sentencetransformer_resolver.attribute_map,
            ),
        )
        documents = geoparser.parse(texts)

        # Assert
        assert [document.text for document in documents] == texts
        for document in documents:
            assert all(f.gazetteer == "andorranames" for f in document.features)
