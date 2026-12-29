from __future__ import annotations

from typing import TYPE_CHECKING

from plexfuse.vfs.entry.AttrEntry import AttrEntry

if TYPE_CHECKING:
    from plexapi.media import MediaPart

    from plexfuse.vfs.ChunkedFile import ChunkedFile
    from plexfuse.vfs.Playable import Playable


class FileEntry(AttrEntry):
    def __init__(self, part: MediaPart, playable: Playable, reader: ChunkedFile):
        self.size = self.get_size(playable, part)
        self.key = part.key
        self.playable = playable
        self.reader = reader

    @property
    def attr(self):
        try:
            return self.playable.timestamps
        except AttributeError:
            return {}

    @staticmethod
    def get_size(playable: Playable, part: MediaPart):
        if part.exists is False:
            raise FileNotFoundError(f"Part does not exist: {part.key}")
        if part.exists is True and part.size is not None:
            return part.size

        key = part.key
        playable.item.reload(checkFiles=True)
        refreshed = next((p for p in playable.item.iterParts() if p.key == key), None)
        if refreshed is None or not refreshed.exists:
            raise FileNotFoundError(f"Part does not exist: {key}")
        return refreshed.size

    def read(self, offset: int, size: int):
        return self.reader.read(self.key, size=size, offset=offset, max_size=self.size)

    def __str__(self):
        return f"FileEntry(key='{self.key}')"

    def __len__(self):
        return self.size
