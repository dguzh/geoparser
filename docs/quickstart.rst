.. _quickstart:

Quickstart
==========

This is a single worked example, built up one step at a time. By the end you will have parsed a text, read the results, dealt with names that do not resolve, and adjusted the pipeline.

It assumes you have worked through :doc:`installation`, so that you have both the package and a gazetteer. The examples use ``geonames``.

Building a Geoparser
--------------------

A geoparser is made of two modules that you provide explicitly: a **recognizer** that finds place names in text, and a **resolver** that links them to a gazetteer.

.. code-block:: python

   from geoparser import Gazetteer, Geoparser
   from geoparser.modules import SentenceTransformerResolver, SpacyRecognizer

   geoparser = Geoparser(
       recognizer=SpacyRecognizer(),
       resolver=SentenceTransformerResolver(gazetteer=Gazetteer("geonames")),
   )

Both modules are required, and there are no defaults. If you only need one of the two stages, you do not need a ``Geoparser``: call the module directly, as shown in :doc:`guides/modules`.

The first time you run this it downloads the models the two modules need, printing something like ``Downloading spaCy model 'en_core_web_sm'...``. That happens once. The modules chosen here are the fast ones, tuned for English and favouring speed over accuracy; :ref:`quickstart-customizing` below covers the alternatives.

Parsing a Text
--------------

Give ``parse()`` a text and it returns a **document**: the text and its **annotations**, one for each place name that was found.

.. code-block:: python

   text = (
       "Heavy rain caused flooding across northern England this week. The worst "
       "damage was reported in Manchester and Leeds, where rivers burst their banks "
       "overnight. Emergency services in Sheffield said they had received hundreds "
       "of calls."
   )

   document = geoparser.parse(text)
   print(f"{len(document.annotations)} place names found")

.. code-block:: text

   4 place names found

A paragraph rather than a sentence, deliberately. The resolver decides between places of the same name by reading the words around them, so it works markedly better on a few sentences of connected prose than on a lone short sentence — see :ref:`quickstart-context`.

Reading the Results
-------------------

Each annotation has two parts: a **toponym**, which is the name as it stands in the text, and a **feature**, which is the place it refers to. A loop gives you both:

.. code-block:: python

   for toponym, feature in document.annotations:
       print(f"{toponym.text}:")
       print(f"  Characters:  {toponym.start}-{toponym.end}")
       print(f"  Name:        {feature.data.get('name')}")
       print(f"  Type:        {feature.data.get('feature_name')}")
       print(f"  Coordinates: {feature.data.get('latitude')}, {feature.data.get('longitude')}")

.. code-block:: text

   England:
     Characters:  43-50
     Name:        England
     Type:        first-order administrative division
     Coordinates: 52.16045, -0.70312
   Manchester:
     Characters:  95-105
     Name:        Manchester
     Type:        seat of a second-order administrative division
     Coordinates: 53.48095, -2.23743
   Leeds:
     Characters:  110-115
     Name:        Leeds
     Type:        seat of a second-order administrative division
     Coordinates: 53.79648, -1.54785
   Sheffield:
     Characters:  181-190
     Name:        Sheffield
     Type:        seat of a second-order administrative division
     Coordinates: 53.38297, -1.4659

A toponym knows where it sits in the text. ``start`` and ``end`` index into ``document.text``, so ``document.text[toponym.start:toponym.end]`` is the name itself, and a wider slice gives you the text around it.

A feature is one entry in the gazetteer. Its ``data`` is a dictionary of whatever that gazetteer records, which varies between gazetteers and even between sources inside one gazetteer — so read it with ``.get()`` rather than ``data["name"]``. :doc:`guides/results` goes through all of these objects and their attributes in full.

Note that the gazetteer's name for a place need not be the name in the text. Ask the same pipeline about Germany and the feature is called ``Federal Republic of Germany``. If you want to group or count places, use ``feature.identifier`` — the gazetteer's stable id for that place, ``2643123`` for Manchester — because names are ambiguous and identifiers are not.

A feature also carries a ``geometry``, a Shapely object you can map or measure:

.. code-block:: python

   toponym, feature = document.annotations[1]
   point = feature.geometry
   print(point, point.x, point.y)

.. code-block:: text

   POINT (-2.23743 53.48095) -2.23743 53.48095

Handling What Is Missing
------------------------

The code above works only because every name resolved and every attribute was present. Neither is guaranteed, so this is the version to actually write:

.. code-block:: python

   text = (
       "The expedition began in Cape Town, where the crew loaded supplies before "
       "heading south. After three weeks at sea they reached South Georgia, a "
       "remote island in the southern Atlantic, and from there they pushed on "
       "toward Antarctica."
   )

   document = geoparser.parse(text)

   for toponym, feature in document.annotations:
       if not feature:
           print(f"{toponym.text}: not resolved")
       else:
           print(f"{toponym.text}: {feature.data.get('name')}")

.. code-block:: text

   Cape Town: Cape Town
   South Georgia: not resolved
   Atlantic: Atlantic Ocean
   Antarctica: Antarctica

Every toponym has a feature, even if the gazetteer does not contain the place. The feature then says that there is no entry. In an ``if``, such a feature behaves like an empty list, so ``if not feature`` is the check.

Like every answer of a resolver, this is a prediction, and it can be wrong. For South Georgia it is: GeoNames does contain the island, but its similarity to the context stayed just below the resolver's threshold. :ref:`quickstart-customizing` shows how to lower it.

Individual attributes go missing too, independently of that:

