"""Load, diff and save ``backend/.env``: the operations behind the UI buttons.

The form model is deliberately simple. Every widget starts from
:func:`initial_widget_values`; a field counts as changed only when its widget
differs from that starting value. An untouched field keeps its exact file text,
even text that does not parse, so the validator reports the file as it really
is instead of a cleaned-up version of it.

Two cases go beyond editing an existing file, because a fresh deployment needs
a *complete* file rather than a patch:

* A missing ``.env`` is edited on top of ``.env.example`` (the snapshot's
  ``template``), so the first save writes the whole commented example plus the
  user's changes, never a bare list of the few keys that were touched.
* An existing file that predates newer settings can be completed on save
  (``fill_missing``): every absent key is written with the value the backend
  already uses for it, so behaviour does not change but the file now spells
  out the whole configuration and can be carried to another machine.
"""

from __future__ import annotations

import difflib
import json
import os
import re
import shutil
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from app.infra.config_editor import catalog
from app.infra.config_editor.env_file import (
    EnvDocument,
    has_expansion,
    read_text,
    sha256,
    write_atomic,
)
from app.infra.config_editor.validation import Report, high_risk_changes, validate


BACKEND_ROOT = Path(__file__).resolve().parents[3]
ENV_PATH = BACKEND_ROOT / ".env"
EXAMPLE_PATH = BACKEND_ROOT / ".env.example"
BACKUP_KEEP = 20

REDACTED = "********"
_URL_PASSWORD = re.compile(r"(://[^/:@\s]+:)[^@\s]+@")


class ConcurrentModificationError(RuntimeError):
    """The file changed on disk after it was loaded."""


class LockedFieldError(RuntimeError):
    """A change targets a field the UI must never write."""


class ValidationFailedError(RuntimeError):
    def __init__(self, report: Report) -> None:
        super().__init__("the candidate configuration does not validate")
        self.report = report


class ConfirmationRequiredError(RuntimeError):
    def __init__(self, keys: tuple[str, ...]) -> None:
        super().__init__(f"high-risk changes need confirmation: {', '.join(keys)}")
        self.keys = keys


@dataclass(frozen=True)
class Snapshot:
    """The file as loaded. ``text is None`` when the file does not exist.

    ``template`` is the text a missing file starts from (``.env.example``).
    The form, the validation and the first save all work on it, so creating
    the file through the form gives the same complete result as copying the
    example and then editing it.
    """

    path: Path
    text: str | None
    mtime: float | None
    template: str | None = None

    @property
    def exists(self) -> bool:
        return self.text is not None

    @property
    def digest(self) -> str | None:
        return None if self.text is None else sha256(self.text)

    @property
    def base_text(self) -> str:
        """What a save is rendered on top of: the file, or its template."""

        if self.text is not None:
            return self.text
        return self.template or ""

    @property
    def document(self) -> EnvDocument:
        return EnvDocument.parse(self.base_text)

    def values(self) -> dict[str, str | None]:
        return self.document.values()


@dataclass(frozen=True)
class Findings:
    unknown_keys: tuple[tuple[str, str | None], ...]  # (key, closest known key)
    duplicate_keys: tuple[str, ...]
    error_lines: tuple[int, ...]
    env_overrides: tuple[str, ...]
    # Values containing ``${``: the backend loads them expanded, while the
    # editor shows the raw text.
    expanded_keys: tuple[str, ...] = ()
    # Known keys the file does not set. The backend runs on code defaults for
    # them, which works but leaves the file an incomplete record of the setup.
    missing_keys: tuple[str, ...] = ()
    # Keys in catalog.RETIRED_KEYS: nothing reads them any more.
    retired_keys: tuple[str, ...] = ()


@dataclass(frozen=True)
class SaveResult:
    backup: Path | None
    restart: tuple[str, ...]
    snapshot: Snapshot
    # Keys added by ``fill_missing``; their values equal what was already in
    # effect, so on their own they need no restart.
    filled: tuple[str, ...] = ()
    created: bool = False


