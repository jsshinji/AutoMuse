from __future__ import annotations

from pathlib import Path
from typing import Any

import gradio as gr
import pytest
from dotenv import dotenv_values

from tan_recommender.infrastructure.settings import RecommenderCoreSettings
from tan_recommender.infrastructure.settings_meta import GROUPS

import app
from schema import build_schema, fields_by_name
from service import SettingsAdmin


_SECRET = "sk-test-0123456789abcdef"


def test_schema_covers_every_field_once_in_group_order() -> None:
    groups = build_schema()

    assert [group.key for group in groups] == [group.key for group in GROUPS]
    assert sorted(fields_by_name(groups)) == sorted(RecommenderCoreSettings.model_fields)


def test_hard_bounds_fill_missing_display_bounds() -> None:
    specs = fields_by_name(build_schema())

    ratio = specs["audio_retrieval_ab_treatment_ratio"]
    assert (ratio.minimum, ratio.maximum) == (0.0, 1.0)
    tokens = specs["llm_max_output_tokens"]
    assert (tokens.minimum, tokens.maximum) == (1, 4096)


def test_canonical_env_name_is_the_first_alias() -> None:
    spec = fields_by_name(build_schema())["embedding_model_version"]

    assert spec.env_name == "EMBEDDING_MODEL_VERSION"
    assert spec.alias_env_names == ("OPENAI_EMBED_MODEL_VERSION",)


def test_kinds_are_derived_from_annotations() -> None:
    specs = fields_by_name(build_schema())

    assert (specs["llm_enabled"].kind, specs["llm_enabled"].optional) == ("bool", True)
    assert (specs["chroma_port"].kind, specs["chroma_port"].optional) == ("int", True)
    assert (specs["fusion_weight_audio"].kind, specs["fusion_weight_audio"].optional) == ("float", False)


# --- value conversion ------------------------------------------------------------


@pytest.mark.parametrize(
    ("name", "value", "raw"),
    [
        ("audio_retrieval_enabled", True, "true"),
        ("audio_retrieval_enabled", False, "false"),
        ("recommender_max_per_artist", 3.0, "3"),
        ("chroma_port", None, None),
        ("fusion_weight_audio", 0.35, "0.35"),
        ("fusion_weight_audio", 0.1 + 0.2, "0.3"),
        ("chroma_host", "", None),  # optional: emptied means unset
        ("audio_embedding_model_version", "", ""),  # required str: explicit empty
        ("llm_model", "local", "local"),
    ],
)
def test_to_raw(name: str, value: Any, raw: str | None) -> None:
    assert app._to_raw(fields_by_name(build_schema())[name], value) == raw


# --- handlers --------------------------------------------------------------------


class _Driver:
    """Calls the app's handlers the way the browser would."""

    def __init__(self, env: Path, process_env: dict[str, str] | None = None) -> None:
        # Chinese only: the assertions below read the Chinese labels and messages.
        self.demo = app.build_app(
            SettingsAdmin(env_file=env, process_env=process_env or {}), languages=("zh",)
        )
        self.fns = {fn.name: fn for fn in self.demo.fns.values()}
        self.inputs = self.fns["on_edit"].inputs
        self.values: dict[int, Any] = {}
        self.refresh()

    def _apply(self, outputs: list, updates: list) -> None:
        for block, update in zip(outputs, updates):
            if isinstance(update, dict) and update.get("__type__") == "update":
                if "value" in update:
                    self.values[block._id] = update["value"]
            else:
                self.values[block._id] = update

    def refresh(self) -> list:
        fn = self.fns["refresh"]
        updates = fn.fn()
        self._apply(fn.outputs, updates)
        return updates

    def component(self, label: str):
        return next(b for b in self.inputs if getattr(b, "label", None) == label)

    def set(self, label: str, value: Any) -> None:
        self.values[self.component(label)._id] = value

    def args(self) -> list:
        return [self.values.get(block._id) for block in self.inputs]

    def edit(self) -> dict[str, Any]:
        fn = self.fns["on_edit"]
        updates = fn.fn(*self.args())
        return dict(zip((block._id for block in fn.outputs), updates))

    def save(self) -> list:
        fn = self.fns["on_save"]
        updates = fn.fn(*self.args())
        self._apply(fn.outputs, updates)
        return updates


