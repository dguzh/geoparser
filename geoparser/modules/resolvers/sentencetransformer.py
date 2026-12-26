from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple, Union

import spacy
import torch
from datasets import Dataset
from sentence_transformers import SentenceTransformer, SentenceTransformerTrainer
from sentence_transformers.sentence_transformer.losses import ContrastiveLoss
from sentence_transformers.sentence_transformer.training_args import (
    SentenceTransformerTrainingArguments,
)
from transformers import AutoTokenizer, logging

from geoparser.document import check_input
from geoparser.gazetteer import Feature, Gazetteer
from geoparser.modules.newlines import NormalizedText
from geoparser.modules.resolvers import Resolver
from geoparser.removed import removed_argument
from geoparser.toponym import Toponym

# Suppress transformers tokenizer token length warnings
logging.set_verbosity_error()


class SentenceTransformerResolver(Resolver):
    """
    A resolver that compares the context of a toponym to descriptions of candidates.

    The resolver searches the gazetteer for candidate features, generates a description
    for each of them, embeds the descriptions and the text around the toponym with a
    SentenceTransformer model, and picks the candidate with the highest cosine similarity.
    It is in the feature's metadata as ``similarity``.
    """

    # Gazetteer-specific attribute mappings for location descriptions
    GAZETTEER_ATTRIBUTE_MAP = {
        "geonames": {
            "name": "name",
            "type": "feature_name",
            "level1": "country_name",
            "level2": "admin1_name",
            "level3": "admin2_name",
        },
        "geonames-cities": {
            "name": "name",
            "type": "feature_name",
            "level1": "country_name",
            "level2": "admin1_name",
            "level3": "admin2_name",
        },
        "swissnames3d": {
            "name": "NAME",
            "type": "OBJEKTART",
            "level1": "KANTON_NAME",
            "level2": "BEZIRK_NAME",
            "level3": "GEMEINDE_NAME",
        },
    }

    @removed_argument("model_name", "Pass it as model={value!r}.")
    @removed_argument(
        "gazetteer_name",
        "Pass the gazetteer itself: gazetteer=Gazetteer({value!r}).",
    )
    def __init__(
        self,
        *,
        model: Union[str, Path] = "dguzh/geo-all-MiniLM-L6-v2",
        gazetteer: Optional[Gazetteer] = None,
        min_similarity: float = 0.6,
        max_tiers: int = 3,
        attribute_map: dict = None,
    ):
        """
        Initialize the SentenceTransformerResolver.

        Args:
            model: Name of a SentenceTransformer model on Hugging Face, or path of a
                   trained one
            gazetteer: Gazetteer to search. GeoNames if not given, which the default
                       model was fine-tuned on.
            min_similarity: Minimum similarity threshold to stop candidate generation
            max_tiers: Maximum number of tiers to expand through search methods
            attribute_map: Optional custom attribute mapping for gazetteer.
                          If None, will look up the gazetteer's name in GAZETTEER_ATTRIBUTE_MAP.
                          If provided, will be used directly.
                          Should have keys: "name", "type", "level1", "level2", "level3"

        Raises:
            TypeError: If the gazetteer is given by its name
            ValueError: If the gazetteer needs an attribute map and none is given
        """
        # Open the gazetteer first, so that a missing one is reported before any
        # time is spent loading models
        if gazetteer is None:
            gazetteer = Gazetteer("geonames")
        elif isinstance(gazetteer, str):
            raise TypeError(
                f"Expected a gazetteer, got a name. Pass Gazetteer({gazetteer!r})."
            )

        model = str(model)

        # Initialize parent with the parameters
        super().__init__(
            model=model,
            gazetteer=gazetteer,
            min_similarity=min_similarity,
            max_tiers=max_tiers,
            attribute_map=attribute_map,
        )

        # Store instance attributes directly from parameters
        self.model = model
        self.gazetteer = gazetteer
        self.min_similarity = min_similarity
        self.max_tiers = max_tiers

        # Validate and set attribute map
        self.attribute_map = self._validate_and_set_attribute_map(
            gazetteer.name, attribute_map
        )

        # Initialize transformer and tokenizer
        self.transformer = SentenceTransformer(model)
        self.tokenizer = AutoTokenizer.from_pretrained(model)

        # Initialize spaCy model for sentence splitting
        self.nlp = self._load_spacy_model("xx_sent_ud_sm")

        # Caches for document processing to avoid recomputation
        self.doc_tokens: Dict[str, int] = {}  # text -> token count
        self.doc_objects: Dict[str, spacy.tokens.Doc] = {}  # text -> spaCy doc object

        # Caches for embeddings to avoid recomputation
        self.context_embeddings: Dict[str, torch.Tensor] = {}  # context -> embedding
        self.candidate_embeddings: Dict[str, torch.Tensor] = (
            {}
        )  # identifier -> embedding

    def _validate_and_set_attribute_map(
        self, gazetteer_name: str, attribute_map: dict = None
    ) -> dict:
        """
        Validate and set the attribute map for the gazetteer.

        Args:
            gazetteer_name: Name of the gazetteer
            attribute_map: Optional custom attribute mapping

        Returns:
            The validated attribute map dictionary

        Raises:
            ValueError: If gazetteer is not configured and no custom map is provided
        """
        if attribute_map is None:
            # Look up in GAZETTEER_ATTRIBUTE_MAP
            if gazetteer_name not in self.GAZETTEER_ATTRIBUTE_MAP:
                raise ValueError(
                    f"Gazetteer '{gazetteer_name}' is not configured in GAZETTEER_ATTRIBUTE_MAP. "
                    f"Please provide a custom attribute_map parameter."
                )
            return self.GAZETTEER_ATTRIBUTE_MAP[gazetteer_name]
        else:
            return attribute_map

    def _load_spacy_model(self, model_name: str) -> spacy.language.Language:
        """
        Load a spaCy model, downloading it if necessary.

        Args:
            model_name: Name of the spaCy model to load

        Returns:
            Loaded spaCy Language model
        """
        try:
            nlp = spacy.load(model_name)
        except OSError:
            # Model not found, download it
            print(f"Downloading spaCy model '{model_name}'...")
            spacy.cli.download(model_name)
            nlp = spacy.load(model_name)
        return nlp

    def predict(
        self,
        texts: Sequence[str],
        toponyms: Sequence[Sequence[Toponym]],
    ) -> List[List[Feature]]:
        """
        Find the feature each toponym refers to.

        Starts with restrictive search methods and progressively expands to less
        restrictive ones, until a candidate is similar enough to the toponym's context.

        Args:
            texts: The texts
            toponyms: The toponyms in each text

        Returns:
            One feature per toponym, with the similarity in the metadata as ``similarity``.
            A feature with the identifier None if no candidate was similar enough.

        Raises:
            TypeError: If something else than texts and toponyms is passed
            ValueError: If a toponym does not fit its text
        """
        texts, toponyms = check_input(texts, toponyms)
        if not texts:
            return []

        texts, toponyms = self._normalize(texts, toponyms)

        # Step 1: Extract contexts for all toponyms
        contexts = self._extract_contexts(texts, toponyms)

        # Step 2: Embed all contexts
        self._embed_contexts(contexts)

        # Initialize tracking structures (nested by text)
        results = [[None for _ in text_toponyms] for text_toponyms in toponyms]
        candidates = [[[] for _ in text_toponyms] for text_toponyms in toponyms]

        # Define search methods in order of preference
        search_methods = [
            "exact",
            "phrase",
            "partial",
            "fuzzy",
        ]

        # Iterative search strategy with increasing tiers
        for tiers in range(1, self.max_tiers + 1):
            for method in search_methods:
                # Skip exact method for tiers > 1
                if method == "exact" and tiers > 1:
                    continue

                # Step 3: Gather candidates for unresolved toponyms
                self._gather_candidates(toponyms, candidates, results, method, tiers)

                # Step 4: Embed new candidates
                self._embed_candidates(candidates, results)

                # Step 5: Evaluate candidates and update results
                self._evaluate_candidates(
                    contexts, candidates, results, self.min_similarity
                )

                # If all toponyms are resolved, we can stop
                if all(
                    all(r is not None for r in text_results) for text_results in results
                ):
                    break

            # If all toponyms are resolved, we can stop
            if all(
                all(r is not None for r in text_results) for text_results in results
            ):
                break

        self._forget_texts()

        # For what is still unresolved, predict that the gazetteer has no entry
        return [
            [
                Feature(self.gazetteer.name, None) if result is None else result
                for result in text_results
            ]
            for text_results in results
        ]

    def _forget_texts(self) -> None:
        """
        Clear what is only of use while a text is being processed.

        It would otherwise add up to the size of a corpus. The embeddings of
        candidates are kept, because the same places occur in many texts.
        """
        self.doc_tokens.clear()
        self.doc_objects.clear()
        self.context_embeddings.clear()

    def _normalize(
        self,
        texts: Sequence[str],
        toponyms: Sequence[Sequence[Toponym]],
    ) -> Tuple[List[str], List[List[Toponym]]]:
        """
        Convert line endings in texts and toponyms.

        Args:
            texts: The texts as the user gave them
            toponyms: The toponyms in each text

        Returns:
            The converted texts, and the toponyms with their positions in them
        """
        normalized_texts = []
        normalized_toponyms = []
        for text, text_toponyms in zip(texts, toponyms, strict=True):
            normalized = NormalizedText(text)
            normalized_texts.append(normalized.text)
            spans = [
                (
                    normalized.from_original(toponym.start),
                    normalized.from_original(toponym.end),
                )
                for toponym in text_toponyms
            ]
            normalized_toponyms.append(
                [
                    Toponym(normalized.text[start:end], start, end)
                    for start, end in spans
                ]
            )
        return normalized_texts, normalized_toponyms

    def _extract_contexts(
        self, texts: List[str], toponyms: List[List[Toponym]]
    ) -> List[List[str]]:
        """
        Extract contexts for all toponyms.

        Args:
            texts: The texts
            toponyms: The toponyms in each text

        Returns:
            List of lists of context strings, matching the structure of toponyms
        """
        return [
            [
                self._extract_context(text, toponym.start, toponym.end)
                for toponym in text_toponyms
            ]
            for text, text_toponyms in zip(texts, toponyms)
        ]

    def _embed_contexts(self, contexts: List[List[str]]) -> None:
        """
        Generate embeddings for contexts, avoiding duplicate work.

        Args:
            contexts: List of lists of context strings
        """
        # Collect unique contexts that need encoding
        contexts_to_encode = set()
        for text_contexts in contexts:
            for context in text_contexts:
                # Only encode contexts we haven't seen before
                if context not in self.context_embeddings:
                    contexts_to_encode.add(context)

        # Encode unique contexts in batch
        if contexts_to_encode:
            unique_contexts = list(contexts_to_encode)
            embeddings = self.transformer.encode(
                unique_contexts,
                convert_to_tensor=True,
                batch_size=32,
                show_progress_bar=True,
            )

            # Store embeddings in cache with context as key
            for context, embedding in zip(unique_contexts, embeddings):
                self.context_embeddings[context] = embedding

    def _gather_candidates(
        self,
        toponyms: List[List[Toponym]],
        candidates: List[List[List[Feature]]],
        results: List[List[Optional[Feature]]],
        method: str,
        tiers: int,
    ) -> None:
        """
        Gather candidates for unresolved toponyms using the specified search method.

        Args:
            toponyms: The toponyms in each text
            candidates: Nested list of candidate lists for each toponym (modified in-place)
            results: Nested list of current results to determine which toponyms need candidates
            method: Search method to use
            tiers: Number of rank tiers to include
        """
        for text_toponyms, text_candidates, text_results in zip(
            toponyms, candidates, results
        ):
            for toponym, candidate_list, result in zip(
                text_toponyms, text_candidates, text_results
            ):
                # Skip already resolved toponyms
                if result is not None:
                    continue

                # Search for new candidates and merge with existing ones, avoiding duplicates
                new_candidates = self.gazetteer.search(
                    toponym.text, method, tiers=tiers
                )
                existing = {candidate.identifier for candidate in candidate_list}
                candidate_list.extend(
                    candidate
                    for candidate in new_candidates
                    if candidate.identifier not in existing
                )

    def _embed_candidates(
        self,
        candidates: List[List[List[Feature]]],
        results: List[List[Optional[Feature]]],
    ) -> None:
        """
        Generate embeddings for candidates that need to be processed.

        Args:
            candidates: Nested list of candidate lists for each toponym
            results: Nested list of current results to determine which candidates need embedding
        """
        # Collect unique candidates that need embedding
        candidates_to_embed = {}  # Use dict to avoid duplicates: id -> candidate

        for text_candidates, text_results in zip(candidates, results):
            for candidate_list, result in zip(text_candidates, text_results):
                # Skip already resolved toponyms
                if result is not None:
                    continue

                # Add candidates that don't have embeddings yet
                for candidate in candidate_list:
                    if candidate.identifier not in self.candidate_embeddings:
                        candidates_to_embed[candidate.identifier] = candidate

        if not candidates_to_embed:
            return

        # Convert to list for consistent ordering
        candidates_list = list(candidates_to_embed.values())

        # Generate descriptions for candidates
        descriptions = [
            self._generate_description(candidate) for candidate in candidates_list
        ]

        # Generate embeddings in batch
        if descriptions:
            embeddings = self.transformer.encode(
                descriptions,
                convert_to_tensor=True,
                batch_size=32,
                show_progress_bar=True,
            )

            # Store embeddings in cache
            for candidate, embedding in zip(candidates_list, embeddings):
                self.candidate_embeddings[candidate.identifier] = embedding

    def _evaluate_candidates(
        self,
        contexts: List[List[str]],
        candidates: List[List[List[Feature]]],
        results: List[List[Optional[Feature]]],
        min_similarity: float = 0.0,
    ) -> None:
        """
        Evaluate candidates against the contexts of toponyms and update results.

        Args:
            contexts: List of lists of context strings
            candidates: Nested list of candidate lists for each toponym
            results: Nested list of current results (modified in-place)
            min_similarity: Minimum similarity threshold (default: 0.0)
        """
        for text_contexts, text_candidates, text_results in zip(
            contexts, candidates, results
        ):
            for index, (context, candidate_list, result) in enumerate(
                zip(text_contexts, text_candidates, text_results)
            ):
                # Skip already resolved toponyms
                if result is not None:
                    continue

                # Skip if no candidates
                if not candidate_list:
                    continue

                # Get context embedding using context as key
                context_embedding = self.context_embeddings[context]

                # Get candidate embeddings
                candidate_embeddings = [
                    self.candidate_embeddings[candidate.identifier]
                    for candidate in candidate_list
                ]

                # Calculate similarities
                similarities = self._calculate_similarities(
                    context_embedding, candidate_embeddings
                )

                # Find best candidate
                best_idx = max(range(len(similarities)), key=lambda j: similarities[j])
                best_similarity = similarities[best_idx]
                best_candidate = candidate_list[best_idx]

                # Check if similarity meets threshold
                if best_similarity >= min_similarity:
                    text_results[index] = best_candidate.with_metadata(
                        {"similarity": best_similarity}
                    )

    def _extract_context(self, text: str, start: int, end: int) -> str:
        """
        Extract context around a single toponym, respecting model token limits.

        Args:
            text: The full text
            start: Start position of the toponym
            end: End position of the toponym

        Returns:
            Context string for the toponym
        """
        max_seq_length = self.transformer.get_max_seq_length()
        # Reserve space for special tokens ([CLS] and [SEP] for BERT-like models)
        token_limit = max_seq_length - 2

        # Check if the entire text fits within token limit
        # Use cached token count if available
        if text not in self.doc_tokens:
            self.doc_tokens[text] = len(self.tokenizer.tokenize(text))
        doc_tokens = self.doc_tokens[text]

        if doc_tokens <= token_limit:
            return text

        # Use spaCy to get sentence boundaries
        # Use cached spaCy doc if available
        if text not in self.doc_objects:
            self.doc_objects[text] = self.nlp(text)
        doc = self.doc_objects[text]
        sentences = list(doc.sents)

        # Find the sentence containing the toponym. Spaces between two sentences
        # belong to neither, so take the first sentence that ends after its start.
        target_idx = next(
            (i for i, sent in enumerate(sentences) if start < sent.end_char),
            len(sentences) - 1,
        )
        target_sentence = sentences[target_idx]
        context_sentences = [target_sentence]

        # Calculate tokens for target sentence
        tokens_count = len(self.tokenizer.tokenize(target_sentence.text))

        # Expand context bidirectionally while respecting token limit
        i, j = target_idx, target_idx

        while True:
            expanded = False

            # Try to add previous sentence
            if i > 0:
                prev_sentence = sentences[i - 1]
                prev_tokens = len(self.tokenizer.tokenize(prev_sentence.text))
                if tokens_count + prev_tokens <= token_limit:
                    context_sentences.insert(0, prev_sentence)
                    tokens_count += prev_tokens
                    i -= 1
                    expanded = True

            # Try to add next sentence
            if j < len(sentences) - 1:
                next_sentence = sentences[j + 1]
                next_tokens = len(self.tokenizer.tokenize(next_sentence.text))
                if tokens_count + next_tokens <= token_limit:
                    context_sentences.append(next_sentence)
                    tokens_count += next_tokens
                    j += 1
                    expanded = True

            if not expanded:
                break

        # Combine sentences to form context
        context = " ".join(sent.text for sent in context_sentences)
        return context

    def _generate_description(self, candidate: Feature) -> str:
        """
        Generate a textual description for a single candidate location.

        Args:
            candidate: Feature object

        Returns:
            Location description string
        """
        # Get location data
        location_data = candidate.data

        # Use the attribute map that was set during initialization
        attr_map = self.attribute_map

        # Extract attributes
        feature_name = location_data.get(attr_map["name"])
        feature_type = location_data.get(attr_map["type"])

        # Build description components
        description_parts = []

        # Add feature name if available
        if feature_name:
            description_parts.append(feature_name)

        # Add feature type in brackets if available
        if feature_type:
            description_parts.append(f"({feature_type})")

        # Build hierarchical context from admin levels
        admin_levels = []
        for level in ["level3", "level2", "level1"]:
            if level in attr_map:
                admin_value = location_data.get(attr_map[level])
                if admin_value:
                    admin_levels.append(admin_value)

        # Combine description parts
        if admin_levels:
            description_parts.append("in")
            description_parts.append(", ".join(admin_levels))

        description = " ".join(description_parts).strip()

        return description

    def _calculate_similarities(
        self,
        context_embedding: torch.Tensor,
        candidate_embeddings: List[torch.Tensor],
    ) -> List[float]:
        """
        Calculate cosine similarities between context and candidate embeddings.

        Args:
            context_embedding: Embedding tensor for the toponym's context
            candidate_embeddings: List of embedding tensors for candidates

        Returns:
            List of similarity scores
        """
        if not candidate_embeddings:
            return []

        # Stack candidate embeddings
        candidate_tensor = torch.stack(candidate_embeddings)

        # Calculate cosine similarities
        similarities = torch.nn.functional.cosine_similarity(
            context_embedding.unsqueeze(0), candidate_tensor, dim=1
        )

        return similarities.tolist()

    def fit(
        self,
        texts: Sequence[str],
        toponyms: Sequence[Sequence[Toponym]],
        features: Sequence[Sequence[Feature]],
        *,
        output_path: Union[str, Path],
        epochs: int = 1,
        batch_size: int = 8,
        learning_rate: float = 2e-5,
        warmup_ratio: float = 0.1,
        save_strategy: str = "epoch",
    ) -> None:
        """
        Fine-tune the SentenceTransformer model on texts with resolved toponyms.

        The candidates the gazetteer has for a toponym become positive and negative
        examples for a contrastive loss. Toponyms with an absent feature are skipped.
        Afterwards, the resolver uses the trained model, and ``model`` is its path.

        Args:
            texts: The texts to train on
            toponyms: The toponyms in each text
            features: The feature each toponym refers to
            output_path: Directory path to save the fine-tuned model
            epochs: Number of training epochs (default: 1)
            batch_size: Training batch size (default: 8)
            learning_rate: Learning rate for training (default: 2e-5)
            warmup_ratio: Warmup ratio for learning rate scheduler (default: 0.1)
            save_strategy: When to save the model during training (default: "epoch")

        Raises:
            ValueError: If there is nothing to train on, if a toponym does not fit its
                text, or if a feature belongs to another gazetteer than the resolver's
        """
        print("Preparing training data...")

        # Step 1: Gather training data from resolved toponyms
        texts, toponyms = check_input(texts, toponyms)
        training_data = self._prepare_training_data(texts, toponyms, features)

        if not training_data["sentence1"] or len(training_data["sentence1"]) == 0:
            raise ValueError(
                "No training examples found. Ensure there are toponyms with features the "
                "gazetteer has an entry for."
            )

        print(f"Created {len(training_data['sentence1'])} training examples")

        # Step 2: Create training dataset
        train_dataset = Dataset.from_dict(training_data)

        # Step 3: Setup training loss
        train_loss = ContrastiveLoss(self.transformer)

        # Step 4: Configure training arguments
        training_args = SentenceTransformerTrainingArguments(
            output_dir=str(output_path),
            num_train_epochs=epochs,
            per_device_train_batch_size=batch_size,
            learning_rate=learning_rate,
            warmup_ratio=warmup_ratio,
            save_strategy=save_strategy,
            logging_strategy="steps",
            logging_steps=max(1, len(training_data["sentence1"]) // (batch_size * 10)),
            eval_strategy="no",  # No evaluation for now
            save_total_limit=2,  # Keep only 2 checkpoints
            load_best_model_at_end=False,
        )

        # Step 5: Create trainer
        trainer = SentenceTransformerTrainer(
            model=self.transformer,
            args=training_args,
            train_dataset=train_dataset,
            loss=train_loss,
        )

        print("Starting model fine-tuning...")

        # Step 6: Train the model
        trainer.train()

        # Step 7: Save the final model
        self.transformer.save_pretrained(str(output_path))

        # From now on, this is the model the resolver uses. Embeddings from before the
        # training no longer match it.
        self.model = self.config["model"] = str(output_path)
        self.candidate_embeddings.clear()

        print(f"Model fine-tuning completed and saved to: {output_path}")

    def _prepare_training_data(
        self,
        texts: Sequence[str],
        toponyms: Sequence[Sequence[Toponym]],
        features: Sequence[Sequence[Feature]],
    ) -> Dict[str, List]:
        """
        Prepare training data from resolved toponyms.

        Pairs the context of each toponym with the descriptions of all its candidates.

        Args:
            texts: The texts
            toponyms: The toponyms in each text
            features: The feature each toponym refers to

        Returns:
            Dictionary with 'sentence1', 'sentence2', and 'label' lists for training

        Raises:
            ValueError: If a feature belongs to another gazetteer than the resolver's
        """
        sentence1_texts = []  # contexts
        sentence2_texts = []  # candidate descriptions
        labels = []  # 1 for positive, 0 for negative

        texts, toponyms = self._normalize(texts, toponyms)
        for text, text_toponyms, text_features in zip(
            texts, toponyms, features, strict=True
        ):
            for toponym, feature in zip(text_toponyms, text_features, strict=True):
                if feature.gazetteer != self.gazetteer.name:
                    raise ValueError(
                        f"{feature} does not belong to the gazetteer of the resolver, "
                        f"'{self.gazetteer.name}'"
                    )

                # Without an entry there is no correct candidate to learn from
                if not feature:
                    continue

                # Extract context for this toponym
                context = self._extract_context(text, toponym.start, toponym.end)

                # Get all candidates for this toponym to create negative examples
                for candidate in self.gazetteer.search(toponym.text):
                    sentence1_texts.append(context)
                    sentence2_texts.append(self._generate_description(candidate))
                    labels.append(1 if candidate == feature else 0)

        self._forget_texts()

        return {
            "sentence1": sentence1_texts,
            "sentence2": sentence2_texts,
            "label": labels,
        }
