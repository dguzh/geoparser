.. _saving:

Saving and Exporting Results
============================

``parse()`` returns documents, but does not save them. This guide shows how to save documents to a file and load them again, and how to turn them into a table or a map.

There are four functions for this in ``geoparser.io``. Two are for your own files: ``save_documents()`` and ``load_documents()``. The other two are for working with other tools: ``to_dataframe()`` and ``to_geojson()``. Wherever documents are expected, you can pass a list of them or a single one.

Saving and Loading
------------------

.. code-block:: python

   from geoparser.io import load_documents, save_documents

   documents = geoparser.parse(texts)

   save_documents(documents, "results.jsonl")

   documents = load_documents("results.jsonl")

The documents you load are equal to the ones you saved, including the metadata of the modules. If the file already exists, it is replaced, and if its folder does not exist, it is created. Annotated texts are documents, too, so a gold standard is saved in the same way.

For every place, the file holds the name of the gazetteer and the identifier of the entry, but not what the gazetteer records about it. ``data`` and ``geometry`` are looked up when you access them, so anyone who works with the file needs the gazetteer installed as well.

It does not have to be the same version of the gazetteer. Entries usually keep their identifier, and only few of them disappear from one version of GeoNames to the next. If a file refers to an entry that your installed gazetteer does not have, accessing its attributes raises an error. ``to_dataframe()`` and ``to_geojson()`` leave them empty instead, and warn you.

To share results with someone who does not have the gazetteer, export them as a table or a map.

Exporting as a Table
--------------------

``to_dataframe()`` gives you a pandas DataFrame with one row per toponym:

.. code-block:: python

   from geoparser.io import to_dataframe

   frame = to_dataframe(documents)

From there on, you can use everything pandas offers, for example to save the table as a CSV file, or to count the places that are mentioned most often:

.. code-block:: python

   frame.to_csv("toponyms.csv", index=False)

   print(frame["feature.data.name"].value_counts().head(10))

The columns are named after where a value comes from in a document:

.. list-table::
   :header-rows: 1
   :widths: 36 64

   * - Column
     - Content
   * - ``document``
     - Position of the document in the list, starting at 0
   * - ``toponym.text``, ``toponym.start``, ``toponym.end``
     - The name as written, and where it is in the text
   * - ``toponym.metadata.entity_type``, …
     - What the recognizer recorded, one column per entry
   * - ``feature.gazetteer``, ``feature.identifier``
     - The place it refers to. The identifier is empty if the name was not resolved
   * - ``feature.metadata.similarity``, …
     - What the resolver recorded, one column per entry
   * - ``feature.data.name``, ``feature.data.latitude``, …
     - What the gazetteer records about the place, one column per attribute

The long names keep things apart that would otherwise collide, such as the name in the text and the name in the gazetteer. To use shorter ones, choose the columns you need and rename them:

.. code-block:: python

   places = frame[["toponym.text", "feature.data.name", "feature.data.country_name"]]
   places.columns = ["toponym", "place", "country"]

The column ``document`` connects the table to your own records. If your texts come from a list of articles, for example, this adds the year of each article:

.. code-block:: python

   frame["year"] = [articles[position]["year"] for position in frame["document"]]

Identifiers are text, even where they look like numbers. If you read a CSV file back in with pandas, tell it so with ``pd.read_csv("toponyms.csv", dtype={"feature.identifier": str})``.

Exporting for a Map
-------------------

``to_geojson()`` writes the resolved toponyms to a GeoJSON file, which QGIS, GeoPandas, and most web maps can read:

.. code-block:: python

   from geoparser.io import to_geojson

   to_geojson(documents, "places.geojson")

A place that is mentioned ten times is in the file ten times. Each entry has the columns described above as its properties. Coordinates are always longitude and latitude in WGS84, as GeoJSON requires, whatever coordinate reference system the gazetteer uses. Toponyms that were not resolved are left out, since there is nowhere to put them.

Saving With Your Own Records
----------------------------

If your texts come with identifiers, dates, or authors, you may prefer to keep the results together with them. ``to_dict()`` turns a document into plain dictionaries and lists, which fit into any record of yours:

.. code-block:: python

   import json

   for article, document in zip(articles, documents):
       article["geoparsing"] = document.to_dict()

   with open("articles.json", "w", encoding="utf-8") as file:
       json.dump(articles, file, ensure_ascii=False)

``Document.from_dict()`` turns the dictionaries back into a document.

Recording How Results Were Made
-------------------------------

A results file does not say which models or which threshold were behind it. ``describe()`` tells you: it returns the version of the library, the configuration of both modules, and the date the gazetteer was built. To keep this information, save it next to your results:

.. code-block:: python

   import json

   with open("pipeline.json", "w", encoding="utf-8") as file:
       json.dump(geoparser.describe(), file, indent=2)

This is a record for you, for a paper, or for whoever inherits the data. It is not a way to rebuild the pipeline.

The File Format
---------------

You do not need to know what the file looks like to use it. If you want to read it with another program or write it yourself, this is the format: ``save_documents()`` writes one document per line, each as JSON. Broken over several lines to be readable, a document looks like this:

.. code-block:: json

   {"text": "The summit was held in Geneva.",
    "annotations": [
      {"toponym": {"text": "Geneva", "start": 23, "end": 29, "metadata": {"entity_type": "GPE"}},
       "feature": {"gazetteer": "geonames", "identifier": "2660646", "metadata": {"similarity": 0.81, "score": 0.92}}}
    ]}

The structure and the names are the same as in Python: a document has annotations, and each annotation has a toponym and a feature. An unresolved toponym has a feature whose identifier is ``null``.

``start`` and ``end`` count characters as Python does, that is, Unicode code points. Languages that count differently, such as JavaScript and Java, get other positions after characters like emoji.
