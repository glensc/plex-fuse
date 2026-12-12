from plexfuse.fs.RefCountedDict import RefCountedDict


def test_file():
    d = RefCountedDict()

    d["key1"] = "value1"
    assert "key1" in d, "set value and it's there"
    assert d["key1"] == "value1"

    d["key1"] = "value1"
    assert "key1" in d, "set value again with same value increases refcount"
    assert d["key1"] == "value1"

    d["key1"] = "value2"
    assert "key1" in d, "setting a different value replaces the stored value"
    assert d["key1"] == "value2"
    assert d.refcount["key1"] == 3

    del d["key1"]
    assert "key1" in d, "deleting will keep last value if refcount>0"
    assert d["key1"] == "value2"

    del d["key1"]
    assert "key1" in d, "deleting will keep last value if refcount>0"
    assert d["key1"] == "value2"

    del d["key1"]
    assert "key1" not in d, "deleting last reference deletes key"


def test_reuse_after_last_reference():
    d = RefCountedDict()

    d["key1"] = "value1"
    del d["key1"]
    d["key1"] = "value2"

    assert d["key1"] == "value2"
    assert d.refcount["key1"] == 1


def test_replace_value_with_open_references():
    d = RefCountedDict()

    first = object()
    second = object()
    d["key1"] = first
    d["key1"] = second

    assert d["key1"] is second, "the newest value replaces the stored one"
    assert d.refcount["key1"] == 2, "replacement keeps the reference count"

    del d["key1"]
    assert "key1" in d, "key remains while a reference is open"
    assert d["key1"] is second

    del d["key1"]
    assert "key1" not in d, "last release removes the key"
