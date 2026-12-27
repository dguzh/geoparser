:orphan:

.. _migration:

Migrating to Versions 0.7 and 0.8
=================================

Version 0.7 introduces a new data model. Earlier versions stored texts and results in a database and returned objects connected to it. Now, parsing a text returns a plain document with its toponyms and features, which can be used directly or saved to a file.

This page lists all changes to the interface, with the old and the new form side by side. For a script that only calls ``parse()`` and reads the results, `Reading Results`_, `Choosing a Gazetteer`_, and `Choosing a Model`_ cover everything. If it uses ``save=True`` or ``Project``, `Saving Results`_ and `Projects`_ show what takes their place. The most common old forms raise an error that names the new one.

Version 0.8 changes how the ``SentenceTransformerResolver`` chooses places. `Changes in Version 0.8`_ describes what that means for existing code.

What Stays the Same
-------------------

- Building a ``Geoparser`` from a recognizer and a resolver, and calling ``parse()`` on one text or several
- Reading ``document.text`` and ``document.toponyms``, and the ``text``, ``start``, and ``end`` of a toponym
- Reading a feature's ``data``, ``geometry``, ``identifier``, ``names``, ``crs``, and ``source``
- Searching a gazetteer with ``search()`` and ``find()``
- Installed gazetteers, custom gazetteer configurations, and trained models
- The results: in version 0.7, the built-in modules find the same names and choose the same places as before

Reading Results
---------------

The place a toponym refers to is no longer found at ``toponym.location``. Instead, a document has ``annotations``, which give you each toponym together with its feature. ``if not feature`` checks for a toponym that was not resolved:

.. code-block:: python

   # Before
   for toponym in document.toponyms:
       if toponym.location is None:
           print(toponym.text, "not resolved")
       else:
           print(toponym.text, toponym.location.data["name"])

   # Now
   for toponym, feature in document.annotations:
       if not feature:
           print(toponym.text, "not resolved")
       else:
           print(toponym.text, feature.data["name"])

Note that ``feature is None`` is never true, because an unresolved toponym has a feature, too. It only says that there is no entry: its ``data`` is an empty dictionary, and its ``identifier`` and ``geometry`` are ``None``.

Choosing a Gazetteer
--------------------

A resolver is given the gazetteer instead of its name. Without one, it still uses GeoNames.

.. code-block:: python

   # Before
   resolver = SentenceTransformerResolver(gazetteer_name="swissnames3d")

   # Now
   from geoparser import Gazetteer

   resolver = SentenceTransformerResolver(gazetteer=Gazetteer("swissnames3d"))

``Gazetteer.gazetteer_name`` is now ``Gazetteer.name``, and ``Feature.gazetteer_name`` is ``Feature.gazetteer``.

Choosing a Model
----------------

``model_name`` is now called ``model`` in both built-in modules, because it takes the path of a model you trained as well as a name. All of their parameters have to be given by name.

.. code-block:: python

   # Before
   recognizer = SpacyRecognizer(model_name="en_core_web_trf")

   # Now
   recognizer = SpacyRecognizer(model="en_core_web_trf")

Running a Single Stage
----------------------

To run only one of the two stages, call the module directly instead of passing ``None``:

.. code-block:: python

   # Before
   documents = Geoparser(recognizer=recognizer, resolver=None).parse(texts)

   # Now
   toponyms = recognizer.predict(texts)

This returns one list of toponyms for each text, in the same order. To run only the resolver, pass it the texts and these toponyms: ``resolver.predict(texts, toponyms)`` returns one list of features for each text.

Saving Results
--------------

Results are saved to a file instead of the database. :doc:`guides/saving` describes this in full.

.. code-block:: python

   # Before
   documents = geoparser.parse(texts, save=True)

   # Now
   from geoparser.io import save_documents

   documents = geoparser.parse(texts)
   save_documents(documents, "results.jsonl")

``load_documents("results.jsonl")`` loads them again. Note that ``save_documents()`` replaces the file if it already exists, whereas ``save=True`` created a new project each time. Use a different file name for each result you want to keep.

Projects
--------

Lists of documents and files take the place of ``Project``:

.. list-table::
   :header-rows: 1
   :widths: 45 55

   * - Before
     - Now
   * - ``Project("name")``, ``create_documents(texts)``
     - A list of texts
   * - ``run_recognizer()`` and ``run_resolver()``
     - ``geoparser.parse(texts)``
   * - ``get_documents()``
     - What ``parse()`` returns, or ``load_documents(path)``
   * - Tags
     - One list of documents for each pipeline, for example in a dictionary
   * - Document ids
     - The position in the list, as shown below
   * - Skipping what was already processed
     - Appending to a file, see :doc:`guides/large-corpora`
   * - ``delete()``
     - Deleting the file

Comparing two pipelines, for example:

.. code-block:: python

   # Before
   project = Project("comparison")
   project.create_documents(texts)
   project.run_recognizer(recognizer, tag="strict")
   project.run_resolver(strict_resolver, tag="strict")
   project.run_recognizer(recognizer, tag="loose")
   project.run_resolver(loose_resolver, tag="loose")
   strict = project.get_documents(tag="strict")
   loose = project.get_documents(tag="loose")

   # Now
   results = {}
   results["strict"] = Geoparser(recognizer, strict_resolver).parse(texts)
   results["loose"] = Geoparser(recognizer, loose_resolver).parse(texts)

Documents are in the order of the texts, which connects them to your own records without an id:

