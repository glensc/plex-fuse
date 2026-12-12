import errno

from plexfuse.fs.plex_errno import plex_errno


def test_plex_errno_file_not_found():
    @plex_errno
    def faulty():
        raise FileNotFoundError("missing file")

    assert faulty() == -errno.ENOENT
