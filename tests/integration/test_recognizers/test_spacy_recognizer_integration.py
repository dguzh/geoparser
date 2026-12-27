"""
Integration tests for geoparser/modules/recognizers/spacy.py

Tests SpacyRecognizer with real spaCy models, verifying actual NER capabilities.
"""

import pytest
import spacy
import torch

from geoparser.modules.recognizers.spacy import SpacyRecognizer
from geoparser.toponym import Toponym


@pytest.fixture
def tiny_transformer_model(tmp_path):
    """
    Save a spaCy model with the same components as en_core_web_trf.

    Its transformer is tiny and untrained, so there is nothing to download, and
    training it takes less than a second.
    """
    nlp = spacy.blank("en")
    transformer = nlp.add_pipe(
        "curated_transformer",
        name="transformer",
        config={
            "model": {
                "@architectures": "spacy-curated-transformers.BertTransformer.v1",
                "vocab_size": 256,
                "hidden_width": 16,
                "intermediate_width": 32,
                "num_attention_heads": 2,
                "num_hidden_layers": 1,
                "piece_encoder": {
                    "@architectures": "spacy-curated-transformers.CharEncoder.v1"
                },
                "with_spans": {
                    "@architectures": "spacy-curated-transformers.WithStridedSpans.v1"
                },
            }
        },
    )
    pieces = ["[PAD]", "[CLS]", "[SEP]", "[UNK]", *map(chr, range(32, 127))]
    transformer.model.get_ref("piece_encoder").attrs["vocab"] = {
        piece: index for index, piece in enumerate(pieces)
    }
    ner = nlp.add_pipe(
        "ner",
        config={
            "model": {
                "@architectures": "spacy.TransitionBasedParser.v2",
                "state_type": "ner",
                "extra_state_tokens": False,
                "hidden_width": 16,
                "maxout_pieces": 1,
                "use_upper": False,
                "tok2vec": {
                    "@architectures": (
                        "spacy-curated-transformers.LastTransformerLayerListener.v1"
                    ),
                    "width": 16,
                    "pooling": {"@layers": "reduce_mean.v1"},
                },
            }
        },
    )
    ner.add_label("LOC")
    nlp.initialize()
    nlp.to_disk(tmp_path / "tiny_transformer")
    return tmp_path / "tiny_transformer"


def _transformer_weights(recognizer):
    """Copy all weights of the transformer of a recognizer into one tensor."""
    model = recognizer.nlp.get_pipe("transformer").model
    return torch.cat(
        [
            parameter.detach().flatten().clone()
            for node in model.walk()
            for shim in node.shims
            for parameter in shim._model.parameters()
        ]
    )


