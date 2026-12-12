from __future__ import annotations

import errno
from typing import TYPE_CHECKING

from plexfuse.cache.FileCache import FileCache
from plexfuse.measure_speed import measure_speed

if TYPE_CHECKING:
    from plexfuse.plex.PlexApi import PlexApi


class ChunkedFile:
    def __init__(self, plex: PlexApi):
        super().__init__()
        self.plex = plex
        self.chunk_size = plex.CHUNK_SIZE
        self.files = FileCache()

    def read(self, path: str, offset: int, size: int, max_size: int | None):
        # A part that no longer exists has no known size, so the read
        # cannot be bounded and must fail instead of guessing a length
        if max_size is None:
            return -errno.EIO

        # To avoid reading beyond end of file, adjusting size
        size = min(size, max_size - offset)
        chunk_number = self.chunk_number(offset)
        chunk_offset = self.chunk_offset(offset)

        reads = []
        while size > 0:
            # A chunk based at or past the end of the file cannot hold
            # the bytes that are still missing
            if self.base_offset(chunk_number) >= max_size:
                return -errno.EIO

            cache_path = self.cache_path(path, chunk_number)

            with self.files.cached_fh(cache_path) as fp:
                fp.seek(chunk_offset)
                buffer = fp.read(size)
                read_bytes = len(buffer)
                # An empty chunk is truncated or stale data. Skipping to
                # the next chunk would return later bytes at the wrong
                # offset and an endless run of empty chunks would never
                # terminate.
                if read_bytes == 0:
                    return -errno.EIO
                size -= read_bytes
                reads.append(buffer)

            chunk_offset = 0
            chunk_number += 1

        return b"".join(reads)

    def cache_path(self, path: str, chunk_number: int):
        file = self.plex.cache_path(path)
        filename = f"{file.stem}-{self.chunk_size}-{chunk_number}{file.suffix}"
        cache_path = file.parent / filename

        if not cache_path.exists():
            base_offset = self.base_offset(chunk_number)

            with measure_speed(cache_path):
                self.plex.download_part(path, cache_path,
                                        offset=base_offset, size=self.chunk_size)

        return cache_path

    def base_offset(self, chunk_number: int):
        """ return absolute offset where chunk numner starts """
        return self.chunk_size * chunk_number

    def chunk_number(self, offset: int):
        """ return chunk number where the absolute offset would be """
        return offset // self.chunk_size

    def chunk_offset(self, offset: int):
        """ return relative offset in chunk for absolute offset """
        chunk_number = self.chunk_number(offset)
        base_offset = self.base_offset(chunk_number)
        return offset - base_offset
