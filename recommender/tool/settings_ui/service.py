"""The settings tool's model: effective values and their sources, and saving.

Resolution mirrors pydantic-settings: process environment beats the .env
file, which beats the default; within one source the first alias choice
wins; names match case-insensitively. Values are validated with a copy of
the settings model whose only source is its keyword arguments, so nothing
leaks in from this process's ``os.environ``. The process environment that
counts is passed in explicitly, captured at start-up before anything could
change it.

Secrets never leave this module: ``FieldState.display`` is the only text a
UI gets, and for a secret it says whether the value is set, not what it is.
Diffs and the audit log use the same masked text.

Every message is in the admin's language (``lang``, Chinese unless given);
``with_lang`` makes an admin for another language that shares the file lock.

Saving never writes a file that validates worse than before: a change is
refused when it adds an error, or touches a field that has one.
"""

from __future__ import annotations

import difflib
import json
import os
import re
import threading
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from tan_recommender.infrastructure.settings import RecommenderCoreSettings, get_project_root
from tan_recommender.infrastructure.settings_meta import EXTERNAL_ENV_KEYS, GROUPS

from checks import CheckResult, run_check
from i18n import MESSAGES, SOURCE_LANG, join, t
from env_file import (
    EnvDocument,
    UnwritableValue,
    apply_changes,
    encode_value,
    parse_env_text,
    read_env_file,
)
from rules import LEVEL_ORDER, Issue, evaluate, experiment_summary
from schema import FieldSpec, GroupSpec, build_schema, fields_by_name, localize


class Source(str, Enum):
    PROCESS_ENV = "process_env"
    ENV_FILE = "env_file"
    ENV_FILE_ALIAS = "env_file_alias"
    DEFAULT = "default"


def source_label(source: Source, lang: str = SOURCE_LANG) -> str:
    return t(lang, f"source.{source.value}")

_SENSITIVE_NAME = re.compile(r"KEY|SECRET|TOKEN|PASSWORD|PASSWD|PWD|DSN|CREDENTIAL", re.I)
_DSN_PASSWORD = re.compile(r"(://[^:/@\s]+:)([^@\s]*)(@)")


class _IsolatedSettings(RecommenderCoreSettings):
    """The real model, fed only by keyword arguments."""

    @classmethod
    def settings_customise_sources(
        cls, settings_cls, init_settings, env_settings, dotenv_settings, file_secret_settings
    ):
        return (init_settings,)


@dataclass(frozen=True, slots=True)
class FieldState:
    spec: FieldSpec
    source: Source
    env_key: str | None
    """The env name that supplied the value, as spelled at its source."""
    value: Any
    """Validated value for the UI; ``None`` for secrets."""
    display: str
    is_set: bool
    effective_display: str | None
    """Set when a fallback field supplies the value actually used."""
    overridden: bool
    """.env sets this key but the process environment wins."""
    error: str | None
    line: int | None

    def source_label(self, lang: str = SOURCE_LANG) -> str:
        return source_label(self.source, lang)


@dataclass(frozen=True, slots=True)
class OtherKey:
    key: str
    display: str
    line: int | None
    note: str


@dataclass(frozen=True, slots=True)
class LoadedSettings:
    env_path: Path
    exists: bool
    sha256: str
    fields: dict[str, FieldState]
    unknown: tuple[OtherKey, ...]
    external: tuple[OtherKey, ...]
    issues: tuple[Issue, ...]
    experiments: tuple[tuple[str, str], ...]
    load_error: str | None = None

    def issues_for_group(self, group: str) -> list[Issue]:
        names = {name for name, state in self.fields.items() if state.spec.group == group}
        return [issue for issue in self.issues if names.intersection(issue.fields)]

    def counts(self) -> dict[str, int]:
        counts = {level: 0 for level in LEVEL_ORDER}
        for issue in self.issues:
            counts[issue.level] += 1
        return counts


def mask_secret(value: str | None, lang: str = SOURCE_LANG) -> str:
    if not value:
        return t(lang, "mask.unset")
    if len(value) >= 12:
        return t(lang, "mask.set_tail", tail=value[-4:])
    return t(lang, "mask.set")


def mask_dsn(value: str) -> str:
    return _DSN_PASSWORD.sub(r"\1***\3", value)


