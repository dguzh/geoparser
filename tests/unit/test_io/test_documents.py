"""
Unit tests for geoparser/io/documents.py
"""

import json

import numpy as np
import pytest

from geoparser import Document, Feature, Toponym
from geoparser.io import load_documents, save_documents


@pytest.fixture
def path(tmp_path):
    """Path of a file that does not exist yet."""
    return tmp_path / "results.jsonl"


@pytest.mark.unit
class TestRoundTrip:
    """Test that nothing is lost between saving and loading."""

    def test_documents_are_restored(self, documents, path):
        """Texts, toponyms, features and metadata survive."""
        save_documents(documents, path)

        restored = load_documents(path)

        assert restored == documents
        assert restored[0].text == "Paris\r\nand Zürich"
        assert restored[0].toponyms[0].metadata == {"entity_type": "GPE"}
        assert restored[2].features[1].metadata == {"reason": "sunk"}

    def test_unusual_line_separators_are_kept(self, path):
        """Characters some programs take for line breaks stay in their document."""
        documents = [Document("a\u2028b\u0085c\x0bd\re"), Document("f")]

        save_documents(documents, path)

        assert load_documents(path) == documents

    def test_accepts_a_path_as_a_string(self, documents, path):
        """Strings and path objects both work."""
        save_documents(documents, str(path))

        assert load_documents(str(path)) == documents

    def test_accepts_a_single_document(self, documents, path):
        """parse() returns a single document for a single text."""
        save_documents(documents[0], path)

        assert load_documents(path) == documents[:1]

    def test_accepts_no_documents(self, path):
        """The file exists, and it is empty."""
        save_documents([], path)

        assert load_documents(path) == []

    def test_does_not_need_the_gazetteer(self, path):
        """Results can be loaded where the gazetteer is not installed."""
        document = Document(
            "Paris", [(Toponym("Paris", 0, 5), Feature("not-installed", "1"))]
        )

        save_documents(document, path)

        assert load_documents(path) == [document]


@pytest.mark.unit
class TestSaveDocuments:
    """Test save_documents()."""

    def test_one_document_per_line(self, documents, path):
        """Each line is what to_dict returns, with readable characters."""
        save_documents(documents, path)

        lines = path.read_bytes().decode("utf-8").split("\n")
        assert lines.pop() == ""
        assert [json.loads(line) for line in lines] == [d.to_dict() for d in documents]
        assert "Zürich" in lines[0]

    def test_rejects_numbers_json_does_not_have(self, path):
        """NaN would make the file unreadable for other programs."""
        toponym = Toponym("a", 0, 1, {"score": float("nan")})

        with pytest.raises(ValueError, match="JSON"):
            save_documents(Document("a", [(toponym, Feature("g", None))]), path)

    def test_converts_numbers_from_numpy(self, path):
        """Models often return their scores as numpy numbers."""
        metadata = {"score": np.float32(0.5), "all": np.array([1, 2]), "n": np.int64(3)}
        toponym = Toponym("a", np.int64(0), np.int64(1), metadata)

        save_documents(Document("a", [(toponym, Feature("g", None))]), path)

        (loaded,) = load_documents(path)
        assert loaded.toponyms == (Toponym("a", 0, 1),)
        assert loaded.toponyms[0].metadata == {"score": 0.5, "all": [1, 2], "n": 3}

    def test_creates_the_folder(self, documents, tmp_path):
        """A missing folder is no reason to lose results."""
        path = tmp_path / "results" / "2026" / "run.jsonl"

        save_documents(documents, path)

        assert load_documents(path) == documents

    def test_a_failure_keeps_the_existing_file(self, documents, path):
        """Results that cannot be saved do not cost earlier ones."""
        save_documents(documents, path)
        toponym = Toponym("a", 0, 1, {"score": object()})

        with pytest.raises(TypeError, match="cannot be saved"):
            save_documents(Document("a", [(toponym, Feature("g", None))]), path)
        assert load_documents(path) == documents

    def test_replaces_an_existing_file(self, documents, path):
        """Without append, earlier content is gone."""
        save_documents(documents, path)
        save_documents(documents[:1], path)

        assert load_documents(path) == documents[:1]

    def test_appends_to_a_file(self, documents, path):
        """With append, documents are added. The file need not exist."""
        for document in documents:
            save_documents(document, path, append=True)

        assert load_documents(path) == documents

    def test_appends_after_a_line_without_an_end(self, documents, path):
        """A document is never joined to an unfinished line."""
        path.write_text(json.dumps(documents[0].to_dict()), encoding="utf-8")

        save_documents(documents[1:], path, append=True)

        assert load_documents(path) == documents

    def test_saves_each_document_right_away(self, documents, path):
        """If producing documents fails, the finished ones are in the file."""

        def produce():
            yield documents[0]
            yield documents[1]
            assert load_documents(path) == documents[:2]
            raise RuntimeError("out of memory")

        with pytest.raises(RuntimeError):
            save_documents(produce(), path)
        assert load_documents(path) == documents[:2]

    @pytest.mark.parametrize("wrong", ["Paris", ["Paris"], [{"text": "Paris"}]])
    def test_rejects_something_else(self, documents, path, wrong):
        """The mistake is reported before the file is touched."""
        save_documents(documents, path)

        with pytest.raises(TypeError, match="Expected documents, got (str|dict)"):
            save_documents(wrong, path)
        assert load_documents(path) == documents

    def test_failing_at_once_keeps_the_file(self, documents, path):
        """A pipeline that does not produce anything does not cost earlier results."""

        def produce():
            raise RuntimeError("model not found")
            yield

        save_documents(documents, path)

        with pytest.raises(RuntimeError):
            save_documents(produce(), path)
        assert load_documents(path) == documents

    @pytest.mark.parametrize("name", ["results.csv", "results.json", "results"])
    def test_rejects_another_type_of_file(self, documents, tmp_path, name):
        """The name of a file must not promise something else than it holds."""
        with pytest.raises(ValueError, match=f"end in .jsonl, got '{name}'"):
            save_documents(documents, tmp_path / name)
        assert not (tmp_path / name).exists()


@pytest.mark.unit
class TestLoadDocuments:
    """Test load_documents()."""

    def test_reports_an_interrupted_line(self, documents, path):
        """A line cut off within a character is reported like any other."""
        save_documents([documents[1], documents[0]], path)
        content = path.read_bytes()
        path.write_bytes(content[: content.index("ü".encode()) + 1])

        with pytest.raises(ValueError, match="Line 2 .*results.jsonl .* interrupted"):
            load_documents(path)

    def test_reports_a_line_that_is_not_a_document(self, path):
        """The message says what is wrong with the line."""
        path.write_text('{"text": "Paris"}\n')

        with pytest.raises(ValueError, match="Line 1 .* not a document: .*annotations"):
            load_documents(path)

    @pytest.mark.parametrize("missing", ["toponym", "feature"])
    def test_reports_an_incomplete_annotation(self, documents, path, missing):
        """An annotation needs both parts. A missing one is not taken for absent."""
        data = documents[0].to_dict()
        del data["annotations"][1][missing]
        path.write_text(json.dumps(data))

        with pytest.raises(ValueError, match=f"Line 1 .* not a document: .*{missing}"):
            load_documents(path)

    def test_skips_empty_lines(self, documents, path):
        """Empty lines, for example from editing the file, are ignored."""
        save_documents(documents, path)
        path.write_text(path.read_text(encoding="utf-8") + "\n\n", encoding="utf-8")

        assert load_documents(path) == documents
