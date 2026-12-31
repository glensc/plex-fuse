# AGENTS.md

Plex FUSE filesystem (`plexfuse`): mounts a Plex Media Server as a read-only FUSE filesystem.

## Setup

- Use Python 3.11 (`pyproject.toml` allows 3.11+; CI uses 3.11).
- Create a standard venv and install the checkout as editable:
  ```sh
  python3.11 -m venv .venv
  source .venv/bin/activate
  python -m pip install -e .
  ```
  Activate the venv in each new shell before running the commands below.
- `fuse-python` needs system FUSE headers (`libfuse-dev`); `Dockerfile.debian` shows how its wheel is built. macOS needs macFUSE or fuse-t.
- `Pipfile`, `Pipfile.lock`, and `.envrc` are developer conveniences; CI installs from `Pipfile` with Pipenv, but agents should use the venv workflow.

## Commands

- Run from a checkout: `python -m plexfuse <mountpoint> -f` (foreground; the editable install makes `src/` importable).
- Installed entrypoint: `plex-fuse <mountpoint> -f`; unmount with `fusermount -u <mountpoint>` (or `umount` on macOS).
- Plex credentials come from `~/.config/plexapi/config.ini` (`[auth] server_baseurl=...`, `server_token=...`); `contrib/plexfuse.sh` documents per-host `PLEXAPI_AUTH_*` overrides.
- Mount options are passed with `-o`: `cache_path=PATH`, `http_cache`, `listen_events`, `control_path=PATH`, `sentry_dsn=DSN`. They are registered in `src/plexfuse/fs/main.py`.
- CI runs linting with Ruff (`.github/workflows/lint.yml`). Local hooks are also defined in `.pre-commit-config.yaml` (isort, flake8, flynt, pyupgrade, whitespace/EOF checks). Note that the checked-in baseline trips flake8 E501 (79-char default), so do not reformat unrelated lines just to clear it.

## Tests

- Tests are plain pytest functions with no pytest config. `pytest` is not a declared dependency; install it in the venv with `python -m pip install pytest`.
- CI (`.github/workflows/test.yml`) only installs dependencies; it never executes pytest. A green test job does not mean tests ran.
- Run offline unit tests by ignoring server-dependent and manual harness tests:
  `python -m pytest tests --ignore=tests/test_chunk_read.py --ignore=tests/test_file_copy.py --ignore=tests/test_file_copy_partial.py --ignore=tests/test_socket_control.py`.
- Tests that need a live Plex server and its fixed media fixtures: `test_chunk_read.py` (hard-coded part key `/library/parts/38908/...`), `test_file_copy.py`, and `test_file_copy_partial.py` (`/library/metadata/1`, file `1.webm`).
- Do not run `tests/test_socket_control.py` as a normal test: it is a manual control-socket harness that idles for ~1000 seconds and must be interrupted.

## Architecture

- Entrypoint: `plexfuse.fs.main:main` creates `PlexFS` (`src/plexfuse/fs/PlexFS.py`), which implements FUSE `getattr/readlink/readdir/read/open/release` and initializes global cache settings in `fsinit`.
- Path resolution lives in `src/plexfuse/vfs/PlexVFS.py` and dispatches by path depth. Layout: `/<section-type>/<library>/<title>/<file>` for movies; `/show/<library>/<show>/<season>/<episode>/<file>` for episodes. Subtitle files (`.srt`, `.vtt`), `.plexmatch` files, and root `/control.sock` (when configured) are resolved alongside media. `src/plexfuse/vfs/entry/` supplies per-entry size, attrs, and symlink targets.
- `src/plexfuse/plex/PlexApi.py` wraps `plexapi`, resolves library items, and downloads media with HTTP Range requests. Default chunk size is 16 MiB.
- Cache layout: `$cache_path/<machineIdentifier>/<CACHE_VERSION>/...`; chunks are named `<stem>-<chunk_size>-<chunk_number><suffix>`. `cache_path` defaults to `./cache` and is overridden by `-o cache_path`.
- `PlexApi.CACHE_PATH` and `PlexApi.HTTP_CACHE` are class attributes mutated by `PlexFS.fsinit()`; code constructing `PlexApi` shares that global state.
- `PlexFS.read` failures return negative errno values (`-errno.EIO` after retries are exhausted); `plex_errno` maps other exceptions to a negative errno instead of letting FUSE interpret a positive value as bytes read.
- VFS lookup keys use NFC. `normalize()` (`src/plexfuse/normalize.py`) replaces `/` with `∕` in display names. `getattr` normalizes paths with `is_path=True` to preserve separators and returns `-errno.ENOENT` for missing paths.
- `readdir` looks up paths without normalization, so an NFD path can miss an NFC key. `_readdir` yields `.` and `..` before catching a VFS `KeyError`, so a missing path lists the same two entries as an empty directory.
- `FileEntry.get_size` raises `FileNotFoundError` for `exists=False` and uses a known size (including zero) for `exists=True`. If existence or size is unknown, it reloads the item once with `checkFiles=True` and matches the part by key. A missing key or nonexistent refreshed part raises `FileNotFoundError`.
- `getattr`/`readlink`/`readdir` and VFS entries are memoized. PMS changes stay invisible until the control-socket command `reload` (or remount); `status` reports cache info. `listen_events` currently only logs events and does not invalidate caches.
- Packages are explicitly enumerated in `pyproject.toml`; add any new `plexfuse.*` subpackage to `[tool.setuptools].packages` or it will not be installed.
