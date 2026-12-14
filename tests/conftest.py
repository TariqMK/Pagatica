"""Shared test setup: Qt without a display, a temporary data folder, and one QApplication."""

import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform.startswith("win"):
    # Offscreen Qt on Windows finds no fonts unless pointed at the system's.
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")

import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def data_dir(tmp_path, monkeypatch):
    folder = tmp_path / "Pagatica-data"
    monkeypatch.setenv("PAGATICA_DATA_DIR", str(folder))
    return folder


@pytest.fixture(scope="session")
def qapp():
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    yield app


@pytest.fixture
def window(qapp):
    from pagatica.settings import Settings, SettingsStore
    from pagatica.ui.main_window import MainWindow

    w = MainWindow(SettingsStore(None), Settings())
    yield w
    # Destroy widgets while the QApplication still exists, or Qt crashes at shutdown.
    w.setWindowModified(False)
    w.close()
    w.deleteLater()
    qapp.processEvents()