def _plain_display(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def _display(spec: FieldSpec, value: Any, lang: str) -> str:
    if spec.widget == "dsn":
        return mask_dsn(value) if value else ""
    if spec.secret:
        return mask_secret(value, lang)
    return _plain_display(value)


def _upper_map(mapping: Mapping[str, str | None]) -> dict[str, tuple[str, str | None]]:
    return {key.upper(): (key, value) for key, value in mapping.items()}


def _first(
    env_names: tuple[str, ...], mapping: dict[str, tuple[str, str | None]]
) -> tuple[int, str, str | None] | None:
    for index, name in enumerate(env_names):
        found = mapping.get(name.upper())
        if found is not None:
            return index, found[0], found[1]
    return None


def _error_text(exc: ValidationError) -> str:
    return "；".join(error["msg"] for error in exc.errors())


def unmask_dsn(new: str, current: str | None) -> str:
    """Put the current password back where ``new`` still shows ``***``."""
    found = _DSN_PASSWORD.search(current or "")
    if found is None:
        return new
    return _DSN_PASSWORD.sub(
        lambda match: match[1] + (found[2] if match[2] == "***" else match[2]) + match[3], new
    )


def _raw_display(spec: FieldSpec | None, key: str, raw: str | None, lang: str) -> str:
    if raw is None:
        return t(lang, "raw.unset")
    if spec is not None and spec.widget == "dsn":
        return mask_dsn(raw)
    if (spec is not None and spec.secret) or (spec is None and _SENSITIVE_NAME.search(key)):
        return mask_secret(raw, lang)
    return raw if raw != "" else t(lang, "raw.empty")


def _removed_display(spec: FieldSpec | None, lang: str) -> str:
    if spec is None:
        return t(lang, "removed")
    if spec.secret or spec.default is None:
        return t(lang, "removed.unset")
    default = _plain_display(spec.default) or t(lang, "word.empty")
    return t(lang, "removed.default", default=default)


_GROUP_LABELS = {group.key: group.label for group in GROUPS}
BACKUP_DIR_NAME = ".env.bak"
AUDIT_LOG_NAME = "settings-audit.log"
BACKUPS_KEPT = 20
PROFILE_GLOB = ".env.*.example"


@dataclass(frozen=True, slots=True)
class ChangeSet:
    values: Mapping[str, str | None] = field(default_factory=dict)
    """Field name -> new raw text; ``None`` removes the line (default applies)."""
    remove_keys: frozenset[str] = frozenset()
    """Env keys to delete from the file, known or not."""
    migrate_aliases: bool = False
    """Rewrite every alias in the file under its canonical name."""


@dataclass(frozen=True, slots=True)
class DiffLine:
    key: str
    kind: str
    """``add``, ``change`` or ``remove``."""
    old: str
    new: str
    field_name: str | None = None
    note: str = ""


@dataclass(frozen=True, slots=True)
class Plan:
    base_sha256: str
    diff: tuple[DiffLine, ...]
    after: LoadedSettings
    blocking: tuple[Issue, ...]
    high_risk: tuple[str, ...]
    """Labels of changed fields marked high risk; saving needs confirmation."""
    text: str = field(repr=False)
    """The file as it would be written. Holds secrets: never shown to a UI."""

    def can_save(self, confirmed_high_risk: bool) -> bool:
        return bool(self.diff) and not self.blocking and (confirmed_high_risk or not self.high_risk)


@dataclass(frozen=True, slots=True)
class SaveResult:
    backup: Path | None
    diff: tuple[DiffLine, ...]
    sha256: str


@dataclass(frozen=True, slots=True)
class Profile:
    name: str
    path: Path | None
    """The example file; ``None`` for a built-in preset."""
    description: str = ""
    """A file's first comment line (as written, in English), or a built-in's title."""
    values: Mapping[str, str] | None = None
    """A built-in preset's values by env name."""
    fill_if_empty: frozenset[str] = frozenset()
    """Fields a built-in proposes only for when they are empty, not to replace a value."""


# Built-in partial presets: switch the retrieval mode and touch nothing else.
# A/B is turned off so the mode applies to every request (the master switch
# alone decides). The audio prerequisites carry the example configurations'
# values and are only meant to fill a gap, not to replace a collection or
# CLAP address that is already set.
_AUDIO_PREREQUISITES: dict[str, str] = {
    "AUDIO_COLLECTION": "audio_v1",
    "AUDIO_EMBEDDING_BASE_URL": "http://127.0.0.1:8091/v1",
}
RETRIEVAL_PRESETS: dict[str, tuple[dict[str, str], dict[str, str]]] = {
    "rag-lyrics": (
        {"AUDIO_RETRIEVAL_ENABLED": "false", "AUDIO_RETRIEVAL_AB_ENABLED": "false"},
        {},
    ),
    "rag-audio": (
        {
            "AUDIO_RETRIEVAL_ENABLED": "true",
            "FUSION_WEIGHT_LYRICS": "0",
            "FUSION_WEIGHT_AUDIO": "1",
            "AUDIO_RETRIEVAL_AB_ENABLED": "false",
        },
        _AUDIO_PREREQUISITES,
    ),
    "rag-hybrid": (
        {
            "AUDIO_RETRIEVAL_ENABLED": "true",
            "FUSION_WEIGHT_LYRICS": "0.5",
            "FUSION_WEIGHT_AUDIO": "0.5",
            "AUDIO_RETRIEVAL_AB_ENABLED": "false",
        },
        _AUDIO_PREREQUISITES,
    ),
}


def _first_comment(path: Path) -> str:
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        return ""
    for line in lines:
        text = line.strip()
        if text.startswith("#") and text.strip("# "):
            return text.lstrip("# ").rstrip(":：")
    return ""


@dataclass(frozen=True, slots=True)
class BackupInfo:
    name: str
    modified: str
    size: int


@dataclass(frozen=True, slots=True)
class RestorePreview:
    name: str
    base_sha256: str
    diff: tuple[DiffLine, ...]
    after: LoadedSettings


class SaveConflict(RuntimeError):
    """The file changed since it was loaded; reload before saving."""


class SaveRefused(RuntimeError):
    """The change set may not be saved as it stands."""


class SettingsAdmin:
    def __init__(
        self,
        env_file: Path,
        process_env: Mapping[str, str],
        lang: str = SOURCE_LANG,
        *,
        _save_lock: threading.Lock | None = None,
    ) -> None:
        self._env_file = env_file
        self._process_env = dict(process_env)
        self._lang = lang
        self._groups = localize(build_schema(), lang)
        self._specs = fields_by_name(self._groups)
        self._save_lock = _save_lock or threading.Lock()

    def with_lang(self, lang: str) -> SettingsAdmin:
        """The same file in another language; saves stay serialised across both."""
        return SettingsAdmin(
            self._env_file, self._process_env, lang, _save_lock=self._save_lock
        )

    def _t(self, key: str, /, **params: object) -> str:
        return t(self._lang, key, **params)

    def schema(self) -> tuple[GroupSpec, ...]:
        return self._groups

    def load(self) -> LoadedSettings:
        try:
            document = read_env_file(self._env_file)
        except (OSError, UnicodeDecodeError) as exc:
            return self._load_from(
                EnvDocument(self._env_file, False, (), "", False),
                load_error=self._t("issue.load_error", path=self._env_file, error=exc),
            )
        return self._load_from(document)

    def _load_from(self, document: EnvDocument, load_error: str | None = None) -> LoadedSettings:
        return self._evaluate(document, load_error)[0]

    def _evaluate(
        self, document: EnvDocument, load_error: str | None = None
    ) -> tuple[LoadedSettings, RecommenderCoreSettings]:
        """The view of ``document`` and the settings the service would build from it.

        The settings object holds secrets; it stays inside this module.
        """
        process = _upper_map(self._process_env)
        file_values = _upper_map(
            {key: value for key, value in document.values().items() if value is not None}
        )
        issues: list[Issue] = []
        raw_inputs: dict[str, str] = {}
        partial: dict[str, dict[str, Any]] = {}

        for name, spec in self._specs.items():
            from_process = _first(spec.env_names, process)
            from_file = _first(spec.env_names, file_values)
            if from_process is not None:
                source, (_, env_key, raw) = Source.PROCESS_ENV, from_process
            elif from_file is not None:
                index, env_key, raw = from_file
                source = Source.ENV_FILE if index == 0 else Source.ENV_FILE_ALIAS
            else:
                source, env_key, raw = Source.DEFAULT, None, None

            error = None
            if env_key is not None:
                try:
                    _IsolatedSettings(**{env_key: raw})
                    raw_inputs[env_key] = raw
                except ValidationError as exc:
                    error = _error_text(exc)
                    issues.append(Issue(
                        "error",
                        self._t("issue.invalid_value", key=env_key, error=error),
                        (name,),
                    ))
            partial[name] = {
                "source": source,
                "env_key": env_key,
                "error": error,
                "overridden": from_process is not None and from_file is not None,
                "line": document.line_of(from_file[1]) if from_file is not None else None,
            }
            issues.extend(self._alias_issues(spec, file_values))

        settings = _IsolatedSettings(**raw_inputs)
        fields: dict[str, FieldState] = {}
        for name, spec in self._specs.items():
            info = partial[name]
            own = getattr(settings, name)
            effective_display = None
            prop = f"effective_{name}"
            if spec.fallback and hasattr(type(settings), prop):
                effective = getattr(settings, prop)
                if effective != own:
                    effective_display = _display(
                        self._specs[spec.fallback], effective, self._lang
                    )
            if info["overridden"]:
                issues.append(Issue(
                    "info",
                    self._t("issue.overridden", key=info["env_key"]),
                    (name,),
                ))
            fields[name] = FieldState(
                spec=spec,
                source=info["source"],
                env_key=info["env_key"],
                value=None if spec.secret else own,
                display=_display(spec, own, self._lang),
                is_set=info["source"] is not Source.DEFAULT,
                effective_display=effective_display,
                overridden=info["overridden"],
                error=info["error"],
                line=info["line"],
            )

        issues.extend(evaluate(settings, self._lang))
        issues.extend(self._file_issues(document))
        unknown, external = self._other_keys(document)
        for other in unknown:
            issues.append(Issue("warning", self._t("issue.unknown_key", key=other.key, note=other.note)))

        issues.sort(key=lambda issue: LEVEL_ORDER[issue.level])
        loaded = LoadedSettings(
            env_path=document.path,
            exists=document.exists,
            sha256=document.sha256,
            fields=fields,
            unknown=unknown,
            external=external,
            issues=tuple(issues),
            experiments=tuple(experiment_summary(settings, self._lang)),
            load_error=load_error,
        )
        return loaded, settings

    def _alias_issues(
        self, spec: FieldSpec, file_values: dict[str, tuple[str, str | None]]
    ) -> list[Issue]:
        present = [name for name in spec.env_names if name.upper() in file_values]
        legacy = [name for name in present if name != spec.env_name]
        if not legacy:
            return []
        if spec.env_name in present:
            return [Issue(
                "warning",
                self._t(
                    "issue.alias_and_canonical",
                    canonical=spec.env_name,
                    aliases=join(self._lang, legacy),
                ),
                (spec.name,),
            )]
        return [Issue(
            "info",
            self._t("issue.alias_only", alias=legacy[0], canonical=spec.env_name),
            (spec.name,),
        )]

    def _file_issues(self, document: EnvDocument) -> list[Issue]:
        issues: list[Issue] = []
        if not document.exists:
            issues.append(Issue("warning", self._t("issue.file_missing", path=document.path)))
            return issues
        if document.has_bom:
            first = next((entry.key for entry in document.assignments()), None)
            issues.append(Issue(
                "warning",
                self._t("issue.bom", first=f" {first}" if first else ""),
            ))
        for key, lines in document.duplicates().items():
            issues.append(Issue(
                "warning",
                self._t("issue.duplicate", key=key, lines=join(self._lang, lines), last=lines[-1]),
                tuple(
                    spec.name for spec in self._specs.values()
                    if key.upper() in {name.upper() for name in spec.env_names}
                ),
            ))
        for entry in document.errors():
            issues.append(Issue("warning", self._t("issue.unparsable", line=entry.line)))
        for entry in document.assignments():
            if entry.value is None:
                issues.append(Issue(
                    "info", self._t("issue.no_equals", line=entry.line, key=entry.key)
                ))
        return issues

    def _other_keys(self, document: EnvDocument) -> tuple[tuple[OtherKey, ...], tuple[OtherKey, ...]]:
        known = {name.upper(): name for spec in self._specs.values() for name in spec.env_names}
        external_names = {name.upper(): name for name in EXTERNAL_ENV_KEYS}
        unknown: list[OtherKey] = []
        external: list[OtherKey] = []
        for key, value in document.values().items():
            upper = key.upper()
            if upper in known:
                continue
            display = (
                mask_secret(value, self._lang) if _SENSITIVE_NAME.search(key)
                else _plain_display(value)
            )
            line = document.line_of(key)
            if upper in external_names:
                name = external_names[upper]
                note_key = f"external.{name}"
                note = self._t(note_key) if note_key in MESSAGES else EXTERNAL_ENV_KEYS[name]
                external.append(OtherKey(key, display, line, note))
                continue
            match = difflib.get_close_matches(upper, list(known), n=1, cutoff=0.85)
            note = (
                self._t("other.typo", suggestion=known[match[0]])
                if match
                else self._t("other.unknown")
            )
            unknown.append(OtherKey(key, display, line, note))
        return tuple(unknown), tuple(external)

    # --- Writing ---------------------------------------------------------------

    @property
    def backup_dir(self) -> Path:
        return self._env_file.parent / BACKUP_DIR_NAME

    def _current_raw(self, state: FieldState, document: EnvDocument) -> str | None:
        if state.env_key is None:
            return None
        if state.source is Source.PROCESS_ENV:
            found = _upper_map(self._process_env).get(state.env_key.upper())
        else:
            found = _upper_map(document.values()).get(state.env_key.upper())
        return found[1] if found else None

    def plan(self, changes: ChangeSet) -> Plan:
        document = read_env_file(self._env_file)
        before = self._load_from(document)
        file_values = _upper_map(document.values())

        values = dict(changes.values)
        if changes.migrate_aliases:
            for name, state in before.fields.items():
                if state.source is Source.ENV_FILE_ALIAS and name not in values:
                    values[name] = self._current_raw(state, document)

        set_values: dict[str, str] = {}
        sections: dict[str, str] = {}
        remove: set[str] = set()
        diff: list[DiffLine] = []
        local: list[Issue] = []

        for name, raw in values.items():
            state = before.fields[name]
            spec = state.spec
            in_file = state.source in (Source.ENV_FILE, Source.ENV_FILE_ALIAS)
            target = state.env_key if in_file else spec.env_name
            current = file_values.get(target.upper(), (target, None))[1] if in_file else None
            migrating = changes.migrate_aliases and state.source is Source.ENV_FILE_ALIAS
            if migrating:
                remove.add(state.env_key)
                target = spec.env_name
            note = ""
            if state.source is Source.PROCESS_ENV or state.overridden:
                note = self._t("note.overridden")
            elif migrating:
                note = self._t("note.migrated", alias=state.env_key)

            if raw is None:
                if in_file:
                    remove.add(state.env_key)
                    diff.append(DiffLine(
                        state.env_key, "remove", _raw_display(spec, target, current, self._lang),
                        _removed_display(spec, self._lang), name, note,
                    ))
                continue
            if spec.widget == "dsn":
                raw = unmask_dsn(raw, self._current_raw(state, document))
                if "***" in raw and _DSN_PASSWORD.search(raw):
                    local.append(Issue("error", self._t("issue.dsn_password", key=target), (name,)))
                    continue
            try:
                encode_value(raw)
            except UnwritableValue:
                local.append(Issue("error", self._t("issue.unwritable", key=target), (name,)))
                continue
            if in_file and raw == current and not migrating:
                continue
            set_values[target] = raw
            if not in_file or migrating:
                sections[target] = _GROUP_LABELS[spec.group]
            diff.append(DiffLine(
                target,
                "change" if in_file and not migrating else "add",
                _raw_display(spec, target, current, self._lang),
                _raw_display(spec, target, raw, self._lang),
                name,
                note,
            ))

        for key in sorted(changes.remove_keys):
            found = file_values.get(key.upper())
            if found is None or key in set_values:
                continue
            remove.add(found[0])
            owner = next(
                (spec for spec in self._specs.values()
                 if key.upper() in {env.upper() for env in spec.env_names}),
                None,
            )
            if owner is not None and any(line.field_name == owner.name for line in diff):
                continue
            diff.append(DiffLine(
                found[0], "remove", _raw_display(owner, found[0], found[1], self._lang),
                _removed_display(owner, self._lang), owner.name if owner else None,
            ))

        text = apply_changes(document, set_values=set_values, remove=remove, sections=sections)
        after = self._load_from(parse_env_text(text, path=document.path))
        changed = {line.field_name for line in diff if line.field_name}
        before_errors = {issue.message for issue in before.issues if issue.level == "error"}
        blocking = local + [
            issue for issue in after.issues
            if issue.level == "error"
            and (issue.message not in before_errors or changed.intersection(issue.fields))
        ]
        high_risk = tuple(
            self._specs[line.field_name].label for line in diff
            if line.field_name and self._specs[line.field_name].risk == "high"
        )
        return Plan(
            base_sha256=document.sha256,
            diff=tuple(diff),
            after=after,
            blocking=tuple(blocking),
            high_risk=high_risk,
            text=text,
        )

    def save(
        self, changes: ChangeSet, *, base_sha256: str, confirmed_high_risk: bool = False
    ) -> SaveResult:
        with self._save_lock:
            plan = self.plan(changes)
            if plan.base_sha256 != base_sha256:
                raise SaveConflict(self._t("save.conflict", path=self._env_file))
            if not plan.diff:
                raise SaveRefused(self._t("save.nothing"))
            if plan.blocking:
                messages = join(self._lang, (i.message for i in plan.blocking), "clauses")
                raise SaveRefused(self._t("save.blocked", messages=messages))
            if plan.high_risk and not confirmed_high_risk:
                raise SaveRefused(
                    self._t("save.needs_confirmation", labels=join(self._lang, plan.high_risk))
                )

            return self._write(plan.text.encode("utf-8"), plan.diff)

    def _write(self, data: bytes, diff: tuple[DiffLine, ...], **audit: Any) -> SaveResult:
        """Back up the current file, replace it atomically with ``data``, audit."""
        backup = self._backup()
        temporary = self._env_file.with_name(f"{self._env_file.name}.tmp-{os.getpid()}")
        temporary.write_bytes(data)
        os.replace(temporary, self._env_file)
        result = SaveResult(backup=backup, diff=diff, sha256=read_env_file(self._env_file).sha256)
        self._audit(result, **audit)
        return result

    def _backup(self) -> Path | None:
        if not self._env_file.is_file():
            return None
        self.backup_dir.mkdir(exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        target = self.backup_dir / f"{self._env_file.name}.{stamp}"
        suffix = 1
        while target.exists():
            target = self.backup_dir / f"{self._env_file.name}.{stamp}-{suffix}"
            suffix += 1
        target.write_bytes(self._env_file.read_bytes())
        backups = sorted(
            (path for path in self.backup_dir.glob(f"{self._env_file.name}.*")
             if path.name != AUDIT_LOG_NAME),
            key=lambda path: path.stat().st_mtime,
        )
        for stale in backups[:-BACKUPS_KEPT]:
            stale.unlink()
        return target

    def _audit(self, result: SaveResult, **extra: Any) -> None:
        self.backup_dir.mkdir(exist_ok=True)
        record = {
            "time": datetime.now().isoformat(timespec="seconds"),
            "file": str(self._env_file),
            "backup": result.backup.name if result.backup else None,
            **extra,
            "changes": [
                {"key": line.key, "kind": line.kind, "old": line.old, "new": line.new}
                for line in result.diff
            ],
        }
        with (self.backup_dir / AUDIT_LOG_NAME).open("a", encoding="utf-8") as log:
            log.write(json.dumps(record, ensure_ascii=False) + "\n")

    # --- Checks, presets, backups -----------------------------------------------

    def check(
        self, targets: list[str], changes: ChangeSet, *, recommender_url: str
    ) -> list[CheckResult]:
        """Run connectivity checks against the form's values, saved or not."""
        plan = self.plan(changes)
        _, settings = self._evaluate(parse_env_text(plan.text, path=self._env_file))
        return [
            run_check(target, settings, recommender_url=recommender_url, lang=self._lang)
            for target in targets
        ]

    def typed_value(self, name: str, raw: str) -> Any:
        """``raw`` as the settings model reads it for field ``name``."""
        return getattr(_IsolatedSettings(**{self._specs[name].env_name: raw}), name)

    def profiles(self) -> list[Profile]:
        """The example files (whole configurations), then the retrieval-mode presets."""
        root = get_project_root()
        files = [
            Profile(path.name[len(".env."):-len(".example")], path, _first_comment(path))
            for path in sorted(root.glob(PROFILE_GLOB))
        ]
        by_env = {spec.env_name: spec.name for spec in self._specs.values()}
        built_in = [
            Profile(
                name,
                None,
                self._t(f"preset.{name}"),
                values={**fixed, **prerequisites},
                fill_if_empty=frozenset(by_env[key] for key in prerequisites),
            )
            for name, (fixed, prerequisites) in RETRIEVAL_PRESETS.items()
        ]
        return files + built_in

    def profile(self, name: str) -> Profile:
        found = next((p for p in self.profiles() if p.name == name), None)
        if found is None:
            raise ValueError(f"unknown preset: {name}")
        return found

    def profile_plan(self, name: str) -> tuple[ChangeSet, Plan]:
        """What adopting the whole preset would change, as a change set and its plan.

        Secrets left empty in the preset are skipped, so a preset never
        clears a real key.
        """
        profile = self.profile(name)
        if profile.path is None:
            preset = _upper_map(profile.values or {})
        else:
            preset = _upper_map(read_env_file(profile.path).values())
        values: dict[str, str | None] = {}
        for spec in self._specs.values():
            found = _first(spec.env_names, preset)
            if found is None or found[2] is None:
                continue
            if spec.secret and not found[2]:
                continue
            values[spec.name] = found[2]
        changes = ChangeSet(values=values)
        return changes, self.plan(changes)

    def backups(self) -> list[BackupInfo]:
        if not self.backup_dir.is_dir():
            return []
        found = [
            path for path in self.backup_dir.glob(f"{self._env_file.name}.*")
            if path.name != AUDIT_LOG_NAME and path.is_file()
        ]
        found.sort(key=lambda path: path.stat().st_mtime, reverse=True)
        return [
            BackupInfo(
                name=path.name,
                modified=datetime.fromtimestamp(path.stat().st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
                size=path.stat().st_size,
            )
            for path in found
        ]

    def _backup_path(self, name: str) -> Path:
        # Only names from the listing: no path from the UI reaches the filesystem.
        if name not in {backup.name for backup in self.backups()}:
            raise SaveRefused(self._t("restore.unknown", name=name))
        return self.backup_dir / name

    def restore_preview(self, name: str) -> RestorePreview:
        """What restoring backup ``name`` changes, and how the result validates."""
        current = read_env_file(self._env_file)
        backup = read_env_file(self._backup_path(name))
        now = _upper_map(current.values())
        then = _upper_map(backup.values())
        owners = {
            env.upper(): spec for spec in self._specs.values() for env in spec.env_names
        }
        diff: list[DiffLine] = []
        for upper in [*then, *(key for key in now if key not in then)]:
            old = now.get(upper, (None, None))
            new = then.get(upper, (None, None))
            if old[1] == new[1]:
                continue
            key = new[0] or old[0]
            spec = owners.get(upper)
            kind = "add" if old[0] is None else "remove" if new[0] is None else "change"
            diff.append(DiffLine(
                key, kind, _raw_display(spec, key, old[1], self._lang),
                _raw_display(spec, key, new[1], self._lang) if new[0] is not None
                else self._t("removed"),
                spec.name if spec else None,
            ))
        return RestorePreview(
            name=name, base_sha256=current.sha256, diff=tuple(diff), after=self._load_from(backup)
        )

    def restore(self, name: str, *, base_sha256: str) -> SaveResult:
        with self._save_lock:
            preview = self.restore_preview(name)
            if preview.base_sha256 != base_sha256:
                raise SaveConflict(self._t("restore.conflict", path=self._env_file))
            data = self._backup_path(name).read_bytes()
            if self._env_file.is_file() and data == self._env_file.read_bytes():
                raise SaveRefused(self._t("restore.same"))
            return self._write(data, preview.diff, restored_from=name)
