"""
Unit tests for geoparser/modules/recognizers/spacy.py

Tests the SpacyRecognizer module with mocked spaCy models.
"""

from unittest.mock import Mock, patch

import pytest

from geoparser.modules.recognizers.spacy import SpacyRecognizer
from geoparser.toponym import Toponym


@pytest.mark.unit
class TestSpacyRecognizerInitialization:
    """Test SpacyRecognizer initialization."""

    @patch("geoparser.modules.recognizers.spacy.spacy.load")
    def test_creates_with_default_parameters(self, mock_spacy_load):
        """Test that SpacyRecognizer can be created with default parameters."""
        # Arrange
        mock_nlp = Mock()
        mock_nlp.pipe_names = []
        mock_spacy_load.return_value = mock_nlp

        # Act
        recognizer = SpacyRecognizer()

        # Assert
        assert recognizer.model_name == "en_core_web_sm"
        assert recognizer.entity_types == {"FAC", "GPE", "LOC"}

    def test_parameters_are_given_by_name(self):
        """Both built-in modules are created in the same way."""
        with pytest.raises(TypeError, match="positional"):
            SpacyRecognizer("en_core_web_sm")

    @patch("geoparser.modules.recognizers.spacy.spacy.load")
    def test_creates_with_custom_model_name(self, mock_spacy_load):
        """Test that SpacyRecognizer can be created with custom model name."""
        # Arrange
        mock_nlp = Mock()
        mock_nlp.pipe_names = []
        mock_spacy_load.return_value = mock_nlp

        # Act
        recognizer = SpacyRecognizer(model_name="en_core_web_lg")

        # Assert
        assert recognizer.model_name == "en_core_web_lg"
        mock_spacy_load.assert_called_once_with("en_core_web_lg")

    @patch("geoparser.modules.recognizers.spacy.spacy.load")
    def test_creates_with_custom_entity_types(self, mock_spacy_load):
        """Test that SpacyRecognizer can be created with custom entity types."""
        # Arrange
        mock_nlp = Mock()
        mock_nlp.pipe_names = []
        mock_spacy_load.return_value = mock_nlp

        # Act
        recognizer = SpacyRecognizer(entity_types=["GPE"])

        # Assert
        assert recognizer.entity_types == {"GPE"}

    @patch("geoparser.modules.recognizers.spacy.spacy.load")
    def test_converts_entity_types_to_set(self, mock_spacy_load):
        """Test that entity_types list is converted to set for efficient lookups."""
        # Arrange
        mock_nlp = Mock()
        mock_nlp.pipe_names = []
        mock_spacy_load.return_value = mock_nlp

        # Act
        recognizer = SpacyRecognizer(entity_types=["GPE", "LOC"])

        # Assert
        assert isinstance(recognizer.entity_types, set)

    @patch("geoparser.modules.recognizers.spacy.spacy.load")
    def test_config_contains_model_and_entity_types(self, mock_spacy_load):
        """Test that config stores model_name and entity_types."""
        # Arrange
        mock_nlp = Mock()
        mock_nlp.pipe_names = []
        mock_spacy_load.return_value = mock_nlp

        # Act
        recognizer = SpacyRecognizer(
            model_name="en_core_web_sm", entity_types=["GPE", "LOC"]
        )

        # Assert
        assert recognizer.config["model_name"] == "en_core_web_sm"
        assert recognizer.config["entity_types"] == ["GPE", "LOC"]

    @patch("geoparser.modules.recognizers.spacy.spacy.load")
    def test_removes_non_ner_pipeline_components(self, mock_spacy_load):
        """Test that non-NER pipeline components are removed for optimization."""
        # Arrange
        mock_nlp = Mock()
        mock_nlp.pipe_names = ["tagger", "parser", "ner", "lemmatizer"]
        mock_spacy_load.return_value = mock_nlp

        # Act
        recognizer = SpacyRecognizer()

        # Assert
        # Should remove tagger, parser, lemmatizer but keep ner
        assert mock_nlp.remove_pipe.call_count == 3
        removed_pipes = [call[0][0] for call in mock_nlp.remove_pipe.call_args_list]
        assert "tagger" in removed_pipes
        assert "parser" in removed_pipes
        assert "lemmatizer" in removed_pipes

    @patch("geoparser.modules.recognizers.spacy.spacy.load")
    def test_only_removes_existing_pipeline_components(self, mock_spacy_load):
        """Test that only existing pipeline components are removed."""
        # Arrange
        mock_nlp = Mock()
        mock_nlp.pipe_names = ["ner"]  # Only NER, no other components
        mock_spacy_load.return_value = mock_nlp

        # Act
        recognizer = SpacyRecognizer()

        # Assert
        # Should not call remove_pipe since no unnecessary components exist
        mock_nlp.remove_pipe.assert_not_called()

    @patch("geoparser.modules.recognizers.spacy.spacy.cli.download")
    @patch("geoparser.modules.recognizers.spacy.spacy.load")
    def test_downloads_model_if_not_found(self, mock_spacy_load, mock_download):
        """Test that model is automatically downloaded if not found."""
        # Arrange
        mock_nlp = Mock()
        mock_nlp.pipe_names = []

        # First call raises OSError (model not found), second call succeeds
        mock_spacy_load.side_effect = [OSError("Model not found"), mock_nlp]

        # Act
        recognizer = SpacyRecognizer(model_name="en_core_web_sm")

        # Assert
        mock_download.assert_called_once_with("en_core_web_sm")
        assert mock_spacy_load.call_count == 2
        assert recognizer.nlp == mock_nlp

    @patch("geoparser.modules.recognizers.spacy.spacy.load")
    def test_does_not_download_if_model_exists(self, mock_spacy_load):
        """Test that model is not downloaded if it already exists."""
        # Arrange
        mock_nlp = Mock()
        mock_nlp.pipe_names = []
        mock_spacy_load.return_value = mock_nlp

        # Act
        recognizer = SpacyRecognizer(model_name="en_core_web_sm")

        # Assert
        # spacy.load should be called only once (no download needed)
        assert mock_spacy_load.call_count == 1
        assert recognizer.nlp == mock_nlp


