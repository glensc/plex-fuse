from collections import UserDict, defaultdict


class RefCountedDict(UserDict):
    """Reference-counted mapping.

    Every assignment increments the reference count of its key. Assigning a
    different value to a key that is already present replaces the stored value
    while keeping the reference count: a cache reload legitimately creates a
    new object for a path that is still open, so a replacement is not an error.
    Deleting a key releases one reference, and the key is removed when its
    last reference is released.
    """

    def __init__(self):
        super().__init__()
        self.refcount = defaultdict(int)

    def __setitem__(self, key, value):
        self.refcount[key] += 1
        super().__setitem__(key, value)

    def __delitem__(self, key):
        self.refcount[key] -= 1
        if self.refcount[key] <= 0:
            super().__delitem__(key)