.. code-block:: python

   for toponym, feature in document.annotations:
       if feature:
           print(f"{toponym.text}: {feature.data.get('country_name')!r}")

.. code-block:: text

   Cape Town: 'South Africa'
   Atlantic: None
   Antarctica: None

An ocean and a continent are in no country, so ``country_name`` is simply absent for them. The same applies to ``geometry``, which is ``None`` for places a gazetteer records by name without locating. Checking the feature, and reading attributes with ``.get()``, is therefore the normal way to work with results.

Parsing Several Texts
---------------------

``parse()`` accepts a list, and processes it as a batch, which is considerably faster than looping:

.. code-block:: python

   texts = [
       "Researchers in Nairobi and Mombasa collected samples along the Kenyan coast.",
       "The festival moved from Salzburg to Vienna after a dispute over funding.",
       "The conference was held in Zurich, with satellite events in Geneva and Basel.",
   ]

   documents = geoparser.parse(texts)

   for i, document in enumerate(documents, start=1):
       print(f"Document {i}:")
       for toponym, feature in document.annotations:
           name = feature.data.get("name") if feature else "unresolved"
           print(f"  {toponym.text} -> {name}")

.. code-block:: text

   Document 1:
     Nairobi -> Nairobi
     Mombasa -> Mombasa
   Document 2:
     Salzburg -> Salzburg
     Vienna -> Vienna
   Document 3:
     Zurich -> Zürich
     Geneva -> Geneva
     Basel -> Basel

The result mirrors the input: pass a string and you get one document, pass a list and you get a list of documents **in the same order**. That ordering is what lets you relate results back to wherever the texts came from:

.. code-block:: python

   for text, document in zip(texts, documents):
       ...

For a corpus too large to hold in memory, ``pipe()`` does the same one batch at a time — see :doc:`guides/large-corpora`.

.. _quickstart-context:

Why Context Matters
-------------------

How much context a text provides has a large effect on the results, and it is worth seeing that directly. Here is a short sentence:

.. code-block:: python

   document = geoparser.parse("She flew from Paris to Tokyo last spring.")

.. code-block:: text

   'Paris'  ->  not resolved
   'Tokyo'  ->  Takeo, Japan

Tokyo has become Takeo, a town in Kyushu, and Paris has not resolved at all. Now the same two names with something around them:

.. code-block:: python

   document = geoparser.parse(
       "She flew from Paris to Tokyo last spring, changing planes twice. The trip "
       "was her first visit to Japan, and she spent a week in the city before "
       "returning to France."
   )

.. code-block:: text

   'Paris'   ->  Paris, France
   'Tokyo'   ->  Tokyo, Japan
   'Japan'   ->  Japan
   'France'  ->  Republic of France

Nothing changed but the surrounding words. The resolver compares the context a name appears in against descriptions of the candidate places, so a name with no context to go on is a name it has little basis to choose for. The recognizer is context-dependent in the same way, and will miss names in a bare sentence that it finds in a paragraph.

The practical consequences:

- **Parse whole paragraphs or documents**, not isolated sentences or bare lists of place names. If your data really is a list of names — a spreadsheet column, say — a geoparser is the wrong tool, and you want a plain gazetteer lookup instead (:doc:`guides/gazetteers`).
- **Check results against the text.** Both errors above are silent: nothing is raised, and ``Takeo`` looks like a plausible answer until you compare it with what the sentence said.
- **The defaults are tuned for English news prose.** That is what the default models were trained on. On historical, literary, or non-English material, expect worse and read the next section.

.. _quickstart-customizing:

Changing the Pipeline
---------------------

Both modules take parameters, which is how you adapt the pipeline to your own material:

.. code-block:: python

   from geoparser import Gazetteer, Geoparser
   from geoparser.modules import SentenceTransformerResolver, SpacyRecognizer

   geoparser = Geoparser(
       # A larger, more accurate spaCy model
       recognizer=SpacyRecognizer(model_name="en_core_web_trf"),
       # A different gazetteer, and a lower confidence threshold
       resolver=SentenceTransformerResolver(
           gazetteer=Gazetteer("swissnames3d"),
           min_similarity=0.5,
       ),
   )

   document = geoparser.parse("Zurich is the largest city in Switzerland.")

Two parameters have the largest effect on how much gets recognized and resolved:

- ``model_name`` on the recognizer. The default ``en_core_web_sm`` is trained on contemporary English news text. On historical, literary, or non-English material it can miss most place names, and nothing downstream can recover a name that was never found. A larger model, or one for your language, usually helps. ``en_core_web_trf`` and the other transformer models are downloaded the first time they are used.
- ``min_similarity`` on the resolver, default ``0.6``. It is how confident the resolver must be before committing. Lower it to resolve more and risk more mistakes; raise it for the opposite. The default is calibrated for English news text against GeoNames, so other material generally wants a lower value.

:doc:`guides/modules` covers every parameter, the second pre-trained resolver model, and how to write modules of your own.

Keeping the Results
-------------------

``parse()`` returns documents, but does not save them. To keep them, save them to a file, and load them whenever you need them:

.. code-block:: python

   from geoparser.io import load_documents, save_documents

   save_documents(documents, "results.jsonl")

   documents = load_documents("results.jsonl")

To work with the results in other programs, turn them into a table or a map:

.. code-block:: python

   from geoparser.io import to_dataframe, to_geojson

   frame = to_dataframe(documents)
   frame.to_csv("toponyms.csv", index=False)

   to_geojson(documents, "places.geojson")

:doc:`guides/saving` covers all of this in full.