@pytest.mark.unit
class TestSpacyRecognizerPredict:
    """Test SpacyRecognizer predict method."""

    @patch("geoparser.modules.recognizers.spacy.spacy.load")
    def test_rejects_a_single_text(self, mock_spacy_load):
        """A string would be read character by character."""
        mock_spacy_load.return_value = Mock(pipe_names=[])

        with pytest.raises(TypeError, match="Expected several texts"):
            SpacyRecognizer().predict("London")

    @patch("geoparser.modules.recognizers.spacy.spacy.load")
    def test_accepts_a_generator(self, mock_spacy_load):
        """Every text gets its result, even if texts can only be read once."""
        nlp = Mock(pipe_names=[])
        nlp.pipe.side_effect = lambda texts: [Mock(ents=[]) for _ in texts]
        mock_spacy_load.return_value = nlp

        assert SpacyRecognizer().predict(t for t in ["London", "Paris"]) == [[], []]

    @patch("geoparser.modules.recognizers.spacy.spacy.load")
    def test_extracts_entities_with_matching_types(self, mock_spacy_load):
        """Test that predict extracts only entities matching configured types."""
        # Arrange
        mock_nlp = Mock()
        mock_nlp.pipe_names = []

        # Create mock entities
        mock_entity_gpe = Mock()
        mock_entity_gpe.label_ = "GPE"
        mock_entity_gpe.start_char = 0
        mock_entity_gpe.end_char = 8

        mock_entity_person = Mock()
        mock_entity_person.label_ = "PERSON"
        mock_entity_person.start_char = 10
        mock_entity_person.end_char = 15

        mock_doc = Mock()
        mock_doc.ents = [mock_entity_gpe, mock_entity_person]
        mock_nlp.pipe.return_value = [mock_doc]
        mock_spacy_load.return_value = mock_nlp

        recognizer = SpacyRecognizer(entity_types=["GPE"])
        texts = ["New York and John"]

        # Act
        results = recognizer.predict(texts)

        # Assert
        assert len(results) == 1
        assert len(results[0]) == 1  # Only GPE entity
        assert results[0][0] == Toponym("New York", 0, 8)
        assert results[0][0].metadata == {"entity_type": "GPE"}

    @patch("geoparser.modules.recognizers.spacy.spacy.load")
    def test_returns_empty_list_when_no_matching_entities(self, mock_spacy_load):
        """Test that predict returns empty list when no matching entities found."""
        # Arrange
        mock_nlp = Mock()
        mock_nlp.pipe_names = []

        mock_doc = Mock()
        mock_doc.ents = []
        mock_nlp.pipe.return_value = [mock_doc]
        mock_spacy_load.return_value = mock_nlp

        recognizer = SpacyRecognizer()
        texts = ["No entities here"]

        # Act
        results = recognizer.predict(texts)

        # Assert
        assert len(results) == 1
        assert results[0] == []

    @patch("geoparser.modules.recognizers.spacy.spacy.load")
    def test_processes_multiple_texts(self, mock_spacy_load):
        """Test that predict processes multiple texts correctly."""
        # Arrange
        mock_nlp = Mock()
        mock_nlp.pipe_names = []

        # Mock documents
        mock_doc1 = Mock()
        mock_entity1 = Mock()
        mock_entity1.label_ = "GPE"
        mock_entity1.start_char = 0
        mock_entity1.end_char = 5
        mock_doc1.ents = [mock_entity1]

        mock_doc2 = Mock()
        mock_entity2 = Mock()
        mock_entity2.label_ = "LOC"
        mock_entity2.start_char = 0
        mock_entity2.end_char = 4
        mock_doc2.ents = [mock_entity2]

        mock_nlp.pipe.return_value = [mock_doc1, mock_doc2]
        mock_spacy_load.return_value = mock_nlp

        recognizer = SpacyRecognizer(entity_types=["GPE", "LOC"])
        texts = ["Paris", "Rome"]

        # Act
        results = recognizer.predict(texts)

        # Assert
        assert len(results) == 2
        assert results[0] == [Toponym("Paris", 0, 5)]
        assert results[1] == [Toponym("Rome", 0, 4)]

    @patch("geoparser.modules.recognizers.spacy.spacy.load")
    def test_handles_empty_text_list(self, mock_spacy_load):
        """Test that predict handles empty text list."""
        # Arrange
        mock_nlp = Mock()
        mock_nlp.pipe_names = []
        mock_nlp.pipe.return_value = []
        mock_spacy_load.return_value = mock_nlp

        recognizer = SpacyRecognizer()
        texts = []

        # Act
        results = recognizer.predict(texts)

        # Assert
        assert results == []

    @patch("geoparser.modules.recognizers.spacy.spacy.load")
    def test_returns_character_offsets(self, mock_spacy_load):
        """Test that predict returns character offsets, not token offsets."""
        # Arrange
        mock_nlp = Mock()
        mock_nlp.pipe_names = []

        mock_entity = Mock()
        mock_entity.label_ = "GPE"
        mock_entity.start_char = 10  # Character offset
        mock_entity.end_char = 20

        mock_doc = Mock()
        mock_doc.ents = [mock_entity]
        mock_nlp.pipe.return_value = [mock_doc]
        mock_spacy_load.return_value = mock_nlp

        recognizer = SpacyRecognizer()
        texts = ["Some text New York here"]

        # Act
        results = recognizer.predict(texts)

        # Assert
        toponym = results[0][0]
        assert (toponym.start, toponym.end) == (10, 20)
        assert toponym.text == texts[0][10:20]


