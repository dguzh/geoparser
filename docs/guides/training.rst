.. _training:

Training Modules
================

This guide explains how to fine-tune modules on annotated data to improve their performance for a specific domain, language, or period.

Overview
--------

The built-in modules are pre-trained, mostly on contemporary English news. On text that differs from that, fine-tuning them on examples of your own can improve the results.

Training works the same for both. You need texts where a human has marked the place names and, for a resolver, the places they refer to. If you do not have such annotations yet, :doc:`annotating` covers producing them. The module's ``fit()`` method learns from them and saves a new model to a folder, which you then use like any other model.

Keep some of your annotated texts out of the training, so that you can tell afterwards whether it helped — see :doc:`evaluation`.

Preparing Training Data
-----------------------

A set of annotated texts is a list of documents, the same kind of object ``Geoparser`` returns. You can write them by hand:

.. code-block:: python

   from geoparser import Document, Feature, Toponym

   gold = [
       Document(
           text="The summit was held in Geneva.",
           annotations=[(Toponym("Geneva", 23, 29), Feature("geonames", "2660646"))],
       ),
   ]

or read them from a file exported from the annotator:

.. code-block:: python

   from geoparser.annotator import read_annotations

   gold = read_annotations("annotations.json")

Positions are character offsets into the text, with ``end`` exclusive. They are checked against the text when the document is created, so an offset that is off by one is reported right away.

GeoNames often has several entries with the same name, so check that you picked the right one. The city of Geneva (``2660646``) and the canton of Geneva (``2660645``) are separate entries, for example. In this sentence the city is meant, and training on the canton would teach the resolver the wrong association. ``Gazetteer("geonames").find("2660646")`` is the quickest way to confirm an identifier before committing to it.

If a place is not in the gazetteer, use ``Feature("geonames", None)``.

Modules take texts, toponyms, and features separately. A document gives you each of them:

.. code-block:: python

   texts = [document.text for document in gold]
   toponyms = [document.toponyms for document in gold]
   features = [document.features for document in gold]

Training the Recognizer
-----------------------

Fine-tuning a ``SpacyRecognizer`` continues the training of an existing spaCy model on your texts:

.. code-block:: python

   from geoparser.modules import SpacyRecognizer

   recognizer = SpacyRecognizer(model="en_core_web_sm")

   recognizer.fit(
       texts,
       toponyms,
       output_path="models/recognizer",
       epochs=10,
       batch_size=8,
       dropout=0.1,
   )

Texts without any toponyms are used as well, and show the model what is not a place name. They only make sense together with others, though: trained on such texts alone, a model soon stops finding any place names.

A recognizer learns nothing from features. If you only have texts with annotated place names, you can therefore do without documents and pass the toponyms directly:

.. code-block:: python

   recognizer.fit(
       ["The summit was held in Geneva."],
       [[Toponym("Geneva", 23, 29)]],
       output_path="models/recognizer",
   )

As in a document, the positions are checked against the text.

The training parameters control how the model learns. The ``epochs`` parameter determines how many times the training iterates over the texts. More epochs can improve performance but may lead to overfitting if you have limited training data. The ``batch_size`` controls how many examples are processed together during each training step. Larger batches provide more stable gradients but require more memory. The ``dropout`` rate adds regularization by randomly dropping neural network connections during training, which helps prevent overfitting. The ``learning_rate`` determines how quickly the model adjusts its parameters during training. Unless you set it, it is 0.001, or 0.00002 for models with a transformer.

Transformer models such as ``en_core_web_trf`` are trained in the same way. Keep their learning rate low if you set it yourself: at a rate of 0.001, they unlearn what they knew and stop finding any place names. Training them also takes much longer than training the small models.

The recognizer you trained uses the new model from now on. To use it in another session, give its path instead of a model name:

.. code-block:: python

   recognizer = SpacyRecognizer(model="models/recognizer")

Training the Resolver
---------------------

The ``SentenceTransformerResolver`` compares the text around a place name to descriptions of the candidates. Training teaches its model which description belongs to which context. For each annotated toponym, the description of the correct place is a positive example, and those of all other places with the same name are negative ones:

.. code-block:: python

   from geoparser import Gazetteer
   from geoparser.modules import SentenceTransformerResolver

   gazetteer = Gazetteer("geonames")
   resolver = SentenceTransformerResolver(gazetteer=gazetteer)

   resolver.fit(
       texts,
       toponyms,
       features,
       output_path="models/resolver",
       epochs=1,
       batch_size=8,
       learning_rate=2e-5,
       warmup_ratio=0.1,
   )

Every toponym needs a feature of the gazetteer the resolver uses. Those marked with ``Feature("geonames", None)`` are left out of the training, because the resolver only learns from names whose correct place is known.

The training parameters differ slightly from the recognizer. Transformer models typically require fewer epochs — often a single epoch is sufficient for fine-tuning. The ``learning_rate`` is usually set quite low (2e-5 is a common default) to avoid destroying the knowledge the model already has. The ``warmup_ratio`` controls how gradually the learning rate increases from zero at the start of training, which helps stabilize the training process.

The trained model is used in the same way. To load it in another session:

.. code-block:: python

   resolver = SentenceTransformerResolver(
       model="models/resolver",
       gazetteer=gazetteer,
   )

A trained resolver is specific to the gazetteer it was trained with. A model trained with GeoNames will not work well with SwissNames3D, because the descriptions have different formats and attributes. If you need to support several gazetteers, train a separate model for each one.

Checking the Result
-------------------

Training can make things worse as well as better. Compare the module before and after on annotated texts it has not seen, as described in :doc:`evaluation`.
