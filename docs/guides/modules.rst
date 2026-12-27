.. _modules:

Configuring Modules
===================

Modules are the interchangeable parts of a pipeline. This guide covers the two built-in ones, the parameters that matter when your results are disappointing, and how to write your own.

What a Module Is
----------------

There are two kinds. A **recognizer** finds place names: it takes texts and returns the toponyms in each. A **resolver** links those names to places: it takes texts and toponyms and returns a feature for each toponym. Each is written independently of the other, and a pipeline is one of each.

That is the whole interface, and it is deliberately small. Both kinds have one method for making predictions, ``predict()``, and one for training, ``fit()``. The practical consequence is that writing a module is a modest job: implement one method, and it works everywhere the built-in ones do. Full signatures for every module are in the :doc:`../api/modules` reference.

A module can be used on its own, which is what to do when you need only one stage or want to look at them separately:

.. code-block:: python

   from geoparser.modules import SentenceTransformerResolver, SpacyRecognizer

   recognizer = SpacyRecognizer()
   resolver = SentenceTransformerResolver()

   texts = ["The conference was held in Zurich, with satellite events in Geneva and Basel."]

   toponyms = recognizer.predict(texts)
   features = resolver.predict(texts, toponyms)

Both always take several texts and return one list per text, in the same order: ``toponyms[0]`` belongs to ``texts[0]``, and ``features[0][2]`` to ``toponyms[0][2]``. ``Geoparser.parse()`` does the same two calls and combines the result into documents.

Built-in Recognizers
--------------------

SpacyRecognizer
~~~~~~~~~~~~~~~

The ``SpacyRecognizer`` uses spaCy's named entity recognition capabilities to identify potential place names in text. By default, it recognizes entities labeled as geopolitical entities (GPE), locations (LOC), and facilities (FAC) as potential toponyms, though this can be customized.

To use the SpacyRecognizer with default settings:

.. code-block:: python

   from geoparser.modules import SpacyRecognizer

   recognizer = SpacyRecognizer()

The default configuration uses the ``en_core_web_sm`` model and recognizes entities of types FAC, GPE, and LOC. You can customize both of these parameters:

.. code-block:: python

   from geoparser.modules import SpacyRecognizer

   # Use a more accurate transformer-based model
   recognizer = SpacyRecognizer(
       model="en_core_web_trf",
       entity_types=["GPE", "LOC"]  # Only geopolitical entities and locations
   )

The ``model`` parameter accepts any spaCy model that includes a named entity recognizer. Larger models like ``en_core_web_trf`` provide higher accuracy but require more memory and processing time. For non-English texts, specify an appropriate spaCy model for that language.

The ``entity_types`` parameter allows you to filter which entity types are considered as toponyms. By default, the recognizer includes FAC (facilities like buildings and landmarks), GPE (geopolitical entities like countries and cities), and LOC (natural locations and regions). If your application only needs to identify country and city names, you might restrict this to just GPE.

Built-in Resolvers
------------------

SentenceTransformerResolver
~~~~~~~~~~~~~~~~~~~~~~~~~~~

The ``SentenceTransformerResolver`` uses transformer-based language models to disambiguate place names by comparing contextual embeddings. It extracts the context surrounding each place name, retrieves candidate locations from the gazetteer, generates textual descriptions of these candidates, and selects the candidate whose description most closely matches the context based on embedding cosine similarity. Candidates with a large population, and those in the same region as other places in the text, get a small bonus.

To use the SentenceTransformerResolver with default settings:

.. code-block:: python

   from geoparser.modules import SentenceTransformerResolver

   resolver = SentenceTransformerResolver()

The default configuration uses the ``dguzh/geo-all-MiniLM-L6-v2`` model with the ``geonames`` gazetteer, a threshold of 0.55, and only the closest matches of each search method. You can customize any of these parameters:

.. code-block:: python

   from geoparser import Gazetteer
   from geoparser.modules import SentenceTransformerResolver

   # Use a more accurate model with Swiss gazetteer
   resolver = SentenceTransformerResolver(
       model="dguzh/geo-all-distilroberta-v1",
       gazetteer=Gazetteer("swissnames3d"),
       min_similarity=0.5,  # Accept less certain matches
       region_weight=0.1  # Rely less on the other places in the text
   )

The ``model`` parameter specifies which SentenceTransformer model to use for generating embeddings. The library provides two pre-trained models fine-tuned for toponym disambiguation: ``dguzh/geo-all-MiniLM-L6-v2`` offers fast processing with good accuracy, while ``dguzh/geo-all-distilroberta-v1`` provides higher accuracy at the cost of speed and memory. These models were trained on English news articles and work best with English text and the GeoNames gazetteer. For other languages or domains, you should train a custom model as described in the :doc:`training` guide.