@pytest.mark.unit
class TestSpacyRecognizerGetDistilledLabel:
    """Test SpacyRecognizer _get_distilled_label method."""

    @patch("geoparser.modules.recognizers.spacy.spacy.load")
    def test_returns_entity_label_when_found_in_span(self, mock_spacy_load):
        """Test that _get_distilled_label returns entity label when found in span."""
        # Arrange
        mock_nlp = Mock()
        mock_nlp.pipe_names = []
        mock_spacy_load.return_value = mock_nlp

        recognizer = SpacyRecognizer(entity_types=["GPE", "LOC"])

        # Create mock base doc with char_span
        mock_entity = Mock()
        mock_entity.label_ = "GPE"

        mock_span = Mock()
        mock_span.ents = [mock_entity]

        mock_base_doc = Mock()
        mock_base_doc.char_span.return_value = mock_span

        # Act
        label = recognizer._get_distilled_label(0, 5, mock_base_doc)

        # Assert
        assert label == "GPE"
        mock_base_doc.char_span.assert_called_once_with(0, 5, alignment_mode="expand")

    @patch("geoparser.modules.recognizers.spacy.spacy.load")
    def test_returns_loc_as_fallback_when_no_entity_found(self, mock_spacy_load):
        """Test that _get_distilled_label returns LOC as fallback."""
        # Arrange
        mock_nlp = Mock()
        mock_nlp.pipe_names = []
        mock_spacy_load.return_value = mock_nlp

        recognizer = SpacyRecognizer()

        # Create mock base doc with no entities
        mock_span = Mock()
        mock_span.ents = []

        mock_token = Mock()
        mock_token.ent_type_ = ""
        mock_span.__iter__ = Mock(return_value=iter([mock_token]))

        mock_base_doc = Mock()
        mock_base_doc.char_span.return_value = mock_span

        # Act
        label = recognizer._get_distilled_label(0, 5, mock_base_doc)

        # Assert
        assert label == "LOC"

    @patch("geoparser.modules.recognizers.spacy.spacy.load")
    def test_returns_token_entity_type_when_found(self, mock_spacy_load):
        """Test that _get_distilled_label returns token entity type when no span entities."""
        # Arrange
        mock_nlp = Mock()
        mock_nlp.pipe_names = []
        mock_spacy_load.return_value = mock_nlp

        recognizer = SpacyRecognizer(entity_types=["GPE", "LOC"])

        # Create mock base doc with token entity
        mock_span = Mock()
        mock_span.ents = []

        mock_token = Mock()
        mock_token.ent_type_ = "LOC"
        mock_span.__iter__ = Mock(return_value=iter([mock_token]))

        mock_base_doc = Mock()
        mock_base_doc.char_span.return_value = mock_span

        # Act
        label = recognizer._get_distilled_label(0, 5, mock_base_doc)

        # Assert
        assert label == "LOC"

    @patch("geoparser.modules.recognizers.spacy.spacy.load")
    def test_returns_loc_when_char_span_is_none(self, mock_spacy_load):
        """Test that _get_distilled_label returns LOC when char_span returns None."""
        # Arrange
        mock_nlp = Mock()
        mock_nlp.pipe_names = []
        mock_spacy_load.return_value = mock_nlp

        recognizer = SpacyRecognizer()

        mock_base_doc = Mock()
        mock_base_doc.char_span.return_value = None

        # Act
        label = recognizer._get_distilled_label(0, 5, mock_base_doc)

        # Assert
        assert label == "LOC"


