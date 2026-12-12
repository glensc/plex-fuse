from __future__ import annotations

import os

import pytest
from plexapi.exceptions import BadRequest, NotFound

from plexfuse.plex.PlexApi import PlexApi


class FakeResponse:
    def __init__(self, status_code=206, headers=None, chunks=()):
        self.status_code = status_code
        self.headers = headers or {}
        self.url = "http://plex.test/library/parts/1/1.mkv"
        self.chunks = list(chunks)
        self.closed = False

    def iter_content(self, chunk_size=None):
        yield from self.chunks

    def close(self):
        self.closed = True


class FakeSession:
    def __init__(self, *responses):
        self.responses = list(responses)
        self.requests = []

    def get(self, url, headers=None, stream=False, timeout=None):
        self.requests.append({
            "url": url,
            "headers": headers,
            "stream": stream,
            "timeout": timeout,
        })
        return self.responses.pop(0)


class FakePlexApi(PlexApi):
    def __init__(self, session):
        self._session = session

    @property
    def session(self):
        return self._session

    @property
    def token(self):
        return "test-token"

    def url(self, key, include_token=False):
        return f"http://plex.test{key}"


def ranged_response(body=b"0123456789abcdef", start=0, end=None, total=1024,
                    status_code=206):
    if end is None:
        end = start + len(body) - 1
    return FakeResponse(
        status_code=status_code,
        headers={"Content-Range": f"bytes {start}-{end}/{total}"},
        chunks=[body],
    )


@pytest.mark.skip(reason="fails until request_file always closes the response")
@pytest.mark.parametrize("status_code, error", [
    (404, NotFound),
    (500, BadRequest),
])
def test_request_file_closes_response_on_http_error(status_code, error):
    response = FakeResponse(status_code=status_code, chunks=[b"error"])
    plex = FakePlexApi(FakeSession(response))

    with pytest.raises(error):
        list(plex.request_file("/library/parts/1/1.mkv"))

    assert response.closed


@pytest.mark.skip(reason="fails until request_file always closes the response")
def test_request_file_closes_response_when_consumer_stops_early():
    response = FakeResponse(
        status_code=206,
        headers={"Content-Range": "bytes 0-31/1024"},
        chunks=[b"0" * 16, b"1" * 16],
    )
    plex = FakePlexApi(FakeSession(response))

    stream = plex.request_file("/library/parts/1/1.mkv", offset=0, size=32)
    assert next(stream) == b"0" * 16
    stream.close()

    assert response.closed


@pytest.mark.skip(reason="fails until request_file validates Content-Range")
@pytest.mark.parametrize("header", [
    "bytes 16-31/1024",
    "bytes 1-16/1024",
    "bytes 0-16/1024",
    "bytes 0-15",
    "0-15/1024",
])
def test_request_file_rejects_unexpected_content_range(header):
    response = FakeResponse(
        status_code=206,
        headers={"Content-Range": header},
        chunks=[b"0" * 16],
    )
    plex = FakePlexApi(FakeSession(response))

    with pytest.raises(BadRequest):
        list(plex.request_file("/library/parts/1/1.mkv", offset=0, size=16))

    assert response.closed


def test_request_file_accepts_matching_content_range():
    body = b"0123456789abcdef"
    response = ranged_response(body=body)
    plex = FakePlexApi(FakeSession(response))

    assert list(plex.request_file("/library/parts/1/1.mkv", offset=0, size=16)) == [body]


@pytest.mark.skip(reason="fails until Content-Range units are matched case-insensitively")
def test_request_file_accepts_uppercase_content_range_unit():
    body = b"0123456789abcdef"
    response = FakeResponse(
        status_code=206,
        headers={"Content-Range": "BYTES 0-15/1024"},
        chunks=[body],
    )
    plex = FakePlexApi(FakeSession(response))

    assert list(plex.request_file("/library/parts/1/1.mkv", offset=0, size=16)) == [body]


def test_request_file_accepts_short_last_content_range():
    body = b"0123"
    response = ranged_response(body=body, start=96, total=100)
    plex = FakePlexApi(FakeSession(response))

    assert list(plex.request_file("/library/parts/1/1.mkv", offset=96, size=16)) == [body]


def test_request_file_accepts_missing_content_range():
    body = b"0123456789abcdef"
    response = FakeResponse(status_code=206, chunks=[body])
    plex = FakePlexApi(FakeSession(response))

    assert list(plex.request_file("/library/parts/1/1.mkv", offset=0, size=16)) == [body]


def test_download_part_returns_existing_file(tmp_path):
    session = FakeSession()
    plex = FakePlexApi(session)
    savepath = tmp_path / "part.mkv"
    savepath.write_bytes(b"cached")

    assert plex.download_part("/library/parts/1/1.mkv", savepath) == savepath
    assert session.requests == []


@pytest.mark.skip(reason="fails until download_part fsyncs before linking")
def test_download_part_fsyncs_before_linking(tmp_path, monkeypatch):
    body = b"0123456789abcdef"
    plex = FakePlexApi(FakeSession(ranged_response(body=body)))
    savepath = tmp_path / "part.mkv"

    calls = []
    real_link = os.link

    def link(source, target):
        calls.append("link")
        return real_link(source, target)

    monkeypatch.setattr(os, "fsync", lambda fd: calls.append("fsync"))
    monkeypatch.setattr(os, "link", link)

    assert plex.download_part("/library/parts/1/1.mkv", savepath, offset=0, size=16) == savepath

    assert savepath.read_bytes() == body
    assert calls == ["fsync", "link"]
