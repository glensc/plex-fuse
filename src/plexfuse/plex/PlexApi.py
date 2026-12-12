from __future__ import annotations

import os
import re
from functools import cached_property
from os import makedirs
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import TYPE_CHECKING

from plexapi.exceptions import BadRequest, NotFound
from plexapi.server import PlexServer

from plexfuse.cache.HttpCache import HttpCache
from plexfuse.vfs.entry.LibraryEntry import LibraryEntry
from plexfuse.vfs.entry.MovieEntry import MovieEntry
from plexfuse.vfs.entry.SectionEntry import SectionEntry

if TYPE_CHECKING:
    from plexapi.video import Show


class PlexApi:
    CACHE_PATH = Path("cache")
    CACHE_VERSION = str(2)
    CHUNK_SIZE = 1024 * 1024 * 16
    HTTP_CACHE = False
    PLEX_TIMEOUT = 30
    PLEX_READ_TIMEOUT = 10

    @cached_property
    def server(self):
        session = None
        if self.HTTP_CACHE:
            http_cache = HttpCache(self.CACHE_PATH / "http_cache")
            session = http_cache.session

        return PlexServer(session=session, timeout=self.PLEX_TIMEOUT)

    @property
    def session(self):
        return self.server._session

    @property
    def token(self):
        return self.server._token

    @cached_property
    def library(self):
        return LibraryEntry(self.server.library)

    @property
    def section_types(self) -> list[str]:
        return list(self.library.section_types)

    def sections_by_type(self, type: str) -> list[SectionEntry] | None:
        try:
            return self.library.sections_by_type[type]
        except KeyError:
            return None

    def section_by_title(self, title: str) -> SectionEntry | None:
        try:
            return self.library.section_by_title[title]
        except KeyError:
            return None

    def library_items(self, library: str):
        try:
            return self.library.section_by_title[library].items
        except KeyError:
            return None

    def library_item(self, library: str, title: str):
        try:
            return self.library.section_by_title[library].items_by_title[title]
        except KeyError:
            return None

    def all_seasons(self, library):
        try:
            return self.library.section_by_title[library].seasons
        except KeyError:
            return None

    def all_episodes(self, library):
        try:
            return self.library.section_by_title[library].episodes
        except KeyError:
            return None

    def show_seasons(self, library: str, title: str):
        show: Show = self.library_item(library, title)
        if not show:
            return None
        seasons = self.all_seasons(library)
        if seasons is None:
            return None
        result = [season for season in seasons
                  if season.item.parentRatingKey == show.item.ratingKey]
        result.append(".plexmatch")
        return result

    def season_episodes(self, library: str, show_title: str, season_name: str):
        seasons = self.show_seasons(library, show_title)
        if seasons is None:
            return None
        try:
            rating_key = [m.item.ratingKey
                          for m in seasons
                          if m.title == season_name][0]
        except IndexError:
            return None

        episodes = self.all_episodes(library)
        if episodes is None:
            return None

        return [m for m in episodes if m.item.parentRatingKey == rating_key]

    def movie_files(self, library: str, title: str):
        movie = self.library_item(library, title)
        if movie is None:
            return None
        files = self.media_part_names(movie)
        subs = movie.subtitles
        if subs:
            files.extend(subs.keys())
        return files

    def episode_files(self, library: str, show_title: str, season_name: str, episode_title: str):
        episode = self.show_episode(library, show_title, season_name, episode_title)
        if not episode:
            return None
        files = self.media_part_names(episode)
        subs = episode.subtitles
        if subs:
            files.extend(subs.keys())
        return files

    def movie_part(self, library: str, title: str, part_name: str):
        movie = self.library_item(library, title)
        if movie is None:
            return None

        part = self.media_parts_by_name(movie, part_name)
        if part is None:
            return None

        return part, movie

    def episode_part(self, library: str, show_title: str, season_name: str, episode_title: str, part_name: str):
        episode = self.show_episode(library, show_title, season_name, episode_title)
        if not episode:
            return None
        part = self.media_parts_by_name(episode, part_name)
        return part, episode

    def show_episode(self, library: str, show_title: str, season_name: str, episode_title: str):
        show: Show = self.library_item(library, show_title)
        if not show:
            return None

        episodes = self.season_episodes(library, show_title, season_name)
        if episodes is None:
            return None
        try:
            return [episode for episode in episodes if episode.title == episode_title][0]
        except IndexError:
            return None

    def media_part_names(self, media: MovieEntry):
        return list(self._media_part_names(media))

    @staticmethod
    def _media_part_names(media: MovieEntry):
        yield from media.media_parts.keys()
        if media.item.type == "movie":
            yield ".plexmatch"

    @staticmethod
    def media_parts_by_name(media: MovieEntry, filename: str):
        try:
            return media.media_parts[filename]
        except KeyError:
            return None

    def url(self, key: str, include_token=False):
        return self.server.url(key, includeToken=include_token)

    def fetch_item(self, key: str):
        return self.library.library.fetchItem(key)

    def cache_path(self, path: str):
        """Return cache path of item consisting machine uuid and a path"""
        return \
            self.CACHE_PATH \
            / self.server.machineIdentifier \
            / self.CACHE_VERSION \
            / path.lstrip("/")

    def request_file(self, key: str, size=None, offset=None):
        url = self.url(key)
        headers = {"X-Plex-Token": self.token}
        accepted_status = (200, 201, 204)
        requested_range = None
        # https://developer.mozilla.org/en-US/docs/Web/HTTP/Headers/Range
        if offset is not None:
            if size is not None:
                end = offset + size - 1
                headers["Range"] = f"bytes={offset}-{end}"
                requested_range = (offset, end)
            else:
                headers["Range"] = f"bytes={offset}-"
                requested_range = (offset, None)
            accepted_status = (206,)
        elif size is not None:
            raise BadRequest("size not supported without offset")

        response = self.session.get(url, headers=headers, stream=True, timeout=self.PLEX_READ_TIMEOUT)
        try:
            if response.status_code not in accepted_status:
                if response.status_code == 404:
                    raise NotFound(response.url)
                raise BadRequest(f"({response.status_code}): {response.url}")

            self._validate_content_range(response, requested_range)

            yield from response.iter_content(chunk_size=self.CHUNK_SIZE)
        finally:
            response.close()

    @staticmethod
    def _validate_content_range(response, requested_range):
        if requested_range is None:
            return

        header = response.headers.get("Content-Range")
        if header is None:
            return

        match = re.fullmatch(r"bytes (\d+)-(\d+)/(\d+|\*)", header.strip(), re.IGNORECASE)
        if match is None:
            raise BadRequest(f"Invalid Content-Range '{header}': {response.url}")

        start, end = int(match.group(1)), int(match.group(2))
        expected_start, expected_end = requested_range
        if start != expected_start or end < start:
            raise BadRequest(f"Unexpected Content-Range '{header}': {response.url}")
        if expected_end is not None and end > expected_end:
            raise BadRequest(f"Unexpected Content-Range '{header}': {response.url}")

        total = match.group(3)
        if total != "*" and end >= int(total):
            raise BadRequest(f"Unexpected Content-Range '{header}': {response.url}")

    def download_part(self, key: str, savepath: Path, size=None, offset=None):
        if savepath.exists():
            return savepath

        content = self.request_file(key, size, offset)
        makedirs(savepath.parent, exist_ok=True)
        with NamedTemporaryFile(dir=savepath.parent, prefix=f"{savepath.stem}.") as handle:
            for chunk in content:
                handle.write(chunk)
            handle.flush()
            os.fsync(handle.fileno())
            os.link(handle.name, savepath)

        return savepath
