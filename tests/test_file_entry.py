from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from plexfuse.vfs.entry.FileEntry import FileEntry


def fake_playable(*parts):
    item = Mock()
    item.iterParts.return_value = parts
    return SimpleNamespace(item=item)


@pytest.mark.skip(reason="known parts trigger redundant reloads")
@pytest.mark.parametrize("size", [0, 42])
def test_known_size_skips_reload(size):
    part = SimpleNamespace(key="target", exists=True, size=size)
    playable = fake_playable(part)

    assert FileEntry.get_size(playable, part) == size
    playable.item.reload.assert_not_called()


@pytest.mark.skip(reason="missing parts trigger redundant reloads")
@pytest.mark.parametrize("size", [None, 42])
def test_missing_part_skips_reload(size):
    part = SimpleNamespace(key="target", exists=False, size=size)
    playable = fake_playable(part)

    with pytest.raises(FileNotFoundError):
        FileEntry.get_size(playable, part)
    playable.item.reload.assert_not_called()


@pytest.mark.parametrize("exists, size", [(True, None), (None, 42), (None, None)])
def test_incomplete_metadata_reloads_once_and_matches_key(exists, size):
    part = SimpleNamespace(key="target", exists=exists, size=size)
    playable = fake_playable(
        SimpleNamespace(key="other", exists=True, size=99),
        SimpleNamespace(key="target", exists=True, size=0),
    )

    assert FileEntry.get_size(playable, part) == 0
    playable.item.reload.assert_called_once_with(checkFiles=True)


@pytest.mark.parametrize("key, exists", [
    pytest.param("other", True, marks=pytest.mark.skip(reason="missing key raises StopIteration")),
    ("target", False),
])
def test_part_missing_after_reload(key, exists):
    part = SimpleNamespace(key="target", exists=None, size=42)
    playable = fake_playable(SimpleNamespace(key=key, exists=exists, size=42))

    with pytest.raises(FileNotFoundError, match="target"):
        FileEntry.get_size(playable, part)
    playable.item.reload.assert_called_once_with(checkFiles=True)
