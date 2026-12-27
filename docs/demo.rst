.. _demo:

Demo
====

The populated places the library finds in Jules Verne's *Around the World in Eighty Days*, drawn on a map — 68 of them, across all 37 chapters. Marker size is how often the place is mentioned; hover over one to read the passages it appears in.

.. raw:: html

   <iframe src="_static/map.html" width="100%" height="550" frameborder="0"></iframe>

Not all of them are right. Three of the many mentions of London, for example, have ended up in the Canadian city of that name, and Sydenham is not the part of London that the train passes through, but a village in Oxfordshire. Mistakes like these are part of geoparsing, and the settings described below have a large influence on how many there are.

The book is from `Project Gutenberg <https://www.gutenberg.org/ebooks/103>`_, and the whole thing runs on the library as documented. The parts that concern geoparsing are walked through below; the rest is downloading the book, splitting it into chapters, and drawing the map.

What the Pipeline Does Here
---------------------------

The novel is split into its 37 chapters, each chapter parsed on its own, and the resolved places aggregated across all of them. These choices matter:

.. code-block:: python

   from geoparser import Geoparser
   from geoparser.modules import SentenceTransformerResolver, SpacyRecognizer

   # A transformer model finds more place names in literary prose
   recognizer = SpacyRecognizer(model="en_core_web_trf")

   # Stricter settings: precision matters more than recall on a map
   # And no bonus for being near other places, since this is a journey around the world
   resolver = SentenceTransformerResolver(min_similarity=0.75, region_weight=0)

   geoparser = Geoparser(recognizer=recognizer, resolver=resolver)

``en_core_web_trf`` rather than the default ``en_core_web_sm``, because nineteenth-century narrative prose is unlike the news text the small model was trained on and it misses noticeably more. ``min_similarity=0.75`` rather than ``0.55``, because a wrong marker on a map is more damaging than a missing one: a mistake is visible and misleading, while an omission is merely absent. And ``region_weight=0`` rather than ``0.2``, because the bonus for places in the same country as others in the text does not suit a journey around the world. When the travellers cross the United States, it would turn the names of an ocean and a river, "Pacific" and "Jordan", into small American towns. With the bonus, the map has more of the places in the book, but also more than four times as many wrong ones. The bonus for large places stays on. The gazetteer is not named here because ``SentenceTransformerResolver`` uses GeoNames unless told otherwise.

This is the general shape of tuning a pipeline: the defaults are a reasonable starting point, and the right values depend on your material and on which kind of error costs you more.

Parsing and Aggregating
-----------------------

The book has a line break after every few words, which would cut names such as "Hong Kong" in two. The notebook therefore joins the lines of each paragraph first. Then each chapter goes in as one text, and the documents come back in the same order:

.. code-block:: python

   chapter_texts = [chapter["text"] for chapter in chapters]
   documents = geoparser.parse(chapter_texts)

Then the mentions are grouped by the place they resolved to. Two details in this step are worth copying:

.. code-block:: python

   from collections import defaultdict

   places = defaultdict(lambda: {"feature": None, "mentions": [], "count": 0})

   for document, chapter in zip(documents, chapters):
       for toponym, feature in document.annotations:
           if not feature:
               continue

           # Populated places only — skip regions, seas, and mountains
           if feature.data.get("feature_class") != "P":
               continue

           # Group by identifier, never by name
           entry = places[feature.identifier]
           entry["feature"] = feature
           entry["count"] += 1

           # Keep the surrounding text, for the hover popups
           start = max(0, toponym.start - 30)
           end = min(len(document.text), toponym.end + 30)
           entry["mentions"].append((chapter["number"], document.text[start:end]))

**Grouping by** ``identifier``, **not by name**, is the important one. Names are shared between genuinely different places — GeoNames has 122 called Paris — so grouping by ``data["name"]`` would merge distinct places into a single marker.

**Filtering on** ``feature_class`` is what keeps the map readable. GeoNames classifies every feature, and ``"P"`` means a populated place; without the filter, "Europe", "the Atlantic", and "the Rocky Mountains" all become single points, which is misleading rather than informative. The full list of classes is in :doc:`guides/gazetteers`.

Keeping the character offsets is what makes the popups possible. The library gives you positions into the original text, so the passage around each mention costs one slice.

From there it is an ordinary plot: read ``latitude`` and ``longitude`` from each feature's ``data``, size the markers by ``count``, and hand it to a plotting library. The notebook uses Plotly.

Run It Yourself
---------------

The complete notebook is in the repository at `demo/demo.ipynb <https://github.com/dguzh/geoparser/blob/main/demo/demo.ipynb>`_. It downloads the book, splits the chapters, runs the pipeline, and builds the map you see above.

To run it in your own environment, you need the library and the ``geonames`` gazetteer, both covered in :doc:`installation`, plus two extras:

.. code-block:: bash

   pip install jupyter plotly

.. code-block:: bash

   python -m geoparser install geonames

.. code-block:: bash

   jupyter lab demo/demo.ipynb

Expect the parse to take a few minutes: the transformer recognizer is slow on CPU, and there are 37 chapters. A GPU makes a substantial difference — see :ref:`Using a GPU <installation>`.

Alternatively, a pre-built Docker image has everything including the gazetteer already installed:

.. code-block:: bash

   docker run -p 8888:8888 dguzh/geoparser-demo:latest

Then open ``http://localhost:8888`` and run ``demo.ipynb``. The image is convenient but large — around 10 GB compressed, expanding to roughly 30 GB, mostly the GeoNames gazetteer — so the first pull takes a while. Later runs start immediately.
