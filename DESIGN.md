# Target design

Status: proposal, nothing implemented. This describes where the library should end up, not the order of work. How users of the released version are told about the change is described under Migration.

## Summary

Text is the input. A document is the result. Two kinds of module turn one into the other: a recognizer finds the toponyms in a text, and a resolver finds the gazetteer feature each toponym refers to. Inputs and predictions are separate values, nothing is ever modified, and nothing is stored unless the user stores it.

```
   texts ──► Recognizer.predict ──► toponyms ──┐
     │                                         ▼
     └──────────────────────────────► Resolver.predict ──► features
                                               ▲
                                           Gazetteer

   Geoparser.parse(texts)  =  both stages, assembled into Documents
```

## Concepts

There are four data concepts, plus the gazetteer that features come from.

| Concept | What it is | Where it comes from |
|---|---|---|
| `Toponym` | A place name as written in a text, and where | A recognizer, or a human annotator |
| `Feature` | An entry in a gazetteer, or the statement that the gazetteer has none | A resolver, or a human annotator |
| `Annotation` | A toponym together with the feature it refers to | Both of the above |
| `Document` | A text and its annotations | `Geoparser.parse`, or a gold standard |

A plain `str` is an unparsed text. A `Document` is a parsed one. That distinction is the only notion of state in the library.

## Principles

1. **Inputs and predictions are separate values.** A module takes what it needs and returns what it produces. Nothing is filled in, so there is no question of whether a stage has run, and nothing to overwrite or ignore.
2. **Documents are only ever outputs.** No module receives a `Document`.
3. **A module always answers.** A recognizer returns a list for every text. A resolver returns a feature for every toponym. There is no "not available": a module that cannot handle an input raises an error.
4. **A document is complete.** "Not yet annotated" is not representable. A text that has not been parsed is a string.
5. **Outputs are self-contained.** A toponym does not reference its text, and a feature does not reference its toponym. What ties them together is a `Document`.
6. **The library models only what it reads.** The user's identifiers and metadata stay in the user's records, joined to results by position. What a module wants to say beyond its answer travels in `metadata`, which the library carries and never interprets.
7. **Nothing is stored unless the user stores it.** Importing the library and parsing a text touches no database and writes no file.
8. **Names come from the domain.** Toponym, feature, gazetteer, document, recognizer, resolver. No second vocabulary.

## Data model

Four immutable types. `Toponym` and `Document` are frozen dataclasses, and `Annotation` is a named tuple, so it can be unpacked. `Feature` is a class of its own, because it loads part of its content on first access.

```python
@dataclass(frozen=True, slots=True)
class Toponym:
    text: str       # the name as written
    start: int      # character offsets into the text it was found in
    end: int
    metadata: Mapping[str, Any] = field(default_factory=dict, compare=False)


class Feature:
    def __init__(
        self,
        gazetteer: str,             # name of the gazetteer
        identifier: str | None,     # the entry's identifier; None: the gazetteer has no entry
        metadata: Mapping[str, Any] | None = None,      # not part of equality
    ): ...

    # loaded from the gazetteer on first access
    data: dict[str, Any]
    geometry: BaseGeometry | None
    names: list[str]
    source: str | None      # the gazetteer source the entry was built from
    crs: str

    def with_metadata(self, metadata: Mapping[str, Any]) -> "Feature": ...

    def __bool__(self) -> bool:
        return self.identifier is not None


class Annotation(NamedTuple):
    toponym: Toponym
    feature: Feature


@dataclass(frozen=True, slots=True)
class Document:
    text: str
    annotations: tuple[Annotation, ...] = ()     # plain pairs are accepted, too

    toponyms: tuple[Toponym, ...]       # derived from the annotations
    features: tuple[Feature, ...]

    def to_dict(self) -> dict: ...
    @classmethod
    def from_dict(cls, data: dict) -> "Document": ...
```

### Toponym

A name and a position. It stores its text because the name is what makes it a toponym, and because keeping the quoted text next to the offsets is the established practice in standoff annotation: the two can be checked against each other. The check happens when a document is constructed.

### Feature

