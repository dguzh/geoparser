import random
import warnings
from pathlib import Path
from typing import Any, List, Optional, Sequence, Tuple, Union

import spacy
from spacy.training import Example

from geoparser.document import check_input, check_texts
from geoparser.modules.newlines import NormalizedText
from geoparser.modules.recognizers import Recognizer
from geoparser.removed import removed_argument
from geoparser.toponym import Toponym

# The spaCy components that contain a transformer model
TRANSFORMER_FACTORIES = {"curated_transformer", "transformer"}


def _to_float(value: Any) -> float:
    """Convert a number, or an array with a single element, to a float."""
    return value.item() if hasattr(value, "item") else float(value)


class SpacyRecognizer(Recognizer):
    """
    A recognizer that uses the named entity recognition of a spaCy model.

    Entities of location types, such as GPE (geopolitical entity), LOC (location)
    and FAC (facility), are toponyms. The entity type is in the toponym's
    metadata as ``entity_type``.
    """

    @removed_argument("model_name", "Pass it as model={value!r}.")
    def __init__(
        self,
        *,
        model: Union[str, Path] = "en_core_web_sm",
        entity_types: List[str] = ["FAC", "GPE", "LOC"],
    ):
        """
        Initialize the recognizer.

        Args:
            model: Name of a spaCy model, or path of a trained one (default:
                   "en_core_web_sm")
            entity_types: List of spaCy entity types to consider as toponyms
                          (default: ["FAC", "GPE", "LOC"])
        """
        model = str(model)

        # Initialize parent with the parameters
        super().__init__(model=model, entity_types=sorted(entity_types))

        # Store instance attributes directly from parameters
        self.model = model
        # Convert entity_types to set for efficient lookups
        self.entity_types = set(entity_types)

        # Load spaCy model with optimized pipeline
        self.nlp = self._load_spacy_model()

    def _load_spacy_model(self) -> spacy.language.Language:
        """
        Load and configure the spaCy model with optimized pipeline.

        Loads the specified model and removes unnecessary pipeline components
        to optimize performance for NER tasks. If the model is not available,
        it will be automatically downloaded.

        Returns:
            Configured spaCy Language model
        """
        # Try to load spaCy model, download if not available
        try:
            nlp = spacy.load(self.model)
        except OSError:
            # Model not found, download it
            print(f"Downloading spaCy model '{self.model}'...")
            spacy.cli.download(self.model)
            nlp = spacy.load(self.model)

        # Remove non-NER components to optimize performance
        pipe_components = [
            "tagger",
            "parser",
            "attribute_ruler",
            "lemmatizer",
        ]
        for pipe_name in [p for p in pipe_components if p in nlp.pipe_names]:
            nlp.remove_pipe(pipe_name)
        return nlp

    def predict(self, texts: Sequence[str]) -> List[List[Toponym]]:
        """
        Find the toponyms in each text.

        Args:
            texts: The texts

        Returns:
            One list of toponyms per text, with the entity type spaCy assigned
            in the metadata as ``entity_type``
        """
        texts = check_texts(texts)
        normalized_texts = [NormalizedText(text) for text in texts]

        # Process all texts together, which lets spaCy batch them
        docs = self.nlp.pipe(normalized.text for normalized in normalized_texts)

        return [
            [
                self._create_toponym(text, normalized, ent)
                for ent in doc.ents
                if ent.label_ in self.entity_types
            ]
            for text, normalized, doc in zip(texts, normalized_texts, docs)
        ]

    def _create_toponym(
        self, text: str, normalized: NormalizedText, ent: spacy.tokens.Span
    ) -> Toponym:
        """
        Create a toponym from a spaCy entity.

        Args:
            text: The text as the user gave it
            normalized: The text spaCy processed
            ent: The entity

        Returns:
            Toponym with positions in the user's text
        """
        start = normalized.to_original(ent.start_char)
        end = normalized.to_original(ent.end_char)
        metadata = {"entity_type": ent.label_}
        return Toponym(text[start:end], start, end, metadata=metadata)

    def fit(
        self,
        texts: Sequence[str],
        toponyms: Sequence[Sequence[Toponym]],
        *,
        output_path: Union[str, Path],
        epochs: int = 10,
        batch_size: int = 8,
        dropout: float = 0.1,
        learning_rate: Optional[float] = None,
    ) -> None:
        """
        Fine-tune the spaCy model on texts with annotated toponyms.

        Texts without toponyms teach the model what is not a place name. Afterwards,
        the recognizer uses the trained model, and ``model`` is its path.

        Args:
            texts: The texts to train on
            toponyms: The toponyms in each text
            output_path: Directory path to save the fine-tuned model
            epochs: Number of training epochs (default: 10)
            batch_size: Training batch size (default: 8)
            dropout: Dropout rate for training (default: 0.1)
            learning_rate: Learning rate for training (default: 0.001, or 0.00002
                if the model contains a transformer, which at 0.001 unlearns what
                it knew)

        Raises:
            ValueError: If there is nothing to train on, or if a toponym does not
                fit its text
        """
        print("Preparing training data...")

        # Prepare training data
        texts, toponyms = check_input(texts, toponyms)
        examples = self._prepare_training_data(texts, toponyms)

        if not examples:
            raise ValueError("No training examples found. Ensure there are texts.")

        if not any(toponyms):
            warnings.warn(
                "None of the texts contains a toponym. A model trained on such texts "
                "alone tends to stop finding any.",
                stacklevel=2,
            )

        print(f"Created {len(examples)} training examples")

        factories = {
            self.nlp.get_pipe_meta(name).factory for name in self.nlp.pipe_names
        }
        if "curated_transformer" in factories:
            self._make_transformer_trainable()

        if learning_rate is None:
            learning_rate = 2e-5 if factories & TRANSFORMER_FACTORIES else 0.001

        # Initialize optimizer
        optimizer = self.nlp.resume_training()
        optimizer.learn_rate = learning_rate

        print("Starting model fine-tuning...")

        # Training loop
        losses = {}
        for epoch in range(epochs):
            # Shuffle examples for each epoch
            epoch_examples = examples.copy()
            random.shuffle(epoch_examples)

            # Process in batches
            for i in range(0, len(epoch_examples), batch_size):
                batch = epoch_examples[i : i + batch_size]
                self.nlp.update(batch, drop=dropout, sgd=optimizer, losses=losses)

        # Save the trained model
        Path(output_path).mkdir(parents=True, exist_ok=True)
        self.nlp.to_disk(output_path)

        # From now on, this is the model the recognizer uses
        self.model = self.config["model"] = str(output_path)

        print(f"Model fine-tuning completed and saved to: {output_path}")

    @staticmethod
    def _make_transformer_trainable() -> None:
        """
        Let spacy-curated-transformers train with numpy 2.4 and later.

        It calls ``float()`` on its loss, an array with one element, which numpy no
        longer converts. As of version 0.3.1 there is no release that fixes this,
        so its module gets a ``float`` that does.
        """
        from spacy_curated_transformers.pipeline import transformer

        transformer.float = _to_float

    def _get_distilled_label(
        self, start: int, end: int, base_doc: spacy.tokens.Doc
    ) -> str:
        """
        Efficiently find the best geographical entity label using spaCy's char_span.

        Args:
            start: Start character position of the toponym
            end: End character position of the toponym
            base_doc: spaCy Doc processed by the frozen base model

        Returns:
            The distilled geographical entity label or "LOC" as fallback
        """
        # Use spaCy's char_span to efficiently find overlapping span
        span = base_doc.char_span(start, end, alignment_mode="expand")

        if span:
            # Check entities that overlap with our span
            for ent in span.ents:
                if ent.label_ in self.entity_types:
                    return ent.label_

            # If no entities in the exact span, check if span overlaps with any entity
            for token in span:
                if token.ent_type_ in self.entity_types:
                    return token.ent_type_

        return "LOC"  # Default fallback

    def _prepare_training_data(
        self,
        texts: Sequence[str],
        toponyms: Sequence[Sequence[Toponym]],
    ) -> List[Example]:
        """
        Convert annotated texts to spaCy's training format.

        Each toponym gets the label the base model would choose for it.

        Args:
            texts: The texts
            toponyms: The toponyms in each text

        Returns:
            List of spaCy Example objects for training
        """
        # Load frozen base pipeline for label distillation
        base_nlp = self._load_spacy_model()

        examples = []

        for text, text_toponyms in zip(texts, toponyms, strict=True):
            normalized = NormalizedText(text)

            # Create spaCy doc from text (for training)
            doc = self.nlp.make_doc(normalized.text)

            # Process text with frozen base model for label distillation, which is
            # only needed if there is something to label
            base_doc = base_nlp(normalized.text) if text_toponyms else None

            # Create entities from toponyms with distilled labels
            entities: List[Tuple[int, int, str]] = []
            for toponym in text_toponyms:
                start = normalized.from_original(toponym.start)
                end = normalized.from_original(toponym.end)
                label = self._get_distilled_label(start, end, base_doc)
                entities.append((start, end, label))

            examples.append(Example.from_dict(doc, {"entities": entities}))

        return examples
