"""Conservative, portable distribution of the paper workflow's Vault files."""

from __future__ import annotations

from collections.abc import Callable
from contextlib import contextmanager
import difflib
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import stat
import tempfile

from .resources import VERSION, resource_text


_MANIFEST = ".paper-flow/manifest.json"
_TEMPLATE = "Templates/文献精读模板.md"
SHARED = ".agents/skills"
ENTRIES = {"paper-note": "agent-entry", "paper-one-pager": "one-pager-entry"}
# Only these exact directories can be aliases. Never link a whole client's skills root.
PROJECT_LINKS = {"claude": ".claude/skills"}
USER_LINKS = {**PROJECT_LINKS, "antigravity": ".gemini/config/skills"}
TARGETS = ("all", "agents", "codex", "antigravity", "claude")


class SyncError(Exception):
    """An unsafe or invalid sync request."""


def _aliases(target: str, clients: dict[str, str]) -> dict[str, str]:
    if target not in TARGETS:
        raise SyncError(f"Unknown sync target: {target}")
    return {
        f"{directory}/{skill}": f"{SHARED}/{skill}"
        for client, directory in clients.items() if target in ("all", client)
        for skill in ENTRIES
    }


def _entries(render: Callable[[str], bytes]) -> dict[str, bytes]:
    return {f"{SHARED}/{skill}/SKILL.md": render(resource) for skill, resource in ENTRIES.items()}


def _canonical(data: bytes) -> bytes:
    return data.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n").encode("utf-8")


def _digest(data: bytes) -> str:
    # Hash logical text so CRLF conversion during cross-device sync is harmless.
    return hashlib.sha256(_canonical(data)).hexdigest()


def _is_link(path: Path) -> bool:
    # Path.is_junction() is unavailable on the supported Python 3.11.
    try:
        info = path.lstat()
    except FileNotFoundError:
        return False
    return (stat.S_ISLNK(info.st_mode) or
            (os.name == "nt" and info.st_reparse_tag == stat.IO_REPARSE_TAG_MOUNT_POINT))


def _path(root: Path, relative: str) -> Path:
    parts = PurePosixPath(relative).parts
    if not parts or PurePosixPath(relative).is_absolute() or any(p in {".", ".."} or ":" in p or "\\" in p for p in parts):
        raise SyncError(f"Unsafe managed path: {relative}")
    current = root
    for part in parts:
        current = current / part
        if _is_link(current):
            raise SyncError(f"Refusing a symlink or junction: {relative}")
        if not current.resolve().is_relative_to(root):
            raise SyncError(f"Path leaves the Vault: {relative}")
    return current


def _read(path: Path) -> bytes | None:
    try:
        return path.read_bytes()
    except FileNotFoundError:
        return None


def _alias_path(root: Path, alias: str) -> Path:
    directory, name = alias.rsplit("/", 1)
    return _path(root, directory) / name


def _linked(root: Path, alias: str, source: str) -> bool:
    """Accept only a direct reference to the designated skill, never a chain."""
    path = _alias_path(root, alias)
    if not _is_link(path):
        return False
    target = os.readlink(path)
    if os.name == "nt":
        target = target.removeprefix("\\\\?\\")
    if Path(os.path.abspath(path.parent / target)) != _path(root, source) or path.resolve() != root / source:
        raise SyncError(f"CONFLICT {alias}: link points elsewhere; preserved.")
    return True


def _alias_state(root: Path, alias: str, source: str, record: dict) -> str:
    if _linked(root, alias, source):
        return "LINKED"
    path = _path(root, alias)
    if not path.exists():
        return "LINK"
    if not path.is_dir():
        raise SyncError(f"CONFLICT {alias}: expected a skill directory; preserved.")
    entry = _path(root, f"{alias}/SKILL.md")
    if (set(path.iterdir()) != {entry} or not entry.is_file()
            or _digest(entry.read_bytes()) not in (record.get("sha256"), record.get("pending_sha256"))):
        raise SyncError(f"CONFLICT {alias}: unmanaged, edited or additional content; preserved.")
    return "MIGRATE"


def _make_link(source: Path, staged: Path, parent: Path) -> None:
    if os.name == "nt":
        # NTFS directory junctions work without Developer Mode or symlink privileges.
        import _winapi
        _winapi.CreateJunction(str(source), str(staged))
    else:
        staged.symlink_to(os.path.relpath(source, parent), target_is_directory=True)