def backup_dir_for(path: Path) -> Path:
    """Backups sit next to the file: ``backend/.env`` -> ``backend/.env.bak/``,
    which the ``.env.*`` rule in .gitignore already covers."""

    return path.parent / f"{path.name}.bak"


def load(path: Path = ENV_PATH, template: Path | None = EXAMPLE_PATH) -> Snapshot:
    """Read ``path``. When it is missing, ``template`` (normally
    ``.env.example``) becomes the starting point; pass ``None`` for none."""

    text = read_text(path)
    if text is not None:
        return Snapshot(path=path, text=text, mtime=path.stat().st_mtime)
    return Snapshot(
        path=path,
        text=None,
        mtime=None,
        template=read_text(template) if template is not None else None,
    )


def example_order(example: Path = EXAMPLE_PATH) -> list[str]:
    text = read_text(example) or ""
    return list(EnvDocument.parse(text).values())


def findings(snapshot: Snapshot, environ: Mapping[str, str] | None = None) -> Findings:
    environ = os.environ if environ is None else environ
    known = catalog.by_key()
    document = snapshot.document
    unknown = []
    retired = []
    for key in document.values():
        if key in catalog.RETIRED_KEYS:
            retired.append(key)
        elif key not in known:
            match = difflib.get_close_matches(key, list(known), n=1, cutoff=0.8)
            unknown.append((key, match[0] if match else None))
    # The backend reads environment variables before .env, so a key set in the
    # environment makes the file's value dead. This sees only the UI process's
    # own environment, which is not necessarily the backend's.
    environ_keys = {key.upper() for key in environ}
    overrides = tuple(key for key in known if key in environ_keys)
    return Findings(
        unknown_keys=tuple(unknown),
        duplicate_keys=tuple(document.duplicate_keys()),
        error_lines=tuple(document.error_lines()),
        env_overrides=overrides,
        expanded_keys=tuple(
            key for key, value in document.values().items() if has_expansion(value)
        ),
        missing_keys=missing_keys(snapshot),
        retired_keys=tuple(retired),
    )


def missing_keys(snapshot: Snapshot) -> tuple[str, ...]:
    """Editable keys the file (or, for a missing file, its template) does not set.

    A key written without ``=`` counts as missing: python-dotenv reads it as
    unset. Locked keys are left out, because the editor never writes them.
    """

    present = {key for key, value in snapshot.values().items() if value is not None}
    return tuple(
        spec.key for spec in catalog.fields() if spec.key not in present and not spec.is_locked
    )


def fill_values(snapshot: Snapshot, changes: Mapping[str, str] | None = None) -> dict[str, str]:
    """Key -> text for every missing key the user did not change.

    The text is the value in effect today (the code default), so writing it
    changes nothing at run time. Secrets are written empty: a fresh machine
    has to be given them, and an empty line is where they go.
    """

    changes = changes or {}
    result: dict[str, str] = {}
    for key in missing_keys(snapshot):
        if key in changes:
            continue
        spec = catalog.by_key()[key]
        result[key] = "" if spec.is_secret else spec.default_text()
    return result


def planned_writes(
    snapshot: Snapshot, changes: Mapping[str, str], fill_missing: bool = False
) -> dict[str, str]:
    """Everything a save would write: the fill-ins, with the user's changes
    on top."""

    if not fill_missing:
        return dict(changes)
    return {**fill_values(snapshot, changes), **changes}


