"""Local GUI for editing backend/.env.

A thin Gradio layer over ``app.infra.config_editor``: every decision about what
may be written lives there. Binds to 127.0.0.1 only. The language choice lives
in the browser session and is never written anywhere; a new session starts in
Japanese.

Besides editing, it covers a deployment from scratch: a missing ``.env`` is
created from ``.env.example`` plus the form, an old one can be completed with
the keys it lacks, and the deployment check looks at what the file points to
(database and migrations, external services, driver context file, launcher).

Run from the backend directory::

    uv run python -m tools.settings_ui

or double-click ``settings_ui_start.bat``.
"""

from __future__ import annotations

import argparse
from collections import Counter
from collections.abc import Mapping, Sequence
from datetime import datetime
from pathlib import Path
from typing import Any

from app.infra.config_editor import catalog, editor, preflight
from app.infra.config_editor.catalog import FieldSpec
from app.infra.config_editor.env_file import EnvRenderError
from app.infra.config_editor.i18n import DEFAULT_LANGUAGE, LANGUAGE_NAMES, LANGUAGES, t
from app.infra.config_editor.i18n import field_label as _label
from app.infra.config_editor.i18n import field_note as _note
from app.infra.config_editor.presets import EXECUTING_PRESETS, MODE_SWITCHES, PRESETS, detect_mode
from app.infra.config_editor.validation import Report, high_risk_changes


DEFAULT_PORT = 17861

_VISIBLE_TIERS = ("switch", "connection", "secret")
# Longer key lists are cut, so a very old file does not bury the other findings.
_MAX_LISTED_KEYS = 12

_STATUS_ICON = {"ok": "✅", "info": "ℹ️", "warning": "⚠", "error": "❌", "skipped": "⏭"}


# ---------------------------------------------------------------------------
# Text builders. Pure functions of (language, data) so they can be tested
# without a browser.
# ---------------------------------------------------------------------------


def field_label(language: str, spec: FieldSpec) -> str:
    label = _label(language, spec.name)
    if spec.ui.risk == "high":
        label += f"  ⚠ {t(language, 'ui.risk_high')}"
    elif spec.ui.risk == "caution":
        label += f"  △ {t(language, 'ui.risk_caution')}"
    return label


def _range_text(spec: FieldSpec) -> str | None:
    if spec.minimum is None and spec.maximum is None:
        return None
    low = "" if spec.minimum is None else f"{spec.minimum:g}"
    high = "" if spec.maximum is None else f"{spec.maximum:g}"
    return f"{low} – {high}"


def field_info(language: str, spec: FieldSpec, snapshot: editor.Snapshot | None) -> str:
    parts = [f"{spec.key}"]
    if spec.is_locked:
        reason = t(language, f"lock.{spec.ui.locked}")
        parts.append(f"🔒 {t(language, 'ui.locked', reason=reason)}")
    if spec.is_secret:
        is_set = snapshot is not None and editor.secret_is_set(snapshot, spec.key)
        parts.append(t(language, "ui.secret_set" if is_set else "ui.secret_unset"))
    else:
        parts.append(t(language, "ui.default", value=spec.default_text() or '""'))
    range_text = _range_text(spec)
    if range_text:
        parts.append(t(language, "ui.range", range=range_text))
    if spec.ui.requires:
        keys = ", ".join(name.upper() for name in spec.ui.requires)
        parts.append(t(language, "ui.requires", keys=keys))
    if spec.ui.pending_signoff:
        parts.append(f"⚠ {t(language, 'ui.pending_signoff')}")
    note = _note(language, spec.name)
    if note:
        parts.append(note)
    return " · ".join(parts)