The ``gazetteer`` parameter is the gazetteer to search, which must be installed on your system. Without it, the resolver uses GeoNames, because that is what the default model was fine-tuned on. Each gazetteer has different coverage and attribute schemas, so make sure your application requirements match the gazetteer's capabilities.

The ``min_similarity`` threshold controls how confident the resolver must be before accepting a match. Higher thresholds reduce false positives but may leave more toponyms unresolved. Lower thresholds resolve more toponyms but may introduce incorrect matches. If no candidate meets this threshold, the resolver predicts that the gazetteer has no entry for the toponym. What is compared to the threshold is the score of a candidate, which is its similarity plus the two bonuses described below.

The ``population_weight`` and ``region_weight`` parameters control these bonuses, which cover what the comparison of texts does not:

- ``population_weight`` is added for every tenfold increase in population. With the default of 0.02, a city of a million gets a bonus of 0.12 and a village of a thousand one of 0.06. If the context fits two places about equally well, the larger one is chosen.
- ``region_weight`` is added if all other places in the text are in the same region as the candidate, and proportionally less if only some of them are. With the default of 0.2, a candidate in Italy gets 0.15 if three of four other places are in Italy. A name counts once, however often it is repeated. To know where the other places are, the resolver first resolves all toponyms without this bonus, and then again with it. It therefore needs to see a text as a whole, and has no effect if there is only one place in it.

Set a weight to 0 to turn a bonus off, for example if your texts are about small places that share their name with a large one, or if they list places from all over the world:

.. code-block:: python

   resolver = SentenceTransformerResolver(population_weight=0, region_weight=0)

The bonuses use what the gazetteer knows. The region is the country in GeoNames and the canton in SwissNames3D. The population is only used with GeoNames, because SwissNames3D does not record it for towns, but only for the municipalities, districts, and cantons around them. The default weights were chosen with GeoNames and English texts, so try out others if you use something else.

The ``max_tiers`` parameter controls how aggressively the resolver searches for candidates. The resolver uses an iterative strategy starting with exact string matching and progressively relaxing to phrase matching, partial matching, and fuzzy matching. For each search method, it ranks results by relevance and groups them into tiers. The ``max_tiers`` parameter determines how many of these tiers to include. With the default of 1, only the names that match best are considered. Higher values help with names that the gazetteer spells very differently, but the resolver then goes on to less and less similar names until one of them fits the context, and may find Tallinn when the text says Turin. They also increase the processing time.

The ``attribute_map`` parameter tells the resolver how to read the gazetteer's attributes. Before comparing a candidate place against the text, this resolver describes the candidate in words — "Paris (city) in Île-de-France, France" — and since every gazetteer names its attributes differently, it needs to be told which ones that sentence is built from. The resolver already knows the mapping for GeoNames and SwissNames3D, so it only has to be passed for a gazetteer of your own:

.. code-block:: python

   from geoparser import Gazetteer
   from geoparser.modules import SentenceTransformerResolver

   resolver = SentenceTransformerResolver(
       gazetteer=Gazetteer("my_gazetteer"),
       attribute_map={
           "name": "place_name",
           "type": "category",
           "level1": "country",
           "level2": "region",
           "level3": "district",
           "population": "inhabitants",
       },
   )

The values are keys of your gazetteer's ``data`` dictionary, and which keys exist is decided when the gazetteer is configured (see :ref:`custom-gazetteers`). ``name`` and ``type`` are both required. The administrative levels are optional, with ``level1`` the outermost enclosing place and ``level3`` the innermost; supply only as many as your data supports. ``level1`` is also the region for the bonus. ``population`` is optional too and not part of the description. Without it, there is no bonus for the population. A gazetteer of ancient places, for example, may have nothing above the Roman province a place falls in:

.. code-block:: python

   resolver = SentenceTransformerResolver(
       gazetteer=Gazetteer("pleiades"),
       attribute_map={
           "name": "title",
           "type": "place_types",
           "level1": "province",
       },
   )

That map describes a candidate as "Pompeii (settlement, urban area) in Italia". Keys that are missing from a feature's ``data`` are left out of its description rather than failing, so a mapping may name an attribute that only some of your features carry.

Bear in mind that the pre-trained models are fine-tuned on GeoNames-style descriptions. Against a gazetteer whose vocabulary is very different, expect to lower ``min_similarity`` and, for the best results, to fine-tune a resolver of your own on data annotated with that gazetteer's features — see :doc:`training`.

The SentenceTransformerResolver works best when place names have distinctive contexts that help disambiguate them. For example, "I visited the Eiffel Tower in Paris" provides strong contextual clues. Short texts with minimal context or lists of place names without surrounding text present more challenging scenarios where the resolver may struggle.

Writing a Recognizer
--------------------

