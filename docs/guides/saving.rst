.. _saving:

Saving and Exporting Results
============================

``Geoparser`` keeps nothing: it returns documents, and what happens to them is up to you. For a quick analysis that is all you need. This guide is about everything beyond that — keeping results between sessions, getting through a corpus that takes hours, comparing pipelines, and handing results to other programs.

Saving Documents
----------------

``write_jsonl()`` writes documents to a file and ``read_jsonl()`` reads them back:

.. code-block:: python

   from geoparser import io

   documents = geoparser.parse(texts)

   io.write_jsonl(documents, "results.jsonl")

   documents = io.read_jsonl("results.jsonl")

The documents you read are equal to the ones you wrote, including the metadata of the modules. The file holds one document per line, as JSON:

.. code-block:: json

   {"text": "The summit was held in Geneva.",
    "annotations": [
      {"toponym": {"text": "Geneva", "start": 23, "end": 29, "metadata": {"entity_type": "GPE"}},
       "feature": {"gazetteer": "geonames", "identifier": "2660646", "metadata": {"similarity": 0.81}}}
    ]}

It is broken over several lines here only to be readable. The structure and the names are the same as in Python: a document has annotations, and each annotation has a toponym and a feature. It makes no difference to the format whether a module or a human made them, so a gold standard can be saved in the same way. An unresolved toponym has a feature whose identifier is ``null``.

Any program that reads JSON can use the file, and you can put it under version control or send it to a colleague. ``start`` and ``end`` count characters as Python does, that is, Unicode code points. Languages that count differently, such as JavaScript and Java, get other positions after characters like emoji.

A feature is saved as a reference to the gazetteer, not with everything the gazetteer records about it. Its ``data`` and ``geometry`` are looked up when you access them, so whoever reads the file needs the same gazetteer installed. If an identifier is no longer in the installed gazetteer, for instance because the gazetteer was rebuilt from newer data, accessing the feature raises an error. To share results with someone who does not have the gazetteer, use one of the exports_ below.

Recording What Produced Them
----------------------------

A results file on its own does not say which models or which threshold were behind it. ``describe()`` tells you, and ``write_jsonl()`` can store it next to the file:

.. code-block:: python

   io.write_jsonl(documents, "results.jsonl", description=geoparser.describe())

This writes a second file, ``results.meta.json``, with the version of the library, the configuration of both modules, and the date the gazetteer was built. The date matters because two installations of the same gazetteer can hold different data. ``read_description()`` reads it back:

.. code-block:: python

   description = io.read_description("results.jsonl")
   print(description["resolver"]["config"]["min_similarity"])

.. code-block:: text

   0.6

The description is a record for you, for a paper, or for whoever inherits the data. It is not a way to rebuild the pipeline.

Saving Alongside Your Own Records
---------------------------------

If your texts come with identifiers, dates, or authors, it is often more useful to keep the results with them. ``to_dict()`` turns a document into plain dictionaries and lists that fit into any record of yours:

.. code-block:: python

   import json

   with open("articles.jsonl", "w", encoding="utf-8") as file:
       for article, document in zip(articles, documents):
           record = {
               "id": article["id"],
               "year": article["year"],
               "geoparsing": document.to_dict(),
           }
           file.write(json.dumps(record, ensure_ascii=False) + "\n")

``Document.from_dict()`` does the reverse.

Processing a Large Corpus
-------------------------

``parse()`` works on all texts at once and returns when it is done. For a corpus that takes hours, or that does not fit into memory, use ``pipe()``. It takes any source of texts and yields documents batch by batch, and ``write_jsonl()`` saves each one as it arrives:

.. code-block:: python

   io.write_jsonl(
       geoparser.pipe(texts, batch_size=64),
       "results.jsonl",
       description=geoparser.describe(),
   )

If the run is interrupted, everything finished so far is in the file. To continue, count what is there, skip as many texts, and append the rest:

.. code-block:: python

   from itertools import islice

   done = sum(1 for _ in io.iter_jsonl("results.jsonl"))

   io.write_jsonl(
       geoparser.pipe(islice(texts, done, None), batch_size=64),
       "results.jsonl",
       append=True,
       description=geoparser.describe(),
   )

This relies on the texts coming in the same order as before. Passing the description again protects you from a different mistake: if the pipeline is not configured as it was, nothing is appended, and the error names what changed. If the program was killed in the middle of writing a line, reading the file reports that line, and you can delete it and continue.

``iter_jsonl()`` is the counterpart for reading. It yields one document at a time, so a file of any size can be searched or summarized without loading it as a whole:

.. code-block:: python

   from collections import Counter

   counts = Counter()
   for document in io.iter_jsonl("results.jsonl"):
       counts.update(feature for feature in document.features if feature)

Comparing Pipelines
-------------------

Results of different pipelines are separate lists of documents, or separate files. To see what a parameter does, vary it and compare:

.. code-block:: python

   from geoparser import Gazetteer
   from geoparser.modules import SentenceTransformerResolver, SpacyRecognizer

   gazetteer = Gazetteer("geonames")
   recognizer = SpacyRecognizer()
   toponyms = recognizer.predict(texts)

   for threshold in [0.5, 0.6, 0.7, 0.8]:
       resolver = SentenceTransformerResolver(gazetteer=gazetteer, min_similarity=threshold)
       features = resolver.predict(texts, toponyms)
       resolved = sum(1 for found in features for feature in found if feature)
       print(f"Threshold {threshold}: {resolved} resolved toponyms")

This runs the two stages separately instead of using a ``Geoparser``. The names are recognized once and every resolver gets the same ones, which saves time and makes the comparison fair.

Counting tells you that two pipelines differ, not which one is better. For that you need annotated data — see :doc:`evaluation`.

.. _exports:

Exporting as a Table
--------------------

``to_records()`` gives you one row per toponym, which is the shape most tools for tabular data expect:

.. code-block:: python

   import pandas as pd

   frame = pd.DataFrame(io.to_records(documents))
   frame.to_csv("toponyms.csv", index=False)

The columns are named after where a value comes from in a document:

.. list-table::
   :header-rows: 1
   :widths: 36 64

   * - Column
     - Content
   * - ``document``
     - Position of the document in the list, starting at 0
   * - ``toponym.text``, ``toponym.start``, ``toponym.end``
     - The name as written, and its offsets
   * - ``feature.gazetteer``, ``feature.identifier``
     - The place it refers to. The identifier is empty if the name was not resolved
   * - ``feature.data.name``, ``feature.data.latitude``, …
     - What the gazetteer records about the place, one column per attribute
   * - ``toponym.metadata.entity_type``, ``feature.metadata.similarity``, …
     - What the modules recorded, one column per entry

The long names keep things apart that would otherwise collide, such as a score from a recognizer and one from a resolver. Rename the columns you need if you prefer shorter ones. To add your own fields, use the ``document`` column to look up the record a row belongs to.

Exporting for a Map
-------------------

``to_geojson()`` returns the resolved toponyms as GeoJSON, which QGIS, GeoPandas, and most web maps can read:

.. code-block:: python

   import json

   with open("places.geojson", "w", encoding="utf-8") as file:
       json.dump(io.to_geojson(documents), file)

There is one entry per mention, so a place that is mentioned ten times is in the file ten times. Its properties are the columns described above. Coordinates are always longitude and latitude in WGS84, as GeoJSON requires, whatever coordinate reference system the gazetteer uses. Toponyms that were not resolved are left out, since there is nowhere to put them.
