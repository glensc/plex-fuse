from __future__ import annotations

import unicodedata

from plexfuse.vfs.Playable import Playable


class FakeItem:
    def __init__(self, parts):
        self._parts = parts

    def iterParts(self):
        return iter(self._parts)


class FakePart:
    def __init__(self, file_path):
        self.file = file_path


def test_playable_media_parts_normalization():
    # NFD filename vs NFC lookup
    nfd_name = unicodedata.normalize("NFD", "Café.mp4")
    nfc_name = unicodedata.normalize("NFC", nfd_name)
    part = FakePart(nfd_name)
    item = FakeItem([part])
    playable = Playable(item)  # type: ignore

    assert nfc_name in playable.media_parts
    assert playable.media_parts[nfc_name] is part
