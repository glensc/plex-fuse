from contextlib import AbstractContextManager
from threading import Lock, local


class TimeoutLock(AbstractContextManager):
    def __init__(self, timeout: float = -1):
        self.lock = Lock()
        self.timeout = timeout
        # Acquisition state is per thread: a timed-out acquire in one thread
        # must not change whether another thread owns the lock.
        self._local = local()

    def _held(self) -> int:
        return getattr(self._local, "held", 0)

    def acquire(self):
        acquired = self.lock.acquire(timeout=self.timeout)
        if acquired:
            self._local.held = self._held() + 1
        return acquired

    def release(self):
        held = self._held()
        if held == 0:
            raise RuntimeError("Lock is not held by this thread")
        self._local.held = held - 1
        self.lock.release()

    def __enter__(self):
        if not self.acquire():
            raise RuntimeError(
                f"Unable to acquire lock in {self.timeout} seconds"
            )
        return self

    def __exit__(self, __exc_type, __exc_value, __traceback):
        self.release()