A pointer into a gazetteer. `(gazetteer, identifier)` is what is compared, hashed and saved. `data`, `geometry`, `names` and `source` are loaded from the installed gazetteer of that name on first access. That access raises an error if the gazetteer is not installed, or if it has no entry with this identifier, for example because of a typo in a gold standard or because the gazetteer was rebuilt since. It never returns empty values in that case, which would look like an absent feature.

`source` names the gazetteer source an entry was built from. It tells entries of different kinds apart where their `data` does not. Like `data`, it is neither compared nor saved.

A feature returned by a gazetteer search already carries its content. `with_metadata` returns a copy that keeps it, so a resolver can attach metadata without a second lookup.

A feature whose `identifier` is `None` states that the gazetteer has no entry for the toponym. "Not found" is always relative to a gazetteer, so the gazetteer is named even then. Such a feature:

- is falsy, so `if not feature:` is the check for an unresolved toponym;
- has `geometry` and `source` of `None`, empty `data` and no `names`;
- can carry `metadata`, for example a resolver's reason for not resolving;
- equals another absent feature of the same gazetteer.

It means one thing everywhere: the gazetteer has no entry for this place. In a gold standard that is a fact, for the version of the gazetteer it was annotated with. From a resolver it is a prediction, which can be wrong like any other. This is what entity linking calls NIL. There is no separate way to say "I do not know", because a module always answers; it can express doubt in `metadata`.

### Document

A text and its annotations, the same structure as in a saved file. `toponyms` and `features` give the two halves separately, because modules and the evaluation functions take them separately. A document cannot be iterated over; `document.annotations` says what is iterated over.

Constructing a document validates it:

- every annotation is a pair of a toponym and a feature;
- toponyms are in order of `start` and do not overlap;
- every toponym lies inside the text;
- `toponym.text == document.text[toponym.start:toponym.end]`.

This is the one place where toponyms meet their text, so it is the one place the check is needed. It also catches module bugs such as offsets counted in bytes or tokens.

