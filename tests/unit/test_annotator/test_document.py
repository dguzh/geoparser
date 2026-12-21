"""
Unit tests for geoparser/annotator/db/crud/document.py

Tests that toponyms found by the recognizer are stored with the right positions.
"""

import io
from unittest.mock import Mock, patch

import pytest
from sqlmodel import Session, create_engine
from sqlmodel.pool import StaticPool

from geoparser.document import Toponym


@pytest.fixture
def db(tmp_path):
    """An annotator database in memory, leaving the user's own untouched."""
    # Importing the annotator creates its directory in the user data directory
    with patch("appdirs.user_data_dir", return_value=str(tmp_path)):
        from geoparser.annotator.db.db import create_db_and_tables

    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    create_db_and_tables(engine)
    with Session(engine) as session:
        yield session
    engine.dispose()


@pytest.fixture
def session_id(db):
    """An annotation session to add documents to."""
    from geoparser.annotator.db.crud.session import SessionRepository
    from geoparser.annotator.db.models.session import AnnotatorSessionCreate

    return SessionRepository.create(db, AnnotatorSessionCreate(gazetteer="testgaz")).id


@pytest.fixture
def recognizer():
    """Replaces the spaCy recognizer with one that finds Berlin."""

    def predict(texts):
        return [
            [Toponym("Berlin", t.index("Berlin"), t.index("Berlin") + 6)] for t in texts
        ]

    with patch(
        "geoparser.annotator.db.crud.document.SpacyRecognizer",
        return_value=Mock(predict=predict),
    ):
        yield


def upload(content: bytes):
    """A text file as the annotator receives it."""
    file = Mock(file=io.BytesIO(content))
    file.filename = "text.txt"
    return file


def positions(document):
    """The stored toponyms of a document."""
    return [(t.text, t.start, t.end) for t in document.toponyms]


@pytest.mark.unit
class TestDocumentRepository:
    """Test the use of the recognizer in the annotator."""

    @pytest.mark.parametrize("newline", [b"\n", b"\r\n"])
    def test_positions_refer_to_the_stored_text(
        self, db, session_id, recognizer, newline
    ):
        """Uploaded files are annotated correctly with any line ending."""
        from geoparser.annotator.db.crud.document import DocumentRepository

        (document,) = DocumentRepository.create_from_text_files(
            db,
            [upload(newline.join([b"One", b"Two", b"in Berlin"]))],
            session_id,
            spacy_model="en_core_web_sm",
            apply_spacy=True,
        )

        assert document.text == "One\nTwo\nin Berlin"
        assert positions(document) == [("Berlin", 11, 17)]

    def test_parse_adds_toponyms_to_an_existing_document(
        self, db, session_id, recognizer
    ):
        """The recognizer can be applied after the upload."""
        from geoparser.annotator.db.crud.document import DocumentRepository

        (document,) = DocumentRepository.create_from_text_files(
            db, [upload(b"in Berlin")], session_id, spacy_model="en_core_web_sm"
        )
        assert positions(document) == []

        document = DocumentRepository.parse(db, document.id)

        assert positions(document) == [("Berlin", 3, 9)]
        assert document.spacy_applied