def initial_widget_values(snapshot: Snapshot) -> dict[str, Any]:
    """Key -> the value each widget starts from.

    Booleans become checkbox states; a boolean that does not parse shows its
    default, and because the checkbox is then untouched the bad file text is
    kept and reported. Secrets always start empty ("keep as is").
    """

    raw = snapshot.values()
    result: dict[str, Any] = {}
    for spec in catalog.fields():
        value = raw.get(spec.key)
        if spec.is_secret:
            result[spec.key] = ""
        elif spec.kind == "bool":
            try:
                result[spec.key] = bool(spec.coerce(value))
            except ValidationError:
                result[spec.key] = bool(spec.default)
        else:
            result[spec.key] = spec.default_text() if value is None else value
    return result


def secret_is_set(snapshot: Snapshot, key: str) -> bool:
    return bool(snapshot.values().get(key))


def collect_changes(
    snapshot: Snapshot,
    widgets: Mapping[str, Any],
    clear_secrets: Mapping[str, bool] | None = None,
) -> dict[str, str]:
    """Key -> new raw value, for the fields the user actually changed.

    Locked fields are never collected, whatever their widget says.
    """

    clear_secrets = clear_secrets or {}
    initial = initial_widget_values(snapshot)
    current = snapshot.values()
    changes: dict[str, str] = {}
    for spec in catalog.fields():
        key = spec.key
        if spec.is_locked or key not in widgets:
            continue
        widget = widgets[key]
        if spec.is_secret:
            if clear_secrets.get(key) and current.get(key):
                changes[key] = ""
            elif widget:
                changes[key] = str(widget)
            continue
        if spec.kind == "bool":
            if bool(widget) != initial[key]:
                changes[key] = catalog.format_value(spec, bool(widget))
            continue
        text = "" if widget is None else str(widget).strip()
        if text != str(initial[key]).strip():
            changes[key] = text
    return changes


def candidate(snapshot: Snapshot, changes: Mapping[str, str]) -> dict[str, str | None]:
    return {**snapshot.values(), **changes}


def check(snapshot: Snapshot, changes: Mapping[str, str]) -> Report:
    return validate(candidate(snapshot, changes), snapshot.values())


def restart_targets(changes: Mapping[str, str]) -> tuple[str, ...]:
    targets: list[str] = []
    for key in changes:
        spec = catalog.by_key().get(key)
        for process in spec.restart if spec else ():
            if process not in targets:
                targets.append(process)
    return tuple(targets)


def render(snapshot: Snapshot, writes: Mapping[str, str], example: Path = EXAMPLE_PATH) -> str:
    return snapshot.document.with_updates(writes, example_order(example))


def _redact_value(key: str, value: str | None) -> str | None:
    spec = catalog.by_key().get(key)
    if value is None:
        return None
    if spec is not None and spec.is_secret:
        return REDACTED if value else ""
    return _URL_PASSWORD.sub(r"\1***@", value)


def _redacted_lines(text: str, changed: Mapping[str, str] | None = None) -> list[str]:
    lines: list[str] = []
    for segment in EnvDocument.parse(text).segments:
        body = segment.text.rstrip("\r\n")
        if segment.key is not None:
            spec = catalog.by_key().get(segment.key)
            if spec is not None and spec.is_secret and segment.value:
                marker = " (updated)" if changed and segment.key in changed else ""
                body = f"{segment.key}={REDACTED}{marker}"
            else:
                body = _URL_PASSWORD.sub(r"\1***@", body)
        lines.extend(body.split("\n") if "\n" in body else [body])
    return lines


def diff(
    snapshot: Snapshot,
    changes: Mapping[str, str],
    example: Path = EXAMPLE_PATH,
    *,
    fill_missing: bool = False,
) -> str:
    """A unified diff with secret values and URL passwords masked.

    For a missing file the "before" side is its template, so the diff shows
    what the form changes relative to ``.env.example`` rather than every line
    as added.
    """

    writes = planned_writes(snapshot, changes, fill_missing)
    before = _redacted_lines(snapshot.base_text)
    after = _redacted_lines(render(snapshot, writes, example), changes)
    source = ".env (current)" if snapshot.exists else ".env.example (template)"
    return "\n".join(difflib.unified_diff(before, after, source, ".env (new)", lineterm="", n=1))