A recognizer is a class that inherits from ``Recognizer`` and implements ``predict()``. Here is a complete one, which finds place names with regular expressions:

.. code-block:: python

   import re

   from geoparser import Toponym
   from geoparser.modules import Recognizer

   class RegexRecognizer(Recognizer):
       """Find place names with regular expressions."""

       def __init__(self, patterns):
           super().__init__(patterns=patterns)
           self.pattern = re.compile("|".join(f"(?:{p})" for p in patterns))

       def predict(self, texts):
           return [
               [
                   Toponym(match.group(), match.start(), match.end())
                   for match in self.pattern.finditer(text)
               ]
               for text in texts
           ]

It can be used like the built-in ones:

.. code-block:: python

   from geoparser import Gazetteer, Geoparser
   from geoparser.modules import SentenceTransformerResolver

   geoparser = Geoparser(
       recognizer=RegexRecognizer([r"\b(?:France|Germany|Italy)\b", r"\bNew Zealand\b"]),
       resolver=SentenceTransformerResolver(gazetteer=Gazetteer("geonames")),
   )

   document = geoparser.parse("After Germany and Italy, the tour continued in New Zealand.")

A few rules apply to what ``predict()`` returns:

- **One list per text**, in the order of the texts. A text without place names gets an empty list, not ``None``.
- **Offsets count characters** of the text as it was passed in, with ``end`` exclusive, so that ``text[start:end]`` is the name. Offsets in bytes or tokens have to be converted.
- **Toponyms are in the order of the text and do not overlap.** If your method finds both "University of Zurich" and "Zurich" in it, decide for one. Combining the patterns into a single expression, as above, has this effect.

``Geoparser`` checks all of this and reports what is wrong, before any time is spent on resolution.

Pass the parameters of your module to ``super().__init__()``. They become its ``config``, which is what ``Geoparser.describe()`` records about it. They have to be values that JSON can represent, or a ``Gazetteer``.

Texts reach a module exactly as the user passed them, including Windows line endings (``\r\n``). Some models behave differently on those. If yours does, convert them inside your module, and keep in mind that this shifts the offsets by one character for each line.

Writing a Resolver
------------------

A resolver inherits from ``Resolver`` and returns a feature for every toponym it is given. This one picks the candidate with the largest population:

.. code-block:: python

   from geoparser import Feature, Gazetteer
   from geoparser.modules import Resolver

   class PopulationResolver(Resolver):
       """Pick the most populous place with exactly this name."""

       def __init__(self, gazetteer):
           super().__init__(gazetteer=gazetteer)
           self.gazetteer = gazetteer

       def predict(self, texts, toponyms):
           return [[self.pick(toponym.text) for toponym in found] for found in toponyms]

       def pick(self, name):
           candidates = self.gazetteer.search(name)
           if not candidates:
               return Feature(self.gazetteer.name, None)
           best = max(candidates, key=lambda feature: feature.data.get("population") or 0)
           return best.with_metadata({"candidates": len(candidates)})

   resolver = PopulationResolver(Gazetteer("geonames"))

The result has the same shape as ``toponyms``: a list for each text, with one feature for each toponym. A toponym that cannot be resolved gets ``Feature(gazetteer_name, None)``, which states that the gazetteer has no entry for it.

Candidates come from the ``Gazetteer`` class. ``search()`` returns the features with a given name, and ``find()`` looks one up by its identifier — see :doc:`gazetteers`. A resolver that knows the identifier from elsewhere, for instance from a language model, can also create the feature directly with ``Feature(gazetteer_name, identifier)``.

Returning More Than the Answer
------------------------------

Often a module knows more than it returns: how confident it was, which alternatives it considered, or why it decided as it did. Put this into the ``metadata`` of the toponym or feature, as ``PopulationResolver`` does above. For a toponym, pass it when creating it:

.. code-block:: python

   Toponym("Paris", 0, 5, metadata={"score": 0.98})

``with_metadata()`` returns a copy of a feature with the metadata attached. An absent feature can have metadata, too, for example the reason why nothing was chosen. The library carries metadata along and saves it with the results, but does not interpret it. Use values that JSON can represent, or numbers and arrays from numpy, which become ordinary numbers and lists when they are saved.

Making a Module Trainable
-------------------------

A module that can be trained implements ``fit()``. It takes what ``predict()`` takes, plus what ``predict()`` should have returned, and any options you need:

.. code-block:: python

   class MyRecognizer(Recognizer):
       def fit(self, texts, toponyms, epochs=10):
           ...

   class MyResolver(Resolver):
       def fit(self, texts, toponyms, features, epochs=10):
           ...

Calling ``fit()`` on a module that does not implement it raises a ``NotImplementedError``. :doc:`training` describes how the built-in modules are trained.
