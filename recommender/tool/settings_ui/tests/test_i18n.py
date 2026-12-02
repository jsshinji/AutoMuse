from __future__ import annotations

import string
from pathlib import Path

import gradio as gr
import pytest

from tan_recommender.infrastructure.settings import RecommenderCoreSettings
from tan_recommender.infrastructure.settings_meta import GROUPS

import app
import field_text
from i18n import DEFAULT_LANG, LANG_NAMES, LANGS, MESSAGES, t
from schema import build_schema, fields_by_name, localize
from service import ChangeSet, SettingsAdmin


def _placeholders(template: str) -> set[str]:
    return {name for _, name, _, _ in string.Formatter().parse(template) if name}


# --- the catalogs ----------------------------------------------------------------


def test_japanese_is_the_default_and_every_language_is_named() -> None:
    assert DEFAULT_LANG == "ja" and LANGS[0] == "ja"
    assert set(LANG_NAMES) == set(LANGS)


@pytest.mark.parametrize("key", sorted(MESSAGES))
def test_every_message_has_every_language_with_the_same_placeholders(key: str) -> None:
    entry = MESSAGES[key]

    assert set(entry) == set(LANGS), f"{key} misses {set(LANGS) - set(entry)}"
    assert all(entry[lang] for lang in LANGS)
    assert len({frozenset(_placeholders(entry[lang])) for lang in LANGS}) == 1, key


def test_field_text_covers_every_group_and_field() -> None:
    specs = fields_by_name(build_schema())

    assert set(field_text.GROUPS) == {group.key for group in GROUPS}
    assert set(field_text.FIELDS) == set(RecommenderCoreSettings.model_fields)
    for name, languages in field_text.FIELDS.items():
        assert set(languages) == set(LANGS) - {"zh"}, name
        for label, help_, notes in languages.values():
            assert label.strip() and help_.strip(), name
            assert len(notes) == len(specs[name].examples), name


@pytest.mark.parametrize("lang", ["ja", "en"])
def test_localize_changes_text_only(lang: str) -> None:
    source = build_schema()
    local = localize(source, lang)

    for group, translated in zip(source, local):
        assert translated.label == field_text.GROUPS[group.key][lang][0]
        for spec, other in zip(group.fields, translated.fields):
            assert other.label == field_text.FIELDS[spec.name][lang][0]
            assert [value for value, _ in other.examples] == [value for value, _ in spec.examples]
            assert (other.env_names, other.default, other.risk) == (
                spec.env_names, spec.default, spec.risk
            )


def test_chinese_is_the_source_and_stays_as_is() -> None:
    assert localize(build_schema(), "zh") == build_schema()


# --- the service speaks the page's language ------------------------------------------------


@pytest.fixture
def env(tmp_path: Path) -> Path:
    path = tmp_path / ".env"
    path.write_text("AUDIO_RETRIEVAL_ENABLED=true\nFUSION_WEIGHT_AUDIO=0.5\n", encoding="utf-8")
    return path


@pytest.mark.parametrize(
    ("lang", "text"),
    [("ja", "AUDIO_COLLECTION が空です"), ("zh", "AUDIO_COLLECTION 为空"), ("en", "AUDIO_COLLECTION is empty")],
)
def test_issues_and_labels_follow_the_admin_language(env: Path, lang: str, text: str) -> None:
    admin = SettingsAdmin(env, {}).with_lang(lang)
    loaded = admin.load()

    assert any(text in issue.message for issue in loaded.issues)
    assert [name for name, _ in loaded.experiments] == [
        t(lang, "exp.mode"), t(lang, "exp.audio"), t(lang, "exp.effect")
    ]
    assert loaded.fields["llm_model"].spec.label == (
        field_text.FIELDS["llm_model"][lang][0] if lang != "zh"
        else fields_by_name(build_schema())["llm_model"].label
    )


def test_save_errors_follow_the_admin_language(env: Path) -> None:
    admin = SettingsAdmin(env, {}).with_lang("en")

    with pytest.raises(RuntimeError, match="nothing to save"):
        admin.save(ChangeSet(), base_sha256=admin.load().sha256)


def test_languages_share_one_save_lock(env: Path) -> None:
    admin = SettingsAdmin(env, {})

    assert admin.with_lang("ja")._save_lock is admin.with_lang("en")._save_lock


# --- one page per language ---------------------------------------------------------------


def test_the_app_has_a_page_per_language_with_japanese_at_home(env: Path) -> None:
    demo = app.build_app(SettingsAdmin(env, {}))

    assert [path for path, *_ in demo.pages] == ["", "zh", "en"]
    labels = {getattr(block, "label", None) for block in demo.blocks.values()}
    for lang in LANGS:
        assert field_text.FIELDS["llm_model"].get(lang, ("LLM 模型",))[0] in labels
    navbar = next(block for block in demo.blocks.values() if isinstance(block, gr.Navbar))
    assert navbar.main_page_name == LANG_NAMES["ja"]


def test_quick_values_and_placeholders_are_localized() -> None:
    groups = localize(build_schema(), "en")
    specs = fields_by_name(groups)

    assert app._quick_values(specs["embedding_batch_size"], specs, "en")[0] == ("Default 32", "32")
    assert app._placeholder(specs["llm_model"], specs, "en") == "Empty: uses OPENAI_RAG_QUERY_MODEL"
    assert ".qv-ja::before" in app.CSS and t("ja", "quick.prefix") in app.CSS