def _install_link(root: Path, alias: str, source: str, state: str, record: dict) -> None:
    path = _alias_path(root, alias)
    path.parent.mkdir(parents=True, exist_ok=True)
    managed = _path(root, ".paper-flow")
    # Stage outside skill discovery. If link creation fails, the old entry stays live.
    with tempfile.TemporaryDirectory(dir=managed, prefix="link-") as tmp:
        staged = Path(tmp) / path.name
        _make_link(_path(root, source), staged, path.parent)
        if _alias_state(root, alias, source, record) != state:
            raise SyncError(f"File changed during sync; preserved: {alias}")
        backup = None
        if state == "MIGRATE":
            client = PurePosixPath(alias).parts[0].lstrip(".")
            saved = Path(tempfile.mkdtemp(dir=managed, prefix=f"previous-skill-{client}-"))
            backup = saved / path.name
            _path(root, alias).rename(backup)
        try:
            staged.rename(path)
        except OSError:
            if backup is not None and not os.path.lexists(path):
                backup.rename(path)
            raise
        if backup is not None:
            print(f"BACKUP {alias} -> {backup}")


def _manifest(root: Path, manifest_name: str, managed: set[str], aliases: dict[str, str]) -> dict:
    raw = _read(_path(root, manifest_name))
    if raw is None:
        return {"schema_version": 1, "files": {}}
    try:
        manifest = json.loads(raw.decode("utf-8"))
        if not isinstance(manifest, dict) or manifest.get("schema_version") != 1 or not isinstance(manifest.get("files"), dict):
            raise ValueError("unsupported manifest schema")
        for name, record in manifest["files"].items():
            if name not in managed or not isinstance(record, dict):
                raise ValueError("unknown managed file or invalid record")
            # Retry after interruption between installing a link and retiring its old hash.
            directory = name.removesuffix("/SKILL.md")
            if directory not in aliases or not _linked(root, directory, aliases[directory]):
                _path(root, name)
            for field in ("sha256", "pending_sha256"):
                value = record.get(field)
                if value is not None and (not isinstance(value, str) or len(value) != 64 or any(c not in "0123456789abcdef" for c in value)):
                    raise ValueError(f"invalid {field}")
            if not record.get("sha256") and not record.get("pending_sha256"):
                raise ValueError("record has no ownership hash")
        return manifest
    except (ValueError, UnicodeError) as exc:
        raise SyncError(f"Invalid {manifest_name}: {exc}") from exc


def _json_bytes(value: dict) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")


