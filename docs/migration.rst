.. _migration:

Migrating to Version 0.7
========================

Version 0.7 changes how the library is used. Earlier versions stored every text and every result in a database and handed out objects connected to it. That made simple things complicated, and it is gone: you put in texts, you get back plain documents, and you decide what to keep.

This page shows the old and the new form of everything the documentation described before. The changes cannot be made gradually, because the old interface does not exist next to the new one. If you would rather not change your code now, stay on the previous version. Its documentation remains `available <https://docs.geoparser.app/en/0.6.2/>`_:

.. code-block:: bash

   pip install "geoparser<0.7"

What Stays the Same
-------------------

- Building a ``Geoparser`` from a recognizer and a resolver, and calling ``parse()`` on one text or several
- Reading a feature's ``data``, ``geometry``, ``identifier``, ``names``, ``crs``, and ``source``
- Searching a gazetteer with ``search()`` and ``find()``
- Installed gazetteers, custom gazetteer configurations, and trained models
- The results: the built-in modules find the same names and choose the same places

Reading Results
---------------

A toponym no longer has a ``location``. Go through the document to get each toponym together with its feature. An unresolved toponym has a feature that counts as false, instead of ``None``.

.. code-block:: python

   # Before
   for toponym in document.toponyms:
       if toponym.location is None:
           print(toponym.text, "not resolved")
       else:
           print(toponym.text, toponym.location.data["name"])

   # Now
   for toponym, feature in document:
       if not feature:
           print(toponym.text, "not resolved")
       else:
           print(toponym.text, feature.data["name"])

Be careful with ``feature is None``: it is never true, and does not raise an error.

A document no longer has an ``id``. Results come back in the order of the texts, so ``zip(texts, documents)`` connects them — see :doc:`guides/results`.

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

``None`` is no longer accepted in place of a module. Call the module you need:

.. code-block:: python

   # Before
   documents = Geoparser(recognizer=recognizer, resolver=None).parse(texts)

   # Now
   toponyms = recognizer.predict(texts)

Saving Results
--------------

``save=True`` and the database behind it are replaced by files. See :doc:`guides/saving`.

.. code-block:: python

   # Before
   documents = geoparser.parse(texts, save=True)

   # Now
   from geoparser import io

   documents = geoparser.parse(texts)
   io.write_jsonl(documents, "results.jsonl")

Projects
--------

``Project`` is gone. What it did is now done with lists of documents and files:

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
     - What ``parse()`` returns, or ``io.read_jsonl(path)``
   * - Tags
     - One list of documents, or one file, for each pipeline
   * - Document ids
     - The position in the list
   * - Skipping what was already processed
     - Appending to a file, see :doc:`guides/saving`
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

**Projects you have already stored are not converted.** They stay in the file ``geoparser.db``, which version 0.7 does not touch, and can be read with ``geoparser<0.7``. If you want to continue using their results, export them from there.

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
           toponyms=[Toponym("Geneva", 23, 29)],
           features=[Feature("geonames", "2660646")],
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

What you previously had to write yourself to compare predictions to annotations is now part of the library — see :doc:`guides/evaluation`.

Custom Modules
--------------

Modules return objects instead of tuples, and always answer. The class attribute ``NAME`` is no longer needed, and neither is the ``id``.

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

Earlier versions converted Windows line endings (``\r\n``) before storing a text, so the positions of toponyms fitted ``document.text`` but not the text you had passed in. Texts are now left as they are, and positions fit both.

If you have saved positions for such texts, they do not match the original: they are too small by one for each line break before the toponym. Texts without Windows line endings are not affected. That includes files read with Python's ``open()`` in its default mode, which converts them.

If You Come from the Paper
--------------------------

The `article in the Journal of Open Source Software <https://doi.org/10.21105/joss.10365>`_ mentions that results can be persisted in a local SQLite project. This refers to version 0.6. Everything else it describes still applies.
