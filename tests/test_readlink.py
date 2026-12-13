import errno
import pytest
from plexfuse.fs.PlexFS import PlexFS
from plexfuse.vfs.entry.DirEntry import DirEntry
from plexfuse.vfs.entry.FileEntry import FileEntry


class DummyItem:
    def reload(self, checkFiles=False):
        pass

    def iterParts(self):
        return [DummyPart()]


class DummyPart:
    key = "/file"
    size = 0
    exists = True


class DummyPlayable:
    item = DummyItem()
    timestamps = {}


class DummyVFS:
    def __getitem__(self, path):
        if path == "/dir":
            return DirEntry({})
        if path == "/file":
            return FileEntry(DummyPart(), DummyPlayable(), None)
        raise KeyError(path)


class MockPlexFS(PlexFS):
    def __init__(self):
        self.options = type("Opts", (), {"cache_path": None, "http_cache": False, "control_path": None, "listen_events": False, "sentry_dsn": None})()
        self.file_map = {}

    @property
    def vfs(self):
        return DummyVFS()


def test_readlink_non_symlink():
    fs = MockPlexFS()
    # /dir is a DirEntry, not a SymlinkEntry (does not have .link)
    res = fs.readlink("/dir")
    assert res == -errno.EINVAL

    # /file is a FileEntry, not a SymlinkEntry
    res2 = fs.readlink("/file")
    assert res2 == -errno.EINVAL


def test_readlink_missing():
    fs = MockPlexFS()
    res = fs.readlink("/missing")
    assert res == -errno.ENOENT