def header_markdown(
    language: str, snapshot: editor.Snapshot, findings: editor.Findings | None
) -> str:
    lines = [f"**{t(language, 'ui.file_label')}**: `{snapshot.path}`"]
    if not snapshot.exists:
        lines.append(f"\n⚠ {t(language, 'ui.file_missing')}")
        return "\n".join(lines)
    if snapshot.mtime is not None:
        stamp = datetime.fromtimestamp(snapshot.mtime).strftime("%Y-%m-%d %H:%M:%S")
        lines[0] += f"　{t(language, 'ui.last_modified')}: {stamp}"

    items: list[str] = []
    if findings is not None:
        if findings.env_overrides:
            keys = ", ".join(f"`{key}`" for key in findings.env_overrides)
            items.append(f"⚠ {t(language, 'ui.env_override', keys=keys)}")
            items.append(f"　{t(language, 'ui.env_override_note')}")
        for key, suggestion in findings.unknown_keys:
            if suggestion:
                items.append(
                    f"⚠ {t(language, 'ui.unknown_key', key=f'`{key}`', suggestion=f'`{suggestion}`')}"
                )
            else:
                items.append(f"⚠ {t(language, 'ui.unknown_key_plain', key=f'`{key}`')}")
        for key in findings.retired_keys:
            reason = t(language, f"retired.{catalog.RETIRED_KEYS[key]}")
            items.append(f"ℹ️ {t(language, 'ui.retired_key', key=f'`{key}`', reason=reason)}")
        if findings.duplicate_keys:
            keys = ", ".join(f"`{key}`" for key in findings.duplicate_keys)
            items.append(f"⚠ {t(language, 'ui.duplicate_key', keys=keys)}")
        if findings.expanded_keys:
            keys = ", ".join(f"`{key}`" for key in findings.expanded_keys)
            items.append(f"⚠ {t(language, 'ui.expanded', keys=keys)}")
        if findings.error_lines:
            numbers = ", ".join(str(line) for line in findings.error_lines)
            items.append(f"⚠ {t(language, 'ui.parse_error', lines=numbers)}")
        if findings.missing_keys:
            missing = findings.missing_keys
            text = t(language, "ui.missing_keys", count=len(missing), keys=_key_list(missing))
            items.append(f"⚠ {text}")
            items.append(f"　{t(language, 'ui.missing_keys_note')}")
    lines.append(f"\n**{t(language, 'ui.findings_title')}**\n")
    if items:
        lines.extend(f"- {item}" for item in items)
    else:
        lines.append(t(language, "ui.no_findings"))
    return "\n".join(lines)


def _key_list(keys: Sequence[str]) -> str:
    shown = ", ".join(f"`{key}`" for key in keys[:_MAX_LISTED_KEYS])
    return shown + (", …" if len(keys) > _MAX_LISTED_KEYS else "")


def mode_markdown(language: str, switches: Mapping[str, bool]) -> str:
    mode = detect_mode(switches)
    name = t(language, f"preset.{mode}") if mode else t(language, "ui.mode_custom")
    text = f"**{t(language, 'ui.detected_mode', mode=name)}**"
    if mode in EXECUTING_PRESETS:
        text += f"　⚠ {t(language, 'ui.executing_preset')}"
    return text


def _issue_line(language: str, issue: Any) -> str:
    if issue.code == "field":
        key = issue.keys[0]
        spec = catalog.by_key().get(key)
        name = _label(language, spec.name) if spec else key
        return f"- **{name}** (`{key}`): {issue.detail}"
    if issue.code == "model":
        keys = ", ".join(f"`{key}`" for key in issue.keys)
        suffix = f" ({keys})" if keys else ""
        return f"- **{t(language, 'ui.model_error')}**{suffix}: {issue.detail}"
    return f"- {t(language, f'rule.{issue.code}')}"


def report_markdown(
    language: str,
    changes: Mapping[str, str],
    report: Report,
    *,
    filled: int = 0,
    creating: bool = False,
) -> str:
    lines: list[str] = []
    if creating:
        lines.append(t(language, "ui.will_create"))
    if changes:
        keys = ", ".join(f"`{key}`" for key in changes)
        lines.append(t(language, "ui.changes", count=len(changes), keys=keys))
    elif not creating and not filled:
        lines.append(t(language, "ui.no_changes"))
    if filled:
        lines.append(t(language, "ui.will_fill", count=filled))

    if report.errors:
        lines.append(f"\n### ❌ {t(language, 'ui.errors_title')}")
        lines.extend(_issue_line(language, issue) for issue in report.errors)
    if report.warnings:
        lines.append(f"\n### ⚠ {t(language, 'ui.warnings_title')}")
        lines.extend(_issue_line(language, issue) for issue in report.warnings)

    risky = high_risk_changes(changes)
    if risky:
        keys = ", ".join(f"`{key}`" for key in risky)
        lines.append(f"\n**⚠ {t(language, 'ui.high_risk_title', keys=keys)}**")

    if report.ok and (changes or creating or filled):
        # With high-risk changes the save still needs the confirmation box, so
        # "ready to save" would be misleading.
        if not risky:
            lines.append(f"\n✅ {t(language, 'ui.validation_ok')}")
        # Filled-in keys keep their effective values, so they restart nothing.
        targets = all_processes() if creating else editor.restart_targets(changes)
        if targets:
            lines.append(f"\n{restart_line(language, targets)}")
    return "\n".join(lines)