def _backup(path: Path, backup_dir: Path, keep: int) -> Path | None:
    if not path.exists():
        return None
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    target = backup_dir / f"{stamp}.env"
    shutil.copy2(path, target)
    backups = sorted(backup_dir.glob("*.env"))
    for old in backups[: max(0, len(backups) - keep)]:
        old.unlink(missing_ok=True)
    return target


def _audit(
    backup_dir: Path,
    path: Path,
    before: Mapping[str, str | None],
    changes: Mapping[str, str],
    backup: Path | None,
    *,
    filled: tuple[str, ...] = (),
    created: bool = False,
) -> None:
    backup_dir.mkdir(parents=True, exist_ok=True)
    record: dict[str, Any] = {
        "at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "file": str(path),
        "backup": backup.name if backup else None,
        "changes": {
            key: {"old": _redact_value(key, before.get(key)), "new": _redact_value(key, value)}
            for key, value in changes.items()
        },
    }
    if created:
        record["created_from_template"] = True
    if filled:
        record["filled"] = list(filled)
    with (backup_dir / "audit.jsonl").open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")


def save(
    snapshot: Snapshot,
    changes: Mapping[str, str],
    *,
    confirmed: bool,
    example: Path = EXAMPLE_PATH,
    backup_dir: Path | None = None,
    keep: int = BACKUP_KEEP,
    fill_missing: bool = False,
) -> SaveResult:
    """Validate, back up and atomically write ``changes`` into the file.

    Refuses when the file changed since ``snapshot`` was taken, when a change
    targets a locked field, when validation fails, or when a high-risk change
    is not ``confirmed``.

    A missing file is created from the snapshot's template, even without
    changes. ``fill_missing`` also writes every absent key (see
    :func:`fill_values`).
    """

    locked = [key for key in changes if (spec := catalog.by_key().get(key)) and spec.is_locked]
    if locked:
        raise LockedFieldError(", ".join(locked))

    on_disk = load(snapshot.path)
    if on_disk.text != snapshot.text:
        raise ConcurrentModificationError(str(snapshot.path))

    report = check(snapshot, changes)
    if not report.ok:
        raise ValidationFailedError(report)

    risky = high_risk_changes(changes)
    if risky and not confirmed:
        raise ConfirmationRequiredError(risky)

    writes = planned_writes(snapshot, changes, fill_missing)
    creating = not snapshot.exists
    # Nothing to write, or a new file with nothing to create it from: an
    # empty .env would look configured without being so.
    if not writes and (not creating or not snapshot.base_text):
        return SaveResult(backup=None, restart=(), snapshot=snapshot)

    text = render(snapshot, writes, example)
    backup_dir = backup_dir or backup_dir_for(snapshot.path)
    backup = _backup(snapshot.path, backup_dir, keep)
    write_atomic(snapshot.path, text)
    filled = tuple(key for key in writes if key not in changes)
    _audit(
        backup_dir,
        snapshot.path,
        snapshot.values(),
        changes,
        backup,
        filled=filled,
        created=creating,
    )
    # A new file is read for the first time by every process.
    restart = restart_targets(changes)
    if creating:
        restart = restart_targets({spec.key: "" for spec in catalog.fields()})
    return SaveResult(
        backup=backup,
        restart=restart,
        snapshot=load(snapshot.path),
        filled=filled,
        created=creating,
    )


def create_from_example(path: Path = ENV_PATH, example: Path = EXAMPLE_PATH) -> Snapshot:
    """Copy ``.env.example`` to ``path``. Never overwrites an existing file."""

    if path.exists():
        raise FileExistsError(str(path))
    text = read_text(example)
    if text is None:
        raise FileNotFoundError(str(example))
    with path.open("x", encoding="utf-8", newline="") as handle:
        handle.write(text)
    return load(path)
