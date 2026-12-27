.. _evaluation:

Evaluating Modules
==================

This guide explains how to measure how well a recognizer or a resolver works on your own material. Published figures describe someone else's corpus; whether a module suits yours, or whether fine-tuning it helped, is something only your own data can tell.

The Gold Standard
-----------------

An evaluation compares what a module predicts to what a human says is correct. The human's answers are called the **gold standard**: texts annotated with their place names and the places these refer to. It is a list of documents, which you can write by hand or produce with the annotator, as described in :doc:`training` and :doc:`annotating`.

.. code-block:: python

   from geoparser import Document, Feature, Toponym

   gold = [
       Document(
           text="Paris is the capital of France.",
           annotations=[
               (Toponym("Paris", 0, 5), Feature("geonames", "2988507")),
               (Toponym("France", 24, 30), Feature("geonames", "3017382")),
           ],
       ),
       Document(
           text="Gulliver set sail from Bristol and was shipwrecked near Lilliput.",
           annotations=[
               (Toponym("Bristol", 23, 30), Feature("geonames", "2654675")),
               (Toponym("Lilliput", 56, 64), Feature("geonames", None)),
           ],
       ),
   ]

``Feature("geonames", None)`` says that the gazetteer has no entry for this place. That is an answer like any other, and a resolver is expected to agree with it — here, by not mistaking Gulliver's Lilliput for one of the real places of that name. It holds for the version of the gazetteer you annotated with, since gazetteers grow: a place that is missing today may have an entry in a later one. Now and then an entry also disappears. If the gold standard refers to one that the installed gazetteer does not have, the evaluation of a resolver stops with an error that names it, so that you can correct the annotation.

The functions below take toponyms and features separately, just like the modules:

.. code-block:: python

   texts = [document.text for document in gold]
   toponyms = [document.toponyms for document in gold]
   features = [document.features for document in gold]

If you have trained a module on part of your annotated texts, evaluate it on the others. On texts it was trained on, any module looks better than it is.

Evaluating a Recognizer
-----------------------

.. code-block:: python

   from geoparser.evaluation import evaluate_recognition
   from geoparser.modules import SpacyRecognizer

   recognizer = SpacyRecognizer()

   scores = evaluate_recognition(toponyms, recognizer.predict(texts))
   print(f"Precision {scores.precision:.2f}, recall {scores.recall:.2f}, F1 {scores.f1:.2f}")

.. code-block:: text

   Precision 1.00, recall 0.50, F1 0.67

Everything the recognizer found here is correct, but it missed half of the names: both of those in the second text.

**Precision** is the share of the names the recognizer found that are correct, and **recall** the share of the names in the gold standard that it found. **F1** combines the two. A name counts as correct only if it starts and ends in exactly the same place: finding "New York" where the gold standard has "New York City" is one name missed and one wrong.

Which of the two matters more depends on your project. Names that were never found are lost for good, while wrong ones can still be left unresolved by the resolver.

Evaluating a Resolver
---------------------

.. code-block:: python

   from geoparser import Gazetteer
   from geoparser.evaluation import evaluate_resolution
   from geoparser.modules import SentenceTransformerResolver

   resolver = SentenceTransformerResolver(gazetteer=Gazetteer("geonames"))

   scores = evaluate_resolution(features, resolver.predict(texts, toponyms))
   print(f"Accuracy {scores.accuracy:.2f}, within 161 km {scores.accuracy_within_distance:.2f}")

.. code-block:: text

   Accuracy 1.00, within 161 km 1.00

The resolver is given the toponyms of the gold standard, not those a recognizer found. Every resolver then has to solve the same task, and their scores can be compared. This one got all four right, including Lilliput, which it left unresolved. (Four names are enough for an example, but not for a conclusion.)

**Accuracy** is the share of toponyms with exactly the right answer. **Accuracy within a distance** is the same, except that a place near the correct one counts as well. This is useful because gazetteers often have several entries for what a reader would call one place, such as a city and the municipality of the same name. "Near" means within 161 kilometers, or 100 miles, which is common in research on geoparsing. You can choose another distance:

