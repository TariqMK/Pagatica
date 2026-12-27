import zipfile

import pytest

from pagatica import epubcheck, matter, packs
from pagatica.book import Book, Chapter
from pagatica.check import ERROR, WARNING
from pagatica.epub import write_epub
from pagatica.ui import plain_cover
from pagatica.ui.workers import CheckWorker

needs_pack = pytest.mark.skipif(
    not epubcheck.available(), reason="run scripts/bundle_tools.py first"
)


@pytest.fixture(autouse=True)
def _data(tmp_path_factory, monkeypatch):
    root = tmp_path_factory.getbasetemp() / "tools-data"
    monkeypatch.setattr(packs, "data_dir", lambda: root)


def book():
    b = Book(
        title="Harbour", subtitle="A novel", author="Ada Moss", language="en", publisher="Quay"
    )
    b.chapters = [Chapter("Arrival", "Text with a note.[^1]\n\n[^1]: The note.")]
    for kind in matter.PAGES:
        b.chapters.insert(matter.place_for(b.chapters, kind), matter.new_page(kind, b))
    return b


def test_report_is_turned_into_issues():
    places = [{"path": "OEBPS/ch001.xhtml", "line": 7}, {"path": "OEBPS/ch002.xhtml", "line": 2}]
    long = 'attribute "x" not allowed here; expected attribute ' + "a, " * 200
    version, issues = epubcheck.parse(
        {
            "checker": {"checkerVersion": "5.4.0"},
            "messages": [
                {"severity": "ERROR", "ID": "RSC-005", "message": long, "locations": places},
                {"severity": "WARNING", "ID": "A-1", "message": "Hm", "locations": []},
                {"severity": "USAGE", "ID": "A-2", "message": "Tip", "locations": []},
            ],
        }
    )
    assert version == "5.4.0"
    assert [i.level for i in issues] == [ERROR, WARNING]
    assert issues[0].message == 'attribute "x" not allowed here. (RSC-005, line 7) and 1 more'
    assert issues[0].where == "OEBPS/ch001.xhtml"


@needs_pack
def test_a_book_with_every_page_is_clean(qapp, tmp_path):
    out = tmp_path / "b.epub"
    write_epub(book(), out, plain_cover=plain_cover.png(book()))
    assert epubcheck.run(out) == ("5.4.0", [])


@needs_pack
def test_a_broken_book_is_reported(tmp_path):
    good, bad = tmp_path / "good.epub", tmp_path / "bad.epub"
    write_epub(book(), good)
    with zipfile.ZipFile(good) as a, zipfile.ZipFile(bad, "w") as b:
        for info in a.infolist():
            data = a.read(info)
            if info.filename.endswith("ch001.xhtml"):
                data = data.replace(b"</section>", b'<img src="none.png"/></section>')
            b.writestr(info, data)
    _version, issues = epubcheck.run(bad)
    assert any(i.level == ERROR and i.where.endswith("ch001.xhtml") for i in issues)


@needs_pack
def test_it_can_be_stopped(tmp_path):
    out = tmp_path / "b.epub"
    write_epub(book(), out)
    with pytest.raises(epubcheck.EpubCheckError, match="stopped"):
        epubcheck.run(out, lambda: False)


@needs_pack
def test_unpacking_can_be_stopped_and_leaves_nothing(tmp_path, monkeypatch):
    monkeypatch.setattr(packs, "data_dir", lambda: tmp_path)
    left = iter([True] * 5)
    with pytest.raises(epubcheck.EpubCheckError, match="stopped"):
        epubcheck.run(tmp_path / "b.epub", lambda: next(left, False))
    assert list((tmp_path / "tools").iterdir()) == []


def test_a_briefly_locked_folder_is_moved_in_the_end(tmp_path, monkeypatch):
    (tmp_path / "a").mkdir()
    real, tries = packs.os.replace, []

    def held(src, dst):
        tries.append(1)
        if len(tries) < 3:
            raise PermissionError("in use")
        real(src, dst)

    monkeypatch.setattr(packs.os, "replace", held)
    monkeypatch.setattr(packs.time, "sleep", lambda _s: None)
    packs._move(tmp_path / "a", tmp_path / "b")
    assert (tmp_path / "b").is_dir() and len(tries) == 3


def test_an_older_copy_in_use_stays_whole(tmp_path, monkeypatch):
    old, new = tmp_path / ("x-" + "0" * 12), tmp_path / ("x-" + "1" * 12)
    for d in (old, new):
        d.mkdir()
        (d / "file").write_text("x")

    def held(*_a):
        raise PermissionError("in use")

    with monkeypatch.context() as m:
        m.setattr(packs.os, "replace", held)
        packs._remove_older(new, "x")
    assert (old / "file").exists()
    packs._remove_older(new, "x")
    assert not old.exists() and (new / "file").exists()


def test_check_works_without_the_pack(qapp, monkeypatch):
    monkeypatch.setattr(epubcheck, "available", lambda: False)
    _issues, built, note = CheckWorker(book()).work()
    assert built and "isn't part of this copy" in note


def test_problems_name_their_chapter(qapp, monkeypatch):
    from pagatica.check import Issue

    monkeypatch.setattr(epubcheck, "available", lambda: True)
    bad = Issue(ERROR, "Bad", "OEBPS/ch001.xhtml", "EPUBCheck")
    monkeypatch.setattr(epubcheck, "run", lambda *_a: ("5.4.0", [bad]))
    b = Book(title="T", author="A", chapters=[Chapter("Arrival", "x")])
    issues, _built, note = CheckWorker(b).work()
    assert [i.where for i in issues if i.source] == ["Arrival"]
    assert note == "EPUBCheck 5.4.0"
