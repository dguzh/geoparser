.. _annotating:

Annotating Data
===============

Two things require annotated data: training a module on your own material, and measuring how well a pipeline performs. Both need the same thing — texts where a human has marked which words are place names and which places they refer to.

The library ships a web application for producing exactly that. This guide covers what it does, how to run it, and how to use what it produces.

.. note::

   The annotator is a standalone tool rather than an integrated part of the library. It was built for an earlier architecture and was adapted to keep annotation working through the redesign, so it has its own database and shares nothing with the rest of the library but the file it exports. The application itself is likely to be reworked or replaced.

Do You Need It?
---------------

You do not need annotations to geoparse text. The built-in modules are pre-trained and work out of the box.

You do need them if you want to:

- **Fine-tune a module** for a language, period, or domain the defaults handle poorly — see :doc:`training`
- **Measure performance** on your own material, rather than trusting figures from someone else's corpus — see :doc:`evaluation`
- **Build a gold-standard corpus** as a research output in its own right

If you already have annotations in another format, you do not need the application either: an annotated text is an ordinary ``Document``, which a few lines of code can create from spans and identifiers, as shown in :doc:`training`. The annotator is for producing annotations by hand.

Starting the Application
------------------------

.. code-block:: bash

   python -m geoparser annotator

It starts a local web server and opens ``http://127.0.0.1:5000/`` in your browser. Stop it with :kbd:`Ctrl-C`.

.. warning::

   The server listens on all network interfaces and has no authentication, so anyone who can reach your machine on port 5000 can read and edit your annotations. Use it on a trusted network only.

The annotator offers **GeoNames** and **SwissNames3D**, whichever of them you have installed. Install one first if you have not already — see :doc:`../installation`.

The Workflow
------------

**1. Start a session.** A session is one annotation job: a set of documents, a chosen gazetteer, and the annotations made so far. Upload one or more plain text files and pick the gazetteer to link places to. The gazetteer is fixed for the session, because identifiers only mean something relative to it.

**2. The recognizer proposes spans.** The first time you open a document, the recognizer runs over it and marks the place names it finds, so that you correct proposals instead of marking every name by hand. This happens automatically and cannot be skipped from the interface; the spaCy model it uses is the one chosen when the session was started.

**3. Correct the place names.** Select a span of text to add a toponym the recognizer missed, and remove the ones it marked in error. Spans may not overlap, so an annotation overlapping an existing toponym is rejected — overlapping spans have no consistent interpretation downstream.

**4. Link each name to a place.** For a marked toponym, the annotator searches the gazetteer and shows the candidates with their attributes and coordinates so you can tell one Springfield from another. Choose the right one. If the place is fictional or genuinely absent from the gazetteer, choose *No suitable location*. This is not the same as leaving a toponym untouched, which means that nobody has looked at it yet.

**5. Download the annotations.** The session exports as a JSON file. Sessions are also stored in the annotator's own database, so you can close the browser and continue later.

Two session settings are worth knowing. *Auto-close annotation modal* moves you straight on after each choice, which is faster once you are used to the interface. *One sense per discourse* applies your choice to other occurrences of the same name in the same document, on the assumption that a repeated name in one text usually means the same place — often true, occasionally not, so review the result.

The Annotation Format
---------------------

The export looks like this:

.. code-block:: json

   {
       "gazetteer": "geonames",
       "documents": [
           {
               "text": "Paris is the capital of France.",
               "toponyms": [
                   {
                       "start": 0,
                       "end": 5,
                       "text": "Paris",
                       "loc_id": "2988507"
                   },
                   {
                       "start": 24,
                       "end": 30,
                       "text": "France",
                       "loc_id": "3017382"
                   }
               ]
           }
       ]
   }

``start`` and ``end`` are character offsets into ``text``, with ``end`` exclusive. ``loc_id`` is the identifier in the named gazetteer. It is ``null`` for a toponym marked as having no suitable location, and an empty string for one that was not annotated.

Using the Annotations
---------------------

``read_annotations()`` turns the file exported from the annotator into documents:

.. code-block:: python

   from geoparser.annotator import read_annotations

   gold = read_annotations("annotations.json")

   for document in gold:
       print(f"{len(document.annotations)} annotations")

These are the same kind of document a ``Geoparser`` returns, so everything that works on results works on annotations: go through them, save them, export them as a table. Once saved with ``save_documents()``, they are loaded with ``load_documents()`` like any other documents; ``read_annotations()`` is only for the annotator's own format, shown above. They can train a module, as in :doc:`training`, or serve as the gold standard for :doc:`evaluation`.

A toponym with no suitable location gets a feature without an identifier. So does one that was not annotated, because a document has no way of saying "not yet". Since the two mean different things to an evaluation, ``read_annotations()`` warns you if there are any of the latter. If you only want to train or evaluate a recognizer, you can ignore the warning.

Texts you never opened in the annotator are left out, with a warning as well. Nobody has looked for place names in them yet, and they would otherwise count as texts without any.

The position of each toponym is checked against its text, and a mismatch is reported as an error.