.. code-block:: python

   predicted = resolver.predict(texts, toponyms)

   for distance in [10, 50, 161]:
       scores = evaluate_resolution(features, predicted, distance_km=distance)
       print(distance, scores.accuracy_within_distance)

Both scores cover all toponyms:

.. list-table::
   :header-rows: 1
   :widths: 25 25 25 25

   * - Gold standard
     - Predicted
     - Accuracy
     - Accuracy within a distance
   * - a place
     - the same place
     - correct
     - correct
   * - a place
     - another place nearby
     - wrong
     - correct
   * - a place
     - another place far away
     - wrong
     - wrong
   * - a place
     - no entry
     - wrong
     - wrong
   * - no entry
     - no entry
     - correct
     - correct
   * - no entry
     - a place
     - wrong
     - wrong

Counting the places without an entry is part of the task: a resolver should notice when there is nothing to choose. Many published evaluations leave them out, however, and score only toponyms that have a location. This makes a difference for texts with many small places, such as streets in local news. To compare your results with such figures, leave them out, too:

.. code-block:: python

   with_entry = [
       Document(
           text=document.text,
           annotations=[a for a in document.annotations if a.feature],
       )
       for document in gold
   ]

   scores = evaluate_resolution(
       [document.features for document in with_entry],
       resolver.predict(
           [document.text for document in with_entry],
           [document.toponyms for document in with_entry],
       ),
   )

Distances are measured between the centers of the two places. If the gazetteer does not record where a place is, only that very entry counts as correct.

Comparing Modules
-----------------

To compare modules, evaluate each of them against the same gold standard. In the same way you can see what a parameter does:

.. code-block:: python

   gazetteer = Gazetteer("geonames")

   for threshold in [0.5, 0.6, 0.7, 0.8]:
       resolver = SentenceTransformerResolver(gazetteer=gazetteer, min_similarity=threshold)
       scores = evaluate_resolution(features, resolver.predict(texts, toponyms))
       print(threshold, scores.accuracy)

If you choose the best value this way, it is the best for these texts. To report how well the module works, evaluate it on others.

Without a gold standard, you can still see how much two resolvers differ. Pass the features of one in place of the correct ones:

.. code-block:: python

   default = SentenceTransformerResolver(gazetteer=gazetteer)
   strict = SentenceTransformerResolver(gazetteer=gazetteer, min_similarity=0.7)

   agreement = evaluate_resolution(default.predict(texts, toponyms), strict.predict(texts, toponyms))
   print(agreement.accuracy)

This is the share of toponyms for which both give the same answer. It does not tell you which of the two is better.

What Is Not Measured, and Why
-----------------------------

**There is no score for a whole pipeline.** In research on geoparsing, resolution is often evaluated on the names the recognizer happened to find. A recognizer that finds only the easy ones then gives its resolver an easy task, and the resolver looks good because the recognizer is bad. Such scores cannot be compared between pipelines, and `Wang and Hu (2020) <https://arxiv.org/abs/2007.07455>`_ advise reading them with this in mind. Evaluating each stage on its own avoids the problem, and it also tells you which of the two to work on.

Do not multiply the two scores to estimate the whole. A resolver may do better or worse on the names a recognizer finds than on all of them.

If you need to compare your results to end-to-end figures from a shared task such as `SemEval-2019 Task 12 <https://aclanthology.org/S19-2155/>`_, where a name counts only if it was both found and resolved correctly, these have to be computed separately.

**There is no mean or median error distance**, although both are common in the literature. An unresolved name has no distance to anything, so these can only be computed for a part of the toponyms, and a resolver that skips the difficult ones looks better. They also say little when the gold standard and the resolver use the same gazetteer. A correct answer is then exactly 0 km off, so the median is 0 as soon as more than half of the answers are correct, while a few mistakes on the other side of the world dominate the mean.
