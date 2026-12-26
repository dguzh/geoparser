:orphan:

.. _migration:

Migrating to Version 0.7
========================

Version 0.7 introduces a new data model. Earlier versions stored texts and results in a database and returned objects connected to it. Now, parsing a text returns a plain document with its toponyms and features, which can be used directly or saved to a file.

This page lists all changes to the interface, with the old and the new form side by side. For a script that parses texts and reads the results, `Reading Results`_ and `Choosing a Gazetteer`_ cover everything. The most common old forms raise an error that names the new one.

What Stays the Same
-------------------

- Building a ``Geoparser`` from a recognizer and a resolver, and calling ``parse()`` on one text or several
- Reading a feature's ``data``, ``geometry``, ``identifier``, ``names``, ``crs``, and ``source``
- Searching a gazetteer with ``search()`` and ``find()``
- Installed gazetteers, custom gazetteer configurations, and trained models
- The results: the built-in modules find the same names and choose the same places

Reading Results
---------------

Instead of a ``location`` on each toponym, a document now has ``annotations``, which give you each toponym together with the feature it refers to. An unresolved toponym has a feature as well, one that says there is no entry, instead of ``None``.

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

Note that ``feature is None`` is never true, so use ``not feature`` to find unresolved toponyms.

Documents are connected to your own records by their order instead of an ``id``: ``zip(texts, documents)`` pairs each text with its document — see :doc:`guides/results`.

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

Running a Single Stage
----------------------

To run only one of the two stages, call the module directly instead of passing ``None``:

.. code-block:: python

   # Before
   documents = Geoparser(recognizer=recognizer, resolver=None).parse(texts)

   # Now
   toponyms = recognizer.predict(texts)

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
     - One list of documents, or one file, for each pipeline
   * - Document ids
     - The position in the list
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
   strict = Geoparser(recognizer, strict_resolver).parse(texts)
   loose = Geoparser(recognizer, loose_resolver).parse(texts)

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

   gold = [
       Document(
           text="The summit was held in Geneva.",
           annotations=[(Toponym("Geneva", 23, 29), Feature("geonames", "2660646"))],
       ),
   ]
   gold = read_annotations("annotations.json")

Modules are trained directly:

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

Modules return objects instead of tuples, and give an answer for every text and every toponym. The class attribute ``NAME`` and the ``id`` are no longer needed.

.. list-table::
   :header-rows: 1
   :widths: 45 55

   * - Before
     - Now
   * - A recognizer returns ``(start, end)``
     - ``Toponym(text[start:end], start, end)``
   * - A recognizer returns ``None`` for a text
     - An empty list, or an error if it cannot handle the text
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

       def predict(self, texts, references):
           return [
               [self.lookup(text[start:end]) for start, end in found]
               for text, found in zip(texts, references)
           ]

       def lookup(self, name):
           candidates = self.gazetteer.search(name)
           return ("geonames", candidates[0].identifier) if candidates else None

   # Now
   class MyResolver(Resolver):
       def predict(self, texts, toponyms):
           return [[self.lookup(toponym.text) for toponym in found] for found in toponyms]

       def lookup(self, name):
           candidates = self.gazetteer.search(name)
           return candidates[0] if candidates else Feature("geonames", None)

:doc:`guides/modules` describes the interface in full.

Texts with Windows Line Endings
-------------------------------

Earlier versions converted Windows line endings (``\r\n``) before storing a text, so the positions of toponyms fitted ``document.text`` but not the text you had passed in. Texts are now kept as they are, and positions fit both.

Positions saved with an earlier version are smaller by one for each Windows line ending before the toponym, compared to the original text. Texts without Windows line endings are not affected. That includes files read with Python's ``open()`` in its default mode, which converts them.

Working with Version 0.6
------------------------

Code written for version 0.6 continues to run with that version, for example to reproduce earlier results or to read stored projects:

.. code-block:: bash

   pip install "geoparser<0.7"

Its documentation is available `here <https://docs.geoparser.app/en/0.6.2/>`_. The `article in the Journal of Open Source Software <https://doi.org/10.21105/joss.10365>`_ also describes version 0.6 where it mentions that results can be stored in a local SQLite project. Everything else in the article applies to version 0.7 as well.
