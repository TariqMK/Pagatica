"""Tests for the settings file: defaults, portable paths and keeping a broken file."""

import json

from pagatica.settings import Settings, SettingsStore, add_recent


def test_missing_file_gives_defaults(data_dir):
    data_dir.mkdir()
    assert SettingsStore(data_dir).load() == Settings()


def test_paths_are_stored_relative_to_data_folder(tmp_path, data_dir):
    data_dir.mkdir()
    store = SettingsStore(data_dir)
    s = Settings()
    add_recent(s, tmp_path / "books" / "one.pagatica")
    store.save(s)
    stored = json.loads((data_dir / "settings.json").read_text())
    assert stored["recent_projects"] == ["../books/one.pagatica"]
    assert store.load().recent_projects == [str((tmp_path / "books" / "one.pagatica").resolve())]


def test_broken_file_is_kept_and_reported(data_dir):
    data_dir.mkdir()
    (data_dir / "settings.json").write_text("{broken", encoding="utf-8")
    store = SettingsStore(data_dir)
    assert store.load() == Settings()
    copies = list(data_dir.glob("settings.broken-*.json"))
    assert len(copies) == 1 and copies[0].read_text() == "{broken"
    assert "started with the defaults" in store.problem


def test_wrong_types_fall_back_to_defaults(data_dir):
    data_dir.mkdir()
    (data_dir / "settings.json").write_text('{"show_preview": "yes"}', encoding="utf-8")
    assert SettingsStore(data_dir).load().show_preview is True


def test_appearance_is_remembered(data_dir):
    data_dir.mkdir()
    store = SettingsStore(data_dir)
    store.save(Settings(appearance="dark"))
    assert store.load().appearance == "dark"
