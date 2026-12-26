"""
Unit tests for geoparser/annotator/annotations.py
"""

import json
import subprocess
import sys

import pytest

from geoparser import Document, Feature, Toponym
from geoparser.annotator import read_annotations


@pytest.fixture
def write(tmp_path):
    """Write annotations the way the annotator exports them."""

    def _write(*toponyms, text="Paris is not Atlantis."):
        path = tmp_path / "annotations.json"
        path.write_text(
            json.dumps(
                {
                    "gazetteer": "geonames",
                    "documents": [
                        {
                            "filename": "a.txt",
                            "spacy_model": "en_core_web_sm",
                            "text": text,
                            "toponyms": list(toponyms),
                        }
                    ],
                }
            ),
            encoding="utf-8",
        )
        return path

    return _write


PARIS = {"text": "Paris", "start": 0, "end": 5, "loc_id": "2988507"}
ATLANTIS = {"text": "Atlantis", "start": 13, "end": 21, "loc_id": None}


@pytest.mark.unit
class TestReadAnnotations:
    """Test read_annotations()."""

    def test_returns_documents(self, write):
        """A toponym without a suitable location has an absent feature."""
        assert read_annotations(write(PARIS, ATLANTIS)) == [
            Document(
                "Paris is not Atlantis.",
                [
                    (Toponym("Paris", 0, 5), Feature("geonames", "2988507")),
                    (Toponym("Atlantis", 13, 21), Feature("geonames", None)),
                ],
            )
        ]

    def test_puts_toponyms_in_order(self, write):
        """The annotator exports toponyms in the order they were added."""
        (document,) = read_annotations(write(ATLANTIS, PARIS))

        assert [toponym.text for toponym in document.toponyms] == ["Paris", "Atlantis"]
        assert document.features[0].identifier == "2988507"

    def test_warns_about_toponyms_without_a_location(self, write):
        """An unfinished annotation is not the statement that there is no entry."""
        path = write(PARIS, {**ATLANTIS, "loc_id": ""})

        with pytest.warns(UserWarning, match="1 of 2 toponyms .* not been annotated"):
            (document,) = read_annotations(path)
        assert not document.features[1]

    @pytest.mark.parametrize("opened", [True, False])
    def test_leaves_out_texts_that_were_never_opened(self, write, opened):
        """Nobody has looked for toponyms in them, so there may be some."""
        path = write()
        data = json.loads(path.read_text())
        data["documents"][0]["spacy_applied"] = opened
        path.write_text(json.dumps(data))

        if opened:
            assert read_annotations(path) == [Document("Paris is not Atlantis.")]
        else:
            with pytest.warns(UserWarning, match="1 of 1 texts .* never opened"):
                assert read_annotations(path) == []

    def test_reports_positions_that_do_not_match(self, write):
        """A file with positions that are off is not read silently."""
        path = write({**PARIS, "start": 1, "end": 6})

        with pytest.raises(ValueError, match="Document 0 .* does not match the text"):
            read_annotations(path)

    def test_text_of_toponyms_may_be_left_out(self, write):
        """Files written by hand need only positions."""
        toponym = {key: PARIS[key] for key in ("start", "end", "loc_id")}

        (document,) = read_annotations(write(toponym))

        assert document.toponyms == (Toponym("Paris", 0, 5),)

    def test_does_not_start_the_annotator(self):
        """Reading a file needs neither the web server nor a database."""
        code = (
            "import sys, geoparser.annotator; "
            "print([m for m in ('fastapi', 'sqlmodel') if m in sys.modules])"
        )

        result = subprocess.run(
            [sys.executable, "-c", code], capture_output=True, text=True, timeout=60
        )

        assert result.stdout.strip() == "[]", result.stderr
