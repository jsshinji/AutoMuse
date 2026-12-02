"""用合成向量验证判定逻辑本身。

这些测试不加载任何模型 —— 它们检查的是"自检能不能抓住该抓的东西"，
而不是某个模型好不好。坍缩的数值取自 MTEB issue #5069 的实测报告。
"""

from __future__ import annotations

import numpy as np

from tan_audio_vdb.embedding.text_encoders import l2_normalize
from tan_audio_vdb.eval.scene_texts import SCENE_TEXTS, by_effect
from tan_audio_vdb.eval.text_tower_checks import (
    Thresholds,
    check_effect_separability,
    check_normalization,
    check_scene_text_fit,
    check_text_tower_health,
)


THRESHOLDS = Thresholds()
RNG = np.random.default_rng(20260914)


def _healthy(n: int = 16, dim: int = 512) -> np.ndarray:
    return RNG.normal(size=(n, dim)).astype(np.float32)


def _collapsed(n: int = 16, dim: int = 512) -> np.ndarray:
    """模拟 larger_clap_music：一个共同方向 + 极小扰动。"""
    base = RNG.normal(size=(1, dim)).astype(np.float32)
    noise = RNG.normal(scale=0.002, size=(n, dim)).astype(np.float32)
    return base + noise


class TestTextTowerHealth:
    def test_healthy_passes(self) -> None:
        result = check_text_tower_health(_healthy(), THRESHOLDS)
        assert result.status == "pass"

    def test_collapsed_fails(self) -> None:
        result = check_text_tower_health(_collapsed(), THRESHOLDS)
        assert result.status == "fail"
        # 必须真的接近 issue #5069 报告的 0.9993，否则说明我们的模拟不成立
        assert result.detail["mean_pairwise_cosine"] > 0.95

    def test_constant_vectors_fail(self) -> None:
        """完全相同的向量是坍缩的极端情形。"""
        constant = np.tile(RNG.normal(size=(1, 512)), (16, 1)).astype(np.float32)
        assert check_text_tower_health(constant, THRESHOLDS).status == "fail"


class TestNormalization:
    def test_detects_already_normalized(self) -> None:
        result = check_normalization(l2_normalize(_healthy()), THRESHOLDS)
        assert result.detail["already_normalized"] is True
        assert result.status == "pass"

    def test_detects_unnormalized(self) -> None:
        result = check_normalization(_healthy() * 7.0, THRESHOLDS)
        assert result.detail["already_normalized"] is False
        # 未归一化不是缺陷，只是需要我们补做 —— 所以不 fail。
        assert result.status == "pass"


class TestSceneTextFit:
    def test_varied_embeddings_pass(self) -> None:
        texts = [item.text for item in SCENE_TEXTS]
        result = check_scene_text_fit(_healthy(len(texts)), texts, THRESHOLDS)
        assert result.status == "pass"

    def test_indistinguishable_embeddings_fail(self) -> None:
        texts = [item.text for item in SCENE_TEXTS]
        result = check_scene_text_fit(_collapsed(len(texts)), texts, THRESHOLDS)
        assert result.status == "fail"


class TestEffectSeparability:
    def test_separated_groups_pass(self) -> None:
        """两组各自聚在不同方向上 -> 应当判为可分。"""
        samples = list(SCENE_TEXTS)
        dim = 512
        axis = RNG.normal(size=(dim,)).astype(np.float32)
        vectors = []
        for item in samples:
            sign = 1.0 if item.target_effect == "calm_down" else -1.0
            vectors.append(sign * axis * 3.0 + RNG.normal(scale=1.0, size=(dim,)))
        result = check_effect_separability(
            np.array(vectors, dtype=np.float32), samples, THRESHOLDS
        )
        assert result.status == "pass"
        assert result.detail["separation"] > 0

    def test_unseparated_groups_flagged(self) -> None:
        """纯随机向量下两组无差异 -> 不应判为 pass。"""
        samples = list(SCENE_TEXTS)
        result = check_effect_separability(_healthy(len(samples)), samples, THRESHOLDS)
        assert result.status in {"warn", "fail"}


