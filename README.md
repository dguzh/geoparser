<p align="center">
  <img src="docs/_static/logo.png" alt="Irchel Geoparser" width="360">
</p>

<p align="center">
  <a href="https://github.com/dguzh/geoparser/actions/workflows/tests-systems.yml?query=branch%3Amain+"><img src="https://img.shields.io/github/actions/workflow/status/dguzh/geoparser/tests-systems.yml?branch=main&logo=github&label=CI" alt="CI"></a>
  <a href="https://coverage-badge.samuelcolvin.workers.dev/redirect/dguzh/geoparser"><img src="https://coverage-badge.samuelcolvin.workers.dev/dguzh/geoparser.svg" alt="Coverage"></a>
  <a href="https://pypi.org/project/geoparser"><img src="https://img.shields.io/pypi/v/geoparser.svg" alt="PyPI"></a>
  <a href="https://pepy.tech/projects/geoparser"><img src="https://static.pepy.tech/badge/geoparser" alt="Downloads"></a>
  <a href="https://github.com/dguzh/geoparser/blob/main/LICENSE"><img src="https://img.shields.io/github/license/dguzh/geoparser.svg" alt="License"></a>
  <a href="https://doi.org/10.21105/joss.10365"><img src="https://joss.theoj.org/papers/10.21105/joss.10365/status.svg" alt="DOI"></a>
</p>

A Python library for extracting place names from text and linking them to geographic locations.

> **Version 0.8 improves how places are chosen,** which changes the results, and renames one parameter of the resolver. Version 0.7 introduced a new interface: parsing returns plain documents that hold toponyms and features, and results are saved to files instead of projects. The [migration guide](https://docs.geoparser.app/en/latest/migration.html) lists all changes and shows how to update existing code.

Geoparsing is split into two stages, and the library keeps them separate: a *recognizer* finds which words are place names, and a *resolver* decides which place each name refers to, choosing from the entries of a *gazetteer*. You supply the recognizer, the resolver, and the gazetteer explicitly, and each can be exchanged for another: a module can be replaced by one that works differently, pointed at a different underlying model, or fine-tuned on your own annotated data, and you can write a module of your own against a small interface. The library ships gazetteer configurations for the modern world and for Switzerland, and other geographic data becomes a gazetteer through a YAML configuration file, with no code to write.

## Installation

```bash
pip install geoparser
```

The library also needs a gazetteer, which is not bundled: it is the database of places that names are resolved against.

```bash
python -m geoparser install geonames
```

See the [installation guide](https://docs.geoparser.app/en/latest/installation.html) for environment setup, the available gazetteers, and their disk requirements.

## Quick Start

```python
from geoparser import Gazetteer, Geoparser
from geoparser.modules import SentenceTransformerResolver, SpacyRecognizer

# Build a pipeline from a recognizer and a resolver
geoparser = Geoparser(
    recognizer=SpacyRecognizer(),
    resolver=SentenceTransformerResolver(gazetteer=Gazetteer("geonames")),
)

# Parse text
document = geoparser.parse(
    "The conference was held in Zurich, with satellite events in Geneva and Basel."
)

# Access results
for toponym, feature in document.annotations:
    if feature:  # False if the name could not be resolved
        print(f"{toponym.text} -> {feature.data['name']}, {feature.data['country_name']} "
              f"({feature.data['latitude']}, {feature.data['longitude']})")
```

```text
Zurich -> Zürich, Switzerland (47.36667, 8.55)
Geneva -> Geneva, Switzerland (46.20222, 6.14569)
Basel -> Basel, Switzerland (47.55839, 7.57327)
```

Each name here has been tied to one specific entry in GeoNames, so besides the name and coordinates printed above you also have a stable identifier for the place, what kind of place it is, the administrative units it belongs to, and a geometry you can map, measure, or export.

## Documentation

Full documentation, including setup, guides, and the API reference, is available at **[docs.geoparser.app](https://docs.geoparser.app)**.

## Project Status

The library is under active development and its architecture is still evolving; while the version remains below `1.0`, minor releases may make breaking changes. [ROADMAP.md](ROADMAP.md) describes the larger changes we intend to make.

## Contributing

Questions, bug reports, and ideas are always welcome via [issues](https://github.com/dguzh/geoparser/issues). Pull requests are appreciated too — see [CONTRIBUTING.md](CONTRIBUTING.md) for local setup and development guidelines.

## Acknowledgments

The Irchel Geoparser originated as part of Diego Gomes' Master's thesis and was further developed with support from the [Department of Geography](https://www.geo.uzh.ch/) at the University of Zurich and the [Public Data Lab](https://publicdatalab.ch/) of the Digitalization Initiative of the Zurich Higher Education Institutions. We thank Prof. Dr. Ross Purves for the opportunity to continue this work as part of a research project.

## License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

Geoparser depends on a number of third-party libraries, listed in [pyproject.toml](pyproject.toml). Each is distributed separately under its own license, which pip installs alongside it.
