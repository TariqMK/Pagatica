"""Recovery copies: kept while there are unsaved changes, offered after a crash, never lost."""

import json
import os
import subprocess
import sys

import pytest

from pagatica.book import Book, Chapter
from pagatica.recovery import Recovery


def crashed_copy(tmp_path, project=None, text="Unsaved words"):
    """Writes a copy from another process that ends without cleaning up, as a crash does."""
    code = (
        "import os,sys\nfrom pathlib import Path\n"
        "from pagatica.book import Book, Chapter\nfrom pagatica.recovery import Recovery\n"
        "r=Recovery(Path(sys.argv[1])); p=Path(sys.argv[2]) if sys.argv[2] else None\n"
        "b=Book(title='Lost', chapters=[Chapter('One', sys.argv[3])])\n"
        "r.opened(p); assert r.write(b, p)\n"
        "os._exit(1)"
    )
    subprocess.run([sys.executable, "-c", code, str(tmp_path), str(project or ""), text])


def test_a_crash_leaves_a_copy_that_is_found(tmp_path):
    crashed_copy(tmp_path)
    (found,) = Recovery(tmp_path).find()
    assert found.book.title == "Lost"
    assert found.book.chapters[0].text == "Unsaved words"
    assert found.project is None and not found.project_changed


def test_a_copy_in_use_is_not_offered(tmp_path):
    mine = Recovery(tmp_path)
    assert mine.write(Book(chapters=[Chapter("One", "x")]), None)
    assert Recovery(tmp_path).find() == []
    mine.clear()
    assert not list((tmp_path / "recovery").glob("*.json"))


def test_project_changed_since_is_noticed(tmp_path):
    project = tmp_path / "book.pagatica"
    project.write_text("{}")
    crashed_copy(tmp_path, project)
    r = Recovery(tmp_path)
    (found,) = r.find()
    assert found.project == project and not found.project_changed
    found.lock.unlock()
    os.utime(project, (1, 1))
    assert r.find()[0].project_changed


@pytest.mark.parametrize("content", ["{broken", "[]", '{"book": 3}', json.dumps({"saved_at": "x"})])
def test_an_unreadable_copy_stays_where_it_is(tmp_path, content):
    path = tmp_path / "recovery" / "a.json"
    path.parent.mkdir()
    path.write_text(content)
    assert Recovery(tmp_path).find() == []
    assert path.read_text() == content


def test_pictures_still_find_their_files(tmp_path):
    r = Recovery(tmp_path / "data")
    folder = tmp_path / "book"
    folder.mkdir()
    r.write(Book(chapters=[Chapter("One", "![A](a.png)", base_dir=folder)]), None)
    r._held.unlock()
    (found,) = Recovery(tmp_path / "data").find()
    assert found.book.chapters[0].base_dir.resolve() == folder.resolve()


def test_no_data_folder(tmp_path):
    r = Recovery(None)
    assert not r.write(Book(), None)
    assert r.find() == []
    r.clear()
