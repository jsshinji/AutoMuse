"""确保 Colab notebook 与 src/ 不发生漂移。

notebook 的价值完全建立在"它跑的就是仓库里的那份逻辑"之上。
一旦两者不一致，Colab 上跑出来的结论就不能代表本仓库的代码 ——
而这种不一致不会有任何报错，只会悄悄发生。所以用测试守住。
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parent.parent
NOTEBOOK = ROOT / "notebooks" / "m2a_text_tower_colab.ipynb"


@pytest.fixture(scope="module")
def notebook() -> dict:
    if not NOTEBOOK.exists():
        pytest.skip("notebook 尚未生成：python scripts/build_colab_notebook.py")
    return json.loads(NOTEBOOK.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def code_source(notebook: dict) -> str:
    return "\n".join(
        "".join(cell["source"]) for cell in notebook["cells"] if cell["cell_type"] == "code"
    )


def test_valid_nbformat(notebook: dict) -> None:
    assert notebook["nbformat"] == 4
    for cell in notebook["cells"]:
        assert cell["cell_type"] in {"code", "markdown"}
        assert isinstance(cell["source"], list)
        if cell["cell_type"] == "code":
            assert "outputs" in cell
            assert "execution_count" in cell


def test_no_stale_outputs(notebook: dict) -> None:
    """生成的 notebook 不应带执行结果 —— 否则 diff 会很吵，且结果会误导。"""
    for cell in notebook["cells"]:
        if cell["cell_type"] == "code":
            assert cell["outputs"] == []


@pytest.mark.parametrize(
    "symbol",
    [
        "class SceneText",
        "SCENE_TEXTS",
        "def by_effect",
        "class ClapTextEncoder",
        "class MuQMuLanTextEncoder",
        "def l2_normalize",
        "def check_text_tower_health",
        "def check_scene_text_fit",
        "def check_normalization",
        "def check_effect_separability",
        "def run_all_checks",
    ],
)
def test_required_symbol_inlined(code_source: str, symbol: str) -> None:
    """四项检查与两个编码器都必须真的嵌进 notebook。"""
    assert symbol in code_source, f"notebook 缺少 {symbol}，请重新生成"


def test_no_package_imports_left(code_source: str) -> None:
    """包内 import 在 notebook 里会 ImportError —— 生成时应已剥除。"""
    assert "from tan_audio_vdb" not in code_source


def test_scene_corpus_matches_source(code_source: str) -> None:
    """notebook 里的语料必须与 src/ 中的一致（抽样比对 scene_id）。"""
    from tan_audio_vdb.eval.scene_texts import SCENE_TEXTS

    for sample in SCENE_TEXTS:
        assert sample.scene_id in code_source, f"notebook 缺少样本 {sample.scene_id}"


def test_thresholds_match_source(code_source: str) -> None:
    """阈值若在两处不同，Colab 的判定就不等于本地判定。"""
    from tan_audio_vdb.eval.text_tower_checks import Thresholds

    defaults = Thresholds()
    assert f"collapse_mean_cos: float = {defaults.collapse_mean_cos}" in code_source
    assert f"min_effect_separation: float = {defaults.min_effect_separation}" in code_source


def test_broken_checkpoint_control_present(code_source: str) -> None:
    """必须保留坏 checkpoint 对照 —— 它是「自检是否有效」的唯一证据。"""
    assert "laion/larger_clap_music" in code_source
    assert "laion/larger_clap_general" in code_source


def test_muq_failure_is_tolerated(code_source: str) -> None:
    """muq 装不上不应中断 notebook —— 它只是可选的参考上界。"""
    assert "muq_report = None" in code_source
    assert "except Exception" in code_source


def test_no_credentials_or_clone(code_source: str) -> None:
    """notebook 必须自包含：仓库是私有的，clone 需要 token，

    而把 token 写进 notebook 是个糟糕的习惯。
    """
    lowered = code_source.lower()
    assert "git clone" not in lowered
    assert "github_token" not in lowered
    assert "hf_token" not in lowered