@pytest.fixture
def env(tmp_path: Path) -> Path:
    path = tmp_path / ".env"
    path.write_text(
        "# local\nOPENAI_API_KEY=" + _SECRET + "\nFOO=1\nRECOMMENDER_MAX_PER_ARTIST=2\n",
        encoding="utf-8",
    )
    return path


def test_every_event_is_private(env: Path) -> None:
    driver = _Driver(env)

    assert all(fn.api_visibility == "private" for fn in driver.demo.fns.values())


def test_refresh_never_sends_a_secret(env: Path) -> None:
    driver = _Driver(env)

    assert _SECRET not in repr(driver.refresh())


def test_untouched_form_has_no_changes(env: Path) -> None:
    driver = _Driver(env)

    assert _SECRET not in repr(driver.edit())
    assert "没有未保存的修改" in repr(driver.edit())


def test_edit_shows_a_diff_and_save_writes_it(env: Path) -> None:
    driver = _Driver(env)
    driver.set("每位艺人最多曲目数", 4)

    edited = repr(driver.edit())
    assert "RECOMMENDER_MAX_PER_ARTIST" in edited and "'interactive': True" in edited

    driver.save()
    assert dotenv_values(env)["RECOMMENDER_MAX_PER_ARTIST"] == "4"
    assert "# local\n" in env.read_text(encoding="utf-8")


def test_new_secret_is_saved_but_never_echoed(env: Path) -> None:
    driver = _Driver(env)
    new_secret = "sk-new-abcdefghijklmnop"
    driver.set("OpenAI API Key", new_secret)

    assert new_secret not in repr(driver.edit())
    assert new_secret not in repr(driver.save())
    assert dotenv_values(env)["OPENAI_API_KEY"] == new_secret


def test_blocked_change_cannot_be_saved(env: Path) -> None:
    driver = _Driver(env)
    driver.set("音频检索（总开关）", True)  # with no AUDIO_COLLECTION configured

    assert "阻止保存" in repr(driver.edit())
    with pytest.raises(gr.Error, match="阻止保存"):
        driver.save()
    assert "AUDIO_RETRIEVAL_ENABLED" not in env.read_text(encoding="utf-8")


def test_external_edit_turns_save_into_a_conflict(env: Path) -> None:
    driver = _Driver(env)
    driver.set("每位艺人最多曲目数", 4)
    env.write_text(env.read_text(encoding="utf-8") + "X=1\n", encoding="utf-8")

    assert "已在其他地方被修改" in repr(driver.edit())
    with pytest.raises(gr.Error, match="重新加载"):
        driver.save()


def test_dependents_follow_their_switch(env: Path) -> None:
    driver = _Driver(env)
    fn = next(f for f in driver.demo.fns.values() if f.name == "on_toggle")
    toggles = [driver.values.get(block._id) for block in fn.inputs]
    labels = [getattr(block, "label", "") for block in fn.inputs]
    toggles[labels.index("音频检索（总开关）")] = True

    updates = dict(zip((getattr(b, "label", "") for b in fn.outputs), fn.fn(*toggles)))

    assert updates["CLAP 服务地址"]["interactive"] is True
    # Needs its own switch (A/B) as well as the master.
    assert updates["音频检索 treatment 比例"]["interactive"] is False


def test_linked_weights_move_together(env: Path) -> None:
    driver = _Driver(env)
    fn = next(f for f in driver.demo.fns.values() if f.name == "link_weights")

    assert fn.fn(0.7, True)["value"] == pytest.approx(0.3)
    assert fn.fn(0.7, False) == gr.skip()


# --- P3 tabs ---------------------------------------------------------------------


def _fn(driver: _Driver, name: str):
    return next(fn for fn in driver.demo.fns.values() if fn.name == name)


