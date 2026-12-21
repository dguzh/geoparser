"""
Integration tests for geoparser/modules/resolvers/sentencetransformer.py

Tests SentenceTransformerResolver with real transformer model and Andorra gazetteer.
"""

import pytest

from geoparser.document import Toponym
from geoparser.gazetteer import Feature, Gazetteer
from geoparser.modules.resolvers.sentencetransformer import (
    SentenceTransformerResolver,
)

# Andorra gazetteer uses GeoNames format
ANDORRA_ATTRIBUTE_MAP = {
    "name": "name",
    "type": "feature_name",
    "level1": "country_name",
    "level2": "admin1_name",
    "level3": "admin2_name",
}


@pytest.mark.integration
class TestSentenceTransformerResolverIntegration:
    """Integration tests for SentenceTransformerResolver with real model and gazetteer."""

    def test_creates_with_default_parameters(self, andorra_gazetteer):
        """Test that SentenceTransformerResolver can be initialized with defaults."""
        # Act
        resolver = SentenceTransformerResolver(
            gazetteer=Gazetteer("andorranames"), attribute_map=ANDORRA_ATTRIBUTE_MAP
        )

        # Assert
        assert resolver is not None
        assert resolver.model_name == "dguzh/geo-all-MiniLM-L6-v2"
        assert resolver.gazetteer.name == "andorranames"

    def test_creates_with_custom_parameters(self, andorra_gazetteer):
        """Test that SentenceTransformerResolver accepts custom parameters."""
        # Act
        resolver = SentenceTransformerResolver(
            model_name="dguzh/geo-all-MiniLM-L6-v2",
            gazetteer=Gazetteer("andorranames"),
            min_similarity=0.6,
            max_tiers=5,
            attribute_map=ANDORRA_ATTRIBUTE_MAP,
        )

        # Assert
        assert resolver.model_name == "dguzh/geo-all-MiniLM-L6-v2"
        assert resolver.gazetteer.name == "andorranames"
        assert resolver.min_similarity == 0.6
        assert resolver.max_tiers == 5

    def test_resolves_toponym_to_andorra_location(
        self, real_sentencetransformer_resolver, andorra_gazetteer
    ):
        """Test that resolver can resolve a toponym to an Andorra location."""
        # Arrange
        texts = ["Andorra la Vella is the capital of Andorra."]
        toponyms = [[Toponym("Andorra la Vella", 0, 16)]]

        # Act
        results = real_sentencetransformer_resolver.predict(texts, toponyms)

        # Assert
        assert len(results) == 1
        assert len(results[0]) == 1
        assert results[0][0]
        # Should resolve to a location in andorranames gazetteer
        assert results[0][0].gazetteer == "andorranames"

    def test_resolves_multiple_toponyms_in_document(
        self, real_sentencetransformer_resolver, andorra_gazetteer
    ):
        """Test that resolver handles multiple toponyms in one document."""
        # Arrange
        texts = ["Travel from Andorra la Vella to les Escaldes."]
        toponyms = [
            [Toponym("Andorra la Vella", 12, 28), Toponym("les Escaldes", 32, 44)]
        ]

        # Act
        results = real_sentencetransformer_resolver.predict(texts, toponyms)

        # Assert
        assert len(results) == 1
        assert len(results[0]) == 2
        # Both should be resolved
        assert results[0][0]
        assert results[0][1]

    def test_resolves_toponyms_across_multiple_documents(
        self, real_sentencetransformer_resolver, andorra_gazetteer
    ):
        """Test that resolver handles multiple documents."""
        # Arrange
        texts = [
            "Andorra la Vella is the capital.",
            "les Escaldes is another parish.",
        ]
        toponyms = [
            [Toponym("Andorra la Vella", 0, 16)],
            [Toponym("les Escaldes", 0, 12)],
        ]

        # Act
        results = real_sentencetransformer_resolver.predict(texts, toponyms)

        # Assert - Check structure is correct
        assert len(results) == 2
        assert len(results[0]) == 1
        assert len(results[1]) == 1
        assert all(isinstance(found[0], Feature) for found in results)

    def test_handles_document_with_no_toponyms(
        self, real_sentencetransformer_resolver, andorra_gazetteer
    ):
        """Test that resolver handles documents with empty toponym lists."""
        # Arrange
        texts = ["No locations here."]
        toponyms = [[]]

        # Act
        results = real_sentencetransformer_resolver.predict(texts, toponyms)

        # Assert
        assert len(results) == 1
        assert results[0] == []

    def test_handles_empty_input(
        self, real_sentencetransformer_resolver, andorra_gazetteer
    ):
        """Test that resolver handles empty input gracefully."""
        # Arrange
        texts = []
        toponyms = []

        # Act
        results = real_sentencetransformer_resolver.predict(texts, toponyms)

        # Assert
        assert results == []

    def test_uses_context_for_disambiguation(
        self, real_sentencetransformer_resolver, andorra_gazetteer
    ):
        """Test that resolver uses surrounding context for better resolution."""
        # Arrange
        # Same toponym text but different contexts
        texts = [
            "The capital Andorra la Vella has many government buildings.",
            "Visit Andorra la Vella for shopping and dining.",
        ]
        toponyms = [
            [Toponym("Andorra la Vella", 12, 28)],
            [Toponym("Andorra la Vella", 6, 22)],
        ]

        # Act
        results = real_sentencetransformer_resolver.predict(texts, toponyms)

        # Assert
        assert len(results) == 2
        # Both should resolve (possibly to the same location given it's the same place)
        assert results[0][0]
        assert results[1][0]

    def test_caches_context_embeddings(
        self, real_sentencetransformer_resolver, andorra_gazetteer
    ):
        """Test that resolver caches context embeddings for efficiency."""
        # Arrange
        texts = ["Andorra la Vella is the capital."]
        toponyms = [[Toponym("Andorra la Vella", 0, 16)]]

        # Act - First call
        real_sentencetransformer_resolver.predict(texts, toponyms)
        initial_cache_size = len(real_sentencetransformer_resolver.context_embeddings)

        # Act - Second call with same text
        real_sentencetransformer_resolver.predict(texts, toponyms)
        final_cache_size = len(real_sentencetransformer_resolver.context_embeddings)

        # Assert - Cache should not grow on second call
        assert initial_cache_size > 0
        assert final_cache_size == initial_cache_size

    def test_caches_candidate_embeddings(
        self, real_sentencetransformer_resolver, andorra_gazetteer
    ):
        """Test that resolver caches candidate embeddings for efficiency."""
        # Arrange
        texts = ["Andorra la Vella is beautiful.", "Andorra la Vella is historic."]
        toponyms = [
            [Toponym("Andorra la Vella", 0, 16)],
            [Toponym("Andorra la Vella", 0, 16)],
        ]

        # Act
        real_sentencetransformer_resolver.predict(texts, toponyms)
        cache_size = len(real_sentencetransformer_resolver.candidate_embeddings)

        # Assert - Should have cached candidate embeddings
        assert cache_size > 0

    def test_caches_doc_tokens_for_multiple_toponyms(
        self, real_sentencetransformer_resolver, andorra_gazetteer
    ):
        """Test that resolver caches document token counts when processing multiple toponyms."""
        # Arrange
        texts = ["Visit Andorra la Vella and les Escaldes today."]
        toponyms = [
            [Toponym("Andorra la Vella", 6, 22), Toponym("les Escaldes", 27, 39)]
        ]

        # Act
        real_sentencetransformer_resolver.predict(texts, toponyms)

        # Assert - Document should be in token cache
        assert texts[0] in real_sentencetransformer_resolver.doc_tokens
        assert isinstance(real_sentencetransformer_resolver.doc_tokens[texts[0]], int)

    def test_reuses_cached_doc_tokens_across_calls(
        self, real_sentencetransformer_resolver, andorra_gazetteer
    ):
        """Test that resolver reuses cached token counts across multiple predict calls."""
        # Arrange
        texts = ["Andorra la Vella is the capital."]
        toponyms = [[Toponym("Andorra la Vella", 0, 16)]]

        # Act - First call
        real_sentencetransformer_resolver.predict(texts, toponyms)
        initial_cache_size = len(real_sentencetransformer_resolver.doc_tokens)

        # Act - Second call with same text
        real_sentencetransformer_resolver.predict(texts, toponyms)
        final_cache_size = len(real_sentencetransformer_resolver.doc_tokens)

        # Assert - Cache should not grow on second call
        assert initial_cache_size > 0
        assert final_cache_size == initial_cache_size
        assert texts[0] in real_sentencetransformer_resolver.doc_tokens

    def test_extract_context_truncates_long_text(
        self, real_sentencetransformer_resolver, andorra_gazetteer
    ):
        """Test that resolver extracts context within token limits."""
        # Arrange
        long_text = (
            "This is a very long document. " * 100
            + "Canillo is a parish in Andorra known for ski resorts. "
            + "This continues for much longer. " * 100
        )
        start = long_text.index("Canillo")
        end = start + len("Canillo")
        token_limit = (
            real_sentencetransformer_resolver.transformer.get_max_seq_length() - 2
        )

        # Act
        context = real_sentencetransformer_resolver._extract_context(
            long_text, start, end
        )

        # Assert - verify truncation behavior
        assert len(real_sentencetransformer_resolver.tokenizer.tokenize(context)) <= (
            token_limit
        )
        assert long_text[start:end] in context
        assert len(context) < len(long_text)

    def test_handles_toponym_at_document_start(
        self, real_sentencetransformer_resolver, andorra_gazetteer
    ):
        """Test that resolver handles toponyms at the very beginning of text."""
        # Arrange
        texts = ["Andorra la Vella is first."]
        toponyms = [[Toponym("Andorra la Vella", 0, 16)]]

        # Act
        results = real_sentencetransformer_resolver.predict(texts, toponyms)

        # Assert
        assert len(results) == 1
        assert results[0][0]

    def test_handles_toponym_at_document_end(
        self, real_sentencetransformer_resolver, andorra_gazetteer
    ):
        """Test that resolver handles toponyms at the very end of text."""
        # Arrange
        texts = ["The capital is Andorra la Vella"]
        start = texts[0].index("Andorra la Vella")
        toponyms = [[Toponym("Andorra la Vella", start, len(texts[0]))]]

        # Act
        results = real_sentencetransformer_resolver.predict(texts, toponyms)

        # Assert
        assert len(results) == 1
        assert results[0][0]

    def test_searches_gazetteer_for_candidates(
        self, real_sentencetransformer_resolver, andorra_gazetteer
    ):
        """Test that resolver searches the gazetteer for location candidates."""
        # Arrange
        texts = ["Canillo is known for its ski resorts."]
        toponyms = [[Toponym("Canillo", 0, 7)]]

        # Act
        results = real_sentencetransformer_resolver.predict(texts, toponyms)

        # Assert
        assert len(results) == 1
        # Should find Canillo in Andorra gazetteer
        assert results[0][0]
        assert results[0][0].data["name"] == "Canillo"

    def test_fit_trains_model_with_annotated_features(
        self,
        real_sentencetransformer_resolver,
        andorra_gazetteer,
        tmp_path,
    ):
        """Test that fit method trains the model with provided annotated features."""
        # Arrange
        texts = [
            "Andorra la Vella is the capital.",
            "Visit les Escaldes for shopping.",
        ]
        toponyms = [
            [Toponym("Andorra la Vella", 0, 16)],
            [Toponym("les Escaldes", 6, 18)],
        ]
        features = [
            [Feature("andorranames", "3041563")],
            [Feature("andorranames", "3041565")],
        ]
        output_path = tmp_path / "trained_model"

        # Act
        real_sentencetransformer_resolver.fit(
            texts=texts,
            toponyms=toponyms,
            features=features,
            output_path=str(output_path),
            epochs=1,
            batch_size=2,
        )

        # Assert - Model should be saved
        assert output_path.exists()
        # Check that model files were created
        assert len(list(output_path.iterdir())) > 0

    def test_fit_raises_error_with_no_training_data(
        self,
        real_sentencetransformer_resolver,
        andorra_gazetteer,
        tmp_path,
    ):
        """Test that fit raises error when no training examples can be created."""
        # Arrange
        texts = []
        toponyms = []
        features = []
        output_path = tmp_path / "trained_model"

        # Act & Assert
        with pytest.raises(ValueError, match="No training examples found"):
            real_sentencetransformer_resolver.fit(
                texts=texts,
                toponyms=toponyms,
                features=features,
                output_path=str(output_path),
                epochs=1,
            )

    def test_fit_creates_positive_and_negative_examples(
        self,
        real_sentencetransformer_resolver,
        andorra_gazetteer,
        tmp_path,
    ):
        """Test that fit creates both positive and negative training examples."""
        # Arrange
        texts = ["Andorra la Vella is beautiful."]
        toponyms = [[Toponym("Andorra la Vella", 0, 16)]]
        features = [[Feature("andorranames", "3041563")]]
        output_path = tmp_path / "trained_model"

        # Act - Should create positive example for the correct feature and negatives for others
        real_sentencetransformer_resolver.fit(
            texts=texts,
            toponyms=toponyms,
            features=features,
            output_path=str(output_path),
            epochs=1,
        )

        # Assert
        assert output_path.exists()

    def test_fit_handles_multiple_toponyms_per_document(
        self,
        real_sentencetransformer_resolver,
        andorra_gazetteer,
        tmp_path,
    ):
        """Test that fit handles documents with multiple toponyms."""
        # Arrange
        texts = ["Visit Andorra la Vella and les Escaldes."]
        toponyms = [
            [Toponym("Andorra la Vella", 6, 22), Toponym("les Escaldes", 27, 39)]
        ]
        features = [
            [Feature("andorranames", "3041563"), Feature("andorranames", "3041565")]
        ]
        output_path = tmp_path / "trained_model"

        # Act
        real_sentencetransformer_resolver.fit(
            texts=texts,
            toponyms=toponyms,
            features=features,
            output_path=str(output_path),
            epochs=1,
        )

        # Assert
        assert output_path.exists()

    def test_fit_discards_embeddings_of_the_old_model(
        self, real_sentencetransformer_resolver, tmp_path
    ):
        """Test that embeddings from before the training are not used after it."""
        # Arrange
        text = "Andorra la Vella is beautiful."
        toponyms = [[Toponym("Andorra la Vella", 0, 16)]]
        resolver = real_sentencetransformer_resolver
        resolver.predict([text], toponyms)
        before = resolver.context_embeddings[text]

        # Act
        resolver.fit(
            [text],
            toponyms,
            [[Feature("andorranames", "3041563")]],
            output_path=tmp_path / "trained_model",
            epochs=3,
            learning_rate=1e-3,
        )
        resolver.predict([text], toponyms)

        # Assert
        assert not before.equal(resolver.context_embeddings[text])

    def test_fit_accepts_custom_training_parameters(
        self,
        real_sentencetransformer_resolver,
        andorra_gazetteer,
        tmp_path,
    ):
        """Test that fit accepts and uses custom training parameters."""
        # Arrange
        texts = ["Canillo is a parish."]
        toponyms = [[Toponym("Canillo", 0, 7)]]
        features = [[Feature("andorranames", "3041204")]]
        output_path = tmp_path / "trained_model"

        # Act - Use custom parameters
        real_sentencetransformer_resolver.fit(
            texts=texts,
            toponyms=toponyms,
            features=features,
            output_path=str(output_path),
            epochs=2,
            batch_size=4,
            learning_rate=1e-5,
            warmup_ratio=0.2,
        )

        # Assert
        assert output_path.exists()
