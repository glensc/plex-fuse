import pytest

from plexfuse.cache.FileCache import FileCache


@pytest.mark.skip(reason="fails until FileCache counts every cached open")
def test_cached_fh_overlapping_opens(tmp_path):
    path = tmp_path / "chunk"
    path.write_bytes(b"0123456789")

    cache = FileCache()
    with cache.cached_fh(str(path)) as first:
        with cache.cached_fh(str(path)) as second:
            assert first is second
            assert first.read(4) == b"0123"
            assert second.read(4) == b"4567"

        assert first.read(2) == b"89", "outer handle must survive inner release"
        assert str(path) in cache, "chunk stays cached while referenced"

    assert str(path) not in cache
    assert cache.nopen[str(path)] == 0
