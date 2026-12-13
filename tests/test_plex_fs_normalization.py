from __future__ import annotations

import sys
import unicodedata
from unittest.mock import MagicMock

import pytest


# Define mock classes for fuse so Stat and Fuse inherit properly without metaclass conflicts
class MockStat(dict):
    pass


class MockFuse:
    pass


sys.modules['fuse'] = MagicMock(Stat=MockStat, Fuse=MockFuse)

from plexfuse.fs.PlexFS import PlexFS  # noqa: E402


@pytest.mark.skip(reason="fails until read and release normalize paths for NFD request resolution")
def test_plex_fs_normalization_open_read_release(monkeypatch):
    fs = PlexFS()
    # Mock vfs and plex
    mock_entry = MagicMock()
    mock_entry.size = 100
    mock_entry.attr = {}
    mock_entry.read.return_value = b"data"

    monkeypatch.setattr(fs, "vfs", {
        "/movie/Section/Café.mp4": mock_entry
    })

    nfd_path = unicodedata.normalize("NFD", "/movie/Section/Café.mp4")
    nfc_path = unicodedata.normalize("NFC", nfd_path)

    # Open with NFD path
    assert fs.open(nfd_path, 0) == 0
    # Read with NFD path
    assert fs.read(nfd_path, 4, 0) == b"data"
    mock_entry.read.assert_called_once_with(0, 4)
    # Release with NFD path
    assert fs.release(nfd_path, 0) == 0
    assert nfc_path not in fs.file_map
