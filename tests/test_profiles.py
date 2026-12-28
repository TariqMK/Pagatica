"""Tests for design profiles: the file, broken files, two windows, and the bar in Design."""

import json

import pytest
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QWheelEvent
from PySide6.QtWidgets import QApplication, QInputDialog, QMessageBox

from pagatica.book import Book, Chapter
from pagatica.profiles import MAX_NAME, Design, ProfileStore, clean_name

NOVEL = Design("modern", "lora", {"gap": "large", "align": "justify"})


@pytest.fixture
def store(data_dir):
    data_dir.mkdir()
    return ProfileStore(data_dir)


def test_profiles_are_kept_in_the_data_folder(store, data_dir):
    store.save("  My   novels ", NOVEL)
    again = ProfileStore(data_dir)
    assert again.profiles == {"My novels": NOVEL}
    again.rename("My novels", "Novels")
    assert ProfileStore(data_dir).names() == ["Novels"]
    again.delete("Novels")
    assert ProfileStore(data_dir).names() == []


def test_a_name_is_one_profile_in_any_case(store):
    store.save("Novels", Design())
    store.save("novels", NOVEL)
    assert store.profiles == {"novels": NOVEL}


def test_two_windows_keep_each_others_profiles(store, data_dir):
    other = ProfileStore(data_dir)
    store.save("One", NOVEL)
    other.save("Two", Design())
    assert ProfileStore(data_dir).names() == ["One", "Two"]


@pytest.mark.parametrize("content", ["{broken", "[]", '{"profiles": []}', "{}"])
def test_broken_file_is_kept_and_reported(data_dir, content):
    data_dir.mkdir()
    (data_dir / "profiles.json").write_text(content, encoding="utf-8")
    store = ProfileStore(data_dir)
    assert store.profiles == {} and "profiles.broken-" in store.problem
    store.save("New", NOVEL)
    copies = list(data_dir.glob("profiles.broken-*.json"))
    assert copies and all(c.read_text(encoding="utf-8") == content for c in copies)


def test_unknown_values_fall_back(data_dir):
    data_dir.mkdir()
    odd = {"style": "future", "font": "future", "layout": {"gap": "huge", "line": "loose"}}
    text = json.dumps({"profiles": {"Odd": odd, "Bad": 3}})
    (data_dir / "profiles.json").write_text(text, encoding="utf-8")
    assert ProfileStore(data_dir).profiles == {"Odd": Design("classic", "", {"line": "loose"})}


def test_failed_save_changes_nothing(store, data_dir, monkeypatch):
    store.save("Novels", NOVEL)
    before = (data_dir / "profiles.json").read_bytes()

    def fail(*_a, **_k):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr("pagatica.profiles.os.replace", fail)
    with pytest.raises(OSError):
        store.delete("Novels")
    assert store.names() == ["Novels"]
    assert (data_dir / "profiles.json").read_bytes() == before


def test_names_are_tidied():
    assert clean_name(" a \n b ") == "a b"
    assert len(clean_name("x" * 100)) == MAX_NAME


# ---- The bar in Design ------------------------------------------------------------------------


@pytest.fixture
def answers(monkeypatch):
    """What the user types in the name dialog, in order."""
    names = []
    monkeypatch.setattr(QInputDialog, "getText", lambda *_a, **_k: (names.pop(0), True))
    return names


@pytest.fixture
def design(window):
    window.load_book(Book(chapters=[Chapter("One", "text")]), None)
    window.set_stage("design")
    return window


def test_save_choose_and_update_a_profile(design, answers):
    assert not design.profile_combo.isEnabled() and not design.profile_more.isEnabled()
    NOVEL.apply(design.book)
    design.refresh_style_ui()
    answers.append("Novels")
    design.save_profile_button.click()
    assert design.profile_combo.currentText() == "Novels"
    assert not design.update_profile_button.isEnabled()

    design.load_book(Book(chapters=[Chapter("Two", "text")]), None)
    assert design.profile_combo.currentIndex() == -1
    design.profile_combo.activated.emit(0)
    assert Design.of(design.book) == NOVEL and design.isWindowModified()
    assert design.style_cards["modern"].isChecked() and design.font_cards["lora"].isChecked()

    design.layout_controls["gap"].buttons["small"].click()  # A change stays with the book …
    assert design.profile_combo.currentText() == "Novels"
    assert design.profiles.profiles["Novels"] == NOVEL
    design.update_profile_button.click()  # … until the profile is updated
    assert design.profiles.profiles["Novels"].layout["gap"] == "small"
    assert not design.update_profile_button.isEnabled()


def test_changing_a_book_never_changes_the_profile_itself(design):
    design.profiles.save("Novels", NOVEL)
    design.apply_profile("Novels")
    design.book.layout["gap"] = "none"
    assert design.profiles.profiles["Novels"].layout["gap"] == "large"


def test_an_opened_book_shows_its_profile(design):
    design.profiles.save("Novels", NOVEL)
    book = Book(chapters=[Chapter("One", "text")])
    NOVEL.apply(book)
    design.load_book(book, None)
    assert design.profile_combo.currentText() == "Novels"
    assert not design.isWindowModified()


def test_replacing_and_deleting_ask_first(design, answers, monkeypatch):
    design.profiles.save("Novels", NOVEL)
    reply = [False]
    monkeypatch.setattr(design, "_confirm", lambda *_a: reply[0])
    answers += ["novels", "novels"]
    design.save_profile_as()
    assert design.profiles.profiles == {"Novels": NOVEL}
    reply[0] = True
    design.save_profile_as()
    assert design.profiles.profiles == {"novels": Design()}
    reply[0] = False
    design.delete_profile()
    assert design.profiles.names() == ["novels"]
    reply[0] = True
    design.delete_profile()
    assert design.profiles.names() == [] and design.profile_combo.currentIndex() == -1


def test_rename_refuses_a_name_in_use(design, answers, monkeypatch):
    shown = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *a: shown.append(a[-1]))
    design.profiles.save("One", NOVEL)
    design.profiles.save("Two", Design())
    design.apply_profile("One")
    answers += ["two", "Novels"]
    design.rename_profile()
    assert design.profiles.names() == ["One", "Two"] and "already" in shown[0]
    design.rename_profile()
    assert design.profiles.names() == ["Novels", "Two"]
    assert design.profile_combo.currentText() == "Novels"


def test_scrolling_over_the_list_does_not_change_the_design(design):
    design.profiles.save("One", NOVEL)
    design.profiles.save("Two", Design())
    design.refresh_style_ui()
    before = Design.of(design.book)
    event = QWheelEvent(
        QPointF(5, 5), QPointF(5, 5), QPoint(0, 0), QPoint(0, 120),
        Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier,
        Qt.ScrollPhase.NoScrollPhase, False,
    )  # fmt: skip
    QApplication.sendEvent(design.profile_combo, event)
    assert Design.of(design.book) == before
