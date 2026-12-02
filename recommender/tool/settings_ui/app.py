"""Gradio GUI for the recommender .env.

Run from this directory:  uv run python app.py [--env-file PATH] [--port N]

The page comes in Japanese (``/``, the default), Chinese (``/zh``) and English
(``/en``); the navbar switches between them. Each page is built in its own
language, and so are the messages the service returns to it.
"""

from __future__ import annotations

import os

# Captured before any import can touch os.environ: source detection needs the
# environment as it was given to this process. (tan_recommender used to call
# load_dotenv on import, which made every .env key look like a process
# environment variable; the snapshot keeps that class of problem out.)
PROCESS_ENV = dict(os.environ)
os.environ["GRADIO_ANALYTICS_ENABLED"] = "False"

import argparse  # noqa: E402
import math  # noqa: E402
from collections.abc import Sequence  # noqa: E402
from pathlib import Path  # noqa: E402
from typing import Any  # noqa: E402

import gradio as gr  # noqa: E402

from tan_recommender.infrastructure.settings import RecommenderCoreSettings  # noqa: E402

from checks import STATUS_ICONS, TARGETS, CheckResult, recommender_running, target_label  # noqa: E402
from i18n import DEFAULT_LANG, LANG_NAMES, LANGS, join, t  # noqa: E402
from rules import Issue  # noqa: E402
from schema import FieldSpec, GroupSpec, fields_by_name  # noqa: E402
from service import (  # noqa: E402
    ChangeSet,
    FieldState,
    LoadedSettings,
    Plan,
    Profile,
    RestorePreview,
    SaveConflict,
    SaveRefused,
    SaveResult,
    SettingsAdmin,
    Source,
    mask_dsn,
)


HOST = "127.0.0.1"
DEFAULT_PORT = 7860
DEFAULT_RECOMMENDER_URL = "http://127.0.0.1:18090"
_LEVEL_ICONS = {"error": "⛔", "warning": "⚠️", "info": "ℹ️"}
_LINKED = ("fusion_weight_lyrics", "fusion_weight_audio")
_TEXT_WIDGETS = frozenset({"secret", "dsn", "text", "url", "textarea", "select"})
# Field descriptions are the main reading on this page: the theme's info
# colour is too faint for them. One-click values: compact, wrapping chips,
# led by a word in the page's language.
CSS = """
.info-text { color: color-mix(in srgb, var(--body-text-color) 72%, transparent) !important;
  line-height: 1.55 !important; }
.quick-values { gap: 6px !important; padding: 0 10px 10px !important; flex-wrap: wrap !important;
  align-items: center !important; }
.quick-values::before { font-size: 12px; opacity: 0.7; margin-right: 2px; }
.quick-values button { flex: 0 0 auto !important; font-size: 12px !important;
  font-weight: normal !important; padding: 2px 10px !important; border-radius: 999px !important;
  border: 1px solid var(--border-color-primary) !important;
  background: var(--background-fill-primary) !important; }
.quick-values button:hover { border-color: var(--color-accent) !important; }
""" + "".join(
    f'.qv-{lang}::before {{ content: "{t(lang, "quick.prefix")}"; }}\n' for lang in LANGS
)


# --- Text ------------------------------------------------------------------------


def _short(text: str, limit: int = 36) -> str:
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _raw(value: Any) -> str:
    """A default or example value as .env text."""
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def _same_raw(spec: FieldSpec, a: str, b: str) -> bool:
    if spec.kind in {"int", "float"}:
        try:
            return math.isclose(float(a), float(b), rel_tol=0, abs_tol=1e-9)
        except ValueError:
            return False
    return a == b


def _value_label(spec: FieldSpec, raw: str, lang: str) -> str:
    if spec.widget == "dsn":
        # The part a person tells DSNs apart by; never a password.
        return _short(raw.rpartition("@")[2] or mask_dsn(raw))
    return _short(raw) if raw != "" else t(lang, "word.empty")


def _quick_values(
    spec: FieldSpec, specs: dict[str, FieldSpec], lang: str = DEFAULT_LANG
) -> list[tuple[str, str | None]]:
    """One-click values for a field: (button label, .env text or ``None`` for empty)."""
    if spec.widget == "toggle":
        return []
    examples = [(_raw(value), note) for value, note in spec.examples]
    values: list[tuple[str, str | None]] = []
    if spec.default is not None and spec.widget != "secret":
        default = _raw(spec.default)
        notes = [note for raw, note in examples if _same_raw(spec, raw, default)]
        examples = [(raw, note) for raw, note in examples if not _same_raw(spec, raw, default)]
        label = t(lang, "quick.default", value=_value_label(spec, default, lang))
        values.append((label + (f" · {notes[0]}" if notes else ""), default))
    elif spec.fallback and spec.widget != "secret":
        values.append((t(lang, "quick.fallback", env=specs[spec.fallback].env_name), None))
    values += [(f"{_value_label(spec, raw, lang)} · {note}", raw) for raw, note in examples]
    return values


