.. _large-corpora:

Processing a Large Corpus
=========================

``parse()`` returns when all texts are processed. With a large corpus this can take hours, and if the program is interrupted before the end, nothing is left of the work. This guide shows how to save results along the way and how to continue after an interruption.

Saving Along the Way
--------------------

``pipe()`` does the same as ``parse()``, but gives you one document after the other instead of a list at the end. ``save_documents()`` writes each of them to the file as soon as it is finished:

.. code-block:: python

   from geoparser.io import save_documents

   save_documents(geoparser.pipe(texts), "results.jsonl")

If the run is interrupted, everything finished so far is in the file.

``pipe()`` processes the texts in batches of 32, and an interruption costs you at most the batch that was being processed. You can choose another size with ``pipe(texts, batch_size=100)``.

A single text can have up to 1,000,000 characters with ``SpacyRecognizer``. Split longer ones, for example a book into its chapters.

Continuing After an Interruption
--------------------------------

The documents in the file are in the order of the texts. Their number therefore tells you where to continue:

.. code-block:: python

   from geoparser.io import load_documents, save_documents

   done = load_documents("results.jsonl")
   rest = texts[len(done):]

   save_documents(geoparser.pipe(rest), "results.jsonl", append=True)

``append=True`` adds the new documents to the file. Without it, the file would be replaced.

This only works if the texts are the same and in the same order as before. Make sure that the geoparser is the same as well, since the file does not show if its documents were made with different settings.

If the program was stopped while it was writing, the last line of the file can be incomplete. ``load_documents()`` then tells you which line it is, and you can delete it and continue.

Texts That Do Not Fit Into Memory
---------------------------------

``pipe()`` does not need a list. It takes the texts from anything you can loop over, and only asks for the next ones when it is ready for them. This reads a folder of text files one at a time:

.. code-block:: python

   from pathlib import Path

   paths = sorted(Path("articles").glob("*.txt"))
   texts = (path.read_text(encoding="utf-8") for path in paths)

   save_documents(geoparser.pipe(texts), "results.jsonl")

To continue after an interruption, leave out the files that are finished, by looping over ``paths[len(done):]``.

``load_documents()`` loads the whole file. If the results are too large for that as well, go through them line by line, since every line is one document:

.. code-block:: python

   import json

   from geoparser import Document

   with open("results.jsonl", encoding="utf-8") as file:
       for line in file:
           document = Document.from_dict(json.loads(line))