def test_check_tab_reports_through_the_form(env: Path) -> None:
    driver = _Driver(env)
    check_all = [fn for fn in driver.demo.fns.values() if fn.name == "on_check"][-1]

    result = check_all.fn(*driver.args())

    assert result.startswith("使用表单中的值")
    for label in ("数据库", "Chroma", "LLM", "歌词向量", "CLAP 音频向量", "Spotify 配置", "推荐服务"):
        assert f"| {label} |" in result
    assert _SECRET not in result


def test_preset_fills_the_form_then_saves(env: Path) -> None:
    driver = _Driver(env)
    choices_update, values, apply_update, note = _fn(driver, "on_preset").fn("local", *driver.args())
    selected = choices_update["value"]

    assert apply_update["interactive"] is True
    assert "llm_model" in selected
    assert "spotify_client_id" not in selected  # Spotify is left for the user to tick

    fn = _fn(driver, "on_preset_apply")
    driver._apply(fn.outputs, fn.fn(selected, values))
    # Every listed item is a real change: nothing the form already shows.
    assert f"待保存的修改（{len(selected)}）" in repr(driver.edit())
    # The preset moves collections and embedding settings: high risk.
    with pytest.raises(gr.Error, match="高风险"):
        driver.save()
    driver.set("我已确认高风险修改", True)
    driver.save()

    saved = dotenv_values(env)
    assert saved["LLM_MODEL"] == "qwen3:4b-instruct"
    assert saved["OPENAI_API_KEY"] == _SECRET  # untouched


def test_restore_tab_restores_a_backup(env: Path) -> None:
    driver = _Driver(env)
    driver.set("每位艺人最多曲目数", 5)
    driver.save()
    backup = SettingsAdmin(env_file=env, process_env={}).backups()[0].name

    preview, button = _fn(driver, "on_backup_choice").fn(backup)
    assert "RECOMMENDER_MAX_PER_ARTIST" in preview and button["interactive"] is True

    state = driver.values[next(b for b in driver.inputs if isinstance(b, gr.State))._id]
    _fn(driver, "on_restore").fn(backup, state)

    assert dotenv_values(env)["RECOMMENDER_MAX_PER_ARTIST"] == "2"


# --- descriptions and one-click values -------------------------------------------


def _specs():
    return fields_by_name(build_schema())


def test_quick_values_offer_the_default_then_the_examples() -> None:
    specs = _specs()

    values = app._quick_values(specs["embedding_batch_size"], specs, "zh")

    assert values[0] == ("默认 32", "32")
    assert ("4 · 本地 Ollama，.env.local.example", "4") in values


def test_an_example_equal_to_the_default_merges_into_the_default() -> None:
    specs = _specs()

    labels = [label for label, _ in app._quick_values(specs["fusion_weight_audio"], specs, "zh")]

    assert labels == ["默认 0.5 · 各半", "0.3 · 偏重歌词", "1.0 · 纯音频 RAG"]


def test_fallback_fields_offer_empty_and_secrets_no_default() -> None:
    specs = _specs()

    assert app._quick_values(specs["llm_base_url"], specs, "zh")[0] == (
        "留空 · 使用 OPENAI_BASE_URL", None
    )
    assert [raw for _, raw in app._quick_values(specs["llm_api_key"], specs, "zh")] == [
        "not-needed", "ollama",
    ]
    assert app._quick_values(specs["audio_retrieval_enabled"], specs, "zh") == []


def test_dsn_quick_values_never_show_a_password() -> None:
    specs = _specs()

    labels = [label for label, _ in app._quick_values(specs["database_url"], specs, "zh")]

    assert labels and not any("postgres:postgres" in label or "_pw" in label for label in labels)


def test_placeholders_say_what_empty_means() -> None:
    specs = _specs()

    assert app._placeholder(specs["llm_model"], specs, "zh") == "留空则使用 OPENAI_RAG_QUERY_MODEL"
    assert app._placeholder(specs["recommender_max_per_artist"], specs, "zh") == "默认：2"
    assert app._placeholder(specs["audio_retrieval_enabled"], specs, "zh") is None