def _replace(root: Path, relative: str, content: bytes, expected: bytes | None) -> None:
    """Publish a complete file, rechecking external edits immediately before replace."""
    path = _path(root, relative)
    path.parent.mkdir(parents=True, exist_ok=True)
    path = _path(root, relative)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(prefix=".paper-flow-", suffix=".tmp", dir=path.parent, delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        path = _path(root, relative)
        if _read(path) != expected:
            raise SyncError(f"File changed during sync; preserved: {relative}. Run sync again.")
        os.replace(temporary, path)
        temporary = None
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


@contextmanager
def _lock(root: Path, lock_name: str = ".paper-flow/sync.lock"):
    """OS locks release after a crash; a persistent lock file needs no stale cleanup."""
    path = _path(root, lock_name)
    path.parent.mkdir(parents=True, exist_ok=True)
    path = _path(root, lock_name)
    with path.open("a+b") as stream:
        acquired = False
        try:
            try:
                if os.name == "nt":
                    import msvcrt

                    stream.seek(0)
                    msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl

                    fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                acquired = True
            except OSError as exc:
                raise SyncError("Another sync is running for this Vault; retry when it finishes.") from exc
            yield
        finally:
            if acquired:
                if os.name == "nt":
                    import msvcrt

                    stream.seek(0)
                    msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    import fcntl

                    fcntl.flock(stream.fileno(), fcntl.LOCK_UN)


def _run(root: Path, desired: dict[str, bytes], check: bool, *, target: str,
         manifest_name: str = _MANIFEST) -> int:
    clients = PROJECT_LINKS if manifest_name == _MANIFEST else USER_LINKS
    all_aliases = _aliases("all", clients)
    selected = _aliases(target, clients)
    managed = set(desired) | {f"{alias}/SKILL.md" for alias in all_aliases}
    manifest_path = _path(root, manifest_name)
    original_manifest = _read(manifest_path)
    manifest = _manifest(root, manifest_name, managed, all_aliases)
    records = manifest["files"]
    links = []
    for alias, source in selected.items():
        legacy = f"{alias}/SKILL.md"
        state = _alias_state(root, alias, source, records.get(legacy, {}))
        if state != "LINKED" or legacy in records:
            print(f"{state} {alias} -> {source}")
            links.append((alias, source, state, legacy))
    actions = []
    conflicts = False
    for relative, content in desired.items():
        current = _read(_path(root, relative))
        record = records.get(relative, {})
        actual_hash = _digest(current) if current is not None else None
        desired_hash = _digest(content)
        owned_hashes = {record.get("sha256"), record.get("pending_sha256")} - {None}
        if current is not None and actual_hash != desired_hash and actual_hash not in owned_hashes:
            conflicts = True
            print(f"CONFLICT {relative}: local content preserved; merge the displayed changes manually.")
            for line in difflib.unified_diff(current.decode("utf-8-sig").splitlines(), content.decode("utf-8").splitlines(), fromfile=f"local/{relative}", tofile=f"distributed/{relative}", lineterm=""):
                print(line)
            continue
        new_record = {"sha256": desired_hash, "version": str(VERSION)}
        if current != content:
            action = "ADD" if current is None else "UPDATE"
        elif record != new_record:
            action = "TRACK"
        else:
            continue
        print(f"{action} {relative}")
        actions.append((relative, content, current, new_record))
    if conflicts:
        print("Sync stopped: resolve local conflicts before applying changes.")
        return 2
    if not actions and not links:
        print("Sync clean: all selected files are current; no files written.")
        return 0
    if check:
        print(f"Sync pending: {len(actions)} file(s), {len(links)} link(s); check made no changes.")
        return 1

    # Journal the *next* hash before changing a file. After an interruption, either
    # its previous or pending text remains recognized as managed. Unrelated local
    # edits still conflict. Commit each file before starting the next transaction.
    # This also makes retrying with a different package version safe.
    manifest_bytes = original_manifest
    writes = 0
    for relative, content, current, new_record in actions:
        if current != content:
            if _read(_path(root, relative)) != current:
                raise SyncError(f"File changed during sync; preserved: {relative}. Run sync again.")
            previous = dict(records.get(relative, {}))
            if current is not None:
                # A previous interrupted upgrade may have left its pending text
                # on disk. Promote that observed, already accepted hash before
                # replacing the journal's pending hash with a newer version.
                previous["sha256"] = _digest(current)
            records[relative] = {**previous, "pending_sha256": new_record["sha256"], "pending_version": str(VERSION)}
            pending = _json_bytes(manifest)
            _replace(root, manifest_name, pending, manifest_bytes)
            manifest_bytes = pending
            _replace(root, relative, content, current)
            writes += 1
        records[relative] = new_record
        committed = _json_bytes(manifest)
        _replace(root, manifest_name, committed, manifest_bytes)
        manifest_bytes = committed
    for alias, source, state, legacy in links:
        if state != "LINKED":
            _install_link(root, alias, source, state, records.get(legacy, {}))
        if legacy in records:
            del records[legacy]
            committed = _json_bytes(manifest)
            _replace(root, manifest_name, committed, manifest_bytes)
            manifest_bytes = committed
    print(f"Sync complete: wrote {writes} content file(s); reconciled {len(links)} link(s).")
    return 0


def sync(vault: Path, target: str, check: bool) -> int:
    """Return 0 when clean/applied, 1 for pending check, 2 for conflict/error.

    Checks never create a directory, lock, manifest, or temporary file. Normal
    syncs serialize writers and leave a recoverable hash journal after a crash.
    """
    try:
        root = Path(vault).expanduser().resolve(strict=True)
        if not root.is_dir():
            raise SyncError(f"Vault is not a directory: {root}")
        def render(key: str) -> bytes:
            return _canonical(resource_text(key).replace("{{VERSION}}", str(VERSION)).encode("utf-8"))

        desired = _entries(render)
        desired[_TEMPLATE] = _canonical(resource_text("note-template").encode("utf-8"))
        if check:
            return _run(root, desired, True, target=target)
        with _lock(root):
            return _run(root, desired, False, target=target)
    except (SyncError, OSError, UnicodeError, ValueError) as exc:
        print(f"Sync error: {exc}")
        return 2