@pytest.mark.integration
class TestSpacyRecognizerIntegration:
    """Integration tests for SpacyRecognizer with real spaCy model."""

    def test_identifies_geopolitical_entities(self, real_spacy_recognizer):
        """Test that SpacyRecognizer identifies GPE entities in text."""
        # Arrange
        texts = ["New York is a major city in the United States."]

        # Act
        results = real_spacy_recognizer.predict(texts)

        # Assert
        assert len(results) == 1
        assert len(results[0]) > 0  # Should find at least one entity
        # New York should be identified
        assert results[0][0] == Toponym("New York", 0, 8)

    def test_identifies_multiple_entities_in_text(self, real_spacy_recognizer):
        """Test that SpacyRecognizer identifies multiple entities in a single text."""
        # Arrange
        texts = ["Paris and London are cities in Europe."]

        # Act
        results = real_spacy_recognizer.predict(texts)

        # Assert
        assert len(results) == 1
        # Should identify multiple locations (Paris, London, Europe)
        assert len(results[0]) >= 2

    def test_returns_character_offsets(self, real_spacy_recognizer):
        """Test that SpacyRecognizer returns correct character offsets."""
        # Arrange
        text = "Tokyo is the capital of Japan."
        texts = [text]

        # Act
        results = real_spacy_recognizer.predict(texts)

        # Assert
        assert len(results) == 1
        # Verify that offsets correspond to actual text
        assert [toponym.text for toponym in results[0]] == ["Tokyo", "Japan"]
        for toponym in results[0]:
            assert text[toponym.start : toponym.end] == toponym.text

    def test_handles_text_without_entities(self, real_spacy_recognizer):
        """Test that SpacyRecognizer returns empty list for text without entities."""
        # Arrange
        texts = ["The number is 42 and the color is blue."]

        # Act
        results = real_spacy_recognizer.predict(texts)

        # Assert
        assert len(results) == 1
        # Should return empty list (no geo entities in this text)
        assert results[0] == []

    def test_processes_multiple_texts(self, real_spacy_recognizer):
        """Test that SpacyRecognizer processes multiple texts correctly."""
        # Arrange
        texts = [
            "Berlin is in Germany.",
            "Sydney is in Australia.",
            "No locations here.",
        ]

        # Act
        results = real_spacy_recognizer.predict(texts)

        # Assert
        assert len(results) == 3
        assert len(results[0]) > 0  # Berlin, Germany
        assert len(results[1]) > 0  # Sydney, Australia
        assert len(results[2]) == 0  # No entities

    def test_handles_empty_text(self, real_spacy_recognizer):
        """Test that SpacyRecognizer handles empty text gracefully."""
        # Arrange
        texts = [""]

        # Act
        results = real_spacy_recognizer.predict(texts)

        # Assert
        assert len(results) == 1
        assert results[0] == []

    def test_uses_configured_entity_types(self):
        """Test that SpacyRecognizer only identifies configured entity types."""
        # Arrange
        recognizer = SpacyRecognizer(
            model="en_core_web_sm", entity_types=["GPE"]  # Only GPE, not LOC
        )
        texts = ["New York is a city."]  # GPE entity

        # Act
        results = recognizer.predict(texts)

        # Assert
        assert len(results) == 1
        # Should find GPE entities
        assert len(results[0]) > 0

    def test_preserves_toponym_order(self, real_spacy_recognizer):
        """Test that toponyms are returned in order of appearance in text."""
        # Arrange
        texts = ["I traveled from Paris to London to Berlin."]

        # Act
        results = real_spacy_recognizer.predict(texts)

        # Assert
        if len(results[0]) >= 2:
            # Each subsequent toponym should start after the previous one
            for i in range(len(results[0]) - 1):
                assert results[0][i].end <= results[0][i + 1].start

    def test_handles_long_text(self, real_spacy_recognizer):
        """Test that SpacyRecognizer can process longer texts."""
        # Arrange
        long_text = " ".join(
            [
                "New York is a city.",
                "Paris is in France.",
                "Tokyo is in Japan.",
                "Sydney is in Australia.",
                "Berlin is in Germany.",
            ]
            * 10
        )  # Repeat to make it longer
        texts = [long_text]

        # Act
        results = real_spacy_recognizer.predict(texts)

        # Assert
        assert len(results) == 1
        # Should find many entities in the long text
        assert len(results[0]) > 10

    def test_fit_trains_model_with_annotations(self, real_spacy_recognizer, tmp_path):
        """Test that fit method trains the model with provided annotations."""
        # Arrange
        texts = [
            "New York is a city.",
            "Paris is in France.",
            "Tokyo is the capital of Japan.",
        ]
        toponyms = [
            [Toponym("New York", 0, 8)],
            [Toponym("Paris", 0, 5)],
            [Toponym("Tokyo", 0, 5)],
        ]
        output_path = tmp_path / "trained_model"

        # Act
        real_spacy_recognizer.fit(
            texts=texts,
            toponyms=toponyms,
            output_path=str(output_path),
            epochs=2,
            batch_size=2,
        )

        # Assert - Model should be saved
        assert output_path.exists()
        # Check that model files were created
        assert len(list(output_path.iterdir())) > 0
        # The recognizer uses the trained model now, and says so
        assert real_spacy_recognizer.model == str(output_path)
        assert real_spacy_recognizer.config["model"] == str(output_path)

    def test_fit_takes_settings_by_name(self, real_spacy_recognizer, tmp_path):
        """A list of numbers does not say what is what."""
        with pytest.raises(TypeError, match="positional"):
            real_spacy_recognizer.fit(["Berlin"], [[]], tmp_path / "m", 5, 8)

    def test_fit_rejects_toponyms_that_do_not_fit(
        self, real_spacy_recognizer, tmp_path
    ):
        """Positions from another text would teach the wrong names."""
        with pytest.raises(ValueError, match="does not match the text"):
            real_spacy_recognizer.fit(
                ["Berlin is in Germany."],
                [[Toponym("Paris", 0, 5)]],
                output_path=tmp_path / "m",
            )

    def test_fit_raises_error_with_no_training_data(
        self, real_spacy_recognizer, tmp_path
    ):
        """Test that fit raises error when no training examples can be created."""
        # Arrange
        texts = []
        toponyms = []
        output_path = tmp_path / "trained_model"

        # Act & Assert
        with pytest.raises(ValueError, match="No training examples found"):
            real_spacy_recognizer.fit(
                texts=texts,
                toponyms=toponyms,
                output_path=str(output_path),
                epochs=1,
            )

    def test_fit_creates_training_examples_from_toponyms(
        self, real_spacy_recognizer, tmp_path
    ):
        """Test that fit creates proper training examples from annotated toponyms."""
        # Arrange
        texts = ["Berlin is in Germany.", "London is in England."]
        toponyms = [[Toponym("Berlin", 0, 6)], [Toponym("London", 0, 6)]]
        output_path = tmp_path / "trained_model"

        # Act - Should not raise exception
        real_spacy_recognizer.fit(
            texts=texts,
            toponyms=toponyms,
            output_path=str(output_path),
            epochs=1,
            batch_size=2,
        )

        # Assert - Training completed successfully
        assert output_path.exists()

    def test_fit_handles_multiple_toponyms_per_text(
        self, real_spacy_recognizer, tmp_path
    ):
        """Test that fit handles texts with multiple toponyms."""
        # Arrange
        texts = ["Travel from Paris to London."]
        toponyms = [[Toponym("Paris", 12, 17), Toponym("London", 21, 27)]]
        output_path = tmp_path / "trained_model"

        # Act
        real_spacy_recognizer.fit(
            texts=texts,
            toponyms=toponyms,
            output_path=str(output_path),
            epochs=1,
        )

        # Assert
        assert output_path.exists()

    def test_fit_learns_from_texts_without_toponyms(
        self, real_spacy_recognizer, tmp_path
    ):
        """Test that such texts teach the model what is not a place name."""
        # Arrange
        texts = ["Turkey and rice were served.", "Berlin is a city in Germany."]
        toponyms = [[], [Toponym("Berlin", 0, 6), Toponym("Germany", 20, 27)]]
        assert real_spacy_recognizer.predict(texts)[0]

        # Act
        real_spacy_recognizer.fit(
            texts, toponyms, output_path=tmp_path / "model", epochs=20
        )

        # Assert
        assert real_spacy_recognizer.predict(texts) == toponyms

    def test_fit_warns_if_no_text_has_toponyms(self, real_spacy_recognizer, tmp_path):
        """Test that such training is possible, but not unnoticed."""
        with pytest.warns(UserWarning, match="None of the texts contains a toponym"):
            real_spacy_recognizer.fit(
                ["Turkey and rice were served."],
                [[]],
                output_path=tmp_path / "model",
                epochs=1,
            )

        assert (tmp_path / "model").exists()

    def test_fit_rejects_toponyms_for_other_texts(
        self, real_spacy_recognizer, tmp_path
    ):
        """Test that texts without a list of toponyms are not silently left out."""
        with pytest.raises(ValueError, match="got 1 for 2 texts"):
            real_spacy_recognizer.fit(
                ["Berlin is a city.", "Paris, too."],
                [[Toponym("Berlin", 0, 6)]],
                output_path=tmp_path / "model",
            )

    def test_line_endings_make_no_difference(self, real_spacy_recognizer):
        """Test that Windows line endings give the same toponyms, in the original text."""
        # Arrange
        text = "He left London.\n\nThen he saw Paris\nand, in New\nYork City, Berlin."
        windows_text = text.replace("\n", "\r\n")

        # Act
        toponyms, windows_toponyms = real_spacy_recognizer.predict([text, windows_text])

        # Assert
        assert len(toponyms) >= 3
        assert [t.text for t in toponyms] == [
            t.text.replace("\r\n", "\n") for t in windows_toponyms
        ]
        assert any(t.start != w.start for t, w in zip(toponyms, windows_toponyms))
        for toponym in windows_toponyms:
            assert windows_text[toponym.start : toponym.end] == toponym.text

    def test_line_endings_make_no_difference_to_training(self, real_spacy_recognizer):
        """Test that the same tokens are annotated with Windows line endings."""
        # Arrange
        text = "First line.\nSecond line.\nBerlin is a city."
        windows_text = text.replace("\n", "\r\n")
        examples = [
            real_spacy_recognizer._prepare_training_data(
                [t], [[Toponym("Berlin", t.index("Berlin"), t.index("Berlin") + 6)]]
            )[0]
            for t in (text, windows_text)
        ]

        # Assert
        for example in examples:
            assert [ent.text for ent in example.reference.ents] == ["Berlin"]

    def test_fit_accepts_custom_training_parameters(
        self, real_spacy_recognizer, tmp_path
    ):
        """Test that fit accepts and uses custom training parameters."""
        # Arrange
        texts = ["Sydney is in Australia."]
        toponyms = [[Toponym("Sydney", 0, 6)]]
        output_path = tmp_path / "trained_model"

        # Act - Use custom parameters
        real_spacy_recognizer.fit(
            texts=texts,
            toponyms=toponyms,
            output_path=str(output_path),
            epochs=3,
            batch_size=4,
            dropout=0.2,
            learning_rate=0.002,
        )

        # Assert
        assert output_path.exists()

    def test_curated_transformer_factory_is_registered(self):
        """trf models need the curated_transformer factory shipped with geoparser."""
        assert spacy.blank("en").has_factory("curated_transformer")

    def test_fit_trains_transformer_model(self, tiny_transformer_model, tmp_path):
        """A model with a transformer can be trained, saved, loaded, and used."""
        # Arrange
        recognizer = SpacyRecognizer(model=tiny_transformer_model)
        texts = ["The summit was held in Geneva.", "She bought three books."]
        toponyms = [[Toponym("Geneva", 23, 29)], []]
        weights = _transformer_weights(recognizer)

        # Act - In the first step, only the untrained entity recognizer learns
        recognizer.fit(texts, toponyms, output_path=tmp_path / "trained", epochs=5)
        loaded = SpacyRecognizer(model=tmp_path / "trained")

        # Assert
        trained_weights = _transformer_weights(recognizer)
        assert not torch.equal(trained_weights, weights)
        assert torch.equal(_transformer_weights(loaded), trained_weights)
        assert loaded.predict(texts) == recognizer.predict(texts)

    def test_fit_chooses_learning_rate_for_model(
        self, real_spacy_recognizer, tiny_transformer_model, tmp_path, monkeypatch
    ):
        """Transformers get a low learning rate, unless the user sets another."""
        # Arrange
        rates = []
        update = spacy.language.Language.update

        def record_rate(nlp, *args, sgd, **kwargs):
            rates.append(sgd.learn_rate)
            return update(nlp, *args, sgd=sgd, **kwargs)

        monkeypatch.setattr(spacy.language.Language, "update", record_rate)
        transformer_recognizer = SpacyRecognizer(model=tiny_transformer_model)
        data = (["Berlin is big."], [[Toponym("Berlin", 0, 6)]])

        # Act
        for recognizer, settings in [
            (real_spacy_recognizer, {}),
            (transformer_recognizer, {}),
            (transformer_recognizer, {"learning_rate": 0.0001}),
        ]:
            recognizer.fit(*data, output_path=tmp_path / "m", epochs=1, **settings)

        # Assert
        assert rates == [0.001, 2e-5, 0.0001]