def _placeholder(
    spec: FieldSpec, specs: dict[str, FieldSpec], lang: str = DEFAULT_LANG
) -> str | None:
    if spec.widget not in {"text", "url", "dsn", "textarea", "number"}:
        return None
    if spec.fallback:
        return t(lang, "placeholder.fallback", env=specs[spec.fallback].env_name)
    if spec.default is None:
        return t(lang, "placeholder.unset")
    return t(lang, "placeholder.default", value=_raw(spec.default))


def _reference_rows(
    groups: tuple[GroupSpec, ...], specs: dict[str, FieldSpec], lang: str = DEFAULT_LANG
) -> list[list[str]]:
    rows: list[list[str]] = []
    for group in groups:
        for spec in group.fields:
            notes = [spec.help] if spec.help else []
            if spec.fallback:
                notes.append(t(lang, "reference.fallback", env=specs[spec.fallback].env_name))
            if spec.depends_on:
                notes.append(t(lang, "reference.depends", label=specs[spec.depends_on].label))
            if spec.risk == "high":
                notes.append(t(lang, "reference.high_risk"))
            env = spec.env_name
            if spec.alias_env_names:
                env += t(lang, "reference.aliases", aliases=", ".join(spec.alias_env_names))
            rows.append([
                group.label + (t(lang, "reference.advanced") if spec.advanced else ""),
                spec.label,
                env,
                _default_text(spec, lang).replace("•••", "***"),
                join(lang, (
                    t(lang, "reference.example", value=_raw(value), note=note)
                    for value, note in spec.examples
                ), "clauses"),
                " ".join(notes),
            ])
    return rows


def _default_text(spec: FieldSpec, lang: str) -> str:
    if spec.widget == "dsn" and spec.default:
        # Info lines render as Markdown, where *** would turn into emphasis.
        return mask_dsn(spec.default).replace("***", "•••")
    if spec.secret:
        return t(lang, "word.unset") if spec.default is None else t(lang, "word.has_default")
    if spec.default is None:
        return t(lang, "word.unset")
    if isinstance(spec.default, bool):
        return "true" if spec.default else "false"
    return str(spec.default) if spec.default != "" else t(lang, "word.empty_string")


def _field_info(state: FieldState, specs: dict[str, FieldSpec], lang: str) -> str:
    spec = state.spec
    source = state.source_label(lang)
    if state.source is Source.ENV_FILE_ALIAS:
        source += f" {state.env_key}"
    if state.line is not None and state.source is not Source.PROCESS_ENV:
        source += t(lang, "field.line", line=state.line)
    parts = [
        f"`{spec.env_name}`",
        t(lang, "field.default", value=_default_text(spec, lang)),
        t(lang, "field.source", source=source),
    ]
    if state.effective_display is not None:
        fallback_env = specs[spec.fallback].env_name if spec.fallback else ""
        value = state.effective_display or t(lang, "word.empty")
        parts.append(t(lang, "field.effective", value=value, env=fallback_env))
    if state.overridden or state.source is Source.PROCESS_ENV:
        parts.append(t(lang, "field.process_env"))
    if spec.depends_on:
        parts.append(t(lang, "field.depends", label=specs[spec.depends_on].label))
    if state.error:
        parts.append(t(lang, "field.invalid", error=state.error))
    line = " · ".join(parts)
    return f"{spec.help}\n{line}" if spec.help else line


def _preset_label(profile: Profile) -> str:
    if profile.path is None:
        return profile.description
    return f"{profile.name} — {profile.description}" if profile.description else profile.name


def _preset_note(profile: Profile, lang: str) -> str:
    if profile.path is None:
        return t(lang, f"preset.note.{profile.name}")
    return t(lang, "preset.note.file", file=profile.path.name, description=profile.description)


def _issue_lines(issues: list[Issue] | tuple[Issue, ...]) -> str:
    return "\n".join(f"- {_LEVEL_ICONS[issue.level]} {issue.message}" for issue in issues)


