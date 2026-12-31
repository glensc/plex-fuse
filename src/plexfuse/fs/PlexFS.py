import errno
from functools import cache, cached_property
from pathlib import Path

import fuse

from plexfuse.control.Control import Control
from plexfuse.control.ControlListener import ControlListener
from plexfuse.fs.FsOptions import FsOptions
from plexfuse.fs.plex_errno import plex_errno
from plexfuse.fs.PlexDirectory import PlexDirectory
from plexfuse.fs.PlexFile import PlexFile
from plexfuse.fs.RefCountedDict import RefCountedDict
from plexfuse.fs.retry import retry
from plexfuse.normalize import normalize
from plexfuse.plex.Monitor import Monitor
from plexfuse.plex.PlexApi import PlexApi
from plexfuse.sentry import sentry
from plexfuse.TimeoutLock import TimeoutLock
from plexfuse.vfs.entry.DirEntry import DirEntry
from plexfuse.vfs.PlexVFS import PlexVFS


class PlexFS(fuse.Fuse):
    control: ControlListener | None
    monitor: Monitor | None

    def __init__(self, *args, **kw):
        super().__init__(*args, **kw)
        self.options = FsOptions()
        self.control = None
        self.monitor = None
        self.file_map = RefCountedDict()
        self.iolock = TimeoutLock(300)

    @cached_property
    def plex(self):
        return PlexApi()

    @cached_property
    def vfs(self):
        return PlexVFS(self.plex, self.options.control_path)

    def fsinit(self):
        # "cache_path" property doesn't get always initialized from options:
        # https://github.com/libfuse/python-fuse/issues/61#issuecomment-1902472620
        cache_path = self.options.cache_path if self.options.cache_path else PlexApi.CACHE_PATH
        PlexApi.CACHE_PATH = Path(cache_path).absolute()
        PlexApi.HTTP_CACHE = self.options.http_cache
        print(f"fsinit: CACHE_PATH={PlexApi.CACHE_PATH}")
        print(f"fsinit: HTTP_CACHE={PlexApi.HTTP_CACHE}")
        print(f"fsinit: control_path={self.options.control_path}")
        print(f"fsinit: listen_events={self.options.listen_events}")
        print(f"fsinit: sentry_dsn={self.options.sentry_dsn}")
        if self.options.sentry_dsn:
            sentry(self.options.sentry_dsn)
        if self.options.control_path:
            control = Control(self.plex, self, self.vfs)
            self.control = ControlListener(self.options.control_path, control).start()
        if self.options.listen_events:
            self.monitor = Monitor(self.plex).start()

    def fsdestroy(self):
        if self.control:
            self.control.stop()

        if self.monitor:
            self.monitor.stop()

    @cache
    @plex_errno
    def getattr(self, path: str):
        path = normalize(path, is_path=True)
        item = self.vfs[path]

        if isinstance(item, DirEntry):
            return PlexDirectory(st_nlink=2 + len(item))

        return PlexFile(st_size=item.size, **item.attr)

    @cache
    @plex_errno
    def readlink(self, path: str):
        path = normalize(path, is_path=True)
        item = self.vfs[path]

        if not hasattr(item, "link"):
            return -errno.EINVAL

        link = item.link
        if link is None:
            print(f"ERROR: readlink: value for {path} is None")
            return -errno.EINVAL

        return link

    @plex_errno
    @cache
    def readdir(self, path: str, offset: int):
        path = normalize(path, is_path=True)
        return list(self._readdir(path))

    # CacheControl discovers these hooks on the outer wrapper.
    readdir.cache_clear = readdir.__wrapped__.cache_clear
    readdir.cache_info = readdir.__wrapped__.cache_info

    def _readdir(self, path: str):
        it = self.vfs[path]
        for r in [".", ".."]:
            yield fuse.Direntry(r)

        for r in it:
            yield fuse.Direntry(r)

    @plex_errno
    @retry(retries=5, delay=1, errno=errno.EIO)
    def read(self, path, size, offset):
        path = normalize(path, is_path=True)
        with self.iolock:
            entry = self.file_map[path]

            return entry.read(offset, size)

    def release(self, path, flags):
        path = normalize(path, is_path=True)
        with self.iolock:
            try:
                del self.file_map[path]
            except KeyError as e:
                print(f"ERROR: release({path}): {e}")
                return -errno.EINVAL

            return 0

    @plex_errno
    def open(self, path, flags):
        path = normalize(path, is_path=True)
        with self.iolock:
            entry = self.vfs[path]

            if isinstance(entry, DirEntry):
                return -errno.EISDIR

            self.file_map[path] = entry
            print(f"Opened: {path}: {entry}")

            return 0
