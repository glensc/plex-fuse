import errno

from plexapi.exceptions import BadRequest

from plexfuse.fs.retry import retry


def test_retry_returns_negative_errno_after_exhaustion():
    attempts = []

    @retry(retries=2, delay=0, errno=errno.EIO)
    def read(path):
        attempts.append(path)
        raise BadRequest("range request failed")

    assert read("/movie.mkv") == -errno.EIO
    assert len(attempts) == 3, "one attempt followed by two retries"


def test_retry_returns_negative_errno_without_retries():
    attempts = []

    @retry(retries=0, delay=0, errno=errno.EIO)
    def read(path):
        attempts.append(path)
        raise BadRequest("range request failed")

    assert read("/movie.mkv") == -errno.EIO
    assert len(attempts) == 1