def test_reference_lists_every_field_with_its_description() -> None:
    groups = build_schema()
    rows = app._reference_rows(groups, fields_by_name(groups), "zh")

    assert len(rows) == len(RecommenderCoreSettings.model_fields)
    assert all(row[-1] for row in rows)
    assert not any("postgres:postgres" in cell for row in rows for cell in row)


def test_quick_value_fills_the_form_and_shows_in_the_diff(env: Path) -> None:
    driver = _Driver(env)
    button = next(
        fn for fn in driver.demo.fns.values()
        if fn.name == "on_quick_value" and getattr(fn.outputs[0], "label", "") == "Embedding 批大小"
        and fn.fn() == 4
    )
    driver._apply(button.outputs, [button.fn()])

    assert "EMBEDDING_BATCH_SIZE" in repr(driver.edit())
    driver.save()
    assert dotenv_values(env)["EMBEDDING_BATCH_SIZE"] == "4"


def test_quick_values_hide_with_their_switch(env: Path) -> None:
    driver = _Driver(env)
    fn = _fn(driver, "on_toggle")
    toggles = [driver.values.get(block._id) for block in fn.inputs]
    labels = [getattr(block, "label", "") for block in fn.inputs]
    toggles[labels.index("音频检索（总开关）")] = True

    rows = [update for block, update in zip(fn.outputs, fn.fn(*toggles)) if isinstance(block, gr.Row)]

    assert rows and any(update["visible"] for update in rows)
    assert not all(update["visible"] for update in rows)  # treatment ratio also needs A/B


# --- retrieval-mode presets --------------------------------------------------------


@pytest.mark.parametrize(
    ("start", "preset", "mode"),
    [
        (
            "AUDIO_RETRIEVAL_ENABLED=true\nAUDIO_COLLECTION=a\nAUDIO_EMBEDDING_BASE_URL=http://x/v1\n",
            "rag-lyrics",
            "纯歌词 RAG",
        ),
        ("", "rag-audio", "纯音频 RAG（歌词 0 / 音频 1）"),
        (
            "FUSION_WEIGHT_LYRICS=0.8\nFUSION_WEIGHT_AUDIO=0.2\n",
            "rag-hybrid",
            "混合 RAG（歌词 0.5 / 音频 0.5）",
        ),
    ],
)
def test_retrieval_presets_switch_the_mode_only(env: Path, start: str, preset: str, mode: str) -> None:
    env.write_text(env.read_text(encoding="utf-8") + start, encoding="utf-8")
    driver = _Driver(env)
    choices_update, values, _apply, note = _fn(driver, "on_preset").fn(preset, *driver.args())

    assert note.strip()
    fn = _fn(driver, "on_preset_apply")
    driver._apply(fn.outputs, fn.fn(choices_update["value"], values))
    driver.set("我已确认高风险修改", True)
    driver.save()

    loaded = SettingsAdmin(env_file=env, process_env={}).load()
    assert dict(loaded.experiments)["检索模式"] == mode
    saved = dotenv_values(env)
    assert saved["RECOMMENDER_MAX_PER_ARTIST"] == "2"  # nothing else moves
    assert saved["OPENAI_API_KEY"] == _SECRET


def test_audio_prerequisites_fill_gaps_but_do_not_replace_values(env: Path) -> None:
    driver = _Driver(env)
    empty = _fn(driver, "on_preset").fn("rag-audio", *driver.args())[0]
    assert {"audio_chroma_collection", "audio_embedding_base_url"} <= set(empty["value"])

    driver.set("音频向量 collection", "my_audio")
    driver.set("CLAP 服务地址", "http://10.0.0.5:8091/v1")
    kept = _fn(driver, "on_preset").fn("rag-audio", *driver.args())[0]

    offered = {value for _, value in kept["choices"]}
    assert "audio_chroma_collection" in offered  # still listed, for the user to tick
    assert "audio_chroma_collection" not in kept["value"]
    assert "audio_embedding_base_url" not in kept["value"]
    assert "fusion_weight_lyrics" in kept["value"]