.. code-block:: python

   # Before
   ids = project.create_documents([article["body"] for article in articles])
   recent = [id for id, article in zip(ids, articles) if article["year"] >= 2020]
   documents = project.get_documents(ids=recent)

   # Now
   documents = geoparser.parse([article["body"] for article in articles])
   recent = [
       document
       for document, article in zip(documents, articles)
       if article["year"] >= 2020
   ]

Projects created with an earlier version are not converted. They remain in the file ``geoparser.db`` and can be read with version 0.6, as described at the end of this page.

Annotations and Training
------------------------

Annotated texts are documents, too. They are created directly, or read from the annotator's export:

.. code-block:: python

   # Before
   project.create_documents(["The summit was held in Geneva."])
   project.create_references(texts, [[(23, 29)]], tag="gold")
   project.create_referents(texts, [[(23, 29)]], [[("geonames", "2660646")]], tag="gold")
   project.load_annotations("annotations.json", tag="gold", create_documents=True)

   # Now
   from geoparser import Document, Feature, Toponym
   from geoparser.annotator import read_annotations

   gold = read_annotations("annotations.json")
   gold.append(
       Document(
           text="The summit was held in Geneva.",
           annotations=[(Toponym("Geneva", 23, 29), Feature("geonames", "2660646"))],
       )
   )

If you only marked the names, with ``create_references()`` but not ``create_referents()``, use ``Feature("geonames", None)`` for each of them. That is enough to train and evaluate a recognizer, but not a resolver.

Modules are trained directly. Other arguments, such as ``epochs``, stay the same and have to be given by name:

.. code-block:: python

   # Before
   project.train_recognizer(recognizer, tag="gold", output_path="models/recognizer")
   project.train_resolver(resolver, tag="gold", output_path="models/resolver")

   # Now
   texts = [document.text for document in gold]
   toponyms = [document.toponyms for document in gold]
   features = [document.features for document in gold]

   recognizer.fit(texts, toponyms, output_path="models/recognizer")
   resolver.fit(texts, toponyms, features, output_path="models/resolver")

Comparing predictions to a gold standard is now part of the library — see :doc:`guides/evaluation`.

Custom Modules
--------------

Modules return objects instead of tuples, and give an answer for every text and every toponym. The class attribute ``NAME`` and the ``id`` are no longer needed. If you call modules yourself, note that ``predict()`` takes and returns the same objects.

.. list-table::
   :header-rows: 1
   :widths: 45 55

   * - Before
     - Now
   * - A recognizer returns ``(start, end)``
     - ``Toponym(text[start:end], start, end)``
   * - A recognizer returns ``None`` for a text
     - An empty list. Raise an error only if everything should stop
   * - A resolver receives ``(start, end)``
     - A ``Toponym`` with ``text``, ``start``, and ``end``
   * - A resolver returns ``("geonames", identifier)``
     - ``Feature("geonames", identifier)``
   * - A resolver returns ``None``
     - ``Feature("geonames", None)``
   * - ``fit(texts, references, referents)``
     - ``fit(texts, toponyms, features)``

For a resolver, that amounts to:

.. code-block:: python

   # Before
   class MyResolver(Resolver):
       NAME = "MyResolver"

       def __init__(self, gazetteer_name):
           super().__init__(gazetteer_name=gazetteer_name)
           self.gazetteer_name = gazetteer_name
           self.gazetteer = Gazetteer(gazetteer_name)

       def predict(self, texts, references):
           return [
               [self.lookup(text[start:end]) for start, end in found]
               for text, found in zip(texts, references)
           ]

       def lookup(self, name):
           candidates = self.gazetteer.search(name)
           return (self.gazetteer_name, candidates[0].identifier) if candidates else None

   # Now
   class MyResolver(Resolver):
       def __init__(self, gazetteer):
           super().__init__(gazetteer=gazetteer)
           self.gazetteer = gazetteer

       def predict(self, texts, toponyms):
           return [[self.lookup(toponym.text) for toponym in found] for found in toponyms]

       def lookup(self, name):
           candidates = self.gazetteer.search(name)
           return candidates[0] if candidates else Feature(self.gazetteer.name, None)

:doc:`guides/modules` describes the interface in full.

Texts with Windows Line Endings
-------------------------------

Earlier versions converted Windows line endings (``\r\n``) before storing a text, so the positions of toponyms fitted ``document.text`` but not the text you had passed in. Texts are now kept as they are, and positions fit both.

This only matters if you saved positions with an earlier version and use them with the original texts, and if these texts contain Windows line endings. Files read with Python's ``open()`` do not, unless you opened them in a special mode.

Changes in Version 0.8
----------------------

The ``SentenceTransformerResolver`` now also considers the population of a place and the region of the other places in a text. Its threshold therefore applies to a score, not only to the similarity, and has a new name:

.. code-block:: python

   # Before
   resolver = SentenceTransformerResolver(min_similarity=0.7)

   # Now
   resolver = SentenceTransformerResolver(min_score=0.7)

The score is usually higher than the similarity, so the same value accepts more places than before. The defaults have changed as well, and with them the results. To get those of version 0.7, use its settings and turn the bonuses off:

.. code-block:: python

   resolver = SentenceTransformerResolver(
       min_score=0.6, max_tiers=3, population_weight=0, region_weight=0
   )

:doc:`guides/modules` explains the new parameters.

Working with Version 0.6
------------------------

Code written for version 0.6 continues to run with that version, for example to reproduce earlier results or to read stored projects:

.. code-block:: bash

   pip install "geoparser<0.7"

Its documentation is available `here <https://docs.geoparser.app/en/0.6.3/>`_. The `article in the Journal of Open Source Software <https://doi.org/10.21105/joss.10365>`_ also describes version 0.6 where it mentions that results can be stored in a local SQLite project. Everything else in the article applies to version 0.7 as well.