def _service_md(url: str, running: bool, lang: str) -> str:
    # In backticks: Markdown would otherwise link the URL and swallow the "）".
    return t(lang, "service.running" if running else "service.down", url=url)


def _counts(lang: str, key: str, counts: dict[str, int]) -> str:
    return t(lang, key, error=counts["error"], warning=counts["warning"], info=counts["info"])


def _header_md(loaded: LoadedSettings, lang: str, banner: str = "", service: str = "") -> str:
    if loaded.load_error:
        status = f"⛔ {loaded.load_error}"
    elif not loaded.exists:
        status = t(lang, "header.missing")
    else:
        status = f"sha256 `{loaded.sha256[:12]}`"
    text = (
        f"{t(lang, 'header.file')}`{loaded.env_path}` · {status}　｜　{service}\n\n"
        f"{_counts(lang, 'header.counts', loaded.counts())}　｜　{t(lang, 'header.restart')}"
    )
    return f"{banner}\n\n{text}" if banner else text


def _overview_md(loaded: LoadedSettings, lang: str, pending: bool = False) -> str:
    rows = "\n".join(f"| {name} | {summary} |" for name, summary in loaded.experiments)
    title = t(lang, "overview.title_pending" if pending else "overview.title")
    return f"{title}\n\n{t(lang, 'overview.headers')}\n|---|---|\n{rows}"


def _issues_md(loaded: LoadedSettings, lang: str, pending: bool = False) -> str:
    title = t(lang, "issues.title_pending" if pending else "issues.title")
    if not loaded.issues:
        return f"{title}\n\n{t(lang, 'issues.none')}"
    return f"{title}\n\n{_issue_lines(loaded.issues)}"


def _cell(text: str) -> str:
    """Plain text inside a Markdown table cell."""
    for char in ("\\", "*", "_", "`", "|", "<", ">"):
        text = text.replace(char, "\\" + char)
    return text.replace("\n", " ")


def _pending_md(plan: Plan, lang: str, *, stale: bool, confirmed: bool) -> str:
    if not plan.diff and not plan.blocking:
        return t(lang, "pending.none")
    rows = "\n".join(
        f"| {t(lang, f'kind.{line.kind}')} | `{line.key}` | {_cell(line.old)} | {_cell(line.new)} "
        f"| {_cell(line.note)} |"
        for line in plan.diff
    )
    parts = [t(lang, "pending.title", count=len(plan.diff))]
    if rows:
        parts.append(f"{t(lang, 'pending.headers')}\n|---|---|---|---|---|\n{rows}")
    if stale:
        parts.append(t(lang, "pending.stale"))
    if plan.blocking:
        parts.append(t(lang, "pending.blocking") + "\n" + _issue_lines(plan.blocking))
    if plan.high_risk:
        parts.append(
            t(lang, "pending.high_risk", labels=join(lang, plan.high_risk))
            + t(lang, "pending.confirmed" if confirmed else "pending.confirm_first")
        )
    return "\n\n".join(parts)


def _saved_banner(result: SaveResult, lang: str, *, running: bool, restored: str = "") -> str:
    keys = join(lang, (f"`{line.key}`" for line in result.diff)) or t(lang, "saved.no_keys")
    backup = t(lang, "saved.backup", name=result.backup.name) if result.backup else ""
    action = (
        t(lang, "saved.restored", name=restored) if restored
        else t(lang, "saved.action", count=len(result.diff))
    )
    restart = t(lang, "saved.running" if running else "saved.next_start")
    return t(lang, "saved.banner", action=action, backup=backup, restart=restart, keys=keys)


def _checks_md(results: list[CheckResult], lang: str) -> str:
    rows = "\n".join(
        f"| {STATUS_ICONS[r.status]} | {target_label(r.target, lang)} | {_cell(r.message)} |"
        for r in results
    )
    return f"{t(lang, 'checks.lead')}\n\n{t(lang, 'checks.headers')}\n|---|---|---|\n{rows}"


def _restore_md(preview: RestorePreview, lang: str) -> str:
    if preview.diff:
        rows = "\n".join(
            f"| {t(lang, f'kind.{line.kind}')} | `{line.key}` | {_cell(line.old)} "
            f"| {_cell(line.new)} |"
            for line in preview.diff
        )
        table = f"{t(lang, 'restore.headers')}\n|---|---|---|---|\n{rows}"
    else:
        table = t(lang, "restore.same_values")
    return (
        f"{t(lang, 'restore.title', name=preview.name, count=len(preview.diff))}\n\n{table}\n\n"
        f"{_counts(lang, 'restore.after', preview.after.counts())}\n\n{t(lang, 'restore.note')}"
    )