def all_processes() -> tuple[str, ...]:
    """Every process that reads the file; all of them see a new file."""

    return editor.restart_targets({spec.key: "" for spec in catalog.fields()})


def restart_line(language: str, targets: Sequence[str]) -> str:
    names = ", ".join(t(language, f"process.{target}") for target in targets)
    return t(language, "ui.restart_required", targets=names)


def diff_markdown(language: str, diff_text: str) -> str:
    if not diff_text:
        return t(language, "ui.diff_empty")
    return f"**{t(language, 'ui.diff_title')}**\n\n```diff\n{diff_text}\n```"


def preset_choices(language: str) -> list[tuple[str, str]]:
    return [(t(language, f"preset.{name}"), name) for name in PRESETS]


def fill_update(language: str, snapshot: editor.Snapshot) -> dict[str, Any]:
    """Label and visibility of the "write the missing keys" checkbox."""

    missing = editor.missing_keys(snapshot) if snapshot.exists else ()
    return {
        "label": t(language, "ui.fill_missing", count=len(missing)),
        "visible": bool(missing),
    }


def preflight_markdown(language: str, checks: Sequence[preflight.Check]) -> str:
    counts = Counter(check.status for check in checks)
    summary = " / ".join(
        f"{_STATUS_ICON[status]} {t(language, f'preflight.status.{status}')} {counts[status]}"
        for status in preflight.STATUSES
        if counts[status]
    )
    blocks = [f"**{t(language, 'preflight.summary', summary=summary)}**"]
    for check in checks:
        name = t(language, f"preflight.check.{check.id}")
        # In running text the values read as code; the fixes place them inside
        # code blocks themselves, so they get the raw values.
        shown = {key: f"`{value}`" for key, value in check.params.items()}
        message = t(language, f"preflight.msg.{check.message}", **shown)
        blocks.append(f"{_STATUS_ICON[check.status]} **{name}** — {message}")
        if check.fix:
            fix = t(language, f"preflight.fix.{check.fix}", **check.params)
            blocks.append(f"**{t(language, 'preflight.fix_label')}**: {fix}")
    return "\n\n".join(blocks)


# ---------------------------------------------------------------------------
# Gradio wiring
# ---------------------------------------------------------------------------