**Toponyms do not overlap.** Each part of a text belongs to at most one toponym. In "University of Zurich", "Zurich" is part of a longer name and not a second mention of the city. The literature disagrees on how to annotate such embedded names ([Gritta et al. 2019](https://arxiv.org/abs/1810.12368)), but the choice is between the whole name and the place inside it, not both. That choice belongs to the recognizer or the annotator. A document with overlapping toponyms raises an error that names the two; the library does not pick one.

### Metadata

`metadata` on `Toponym` and `Feature` is where a module puts anything beyond its answer: a confidence score, a label, ranked candidates, the evidence a language model gave.

```python
Toponym("Paris", 0, 5, metadata={"entity_type": "GPE"})
Feature("geonames", "2988507", metadata={"similarity": 0.71, "evidence": "…"})
Feature("geonames", None, metadata={"reason": "below threshold"})
```

- The library never reads it. It carries it through `parse` and writes it to files.
- It must be JSON-serialisable.
- It is ignored for equality and hashing.
- Its keys belong to the module. Values from different modules are not comparable. The built-in modules name them after their parameters: `entity_type` (`entity_types`) and `similarity` (`min_similarity`).

## Modules

A module is a recognizer or a resolver. Both work on batches.

```python
class Recognizer(Module):
    @abstractmethod
    def predict(self, texts: Sequence[str]) -> list[list[Toponym]]:
        """The toponyms in each text. An empty list where there are none."""

    def fit(self, texts: Sequence[str], toponyms: Sequence[Sequence[Toponym]], **options) -> None:
        """Optional."""


class Resolver(Module):
    @abstractmethod
    def predict(
        self, texts: Sequence[str], toponyms: Sequence[Sequence[Toponym]]
    ) -> list[list[Feature]]:
        """A feature for every toponym, in the same shape as `toponyms`."""

    def fit(
        self,
        texts: Sequence[str],
        toponyms: Sequence[Sequence[Toponym]],
        features: Sequence[Sequence[Feature]],
        **options,
    ) -> None:
        """Optional."""
```

- **One verb for prediction, one for training,** on both kinds of module.
- **`fit` takes what `predict` takes, plus what `predict` returns.**
- **Both modules start from the same input,** a list of texts. The resolver additionally takes the toponyms, one list per text.
- **Every result is aligned with its input by position.** `predict(texts)[i]` belongs to `texts[i]`; a resolver's `[i][j]` belongs to `toponyms[i][j]`.
- **`fit` is optional.** The base implementation raises `NotImplementedError`.
- **`Module` keeps `config`,** captured through `super().__init__(**config)` as today, for `Geoparser.describe()`. A gazetteer in it is recorded by name and build date. The `NAME` attribute and the `id` hash are removed.

`SentenceTransformerResolver` keeps its caches of token counts and embeddings between calls, as today. Its cache of parsed spaCy documents is cleared after each `predict`: it is by far the largest per text, helps mainly within one call, and would grow without limit in `pipe`.

**Texts reach a module exactly as the user gave them,** and offsets count characters of that text. The released version converts Windows line endings (`\r\n`) before storing a text, so its offsets differ from the user's original by one character per line break. The built-in modules convert line endings internally, because models and name lookup behave differently on them, and translate offsets back. Authors of other modules decide for themselves.

**Training a recognizer** includes texts without toponyms, because an empty document says that there are none. If no text has any, there is a warning: a model trained on such texts alone stops finding place names. **Training a resolver** skips toponyms with an absent feature, and raises an error for features from a gazetteer other than its own.

Compared with the released interface:

| Released | Target |
|---|---|
| `predict(texts)` returns `(start, end)` tuples, or `None` for a text | returns `Toponym`s; always a list |
| `predict(texts, references)` returns `(gazetteer, identifier)` tuples, or `None` | `predict(texts, toponyms)` returns a `Feature` for every toponym |
| `None` means "not available, try again next run" | removed; an absent feature means "no entry" |
| `fit` found with `hasattr` | `fit` defined on the base class |
| `ManualRecognizer`, `ManualResolver` | removed; a gold standard is a list of documents |

## Gazetteer

`Gazetteer("geonames")` opens an installed gazetteer, as today. It stays a concrete class with `search` and `find`. Installing, building, the artifact format and the CLI are unchanged.

What changes is how a resolver gets one. It is given the gazetteer, not its name:

```python
SentenceTransformerResolver(gazetteer=Gazetteer("geonames"))
```

Without one, `SentenceTransformerResolver` uses GeoNames, because its default model was fine-tuned on GeoNames.

`Gazetteer.gazetteer_name` becomes `Gazetteer.name`.

`find` returns `None` when no entry has the identifier, as today. An absent feature is a statement about a toponym; `find` is a plain lookup. `if not feature:` works for both.

The fuzzy matching functions (`levenshtein`, `soundex`) move from `geoparser/db/functions/` into the gazetteer package, which is their only user.

## Pipeline

```python
class Geoparser:
    def __init__(self, recognizer: Recognizer, resolver: Resolver): ...

    def parse(self, texts):                        # str            -> Document
        ...                                        # Sequence[str]  -> list[Document]

    def pipe(self, texts: Iterable[str], batch_size: int = 32) -> Iterator[Document]: ...

    def describe(self) -> dict: ...
```

- **Both modules are required.** A geoparser is the composition of the two stages. To run one stage, call the module.
- **The input is text and only text.**
- **`parse` mirrors its input:** one text gives one document, a sequence gives a list in the same order. Module `predict` is batch-only.
- **`parse` is `predict`, `predict`, assemble.** Toponyms are checked before they reach the resolver, so a mistake in a recognizer is reported before any time is spent resolving.
- **`pipe` is lazy** and yields documents in input order. The progress bars of the built-in resolver stay, per batch.
- **`describe` returns the configuration of a run** as a plain dictionary: library version, and each module's name and config. A resolver's config names its gazetteer and the date it was built. The date matters because two installations of the same gazetteer can hold different data.

## I/O

`geoparser/io/`. Four functions, named after what they are for. Each accepts one document or several.

| For | Functions | Lossless |
|---|---|---|
| Your own files | `save_documents`, `load_documents` | yes |
| Other tools | `to_dataframe`, `to_geojson` | no |

```python
save_documents(documents, path, *, append=False) -> None
load_documents(path) -> list[Document]

to_dataframe(documents) -> pandas.DataFrame    # one row per toponym
to_geojson(documents, path) -> None            # one GeoJSON feature per resolved toponym: QGIS, GeoPandas, web maps
```

- **`save_documents` writes each document as it arrives,** so it can be combined with `pipe`, and an interrupted run keeps what was finished. It replaces an existing file unless told to append. A failure before the first document leaves an existing file as it is.
- **The name of a results file ends in `.jsonl`.** Another ending is an error that points to the exports. Otherwise a file called `results.csv` would hold JSON.
- **`to_dataframe` returns a pandas DataFrame** because that is what users of tabular data in Python know. Its methods cover CSV and other formats, so the library needs no functions for them. pandas was already installed through `datasets` and is now a dependency of its own.
- **`to_geojson` writes a file** because a map program opens one. GeoJSON requires WGS84 coordinates, so geometries are converted from the gazetteer's `crs` where it differs, and elevations are left out.
- **An entry the installed gazetteer does not have does not prevent an export.** Documents can come from someone with an older or newer version of the gazetteer. What it would record is left empty, and one warning says how many toponyms are affected. Accessing such a feature directly raises an error, because there the identifier may as well be wrong.

Both exports name a value after where it comes from in a document: `toponym.text`, `feature.identifier`, `feature.data.name`, `feature.metadata.similarity`. This keeps apart what the gazetteer calls an attribute, what a module calls a score and what the library provides, whatever names a gazetteer or module chooses. The column `document` is the position of the document in the input. The properties of a GeoJSON feature are the columns of its row in the table.

### The native format

One document per line, exactly as `Document.to_dict()` produces it. The structure is that of the document in memory.

```json
{"text": "The summit was held in Geneva.",
 "annotations": [
   {"toponym": {"text": "Geneva", "start": 23, "end": 29, "metadata": {"entity_type": "GPE"}},
    "feature": {"gazetteer": "geonames", "identifier": "2660646", "metadata": {"similarity": 0.81}}}
 ]}
```

An annotation is information attached to a passage of text, whether by a module or by a human, so the name fits predictions and gold standards alike. Both parts are required.

`start` and `end` count Unicode code points, as Python and the W3C Web Annotation model do.

### The description of a run

A results file holds toponyms and features but not which recognizer, model and gazetteer produced them. `Geoparser.describe()` returns that as a dictionary, which the user can save next to the results with `json.dump`. The library does not manage a second file.

### The annotator

Reading the annotator's export is not part of `io`. It lives in the annotator package, `geoparser.annotator.read_annotations(path) -> list[Document]`, and leaves with it when the annotator is rebuilt.

The export marks a toponym with "no suitable location" differently from one that has not been annotated yet. Both are read as an absent feature, because a document has no other way to express it, and `read_annotations` warns about the latter.

### Other formats

Third-party corpus formats are not supported in the core. Geoparsing has no standard one, and building a `Document` by hand is a few lines; the documentation should show how.

## Evaluation

`geoparser/evaluation.py`. One function per stage, on the values that stage produces. References first, predictions second. There is no function that scores a whole pipeline; the reasons follow below.

```python
evaluate_recognition(gold: Sequence[Sequence[Toponym]], predicted: Sequence[Sequence[Toponym]]) -> RecognitionScores
evaluate_resolution(gold: Sequence[Sequence[Feature]], predicted: Sequence[Sequence[Feature]], *, distance_km: float = 161) -> ResolutionScores
```

Each function checks that its two arguments align and raises if they do not.

**Recognition.** The two arguments must cover the same number of texts. A predicted toponym is correct when a gold toponym has the same `start` and `end`. Result: precision, recall, F1 and the counts they are computed from. If neither side has any toponyms, all three are 1, as in [GERBIL](https://github.com/dice-group/gerbil/wiki/Precision,-Recall-and-F1-measure).

**Resolution.** The two arguments must have the same shape: the same number of features for each text, since both describe the same toponyms.

- *Accuracy:* a prediction is correct when it equals the gold feature. That includes agreeing that there is no entry.
- *Accuracy within a distance:* the same, but a place within `distance_km` of the correct one also counts as correct. 161 km (100 miles) is the usual threshold in the geoparsing literature.

Both scores cover all toponyms. A toponym the resolver leaves unresolved is wrong unless the gold standard agrees that there is no entry, so leaving out the difficult ones does not improve a score. Published figures often leave out toponyms without a known location, so they are higher; the documentation shows how to compute a comparable one. Distances are taken on the earth's surface between the centers of the geometries, converted to WGS84 where the gazetteer's `crs` differs. A feature without a geometry is not near any other.

Passing two resolvers' outputs measures their agreement instead of their accuracy.

### No end-to-end score

A pipeline is evaluated one stage at a time: the recognizer against the gold toponyms, and the resolver on the gold toponyms against the gold features. Every resolver is then scored on the same toponyms, so resolvers can be compared with each other.

The usual end-to-end practice in geoparsing is to compute the distance metrics on the toponyms the recognizer found correctly ([Gritta et al. 2019](https://arxiv.org/abs/1810.12368)). Those numbers depend on the recognizer: one that finds only the easy toponyms gives its resolver an easy task. [Wang and Hu (2020)](https://arxiv.org/abs/2007.07455) note that the metrics of different geoparsers then rest on different numbers of toponyms and have to be read with that in mind. The shape check in `evaluate_resolution` rules this measurement out, since features predicted for a recognizer's own toponyms do not line up with the gold features.

The alternative is one precision, recall and F1 for the pipeline, where a toponym counts only if it was both found and resolved correctly. [SemEval-2019 Task 12](https://aclanthology.org/S19-2155/) and end-to-end entity linking use it. It is well defined and can be added as a further function without changing the two above.

## What is removed

| Removed | Replaced by |
|---|---|
| `geoparser/db/` | the data model; the fuzzy matching functions move to `gazetteer/` |
| `geoparser/services/` | `Geoparser.parse` |
| `geoparser/context/`, tags | one list of documents per run |
| `geoparser/project/` | `io` and `evaluation` |
| `ManualRecognizer`, `ManualResolver` | documents |
| `Reference`, `Referent`, `toponym.location` | `Toponym`, `Feature`, `Annotation` |
| document ids from `create_documents` | results in input order |
| `None` as a module output | empty lists, absent features |
| global database, `DATABASE_URL` | nothing |

SQLModel and SQLAlchemy remain dependencies only because the annotator has its own database.

```
geoparser/
    toponym.py         Toponym
    annotation.py      Annotation
    document.py        Document
    geoparser.py       Geoparser
    evaluation.py      evaluate_recognition, evaluate_resolution
    modules/           Module, Recognizer, Resolver, built-in modules
    gazetteer/         Gazetteer, Feature, artifact, build
    io/                documents, dataframe, geojson
    annotator/         adapted to the new recognizer, plus read_annotations
    cli/               unchanged
    removed.py         errors for what was removed, see Migration
```

## What using the library looks like

### Parsing a text

```python
from geoparser import Gazetteer, Geoparser
from geoparser.modules import SentenceTransformerResolver, SpacyRecognizer

geoparser = Geoparser(
    recognizer=SpacyRecognizer(),
    resolver=SentenceTransformerResolver(gazetteer=Gazetteer("geonames")),
)

document = geoparser.parse("Heavy rain caused flooding in Manchester and Leeds.")

for toponym, feature in document.annotations:
    if not feature:
        print(f"{toponym.text}: not in {feature.gazetteer}")
        continue
    print(toponym.text, toponym.start, toponym.end)
    print(feature.identifier, feature.data.get("name"), feature.geometry)
```

### What a module said beyond its answer

```python
for toponym, feature in document.annotations:
    print(toponym.text, toponym.metadata.get("entity_type"), feature.metadata.get("similarity"))
```

### A corpus, joined to your own records

Results come back in the order the texts went in.

```python
articles = load_articles()
documents = geoparser.parse([a["body"] for a in articles])

for article, document in zip(articles, documents):
    article["places"] = [feature.identifier for feature in document.features if feature]
```

### Saving

```python
from geoparser.io import load_documents, save_documents

save_documents(documents, "results.jsonl")
documents = load_documents("results.jsonl")
```

Or inside your own records:

```python
import json

for article, document in zip(articles, documents):
    article["geoparsing"] = document.to_dict()

with open("articles.json", "w") as f:
    json.dump(articles, f)
```

### A large corpus, with resume

```python
save_documents(geoparser.pipe(texts), "results.jsonl")

# After an interruption
done = load_documents("results.jsonl")
save_documents(geoparser.pipe(texts[len(done):]), "results.jsonl", append=True)
```

### Running the stages separately

```python
toponyms = recognizer.predict(texts)
features = resolver.predict(texts, toponyms)
```

### Comparing two resolvers on the same toponyms

```python
from geoparser.evaluation import evaluate_resolution

gazetteer = Gazetteer("geonames")
strict = SentenceTransformerResolver(gazetteer=gazetteer, min_similarity=0.7)
loose = SentenceTransformerResolver(gazetteer=gazetteer, min_similarity=0.5)

toponyms = recognizer.predict(texts)
a = strict.predict(texts, toponyms)
b = loose.predict(texts, toponyms)

print(evaluate_resolution(a, b).accuracy)      # how often they agree
```

### A gold standard

```python
from geoparser import Document, Feature, Toponym

gold = [
    Document(
        text="Paris is the capital of France.",
        annotations=[
            (Toponym("Paris", 0, 5), Feature("geonames", "2988507")),
            (Toponym("France", 24, 30), Feature("geonames", "3017382")),
        ],
    ),
]
```

A toponym the gazetteer has no entry for is annotated as `Feature("geonames", None)`.

From the annotator:

```python
from geoparser.annotator import read_annotations

gold = read_annotations("annotations.json")
```

### Evaluation

```python
from geoparser.evaluation import evaluate_recognition, evaluate_resolution

texts = [d.text for d in gold]
toponyms = [d.toponyms for d in gold]
features = [d.features for d in gold]

# the recognizer, on the texts
print(evaluate_recognition(toponyms, recognizer.predict(texts)).f1)

# the resolver, on the gold toponyms
print(evaluate_resolution(features, resolver.predict(texts, toponyms)).accuracy)
```

On a subset of the material:

```python
recent = [i for i, a in enumerate(articles) if a["year"] >= 2020]
predicted = recognizer.predict(texts)
scores = evaluate_recognition([toponyms[i] for i in recent], [predicted[i] for i in recent])
```

### Training

```python
recognizer = SpacyRecognizer(model_name="en_core_web_sm")
recognizer.fit(texts, toponyms, output_path="models/recognizer", epochs=10)

resolver = SentenceTransformerResolver(gazetteer=gazetteer)
resolver.fit(texts, toponyms, features, output_path="models/resolver")
```

### Writing a recognizer

```python
import re
from geoparser import Toponym
from geoparser.modules import Recognizer

class RegexRecognizer(Recognizer):
    def __init__(self, patterns: list[str]):
        super().__init__(patterns=patterns)
        self.pattern = re.compile("|".join(f"(?:{p})" for p in patterns), re.IGNORECASE)

    def predict(self, texts):
        return [
            [Toponym(m.group(), m.start(), m.end()) for m in self.pattern.finditer(text)]
            for text in texts
        ]
```

Combining the patterns into one expression gives matches in order and without overlaps.

### Writing a resolver

```python
from geoparser import Feature, Gazetteer
from geoparser.modules import Resolver

class PopulationResolver(Resolver):
    """Pick the most populous feature with exactly this name."""

    def __init__(self, gazetteer: Gazetteer):
        super().__init__(gazetteer=gazetteer)
        self.gazetteer = gazetteer

    def predict(self, texts, toponyms):
        return [[self._pick(toponym.text) for toponym in found] for found in toponyms]

    def _pick(self, name):
        candidates = self.gazetteer.search(name)
        if not candidates:
            return Feature(self.gazetteer.name, None)
        best = max(candidates, key=lambda f: f.data.get("population") or 0)
        return best.with_metadata({"candidates": len(candidates)})
```

### Exporting

```python
from geoparser.io import to_dataframe, to_geojson

frame = to_dataframe(documents)
to_geojson(documents, "places.geojson")
```

## Migration

The new design is released as 0.7.0 and is a clean break. There is no compatibility layer and no release that only adds deprecation warnings. Users who need the previous interface pin `geoparser<0.7`.

Building a `Geoparser`, calling `parse` on one text or several, reading a feature's `data` and `geometry`, and searching a gazetteer stay as they are. What changes is how a toponym's feature is reached, how a resolver is given its gazetteer, how modules are written, and everything that went through `Project`.

**Errors that point to the replacement.** The most common uses of the old interface raise an error that names the new form and links to the migration page:

| Old use | The error points to |
|---|---|
| `from geoparser import Project` | the migration page |
| `toponym.location` | `document.annotations` |
| `SentenceTransformerResolver(gazetteer_name=...)` | `gazetteer=Gazetteer(...)` |
| `parse(..., save=True)` | `save_documents` |
| `Geoparser(..., resolver=None)`, `recognizer=None` | calling the module directly |

These raise and do nothing else. They live in `geoparser/removed.py` and can be deleted in a later release.

**A migration page in the documentation.** It shows the old and the new form side by side for each documented workflow: reading results, saving, projects and tags, annotations, training, and custom modules. It also states that:

- projects stored by an earlier version are not converted, and stay readable with `geoparser<0.7`;
- the SQLite project described in the JOSS paper refers to version 0.6.

**A notice** at the top of the README and on the front page of the documentation, linking to the migration page. The page is not listed in the navigation, because it is only needed for a time. The release notes for 0.7.0 lead with the change.

**The 0.6 documentation stays online** as a version on Read the Docs, for users who pin. The migration page links to it.

## Alternatives considered

- **A document that stages fill in** (the spaCy, Stanza and Flair approach). A stage would take documents and return them with more attached. This needs a rule for input that already carries what the stage produces, and an empty result cannot show that a stage has run. The released database solves the second problem with its `Recognition` and `Resolution` marker tables. Rejected in favour of separate inputs and predictions.
- **A feature nested inside its toponym** (`toponym.feature`). It reads well, but then a resolver receives toponyms that may already hold an answer. Rejected; the pairing lives in the document.
- **A toponym that references its document.** It allows `toponym.text` to be derived and a resolver to take a flat list of toponyms. Rejected because toponyms and features are both stage outputs and should have the same shape, and because it made the text argument of `fit` redundant.
- **A toponym without its text,** only `start` and `end`. Nothing to verify, but the name would only be reachable through the document. Rejected.
- **Overlapping toponyms,** so that a recognizer can return both "University of Zurich" and "Zurich". The two are competing readings of the same words, not two mentions. Allowing both would also complicate counting and highlighting, and neither spaCy's entity recognition nor the annotator supports it. Rejected; a recognizer that finds both picks one.
- **A separate input type, `Document(text, id)`, and a separate result type.** Two types for one thing. Rejected; the input is a string and `Document` is the result.
- **A document identifier.** Requested in review ([dguzh/geoparser#95](https://github.com/dguzh/geoparser/issues/95)) so that results could be joined back to source material. That need arose because the project layer stored documents and returned them detached from the user's records. With results returned in input order it is met by position, and `Document.to_dict()` lets a result be stored inside the user's own record. An optional identifier can be added later without breaking anything.
- **`None` for an unresolved toponym.** The conventional choice, and a forgotten check fails immediately. Rejected because it cannot name the gazetteer that was searched and has nowhere to carry a resolver's reason.
- **"Not available" as a module output,** as in the released interface. It existed for the database's bookkeeping and the manual modules. Rejected; a module always answers.
- **Scores as fields on toponyms and features.** A score only means something inside the module that produced it, and modules differ in what they produce. Rejected in favour of `metadata`.
- **A wrapper around a resolver's answer** to hold its extras. It reintroduces a layer between toponym and feature. Rejected; `metadata` on the feature does the job once an absent feature is itself a `Feature`.
- **Separate verbs, `recognize` and `resolve`.** Rejected for consistency with `fit`, which is shared.
- **`Gazetteer` as an abstract interface with an `open` factory.** It anticipated gazetteers not backed by an installed file. Nobody needs that yet. Rejected; `Gazetteer("geonames")` stays.
- **Two parallel lists of toponyms and features,** in the file and in `Document`. Modules and evaluation need them separately, but that only requires access to both, which derived attributes give. As the stored form, parallel lists are hard to read and write by hand, and an edit to only one of them shifts every feature after it. Rejected in favour of annotations, in both places.
- **The feature inside the toponym in the file.** It suggests a `toponym.feature` that does not exist. Rejected.
- **Documents with only one of the two stages.** Toponyms that have not been resolved would make a missing feature ambiguous between "not found" and "not tried". A recognizer is trained and evaluated without documents. Features of a text as a whole, without a toponym, belong to a different task. Rejected for now; the file format could later allow annotations with only one part without invalidating existing files.
- **A single JSON file with the run's description at the top.** Self-contained, but it cannot be appended to or read lazily, and appending is what makes a long run resumable. Rejected in favour of JSONL.
- **A second file with the run's description next to the results** (`results.meta.json`), written and checked by the library. It was implemented first. It protected a continued run against a changed configuration, but it needed two more arguments, another function and a rule for naming the file, and most of the code for saving. Rejected; `describe()` and `json.dump` do the same in two lines.
- **Functions named after formats** (`write_jsonl`, `to_records`). Also implemented first. A beginner wants to save results, not to write JSON lines, and each function worked differently: one wrote a file, one returned a list for pandas, one a dictionary to be written by hand. Rejected in favour of names for the task.
- **A results object with methods** such as `results.save()` in place of a list of documents. Easy to discover, but filtering the results or writing documents by hand gives a list without these methods. Rejected.
- **One `save` function that chooses the format by the ending of the file.** Only one of the formats could be loaded again. Rejected.
- **Evaluation on documents only.** It forces building documents by hand to evaluate one stage. Rejected; there is a function per stage.
- **An end-to-end evaluation function.** Scoring resolution on the toponyms a recognizer happened to find gives numbers that depend on the recognizer and cannot be compared between pipelines. A single pipeline F1 avoids that, but it is left out until there is a need for it. See "No end-to-end score".
- **Mean and median error distance.** Common in the literature, but there is no distance for a toponym that was not resolved, so they cover only a part of the toponyms. Assigning those the largest possible distance would let it dominate the mean and reward guessing. They also say little where gold standard and resolver share a gazetteer: a correct answer is exactly 0 km off, so the median is 0 as soon as more than half of the answers are correct. Rejected; the accuracy can be computed for several distances instead.
- **Keeping a database-backed `Project`.** Comparing runs is two lists of documents; resuming a run is appending to a file. A store can be built on top later if a need appears that files do not meet.
- **A compatibility layer with deprecation warnings.** Renamed arguments and `toponym.location` could be bridged, but `Project`, tags and document ids only by keeping the database and the services around it. Some old code would then work and the rest would not. Rejected in favour of a clean break before version 1.
- **A converter for stored projects.** Most use of the library is believed to be ad hoc, and stored projects stay readable with the version that wrote them. Rejected.

## Limitations

- **A forgotten check on an absent feature fails quietly.** Its `geometry` is `None` and its `data` is empty, so a mistake surfaces later than it would with `None`.
- **`Feature` can mean "no feature".** The name is strained in that one case.
- **Documents saved on their own carry no identifier.** Lines in a results file correspond to the input by position only.
- **A results file does not say what produced it.** Continuing a run with other settings mixes results without a warning.
- **There is no single score for a pipeline on raw text.** Published end-to-end figures cannot be reproduced with the library alone. The two stage scores do not multiply into one either, because a resolver's accuracy on gold toponyms can differ from its accuracy on the toponyms a recognizer finds.
- **A toponym that was not annotated with a location cannot be told from one without an entry** once the annotator's export has been read. `read_annotations` warns about it.

## Deferred

- **Modular packaging,** as described in `ROADMAP.md`. This design reduces the core to the data model, the module interfaces, the pipeline, I/O and evaluation, which is the shape that split needs.
- **A highlighted-text rendering of a document** for notebooks. Visualisation, not I/O.