# --- Values ------------------------------------------------------------------------


def _field_value(state: FieldState) -> Any:
    """What the component shows; also the baseline for change detection."""
    spec = state.spec
    if spec.widget == "secret":
        return ""
    if spec.secret or spec.widget in {"text", "url", "textarea", "select"}:
        return state.display
    if spec.widget == "toggle":
        if state.value is None:
            # llm_enabled: unset means "use the fallback", show what that is.
            return state.effective_display == "true"
        return bool(state.value)
    if spec.widget == "slider" and state.value is None:
        # llm_temperature: unset means "use the fallback", show what that is.
        try:
            return float(state.effective_display or "")
        except ValueError:
            return spec.minimum if spec.minimum is not None else 0
    return state.value


def _same(a: Any, b: Any) -> bool:
    numbers = (int, float)
    if isinstance(a, numbers) and isinstance(b, numbers) and not isinstance(a, bool):
        return math.isclose(a, b, rel_tol=0, abs_tol=1e-9)
    return a == b


def _to_raw(spec: FieldSpec, value: Any) -> str | None:
    """Component value -> .env text; ``None`` removes the line."""
    if spec.kind == "bool":
        return "true" if value else "false"
    if spec.kind in {"int", "float"}:
        if value is None or value == "":
            return None
        if spec.kind == "int":
            return str(int(round(float(value))))
        return format(float(value), ".12g")
    text = "" if value is None else str(value)
    # An emptied optional text field means "unset", not "set to empty".
    return None if text == "" and spec.optional else text


def _dependency_chain(spec: FieldSpec, specs: dict[str, FieldSpec]) -> list[str]:
    chain: list[str] = []
    while spec.depends_on:
        chain.append(spec.depends_on)
        spec = specs[spec.depends_on]
    return chain


def _file_keys(loaded: LoadedSettings) -> list[str]:
    keys = [
        state.env_key for state in loaded.fields.values()
        if state.source in (Source.ENV_FILE, Source.ENV_FILE_ALIAS) and state.env_key
    ]
    keys += [other.key for other in (*loaded.unknown, *loaded.external)]
    return sorted(set(keys))


def _other_rows(items) -> list[list[Any]]:
    return [[item.key, item.display, item.line or "", item.note] for item in items]


# --- UI ------------------------------------------------------------------------------


def _component(spec: FieldSpec, placeholder: str | None = None) -> gr.components.Component:
    common: dict[str, Any] = {"label": spec.label}
    if spec.widget == "toggle":
        return gr.Checkbox(**common)
    if spec.widget == "number":
        return gr.Number(
            minimum=spec.minimum,
            maximum=spec.maximum,
            step=spec.step or 1,
            precision=0 if spec.kind == "int" else None,
            placeholder=placeholder,
            **common,
        )
    if spec.widget == "slider":
        return gr.Slider(
            minimum=spec.minimum if spec.minimum is not None else 0,
            maximum=spec.maximum if spec.maximum is not None else 1,
            step=spec.step or 0.01,
            **common,
        )
    if spec.widget == "select":
        return gr.Dropdown(choices=list(spec.options or ()), allow_custom_value=True, **common)
    if spec.widget == "secret":
        return gr.Textbox(type="password", max_lines=1, **common)
    if spec.widget == "textarea":
        return gr.Textbox(lines=3, placeholder=placeholder, **common)
    return gr.Textbox(max_lines=1, placeholder=placeholder, **common)


def build_app(
    admin: SettingsAdmin,
    *,
    recommender_url: str = DEFAULT_RECOMMENDER_URL,
    languages: Sequence[str] = LANGS,
) -> gr.Blocks:
    """One page per language; the first is the home page at ``/``, the rest at ``/<lang>``."""
    home, *others = languages
    with gr.Blocks(title="TAN Recommender Settings", analytics_enabled=False) as demo:
        if others:
            gr.Navbar(main_page_name=LANG_NAMES[home])
        _build_page(demo, admin.with_lang(home), home, recommender_url)
    for lang in others:
        with demo.route(LANG_NAMES[lang], f"/{lang}"):
            _build_page(demo, admin.with_lang(lang), lang, recommender_url)
    return demo


