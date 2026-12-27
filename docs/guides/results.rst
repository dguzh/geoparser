.. _results:

Working with Results
====================

This guide describes what a pipeline gives you back and how to read it: the kinds of object a parse produces, the attributes each one carries, and the two cases — an unresolved name and a missing attribute — that any code reading results has to allow for.

The Shape of the Output
-----------------------

Whatever you parse, you get **documents**. Each document holds a text and its **annotations**, and each annotation holds a **toponym** and the **feature** it refers to.

.. code-block:: python

   from geoparser import Gazetteer, Geoparser
   from geoparser.modules import SentenceTransformerResolver, SpacyRecognizer

   geoparser = Geoparser(
       recognizer=SpacyRecognizer(),
       resolver=SentenceTransformerResolver(gazetteer=Gazetteer("geonames")),
   )

   document = geoparser.parse(
       "The conference was held in Zurich, with satellite events in Geneva and Basel."
   )

   for toponym, feature in document.annotations:
       print(toponym.text, toponym.start, toponym.end, feature)

.. code-block:: text

   Zurich 27 33 Feature(geonames:2657896)
   Geneva 60 66 Feature(geonames:2660646)
   Basel 71 76 Feature(geonames:2661604)

Four objects, each answering a different question:

.. list-table::
   :header-rows: 1
   :widths: 22 78

   * - Object
     - What you get from it
   * - ``Document``
     - ``text`` and ``annotations``
   * - ``Annotation``
     - ``toponym`` and ``feature``
   * - ``Toponym``
     - ``text`` as written, ``start`` and ``end`` character offsets, and ``metadata``
   * - ``Feature``
     - ``gazetteer``, ``identifier``, ``data`` attributes, ``geometry``, ``crs``, ``names``, ``source``, and ``metadata``

An annotation can be unpacked into its two parts, as in the loop above, which is what you want most of the time. When you need only one of the two, ``document.toponyms`` and ``document.features`` give you all toponyms or all features, in the order of the annotations. A toponym on its own does not know its feature.

A document is a finished result: its text and annotations cannot be changed, and they are checked against each other when it is created. Only the ``metadata`` is an ordinary dictionary, to which you can add notes of your own. Full signatures are in the :doc:`../api/document` reference.

Toponyms
--------

A toponym is a place name as it was found in the text. ``text`` is the name as written, which need not be the gazetteer's name for the place: the toponym above reads ``Zurich``, while GeoNames names that city ``Zürich``.

``start`` and ``end`` are character offsets into ``document.text``, with ``end`` exclusive, so ``document.text[toponym.start:toponym.end]`` gives the toponym back and a wider slice gives the text around it. ``document.text`` is exactly the text you passed in, so the offsets fit your own copy of it, too.

Toponyms come in the order of the text and never overlap. In "University of Zurich", either the whole name is the toponym or only "Zurich", depending on the recognizer, but not both.

Features
--------

A feature is one entry in the gazetteer the resolver was using, whose name is in ``feature.gazetteer``.

``data`` holds that gazetteer's attributes for the place, as a dictionary. Which keys exist depends on the gazetteer, and can differ between sources within one gazetteer, so read them with ``.get()``:

.. code-block:: python

   toponym, feature = document.annotations[0]
   print(feature.data.get("name"), feature.data.get("country_name"), feature.data.get("feature_name"))

``identifier`` is the gazetteer's stable id for the place. It is what to store when you need a reference that survives — in annotations, in exported data, in anything you come back to — and what to group or count by. Names are not unique: GeoNames has 122 places called Paris, so counting by ``data["name"]`` silently merges places that happen to share a name, while counting by ``identifier`` does not. Two features are equal if they have the same identifier in the same gazetteer, so you can also count the features themselves:

.. code-block:: python

   from collections import Counter

   counts = Counter(feature for feature in document.features if feature)
   for feature, count in counts.most_common(10):
       print(feature.data.get("name"), count)

``geometry`` is a Shapely object — usually a point, but lines, polygons, and multi-part geometries occur — expressed in the coordinate reference system named by ``crs``, which is ``EPSG:4326`` for both pre-configured gazetteers. Because it is a Shapely object, it can be measured, transformed, or handed to any library that reads Shapely geometries.

``names`` lists every string the place is searchable by, and ``source`` names the gazetteer source the feature came from, which is how features of different kinds within one gazetteer can be told apart.

Metadata
--------

A module can say more than its answer. What it says is in the ``metadata`` of the toponym or the feature, as a dictionary:

.. code-block:: python

   for toponym, feature in document.annotations:
       print(toponym.text, toponym.metadata, feature.metadata)

The built-in modules make use of this. ``SpacyRecognizer`` records the type spaCy assigned to the name as ``entity_type``, for example ``GPE`` for a country or city and ``LOC`` for a mountain range. ``SentenceTransformerResolver`` records how similar the description of the place was to the context as ``similarity``. With the bonuses for the population and the region added, it is the ``score``, which is the number its threshold ``min_similarity`` is compared to. What other modules record is up to them.

Metadata belongs to the module that wrote it. The library carries it along and saves it with the results, but never reads it, and scores from different modules are not comparable.

What May Be Missing
-------------------

Two things are absent often enough that reading results means allowing for them.

**A toponym may not be resolved.** It still has a feature, but one whose ``identifier`` is ``None``, which says that the gazetteer has no entry for the place. You can check for this with ``if not feature``:

.. code-block:: python

   for toponym, feature in document.annotations:
       if not feature:
           print(f"{toponym.text}: not found in {feature.gazetteer}")
           continue
       print(f"{toponym.text}: {feature.data.get('name')}")

This is a prediction like any other, and it can be wrong. ``SentenceTransformerResolver`` predicts that there is no entry if no candidate is similar enough to the context, so an unresolved toponym may well be in the gazetteer. Searching for it, as described in :doc:`gazetteers`, tells you.

Without the check, you get empty values rather than an error: ``data`` is an empty dictionary, and ``geometry`` is ``None``. ``feature.data.get("name")`` is then ``None``, just as it is for an attribute the gazetteer does not record. Check the feature wherever that difference matters to you.

**A feature may lack an attribute or a geometry.** Attributes are absent wherever the gazetteer has nothing to record: the Pacific Ocean, for instance, has no ``country_name``. ``geometry`` can likewise be ``None`` — every GeoNames entry has coordinates, but a gazetteer you build yourself need not give all of its places a geometry.

.. code-block:: python

   if feature.geometry is not None:
       print(feature.geometry.x, feature.geometry.y)

Which of these you see says something about your setup rather than about the library. A name that recurs in your corpus and never resolves usually means the gazetteer does not cover that kind of place, or that the resolver's threshold is too high for your material — see :doc:`modules`. It is also worth parsing whole paragraphs rather than isolated sentences, since the resolver uses the words around a name to choose between places that share it — see :ref:`quickstart-context`.

Relating Results to Your Own Records
------------------------------------

Parsed documents are usually a means to an end: you had records — articles, interviews, files — and you want the geography attached to those.

Order is the link. A list of texts returns a list of documents in the same order:

.. code-block:: python

   documents = geoparser.parse([article["body"] for article in articles])

   for article, document in zip(articles, documents):
       article["places"] = [feature.identifier for feature in document.features if feature]

Whatever identifies or describes a record stays in your record. The same goes for working with a part of your material, which is a matter of selecting documents:

.. code-block:: python

   recent = [
       document
       for article, document in zip(articles, documents)
       if article["year"] >= 2020
   ]

If you want to keep results together with your records on disk, see :doc:`saving`.
