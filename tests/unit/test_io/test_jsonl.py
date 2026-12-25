"""
Unit tests for geoparser/io/jsonl.py
"""

import json

import pytest

from geoparser import Document, Feature, Toponym, io

DESCRIPTION = {
    "geoparser": "0.7.0",
    "resolver": {"name": "R", "config": {"min_similarity": 0.6, "types": ("a", "b")}},
}


@pytest.fixture
def path(tmp_path):
    """Path of a file that does not exist yet."""
    return tmp_path / "results.jsonl"


@pytest.mark.unit
class TestRoundTrip:
    """Test that nothing is lost between writing and reading."""

    def test_documents_are_restored(self, documents, path):
        """Texts, toponyms, features and metadata survive."""
        io.write_jsonl(documents, path)

        restored = io.read_jsonl(path)

        assert restored == documents
        assert restored[0].text == "Paris\r\nand Zürich"
        assert restored[0].toponyms[0].metadata == {"entity_type": "GPE"}
        assert restored[2].features[1].metadata == {"reason": "sunk"}

    def test_unusual_line_separators_are_kept(self, path):
        """Characters some programs take for line breaks stay in their document."""
        documents = [Document("a\u2028b\u0085c\x0bd\re"), Document("f")]

        io.write_jsonl(documents, path)

        assert io.read_jsonl(path) == documents

    def test_accepts_a_path_as_a_string(self, documents, path):
        """Strings and path objects both work."""
        io.write_jsonl(documents, str(path))

        assert io.read_jsonl(str(path)) == documents


@pytest.mark.unit
class TestFormat:
    """Test what the file looks like."""

    def test_one_document_per_line(self, documents, path):
        """Each line is what to_dict returns, with readable characters."""
        io.write_jsonl(documents, path)

        lines = path.read_bytes().decode("utf-8").split("\n")
        assert lines.pop() == ""
        assert [json.loads(line) for line in lines] == [d.to_dict() for d in documents]
        assert "Zürich" in lines[0]

    def test_rejects_numbers_json_does_not_have(self, path):
        """NaN would make the file unreadable for other programs."""
        toponym = Toponym("a", 0, 1, {"score": float("nan")})

        with pytest.raises(ValueError, match="JSON"):
            io.write_jsonl([Document("a", [(toponym, Feature("g", None))])], path)


@pytest.mark.unit
class TestWrite:
    """Test write_jsonl()."""

    def test_replaces_an_existing_file(self, documents, path):
        """Without append, earlier content is gone."""
        io.write_jsonl(documents, path)
        io.write_jsonl(documents[:1], path)

        assert io.read_jsonl(path) == documents[:1]

    def test_appends_to_a_file(self, documents, path):
        """With append, documents are added. The file need not exist."""
        for document in documents:
            io.write_jsonl([document], path, append=True)

        assert io.read_jsonl(path) == documents

    def test_appends_after_a_line_without_an_end(self, documents, path):
        """A document is never joined to an unfinished line."""
        path.write_text(json.dumps(documents[0].to_dict()), encoding="utf-8")

        io.write_jsonl(documents[1:], path, append=True)

        assert io.read_jsonl(path) == documents

    def test_saves_each_document_right_away(self, documents, path):
        """If producing documents fails, the finished ones are in the file."""

        def produce():
            yield documents[0]
            assert io.read_jsonl(path) == documents[:1]
            raise RuntimeError("out of memory")

        with pytest.raises(RuntimeError):
            io.write_jsonl(produce(), path)
        assert io.read_jsonl(path) == documents[:1]

    def test_rejects_a_single_document(self, documents, path):
        """The mistake is reported before the file is touched."""
        io.write_jsonl(documents, path)

        with pytest.raises(TypeError, match="not iterable"):
            io.write_jsonl(documents[0], path)
        assert io.read_jsonl(path) == documents