def _build_page(
    demo: gr.Blocks, admin: SettingsAdmin, lang: str, recommender_url: str
) -> None:
    def _(key: str, /, **params: object) -> str:
        return t(lang, key, **params)

    groups = admin.schema()
    specs = fields_by_name(groups)
    components: dict[str, gr.components.Component] = {}
    clears: dict[str, gr.Checkbox] = {}
    group_issue_mds: list[tuple[GroupSpec, gr.Markdown]] = []
    link: gr.Checkbox | None = None

    # Per field: its one-click values (as .env text) and the row of buttons.
    quick: dict[str, list[tuple[gr.Button, str | None]]] = {}
    quick_rows: dict[str, gr.Row] = {}

    def render(spec: FieldSpec) -> None:
        with gr.Group():
            placeholder = _placeholder(spec, specs, lang)
            if spec.widget == "secret":
                with gr.Row(equal_height=True):
                    components[spec.name] = _component(spec, placeholder)
                    clears[spec.name] = gr.Checkbox(label=_("field.clear"), scale=0, min_width=90)
            else:
                components[spec.name] = _component(spec, placeholder)
            values = _quick_values(spec, specs, lang)
            if values:
                with gr.Row(elem_classes=["quick-values", f"qv-{lang}"]) as row:
                    quick_rows[spec.name] = row
                    quick[spec.name] = [
                        (gr.Button(label, size="sm", variant="secondary", scale=0, min_width=0), raw)
                        for label, raw in values
                    ]

    state = gr.State({"initial": {}, "sha": ""})
    gr.Markdown(_("page.title"))
    with gr.Row():
        header = gr.Markdown()
        reload_button = gr.Button(_("page.reload"), scale=0, min_width=120)

    with gr.Accordion(_("quickstart.title"), open=False) as quickstart:
        gr.Markdown(_("quickstart.guide"))
        preset_state = gr.State({})
        with gr.Row(equal_height=True):
            preset = gr.Dropdown(
                label=_("preset.label"),
                info=_("preset.info"),
                choices=[(_preset_label(p), p.name) for p in admin.profiles()],
                value=None,
            )
            preset_apply = gr.Button(
                _("preset.apply"), interactive=False, scale=0, min_width=140
            )
        preset_note = gr.Markdown()
        preset_items = gr.CheckboxGroup(label=_("preset.items"), choices=[])

    with gr.Row():
        overview = gr.Markdown()
        issues = gr.Markdown()

    with gr.Tabs():
        with gr.Tab(_("tab.settings")):
            with gr.Tabs():
                for group in groups:
                    with gr.Tab(group.label):
                        if group.description:
                            gr.Markdown(f"**{group.description}**")
                        group_issue_mds.append((group, gr.Markdown()))
                        advanced = [spec for spec in group.fields if spec.advanced]
                        for spec in group.fields:
                            if spec.advanced:
                                continue
                            render(spec)
                            if spec.name == _LINKED[-1]:
                                link = gr.Checkbox(value=True, label=_("link_weights"))
                        if advanced:
                            with gr.Accordion(_("advanced", count=len(advanced)), open=False):
                                for spec in advanced:
                                    render(spec)
        with gr.Tab(_("tab.reference")):
            gr.Markdown(_("reference.intro"))
            gr.Dataframe(
                value=_reference_rows(groups, specs, lang),
                headers=_("reference.headers").split("|"),
                interactive=False,
                wrap=True,
                show_search="search",
                column_widths=["10%", "12%", "18%", "12%", "18%", "30%"],
                max_height=640,
            )
        with gr.Tab(_("tab.checks")):
            gr.Markdown(_("checks.intro"))
            with gr.Row():
                check_buttons = {
                    target: gr.Button(target_label(target, lang), size="sm") for target in TARGETS
                }
                check_all = gr.Button(_("checks.all"), variant="primary", size="sm")
            check_results = gr.Markdown()
        with gr.Tab(_("tab.backups")):
            gr.Markdown(_("backups.intro"))
            with gr.Row():
                backup_choice = gr.Dropdown(label=_("backups.label"), choices=[], value=None)
                restore_button = gr.Button(
                    _("backups.restore"), variant="stop", interactive=False, scale=0, min_width=140
                )
            restore_preview = gr.Markdown()
        with gr.Tab(_("tab.other")):
            gr.Markdown(_("other.intro"))
            other_headers = _("other.headers").split("|")
            unknown_df = gr.Dataframe(
                headers=other_headers, label=_("other.unknown_label"), interactive=False
            )
            external_df = gr.Dataframe(
                headers=other_headers, label=_("other.external_label"), interactive=False
            )

    with gr.Group():
        pending = gr.Markdown(_("pending.none"))
        with gr.Row():
            remove_keys = gr.Dropdown(
                label=_("remove_keys.label"),
                info=_("remove_keys.info"),
                multiselect=True,
                choices=[],
            )
            migrate = gr.Checkbox(label=_("migrate"), visible=False)
        with gr.Row():
            confirm = gr.Checkbox(label=_("confirm"), visible=False)
            save_button = gr.Button(
                _("save"), variant="primary", interactive=False, scale=0, min_width=160
            )

    names = list(components)
    secret_names = list(clears)
    field_outputs = [components[name] for name in names]
    clear_outputs = [clears[name] for name in secret_names]
    group_outputs = [markdown for _group, markdown in group_issue_mds]
    edit_inputs = [state, *field_outputs, *clear_outputs, remove_keys, migrate, confirm]
    edit_outputs = [overview, issues, *group_outputs, pending, save_button, confirm]
    quick_names = list(quick_rows)
    quick_outputs = [quick_rows[name] for name in quick_names]
    refresh_outputs = [
        header, quickstart, overview, issues, *group_outputs, *field_outputs, *clear_outputs,
        *quick_outputs, unknown_df, external_df, remove_keys, migrate, confirm, pending,
        save_button, state, backup_choice, restore_preview, restore_button,
    ]
    controllers = sorted({spec.depends_on for spec in specs.values() if spec.depends_on})
    dependents = [name for name in names if specs[name].depends_on]
    dependency_outputs = [components[name] for name in dependents]
    dependency_outputs += [clears[name] for name in dependents if name in clears]
    dependency_outputs += [quick_rows[name] for name in dependents if name in quick_rows]

    def interactivity(toggles: dict[str, bool]) -> dict[str, bool]:
        return {
            name: all(toggles.get(dep, False) for dep in _dependency_chain(specs[name], specs))
            for name in dependents
        }

    def changes_from(args: tuple[Any, ...]) -> tuple[dict, ChangeSet, bool]:
        base, *rest = args
        field_values = dict(zip(names, rest[: len(names)]))
        clear_values = dict(zip(secret_names, rest[len(names): len(names) + len(secret_names)]))
        removed, migrate_value, confirmed = rest[len(names) + len(secret_names):]
        values: dict[str, str | None] = {}
        for name, value in field_values.items():
            spec = specs[name]
            if spec.widget == "secret":
                if clear_values[name]:
                    values[name] = ""
                elif value:
                    values[name] = value
                continue
            if not _same(value, base["initial"].get(name)):
                values[name] = _to_raw(spec, value)
        changes = ChangeSet(
            values=values,
            remove_keys=frozenset(removed or ()),
            migrate_aliases=bool(migrate_value),
        )
        return base, changes, bool(confirmed)

    def refresh(banner: str = "") -> list[Any]:
        loaded = admin.load()
        service = _service_md(recommender_url, recommender_running(recommender_url), lang)
        initial = {name: _field_value(loaded.fields[name]) for name in names}
        enabled = interactivity({name: bool(initial[name]) for name in controllers})
        updates: list[Any] = [
            _header_md(loaded, lang, banner, service),
            # A new .env: the presets are the quickest way to a working one.
            gr.update(open=not loaded.exists),
            _overview_md(loaded, lang),
            _issues_md(loaded, lang),
        ]
        updates += [
            _issue_lines(loaded.issues_for_group(group.key)) for group, _md in group_issue_mds
        ]
        for name in names:
            field_state = loaded.fields[name]
            update: dict[str, Any] = {
                "value": initial[name],
                "info": _field_info(field_state, specs, lang),
                "interactive": enabled.get(name, True),
            }
            if specs[name].widget == "secret":
                update["placeholder"] = _("field.secret_placeholder", display=field_state.display)
            updates.append(gr.update(**update))
        updates += [
            gr.update(value=False, interactive=enabled.get(name, True)) for name in secret_names
        ]
        updates += [gr.update(visible=enabled.get(name, True)) for name in quick_names]
        has_alias = any(s.source is Source.ENV_FILE_ALIAS for s in loaded.fields.values())
        updates += [
            _other_rows(loaded.unknown),
            _other_rows(loaded.external),
            gr.update(choices=_file_keys(loaded), value=[]),
            gr.update(value=False, visible=has_alias),
            gr.update(value=False, visible=False),
            _("pending.none"),
            gr.update(interactive=False),
            {"initial": initial, "sha": loaded.sha256},
            gr.update(
                choices=[
                    (_("backups.choice", name=b.name, modified=b.modified, size=b.size), b.name)
                    for b in admin.backups()
                ],
                value=None,
            ),
            "",
            gr.update(interactive=False),
        ]
        return updates

    def on_edit(*args: Any) -> list[Any]:
        base, changes, confirmed = changes_from(args)
        plan = admin.plan(changes)
        stale = plan.base_sha256 != base["sha"]
        dirty = bool(plan.diff)
        updates: list[Any] = [
            _overview_md(plan.after, lang, dirty), _issues_md(plan.after, lang, dirty)
        ]
        updates += [
            _issue_lines(plan.after.issues_for_group(group.key)) for group, _md in group_issue_mds
        ]
        updates += [
            _pending_md(plan, lang, stale=stale, confirmed=confirmed),
            gr.update(interactive=plan.can_save(confirmed) and not stale),
            gr.update(visible=bool(plan.high_risk)),
        ]
        return updates

    def on_save(*args: Any) -> list[Any]:
        base, changes, confirmed = changes_from(args)
        try:
            result = admin.save(changes, base_sha256=base["sha"], confirmed_high_risk=confirmed)
        except (SaveConflict, SaveRefused) as exc:
            raise gr.Error(str(exc)) from exc
        gr.Info(_("saved.toast", count=len(result.diff)))
        running = recommender_running(recommender_url)
        return refresh(_saved_banner(result, lang, running=running))

    def on_check(targets: list[str], *args: Any) -> str:
        _base, changes, _confirmed = changes_from(args)
        return _checks_md(admin.check(targets, changes, recommender_url=recommender_url), lang)

    def ui_value(name: str, raw: str | None) -> Any:
        """.env text (``None``: empty) as the field's component holds it."""
        if specs[name].widget in _TEXT_WIDGETS:
            return raw or ""
        if raw is None:
            return None
        return admin.typed_value(name, raw)

    def on_preset(name: str | None, *args: Any) -> list[Any]:
        if not name:
            return [gr.update(choices=[], value=[]), {}, gr.update(interactive=False), ""]
        profile = admin.profile(name)
        _base, current, _confirmed = changes_from(args)
        form = dict(zip(names, args[1: len(names) + 1]))
        preset_changes, _plan = admin.profile_plan(name)
        # Against the form as it stands: unsaved edits count as current.
        plan = admin.plan(ChangeSet(values={**current.values, **preset_changes.values}))
        choices, selected, values = [], [], {}
        for line in plan.diff:
            name_ = line.field_name
            if name_ not in preset_changes.values:
                continue
            spec = specs[name_]
            # Already what the form shows (e.g. the preset spells out a
            # default): adopting it would change nothing.
            if spec.widget != "secret" and _same(
                ui_value(name_, preset_changes.values[name_]), form[name_]
            ):
                continue
            choices.append((f"{line.key}: {line.old} → {line.new}", name_))
            values[name_] = preset_changes.values[name_]
            # A prerequisite fills a gap; it does not replace a value already there.
            keeps_value = name_ in profile.fill_if_empty and form[name_] not in ("", None)
            if not spec.secret and spec.group != "spotify" and not keeps_value:
                selected.append(name_)
        return [
            gr.update(choices=choices, value=selected), values,
            gr.update(interactive=bool(choices)), _preset_note(profile, lang),
        ]

    def on_preset_apply(selected: list[str], values: dict[str, str]) -> list[Any]:
        chosen = [name for name in (selected or ()) if name in values]
        updates: list[Any] = []
        for name in names:
            if name not in chosen:
                updates.append(gr.skip())
                continue
            updates.append(gr.update(value=ui_value(name, values[name])))
        gr.Info(_("preset.applied", count=len(chosen)))
        return updates

    def on_backup_choice(name: str | None) -> list[Any]:
        if not name:
            return ["", gr.update(interactive=False)]
        return [_restore_md(admin.restore_preview(name), lang), gr.update(interactive=True)]

    def on_restore(name: str | None, base: dict) -> list[Any]:
        if not name:
            raise gr.Error(_("backups.pick_first"))
        try:
            result = admin.restore(name, base_sha256=base["sha"])
        except (SaveConflict, SaveRefused) as exc:
            raise gr.Error(str(exc)) from exc
        gr.Info(_("backups.restored_toast", name=name))
        running = recommender_running(recommender_url)
        return refresh(_saved_banner(result, lang, running=running, restored=name))

    def on_toggle(*toggle_values: bool) -> list[Any]:
        enabled = interactivity(dict(zip(controllers, toggle_values)))
        updates = [gr.update(interactive=enabled[name]) for name in dependents]
        updates += [gr.update(interactive=enabled[name]) for name in dependents if name in clears]
        updates += [gr.update(visible=enabled[name]) for name in dependents if name in quick_rows]
        return updates

    def link_weights(value: float, linked: bool) -> Any:
        return gr.update(value=round(1 - value, 6)) if linked else gr.skip()

    private: dict[str, Any] = {"api_visibility": "private"}
    edit: dict[str, Any] = {
        "fn": on_edit, "inputs": edit_inputs, "outputs": edit_outputs,
        "trigger_mode": "always_last", **private,
    }

    demo.load(refresh, outputs=refresh_outputs, **private)
    reload_button.click(refresh, outputs=refresh_outputs, **private)
    save_button.click(on_save, inputs=edit_inputs, outputs=refresh_outputs, **private)

    def check_handler(targets: list[str]):
        def handler(*args: Any) -> str:
            return on_check(targets, *args)
        handler.__name__ = "on_check"
        return handler

    for target, button in check_buttons.items():
        button.click(check_handler([target]), edit_inputs, [check_results], **private)
    check_all.click(check_handler(list(TARGETS)), edit_inputs, [check_results], **private)
    preset.input(
        on_preset, [preset, *edit_inputs],
        [preset_items, preset_state, preset_apply, preset_note], **private,
    )
    preset_apply.click(
        on_preset_apply, [preset_items, preset_state], field_outputs, **private
    ).then(**edit)
    backup_choice.input(
        on_backup_choice, [backup_choice], [restore_preview, restore_button], **private
    )
    restore_button.click(on_restore, [backup_choice, state], refresh_outputs, **private)

    # A programmatic update does not fire .input, so the edit handler is
    # chained with .then wherever one control moves another.
    lyrics, audio = components[_LINKED[0]], components[_LINKED[1]]
    partner = {_LINKED[0]: audio, _LINKED[1]: lyrics}

    def quick_handler(name: str, raw: str | None):
        def on_quick_value() -> Any:
            return ui_value(name, raw)
        return on_quick_value

    for name, buttons in quick.items():
        for button, raw in buttons:
            event = button.click(quick_handler(name, raw), outputs=[components[name]], **private)
            if name in partner:
                event = event.then(
                    link_weights, [components[name], link], [partner[name]], **private
                )
            event.then(**edit)
    lyrics.input(link_weights, [lyrics, link], [audio], **private).then(**edit)
    audio.input(link_weights, [audio, link], [lyrics], **private).then(**edit)
    controller_inputs = [components[name] for name in controllers]
    for name in controllers:
        components[name].input(
            on_toggle, controller_inputs, dependency_outputs, **private
        ).then(**edit)
    for name, component in components.items():
        if name not in _LINKED and name not in controllers:
            component.input(**edit)
    for control in (*clears.values(), remove_keys, migrate, confirm):
        control.input(**edit)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--env-file",
        type=Path,
        default=Path(RecommenderCoreSettings.model_config["env_file"]),
        help="the .env to edit (default: the one the recommender reads)",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=int(PROCESS_ENV.get("SETTINGS_UI_PORT", DEFAULT_PORT)),
    )
    parser.add_argument("--no-browser", action="store_true", help="do not open a browser tab")
    parser.add_argument(
        "--recommender-url",
        default=PROCESS_ENV.get("SETTINGS_UI_RECOMMENDER_URL", DEFAULT_RECOMMENDER_URL),
        help="where the recommender runs, for its status and the Spotify callback check",
    )
    args = parser.parse_args()

    password = PROCESS_ENV.get("SETTINGS_UI_PASSWORD")
    auth = [(PROCESS_ENV.get("SETTINGS_UI_USER", "admin"), password)] if password else None

    admin = SettingsAdmin(env_file=args.env_file.resolve(), process_env=PROCESS_ENV)
    # Fixed, not configurable: this tool reads secrets and writes .env.
    build_app(admin, recommender_url=args.recommender_url).launch(
        server_name=HOST,
        server_port=args.port,
        share=False,
        mcp_server=False,
        enable_monitoring=False,
        footer_links=[],
        css=CSS,
        auth=auth,
        inbrowser=not args.no_browser,
    )


if __name__ == "__main__":
    main()
