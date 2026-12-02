"""M2a 的四项文本端自检。

全部只依赖文本编码器，**不需要任何音频文件** —— 这是它能在音频到位前先跑的原因。

判定阈值来自 MTEB issue #5069 中报告的实测对比
（正常 checkpoint 文本两两相似度 0.2-0.3，坍缩的 `larger_clap_music` 为 0.9993），
以及 docs/upstream-contract.md §1 对上游相似度计算的要求。阈值写在 ``Thresholds`` 里，
而不是散落在判定逻辑中，便于后续按实测调整。

**关于 0.2-0.3 这个"正常区间"**：它来自 issue #5069 的语料，与我们的不同源。
M2a 实测（2026-09-15）显示，本仓库这 16 条同质的驾驶舱场景文本上，
健康模型给出的是 CLAP 0.72 / MuQ-MuLan 0.85 —— 都远高于 0.2-0.3，
但都远低于坍缩的 0.9999。高相似度主要来自语料同质性，不是模型缺陷。
所以 0.2-0.3 只作为**坍缩对照的量级参考**，不是本项目的合格线。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

import numpy as np

from tan_audio_vdb.embedding.text_encoders import EncoderInfo, TextEncoder, l2_normalize
from tan_audio_vdb.eval.scene_texts import SCENE_TEXTS, SceneText


Status = Literal["pass", "warn", "fail"]


@dataclass(frozen=True, slots=True)
class Thresholds:
    """判定阈值。集中在此处，便于按实测调整而不必改判定逻辑。"""

    # 文本塔坍缩：issue #5069 中坍缩模型为 0.9993，正常为 0.2-0.3。
    # 0.95 留出足够余量，既不会误报正常模型，也能抓住坍缩。
    collapse_mean_cos: float = 0.95
    # 逼近坍缩但尚未到阈值，值得人工看一眼。
    # 初值 0.80 按 issue #5069 的跨领域语料设定，在本项目语料上会误报：
    # M2a 实测健康模型为 0.72(CLAP) / 0.85(MuQ)，后者被 0.80 误判为 WARN。
    # 改为 0.90 —— 落在实测健康上界 0.85 与坍缩值 0.9999 之间。
    suspicious_mean_cos: float = 0.90
    # 每个维度的标准差过小 = 向量几乎不随输入变化。
    min_embedding_std: float = 0.01
    # 判定"模型输出本就已归一化"的容差。
    norm_tolerance: float = 1e-3
    # 唤醒度可分性：组内相似度应高于组间。低于此值说明两组在
    # 文本空间里没有分开，音频检索大概率也分不开。
    min_effect_separation: float = 0.01


@dataclass
class CheckResult:
    """一项自检的结果。``status`` 决定进程退出码。"""

    name: str
    status: Status
    summary: str
    detail: dict[str, object] = field(default_factory=dict)


def _pairwise_cosine(normalized: np.ndarray) -> np.ndarray:
    """已归一化向量的两两 cosine，取严格上三角（排除自身与重复对）。"""
    similarity = normalized @ normalized.T
    rows, cols = np.triu_indices(similarity.shape[0], k=1)
    return similarity[rows, cols]


def check_text_tower_health(raw: np.ndarray, thresholds: Thresholds) -> CheckResult:
    """第 1 项（最高优先级）：文本塔是否坍缩。

    坍缩的文本塔不会抛错，只会让检索结果看起来"质量差"。
    若不知情，极可能把它误判成"音频模态无用"而否掉整个方向 ——
    所以这一项必须在任何检索实验之前跑。
    """
    normalized = l2_normalize(raw)
    pairwise = _pairwise_cosine(normalized)
    mean_cos = float(pairwise.mean())
    max_cos = float(pairwise.max())
    per_dim_std = float(raw.std(axis=0).mean())

    detail: dict[str, object] = {
        "mean_pairwise_cosine": round(mean_cos, 6),
        "max_pairwise_cosine": round(max_cos, 6),
        "min_pairwise_cosine": round(float(pairwise.min()), 6),
        "mean_per_dim_std": round(per_dim_std, 6),
        "n_pairs": int(pairwise.size),
        # 0.9993 来自 issue #5069 的坍缩 checkpoint；
        # 0.72/0.85 是 M2a 在本仓库语料上实测的健康值（见 spike 文档）。
        "reference_collapsed": 0.9993,
        "reference_healthy_crossdomain": "0.2-0.3",
        "reference_healthy_our_corpus": "0.72 (CLAP) / 0.85 (MuQ-MuLan)",
    }

    if mean_cos >= thresholds.collapse_mean_cos or per_dim_std < thresholds.min_embedding_std:
        return CheckResult(
            name="text_tower_health",
            status="fail",
            summary=(
                f"文本塔疑似坍缩：两两 cosine 均值 {mean_cos:.4f}"
                f"（坍缩参考 0.9993；本语料上健康值实测为 0.72-0.85）。"
                "换 checkpoint，不要继续。"
            ),
            detail=detail,
        )
    if mean_cos >= thresholds.suspicious_mean_cos:
        return CheckResult(
            name="text_tower_health",
            status="warn",
            summary=(
                f"两两 cosine 均值 {mean_cos:.4f} 偏高，尚未达坍缩阈值 "
                f"{thresholds.collapse_mean_cos}，建议人工确认。"
            ),
            detail=detail,
        )
    return CheckResult(
        name="text_tower_health",
        status="pass",
        summary=f"文本塔健康：两两 cosine 均值 {mean_cos:.4f}，落在正常区间。",
        detail=detail,
    )


def check_normalization(raw: np.ndarray, thresholds: Thresholds) -> CheckResult:
    """第 3 项：模型输出是否已归一化。

    这一项**永远不会 fail** —— 未归一化不是缺陷，只是需要我们在入库前补做。
    它的价值是把"要不要显式 normalize"从猜测变成事实：
    上游对未归一化向量不报错、只丢失排序信息，是个静默失效点。
    """
    norms = np.linalg.norm(raw, axis=1)
    mean_norm = float(norms.mean())
    already = bool(np.allclose(norms, 1.0, atol=thresholds.norm_tolerance))
    detail = {
        "mean_l2_norm": round(mean_norm, 6),
        "min_l2_norm": round(float(norms.min()), 6),
        "max_l2_norm": round(float(norms.max()), 6),
        "already_normalized": already,
    }
    if already:
        summary = (
            "模型已输出 L2 归一化向量；入库前再做一次归一化是无害的幂等操作。"
            "注意 transformers v5 的 ClapModel 会在 get_text_features 内部做 "
            "F.normalize，v4 不会 —— 所以这一项的结果取决于运行环境的版本，"
            "不要据此假设「模型总是归一化的」。"
        )
    else:
        summary = (
            f"模型输出未归一化（L2 范数均值 {mean_norm:.4f}）。"
            "入库与查询前必须显式 L2 normalize —— 否则上游不报错，只丢失排序。"
        )
    return CheckResult(
        name="normalization", status="pass", summary=summary, detail=detail
    )


def check_scene_text_fit(raw: np.ndarray, texts: list[str], thresholds: Thresholds) -> CheckResult:
    """第 2 项：场景文本是否落在模型的可用分布内。

    CLAP 文本端的训练语料是音频字幕（"upbeat electronic with heavy bass"），
    不是驾驶舱场景段落。这是方案 B 的核心假设，必须用**上游真实产出的文本形态**测。

    判据：真实场景文本之间应当有区分度。若这些 60-140 词的段落全部被映射到
    几乎同一处，说明文本编码器读不懂这种输入 —— 这与整体坍缩不同，
    因为坍缩检查用的也是这批文本，两项合起来才能区分
    "模型坏了" 与 "模型没坏但读不懂我们的输入"。
    """
    normalized = l2_normalize(raw)
    pairwise = _pairwise_cosine(normalized)
    spread = float(pairwise.max() - pairwise.min())
    lengths = [len(item.split()) for item in texts]

    detail = {
        "cosine_spread": round(spread, 6),
        "cosine_std": round(float(pairwise.std()), 6),
        "word_count_min": min(lengths),
        "word_count_max": max(lengths),
        "word_count_mean": round(sum(lengths) / len(lengths), 1),
        "upstream_target_range": "60-140 words (rag_query_prompt.py)",
    }

    if spread < 0.05:
        return CheckResult(
            name="scene_text_fit",
            status="fail",
            summary=(
                f"场景文本几乎不可区分（cosine 跨度仅 {spread:.4f}）。"
                "文本编码器读不懂驾驶舱场景段落，方案 B 的前提不成立。"
            ),
            detail=detail,
        )
    if spread < 0.15:
        return CheckResult(
            name="scene_text_fit",
            status="warn",
            summary=f"场景文本区分度偏低（cosine 跨度 {spread:.4f}），建议人工检查检索结果。",
            detail=detail,
        )
    return CheckResult(
        name="scene_text_fit",
        status="pass",
        summary=f"场景文本区分度正常（cosine 跨度 {spread:.4f}）。",
        detail=detail,
    )


def check_effect_separability(
    raw: np.ndarray, samples: list[SceneText], thresholds: Thresholds
) -> CheckResult:
    """第 4 项（文本侧）：唤醒度二分轴在文本空间里是否分得开。

    上游 ``target_effect`` 只有 calm_down / refresh_up，本质是唤醒度二分 ——
    引入音频模态的全部理由就是这条轴。若两组场景文本在**文本空间**里
    就已经分不开，音频检索大概率也分不开。

    这是 M2b 唤醒度 sanity 检索的**前置指标**：它不需要音频，
    却能提前预警那项实验会不会失败。
    """
    normalized = l2_normalize(raw)
    effects = np.array([item.target_effect for item in samples])
    similarity = normalized @ normalized.T
    size = similarity.shape[0]

    within: list[float] = []
    between: list[float] = []
    for i in range(size):
        for j in range(i + 1, size):
            (within if effects[i] == effects[j] else between).append(float(similarity[i, j]))

    within_mean = float(np.mean(within))
    between_mean = float(np.mean(between))
    separation = within_mean - between_mean

    detail = {
        "within_effect_mean_cosine": round(within_mean, 6),
        "between_effect_mean_cosine": round(between_mean, 6),
        "separation": round(separation, 6),
        "n_within_pairs": len(within),
        "n_between_pairs": len(between),
    }

    if separation < 0:
        return CheckResult(
            name="effect_separability",
            status="fail",
            summary=(
                f"唤醒度两组在文本空间中反向（separation {separation:+.4f}）："
                "组间比组内更相似。M2b 的唤醒度检索预计会失败。"
            ),
            detail=detail,
        )
    if separation < thresholds.min_effect_separation:
        return CheckResult(
            name="effect_separability",
            status="warn",
            summary=(
                f"唤醒度可分性很弱（separation {separation:+.4f}）。"
                "音频端可能仍然可分 —— 这正是引入音频模态的理由 —— 但需在 M2b 重点验证。"
            ),
            detail=detail,
        )
    return CheckResult(
        name="effect_separability",
        status="pass",
        summary=f"唤醒度两组在文本空间可分（separation {separation:+.4f}）。",
        detail=detail,
    )


@dataclass
class EncoderReport:
    """一个编码器的全部自检结果。"""

    info: EncoderInfo
    results: list[CheckResult]
    elapsed_seconds: float

    @property
    def worst_status(self) -> Status:
        statuses = {result.status for result in self.results}
        if "fail" in statuses:
            return "fail"
        if "warn" in statuses:
            return "warn"
        return "pass"


def run_all_checks(
    encoder: TextEncoder,
    *,
    samples: tuple[SceneText, ...] = SCENE_TEXTS,
    thresholds: Thresholds | None = None,
) -> EncoderReport:
    """对一个编码器跑完四项自检。"""
    import time

    thresholds = thresholds or Thresholds()
    texts = [item.text for item in samples]

    started = time.perf_counter()
    raw = encoder.encode_raw(texts)
    elapsed = time.perf_counter() - started

    if raw.ndim != 2 or raw.shape[0] != len(texts):
        raise RuntimeError(f"编码器返回形状异常：{raw.shape}，期望 ({len(texts)}, D)")

    return EncoderReport(
        info=encoder.info,
        results=[
            check_text_tower_health(raw, thresholds),
            check_scene_text_fit(raw, texts, thresholds),
            check_normalization(raw, thresholds),
            check_effect_separability(raw, list(samples), thresholds),
        ],
        elapsed_seconds=elapsed,
    )