@pytest.mark.unit
class TestRead:
    """Test read_jsonl() and iter_jsonl()."""

    def test_reads_one_document_at_a_time(self, documents, path):
        """A broken line does not matter until it is reached."""
        io.write_jsonl(documents[:1], path)
        with open(path, "a") as file:
            file.write("broken")

        iterator = io.iter_jsonl(path)

        assert next(iterator) == documents[0]
        with pytest.raises(ValueError, match="Line 2 of .*results.jsonl"):
            next(iterator)

    def test_reports_an_interrupted_line(self, documents, path):
        """A line cut off within a character is reported like any other."""
        io.write_jsonl(documents[:1], path)
        content = path.read_bytes()
        path.write_bytes(content[: content.index("ü".encode()) + 1])

        with pytest.raises(ValueError, match="Line 1 .* interrupted"):
            io.read_jsonl(path)

    def test_reports_a_line_that_is_not_a_document(self, path):
        """The message says what is wrong with the line."""
        path.write_text('{"text": "Paris"}\n')

        with pytest.raises(ValueError, match="Line 1 .* not a document: .*annotations"):
            io.read_jsonl(path)

    @pytest.mark.parametrize("missing", ["toponym", "feature"])
    def test_reports_an_incomplete_annotation(self, documents, path, missing):
        """An annotation needs both parts. A missing one is not taken for absent."""
        data = documents[0].to_dict()
        del data["annotations"][1][missing]
        path.write_text(json.dumps(data))

        with pytest.raises(ValueError, match=f"Line 1 .* not a document: .*{missing}"):
            io.read_jsonl(path)

    def test_skips_empty_lines(self, documents, path):
        """Empty lines, for example from editing the file, are ignored."""
        io.write_jsonl(documents, path)
        path.write_text(path.read_text(encoding="utf-8") + "\n\n", encoding="utf-8")

        assert io.read_jsonl(path) == documents


@pytest.mark.unit
class TestDescription:
    """Test the description next to the file."""

    def test_is_written_next_to_the_file(self, documents, path):
        """results.jsonl gets results.meta.json."""
        io.write_jsonl(documents, path, description={"geoparser": "0.7.0"})

        assert (path.parent / "results.meta.json").exists()
        assert io.read_description(path) == {"geoparser": "0.7.0"}

    def test_is_optional(self, documents, path):
        """Without a description, there is none to read."""
        io.write_jsonl(documents, path)

        assert io.read_description(path) is None
        assert [p.name for p in path.parent.glob("results*")] == ["results.jsonl"]

    def test_goes_with_the_file_it_describes(self, documents, path):
        """Replacing a file does not leave the description of the old one."""
        io.write_jsonl(documents, path, description=DESCRIPTION)
        io.write_jsonl(documents, path)

        assert io.read_description(path) is None

    def test_same_description_can_be_appended(self, documents, path):
        """A run can be continued with the same configuration."""
        for document in documents:
            io.write_jsonl([document], path, append=True, description=DESCRIPTION)

        assert io.read_jsonl(path) == documents

    def test_different_description_cannot_be_appended(self, documents, path):
        """The message names what differs, and the file stays as it is."""
        io.write_jsonl(documents, path, description=DESCRIPTION)
        changed = {
            "geoparser": "0.7.0",
            "resolver": {
                "name": "R",
                "config": {"min_similarity": 0.5, "types": ["a", "b"]},
            },
        }

        with pytest.raises(ValueError) as error:
            io.write_jsonl(documents, path, append=True, description=changed)

        assert str(error.value).endswith(
            ": resolver.config.min_similarity was 0.6 and is now 0.5"
        )
        assert io.read_jsonl(path) == documents

    def test_cannot_be_added_to_documents_of_unknown_origin(self, documents, path):
        """A description must not claim documents it does not know."""
        io.write_jsonl(documents, path)

        with pytest.raises(ValueError, match="has no description"):
            io.write_jsonl(documents, path, append=True, description=DESCRIPTION)

    def test_can_be_left_out_when_appending(self, documents, path):
        """Without a description there is nothing to compare."""
        io.write_jsonl(documents[:1], path, description=DESCRIPTION)
        io.write_jsonl(documents[1:], path, append=True)

        assert io.read_jsonl(path) == documents