def build_ui(env_path: Path = editor.ENV_PATH, example_path: Path = editor.EXAMPLE_PATH) -> Any:
    try:
        import gradio as gr
    except ImportError as exc:  # pragma: no cover - gradio is a declared dependency
        raise RuntimeError("Gradio is not installed. Run: uv sync") from exc

    lang0 = DEFAULT_LANGUAGE

    field_components: list[tuple[FieldSpec, Any]] = []
    clear_components: list[tuple[FieldSpec, Any]] = []
    # (component, function(language) -> gr.update) for everything else with text.
    static: list[tuple[Any, Any]] = []

    def add_field(spec: FieldSpec) -> None:
        common = {
            "label": field_label(lang0, spec),
            "info": field_info(lang0, spec, None),
            "interactive": not spec.is_locked,
        }
        if spec.kind == "bool":
            component = gr.Checkbox(**common)
        elif spec.is_secret:
            component = gr.Textbox(type="password", **common)
            clear = gr.Checkbox(label=t(lang0, "ui.clear_secret"), value=False)
            clear_components.append((spec, clear))
        else:
            component = gr.Textbox(**common)
        field_components.append((spec, component))

    with gr.Blocks(title=t(lang0, "ui.title"), analytics_enabled=False) as demo:
        lang_state = gr.State(DEFAULT_LANGUAGE)
        snap_state = gr.State(None)

        with gr.Row():
            title_md = gr.Markdown(f"# {t(lang0, 'ui.title')}")
            lang_dd = gr.Dropdown(
                choices=[(LANGUAGE_NAMES[code], code) for code in LANGUAGES],
                value=DEFAULT_LANGUAGE,
                label=t(lang0, "ui.language"),
                scale=0,
                min_width=160,
            )
        static.append((title_md, lambda lang: gr.update(value=f"# {t(lang, 'ui.title')}")))
        static.append((lang_dd, lambda lang: gr.update(label=t(lang, "ui.language"))))
        intro_md = gr.Markdown(t(lang0, "ui.intro"))
        static.append((intro_md, lambda lang: gr.update(value=t(lang, "ui.intro"))))
        header_md = gr.Markdown()
        create_btn = gr.Button(t(lang0, "ui.create_from_example"), visible=False)

        with gr.Accordion(t(lang0, "group.run_mode"), open=True) as mode_acc:
            static.append((mode_acc, lambda lang: gr.update(label=t(lang, "group.run_mode"))))
            preset_hint = gr.Markdown(t(lang0, "ui.preset_hint"))
            static.append((preset_hint, lambda lang: gr.update(value=t(lang, "ui.preset_hint"))))
            with gr.Row():
                preset_dd = gr.Dropdown(
                    choices=preset_choices(lang0), value=None, label=t(lang0, "ui.preset")
                )
                apply_btn = gr.Button(t(lang0, "ui.apply_preset"), scale=0)
            static.append(
                (
                    preset_dd,
                    lambda lang: gr.update(
                        label=t(lang, "ui.preset"), choices=preset_choices(lang)
                    ),
                )
            )
            static.append((apply_btn, lambda lang: gr.update(value=t(lang, "ui.apply_preset"))))
            mode_md = gr.Markdown()
            with gr.Row():
                for name in MODE_SWITCHES:
                    add_field(catalog.by_name(name))
            with gr.Row():
                for spec in catalog.in_group("run_mode"):
                    if spec.name not in MODE_SWITCHES:
                        add_field(spec)

        for group in catalog.GROUP_ORDER:
            if group == "run_mode":
                continue
            members = catalog.in_group(group)
            visible = [spec for spec in members if spec.ui.tier in _VISIBLE_TIERS]
            advanced = [spec for spec in members if spec.ui.tier not in _VISIBLE_TIERS]
            with gr.Accordion(t(lang0, f"group.{group}"), open=False) as group_acc:
                static.append(
                    (group_acc, lambda lang, g=group: gr.update(label=t(lang, f"group.{g}")))
                )
                for spec in visible:
                    add_field(spec)
                if advanced:
                    with gr.Accordion(
                        t(lang0, "ui.advanced", count=len(advanced)), open=False
                    ) as advanced_acc:
                        static.append(
                            (
                                advanced_acc,
                                lambda lang, n=len(advanced): gr.update(
                                    label=t(lang, "ui.advanced", count=n)
                                ),
                            )
                        )
                        for spec in advanced:
                            add_field(spec)

        fill_cb = gr.Checkbox(label=t(lang0, "ui.fill_missing", count=0), value=False)
        confirm_cb = gr.Checkbox(label=t(lang0, "ui.confirm_high_risk"), value=False)
        with gr.Row():
            validate_btn = gr.Button(t(lang0, "ui.validate"))
            save_btn = gr.Button(t(lang0, "ui.save"), variant="primary")
            reload_btn = gr.Button(t(lang0, "ui.reload"))
        for button, key in ((validate_btn, "validate"), (save_btn, "save"), (reload_btn, "reload")):
            static.append((button, lambda lang, k=key: gr.update(value=t(lang, f"ui.{k}"))))
        result_md = gr.Markdown()
        diff_md = gr.Markdown()

        with gr.Accordion(t(lang0, "preflight.title"), open=True) as preflight_acc:
            static.append((preflight_acc, lambda lang: gr.update(label=t(lang, "preflight.title"))))
            preflight_intro = gr.Markdown(t(lang0, "preflight.intro"))
            static.append(
                (preflight_intro, lambda lang: gr.update(value=t(lang, "preflight.intro")))
            )
            preflight_btn = gr.Button(t(lang0, "preflight.run"))
            static.append((preflight_btn, lambda lang: gr.update(value=t(lang, "preflight.run"))))
            preflight_md = gr.Markdown()

        field_list = [component for _, component in field_components]
        clear_list = [component for _, component in clear_components]
        static_list = [component for component, _ in static]
        # The order of the form inputs, for callers that drive the event
        # handlers without a browser (the tests).
        demo.form_field_keys = tuple(spec.key for spec, _ in field_components)
        demo.form_clear_keys = tuple(spec.key for spec, _ in clear_components)
        switch_list = [
            component for spec, component in field_components if spec.name in MODE_SWITCHES
        ]
        form_inputs = [*field_list, *clear_list]
        all_outputs = [
            lang_state,
            snap_state,
            *field_list,
            *clear_list,
            *static_list,
            create_btn,
            header_md,
            mode_md,
            result_md,
            diff_md,
            confirm_cb,
            fill_cb,
        ]

        def read_form(values: Sequence[Any]) -> tuple[dict[str, Any], dict[str, bool]]:
            fields_part = values[: len(field_components)]
            clears_part = values[len(field_components) :]
            widgets = {spec.key: value for (spec, _), value in zip(field_components, fields_part)}
            clears = {spec.key: bool(v) for (spec, _), v in zip(clear_components, clears_part)}
            return widgets, clears

        def render(
            lang: str,
            snapshot: editor.Snapshot,
            *,
            reset: bool,
            switches: Mapping[str, bool] | None = None,
            result: str = "",
            diff_text: str = "",
        ) -> list[Any]:
            initial = editor.initial_widget_values(snapshot) if reset else {}
            field_updates = []
            for spec, _ in field_components:
                update: dict[str, Any] = {
                    "label": field_label(lang, spec),
                    "info": field_info(lang, spec, snapshot),
                }
                if reset:
                    update["value"] = initial[spec.key]
                field_updates.append(gr.update(**update))
            clear_updates = [
                gr.update(label=t(lang, "ui.clear_secret"), **({"value": False} if reset else {}))
                for _ in clear_components
            ]
            if switches is None:
                values = initial or editor.initial_widget_values(snapshot)
                switches = {name: bool(values[name.upper()]) for name in MODE_SWITCHES}
            return [
                lang,
                snapshot,
                *field_updates,
                *clear_updates,
                *(builder(lang) for _, builder in static),
                gr.update(value=t(lang, "ui.create_from_example"), visible=not snapshot.exists),
                header_markdown(lang, snapshot, editor.findings(snapshot)),
                mode_markdown(lang, switches),
                result,
                diff_text,
                gr.update(label=t(lang, "ui.confirm_high_risk"), value=False),
                gr.update(**fill_update(lang, snapshot), **({"value": False} if reset else {})),
            ]

        def load() -> editor.Snapshot:
            # A missing file is shown, validated and saved on top of the example.
            return editor.load(env_path, example_path)

        def on_refresh(lang: str) -> list[Any]:
            return render(lang or DEFAULT_LANGUAGE, load(), reset=True)

        def on_create(lang: str) -> list[Any]:
            try:
                snapshot = editor.create_from_example(env_path, example_path)
            except FileExistsError:
                snapshot = load()
            return render(lang, snapshot, reset=True)

        def on_language(lang: str, snapshot: editor.Snapshot | None, *switch_values: bool):
            snapshot = snapshot or load()
            switches = dict(zip(MODE_SWITCHES, (bool(v) for v in switch_values)))
            return render(lang, snapshot, reset=False, switches=switches)

        def on_preset(name: str | None, lang: str, *switch_values: bool):
            if not name:
                current = dict(zip(MODE_SWITCHES, (bool(v) for v in switch_values)))
                return [*switch_values, mode_markdown(lang, current)]
            values = PRESETS[name]
            return [*values, mode_markdown(lang, dict(zip(MODE_SWITCHES, values)))]

        def on_switch(lang: str, *switch_values: bool) -> str:
            return mode_markdown(lang, dict(zip(MODE_SWITCHES, (bool(v) for v in switch_values))))

        def plan(
            snapshot: editor.Snapshot, fill: bool, values: Sequence[Any]
        ) -> tuple[dict[str, Any], dict[str, str], dict[str, str], bool]:
            """(widgets, changes, everything a save would write, fill)."""

            widgets, clears = read_form(values)
            changes = editor.collect_changes(snapshot, widgets, clears)
            # A new file is the whole example already; nothing is missing.
            fill = bool(fill) and snapshot.exists
            return widgets, changes, editor.planned_writes(snapshot, changes, fill), fill

        def outline(
            lang: str,
            snapshot: editor.Snapshot,
            changes: Mapping[str, str],
            writes: Mapping[str, str],
            report: Report,
        ) -> str:
            return report_markdown(
                lang,
                changes,
                report,
                filled=len(writes) - len(changes),
                creating=not snapshot.exists,
            )

        def on_validate(snapshot: editor.Snapshot | None, lang: str, fill: bool, *values: Any):
            snapshot = snapshot or load()
            _, changes, writes, fill = plan(snapshot, fill, values)
            report = editor.check(snapshot, changes)
            try:
                diff_text = editor.diff(snapshot, changes, example_path, fill_missing=fill)
            except EnvRenderError as exc:
                return f"❌ {t(lang, 'ui.render_error', detail=exc)}", ""
            return (
                outline(lang, snapshot, changes, writes, report),
                diff_markdown(lang, diff_text),
            )

        def on_preflight(snapshot: editor.Snapshot | None, lang: str, fill: bool, *values: Any):
            snapshot = snapshot or load()
            _, _, writes, _ = plan(snapshot, fill, values)
            return preflight_markdown(lang, preflight.run(editor.candidate(snapshot, writes)))

        def on_save(
            snapshot: editor.Snapshot | None,
            lang: str,
            confirmed: bool,
            fill: bool,
            *values: Any,
        ):
            snapshot = snapshot or load()
            widgets, changes, writes, fill = plan(snapshot, fill, values)
            switches = {
                name: bool(widgets[name.upper()])
                for name in MODE_SWITCHES
                if name.upper() in widgets
            }

            def failed(message: str) -> list[Any]:
                # Keep the user's edits and the diff on screen so they can fix
                # the problem and save again.
                try:
                    diff_text = diff_markdown(
                        lang, editor.diff(snapshot, changes, example_path, fill_missing=fill)
                    )
                except EnvRenderError:
                    diff_text = ""
                return render(
                    lang,
                    snapshot,
                    reset=False,
                    switches=switches,
                    result=message,
                    diff_text=diff_text,
                )

            try:
                result = editor.save(
                    snapshot,
                    changes,
                    confirmed=bool(confirmed),
                    example=example_path,
                    fill_missing=fill,
                )
            except editor.ConcurrentModificationError:
                return failed(f"❌ {t(lang, 'ui.concurrent')}")
            except editor.ValidationFailedError as exc:
                return failed(outline(lang, snapshot, changes, writes, exc.report))
            except editor.ConfirmationRequiredError:
                report = editor.check(snapshot, changes)
                return failed(
                    f"⚠ **{t(lang, 'ui.confirm_required')}**\n\n"
                    + outline(lang, snapshot, changes, writes, report)
                )
            except EnvRenderError as exc:
                return failed(f"❌ {t(lang, 'ui.render_error', detail=exc)}")

            if not (changes or result.filled or result.created):
                message = t(lang, "ui.no_changes")
            else:
                parts = [f"✅ {t(lang, 'ui.created' if result.created else 'ui.saved')}"]
                if result.backup is not None:
                    parts.append(t(lang, "ui.backup", path=f"`{result.backup}`"))
                if result.filled:
                    parts.append(t(lang, "ui.filled", count=len(result.filled)))
                if result.restart:
                    parts.append(restart_line(lang, result.restart))
                message = "\n\n".join(parts)
            return render(lang, result.snapshot, reset=True, result=message)

        demo.load(on_refresh, inputs=[lang_state], outputs=all_outputs)
        reload_btn.click(on_refresh, inputs=[lang_state], outputs=all_outputs)
        create_btn.click(on_create, inputs=[lang_state], outputs=all_outputs)
        lang_dd.change(on_language, inputs=[lang_dd, snap_state, *switch_list], outputs=all_outputs)
        apply_btn.click(
            on_preset,
            inputs=[preset_dd, lang_state, *switch_list],
            outputs=[*switch_list, mode_md],
        ).then(
            on_validate,
            inputs=[snap_state, lang_state, fill_cb, *form_inputs],
            outputs=[result_md, diff_md],
        )
        for switch in switch_list:
            switch.input(on_switch, inputs=[lang_state, *switch_list], outputs=[mode_md])
        validate_btn.click(
            on_validate,
            inputs=[snap_state, lang_state, fill_cb, *form_inputs],
            outputs=[result_md, diff_md],
        )
        save_btn.click(
            on_save,
            inputs=[snap_state, lang_state, confirm_cb, fill_cb, *form_inputs],
            outputs=all_outputs,
        )
        preflight_btn.click(
            on_preflight,
            inputs=[snap_state, lang_state, fill_cb, *form_inputs],
            outputs=[preflight_md],
        )

    return demo


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Local editor for backend/.env")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument(
        "--env-file",
        type=Path,
        default=editor.ENV_PATH,
        help="file to edit (default: backend/.env); useful for trying the editor on a copy",
    )
    args = parser.parse_args(argv)
    # Loopback only: this UI writes a file that holds credentials.
    build_ui(env_path=args.env_file.resolve()).launch(
        server_name="127.0.0.1", server_port=args.port, share=False
    )


if __name__ == "__main__":
    main()