class TestSceneCorpus:
    def test_both_effects_present(self) -> None:
        assert len(by_effect("calm_down")) >= 8
        assert len(by_effect("refresh_up")) >= 8

    def test_scene_ids_unique(self) -> None:
        ids = [item.scene_id for item in SCENE_TEXTS]
        assert len(ids) == len(set(ids))

    def test_word_counts_match_upstream_prompt(self) -> None:
        """上游提示词要求 60-140 词；语料必须落在这个区间内。

        否则我们测的就不是真实检索时会遇到的输入形态。
        """
        for item in SCENE_TEXTS:
            words = len(item.text.split())
            assert 60 <= words <= 140, f"{item.scene_id} 有 {words} 词，超出 60-140"

    def test_no_field_names_leaked(self) -> None:
        """上游提示词禁止字面出现字段名，语料也应遵守。"""
        banned = ("emotion_score", "fatigue_score", "stress_score", "target_effect")
        for item in SCENE_TEXTS:
            lowered = item.text.lower()
            for token in banned:
                assert token not in lowered, f"{item.scene_id} 出现了字段名 {token}"


class TestL2Normalize:
    def test_unit_norms(self) -> None:
        normalized = l2_normalize(_healthy())
        assert np.allclose(np.linalg.norm(normalized, axis=1), 1.0, atol=1e-5)

    def test_zero_vector_does_not_produce_nan(self) -> None:
        """零向量若按 0/0 归一化会产生 NaN，并静默污染所有后续相似度。"""
        matrix = np.zeros((3, 8), dtype=np.float32)
        matrix[1] = 1.0
        normalized = l2_normalize(matrix)
        assert not np.isnan(normalized).any()


class TestTransformersVersionCompat:
    """transformers v5 把 get_text_features 的返回值从张量改成了

    BaseModelOutputWithPooling（投影后的向量在 .pooler_output）。
    Colab 已是 v5，本地可能仍是 v4，两者都必须能跑。
    """

    def _encoder(self):
        """构造一个不加载模型的 ClapTextEncoder。"""
        from tan_audio_vdb.embedding.text_encoders import ClapTextEncoder

        return ClapTextEncoder.__new__(ClapTextEncoder)

    def test_v4_tensor_passthrough(self) -> None:
        sentinel = object()
        assert self._encoder()._to_tensor(sentinel) is sentinel

    def test_v5_pooler_output_unwrapped(self) -> None:
        class V5Output:
            pooler_output = "the-vector"

        assert self._encoder()._to_tensor(V5Output()) == "the-vector"

    def test_tuple_return_unwrapped(self) -> None:
        """return_dict=False 时返回 tuple。"""
        assert self._encoder()._to_tensor(("first", "second")) == "first"


class TestThresholdsAgainstMeasuredValues:
    """用 M2a 的实测值锁住阈值标定。

    数据来源：2026-09-15，Colab / T4 / transformers 5.16.1，
    本仓库的 16 条场景文本。见 docs/surveys/spike-m2a-text-tower.md。

    这些测试的作用是：将来有人调阈值时，若会把健康模型误判为坏、
    或让坏 checkpoint 蒙混过关，立刻失败。
    """

    # 实测的两两 cosine 均值
    MEASURED_CLAP_GENERAL = 0.721223
    MEASURED_MUQ_MULAN = 0.848676
    MEASURED_CLAP_MUSIC_BROKEN = 0.999931

    def test_broken_checkpoint_is_caught(self) -> None:
        assert self.MEASURED_CLAP_MUSIC_BROKEN >= THRESHOLDS.collapse_mean_cos

    def test_healthy_models_are_not_failed(self) -> None:
        for value in (self.MEASURED_CLAP_GENERAL, self.MEASURED_MUQ_MULAN):
            assert value < THRESHOLDS.collapse_mean_cos

    def test_healthy_models_are_not_even_warned(self) -> None:
        """0.80 这个初值会把 MuQ-MuLan(0.849) 误报为 WARN —— 不应回退。"""
        for value in (self.MEASURED_CLAP_GENERAL, self.MEASURED_MUQ_MULAN):
            assert value < THRESHOLDS.suspicious_mean_cos

    def test_warn_band_still_exists_below_collapse(self) -> None:
        """WARN 区间不能被压没，否则逼近坍缩的模型会毫无预警地通过。"""
        assert THRESHOLDS.suspicious_mean_cos < THRESHOLDS.collapse_mean_cos

    def test_effect_separation_measurements_straddle_threshold(self) -> None:
        """实测：CLAP +0.0028 未达标、MuQ +0.0203 达标。

        这个差异是 M2b 要重点验证唤醒度的依据 —— 若阈值调到两者同侧，
        这条依据就消失了，应当是一次自觉的决定而不是顺手改动。
        """
        assert 0.002816 < THRESHOLDS.min_effect_separation
        assert 0.020338 > THRESHOLDS.min_effect_separation