@pytest.mark.unit
class TestSpacyRecognizerPrepareTrainingData:
    """Test SpacyRecognizer _prepare_training_data method."""

    @patch("geoparser.modules.recognizers.spacy.spacy.load")
    def test_creates_training_examples_from_toponyms(self, mock_spacy_load):
        """Test that _prepare_training_data creates training examples."""
        # Arrange
        mock_nlp = Mock()
        mock_nlp.pipe_names = []

        # Mock make_doc for creating training docs
        mock_doc = Mock()
        mock_nlp.make_doc.return_value = mock_doc

        mock_spacy_load.return_value = mock_nlp

        recognizer = SpacyRecognizer()

        # Mock the _load_spacy_model to return a base NLP
        mock_base_nlp = Mock()
        mock_base_doc = Mock()
        mock_base_nlp.return_value = mock_base_doc

        with patch.object(recognizer, "_load_spacy_model", return_value=mock_base_nlp):
            with patch.object(recognizer, "_get_distilled_label", return_value="GPE"):
                # Create mock Example.from_dict
                with patch(
                    "geoparser.modules.recognizers.spacy.Example"
                ) as mock_example:
                    mock_example_instance = Mock()
                    mock_example.from_dict.return_value = mock_example_instance

                    texts = ["Paris is beautiful"]
                    toponyms = [[Toponym("Paris", 0, 5)]]

                    # Act
                    examples = recognizer._prepare_training_data(texts, toponyms)

                    # Assert
                    assert len(examples) == 1
                    assert examples[0] == mock_example_instance
                    mock_example.from_dict.assert_called_once()

    @patch("geoparser.modules.recognizers.spacy.spacy.load")
    def test_handles_multiple_toponyms_in_text(self, mock_spacy_load):
        """Test that _prepare_training_data handles multiple toponyms."""
        # Arrange
        mock_nlp = Mock()
        mock_nlp.pipe_names = []
        mock_doc = Mock()
        mock_nlp.make_doc.return_value = mock_doc
        mock_spacy_load.return_value = mock_nlp

        recognizer = SpacyRecognizer()

        mock_base_nlp = Mock()
        mock_base_doc = Mock()
        mock_base_nlp.return_value = mock_base_doc

        with patch.object(recognizer, "_load_spacy_model", return_value=mock_base_nlp):
            with patch.object(recognizer, "_get_distilled_label", return_value="GPE"):
                with patch(
                    "geoparser.modules.recognizers.spacy.Example"
                ) as mock_example:
                    mock_example_instance = Mock()
                    mock_example.from_dict.return_value = mock_example_instance

                    texts = ["Paris and London"]
                    toponyms = [[Toponym("Paris", 0, 5), Toponym("London", 10, 16)]]

                    # Act
                    examples = recognizer._prepare_training_data(texts, toponyms)

                    # Assert
                    assert len(examples) == 1
                    # Should have created one example with 2 entities
                    call_args = mock_example.from_dict.call_args[0]
                    entity_dict = call_args[1]
                    assert len(entity_dict["entities"]) == 2

    @patch("geoparser.modules.recognizers.spacy.spacy.load")
    def test_handles_multiple_documents(self, mock_spacy_load):
        """Test that _prepare_training_data handles multiple documents."""
        # Arrange
        mock_nlp = Mock()
        mock_nlp.pipe_names = []
        mock_doc = Mock()
        mock_nlp.make_doc.return_value = mock_doc
        mock_spacy_load.return_value = mock_nlp

        recognizer = SpacyRecognizer()

        mock_base_nlp = Mock()
        mock_base_doc = Mock()
        mock_base_nlp.return_value = mock_base_doc

        with patch.object(recognizer, "_load_spacy_model", return_value=mock_base_nlp):
            with patch.object(recognizer, "_get_distilled_label", return_value="GPE"):
                with patch(
                    "geoparser.modules.recognizers.spacy.Example"
                ) as mock_example:
                    mock_example_instance = Mock()
                    mock_example.from_dict.return_value = mock_example_instance

                    texts = ["Paris", "London"]
                    toponyms = [[Toponym("Paris", 0, 5)], [Toponym("London", 0, 6)]]

                    # Act
                    examples = recognizer._prepare_training_data(texts, toponyms)

                    # Assert
                    assert len(examples) == 2
