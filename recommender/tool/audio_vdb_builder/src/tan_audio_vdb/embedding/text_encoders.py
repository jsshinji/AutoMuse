"""M2a 只需要文本端，所以这里只定义文本编码器。

音频端在 M2b 加入（需要真实切片）。两端共用同一个模型对象，
因此这里的加载逻辑到 M2b 可以直接复用。

**归一化约定**：本模块所有 ``encode`` 返回的都是 **已 L2 归一化** 的向量。
上游 ``chroma_store.query_similar`` 计算 ``clamp(1.0 - cosine_distance)``
且下界为 0，未归一化的向量不会报错、只会丢失排序信息（docs/upstream-contract.md §1）。
把归一化放在编码器边界内，能保证这件事不依赖调用方记得做。

原始（未归一化）向量通过 ``encode_raw`` 取得 —— 自检需要它来判断
模型是否本来就输出归一化向量。
"""

from __future__ import annotations

from typing import Protocol

import numpy as np

# 建库流程只用到这两个，放在独立模块里，使它不必导入本文件。
from tan_audio_vdb.embedding.vectors import EncoderInfo, l2_normalize


class TextEncoder(Protocol):
    """M2a 需要的最小接口。"""

    info: EncoderInfo

    def encode_raw(self, texts: list[str]) -> np.ndarray:
        """返回模型原样输出，**不做归一化** —— 自检据此判断模型行为。"""
        ...

    def encode(self, texts: list[str]) -> np.ndarray:
        """返回 L2 归一化后的向量，即入库时应当使用的形态。"""
        ...


class _BaseTextEncoder:
    info: EncoderInfo

    def encode(self, texts: list[str]) -> np.ndarray:
        return l2_normalize(self.encode_raw(texts))


class ClapTextEncoder(_BaseTextEncoder):
    """LAION-CLAP / 任何 transformers 中的 ClapModel。

    默认 ``laion/larger_clap_general``。**不要改成 ``larger_clap_music``** ——
    该 checkpoint 文本塔已坍缩（MTEB issue #5069），
    详见 docs/surveys/audio-embedding-landscape.md §2。
    本脚本的第一项自检就是为了抓住这类问题。
    """

    def __init__(
        self,
        model_id: str = "laion/larger_clap_general",
        *,
        device: str | None = None,
        batch_size: int = 8,
    ) -> None:
        try:
            import torch
            from transformers import AutoTokenizer, ClapModel
        except ImportError as exc:  # pragma: no cover - 环境问题，不是逻辑问题
            raise RuntimeError(
                "缺少依赖：pip install 'transformers' 'torch'"
            ) from exc

        self._torch = torch
        self._device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        self._batch_size = max(1, batch_size)
        self._tokenizer = AutoTokenizer.from_pretrained(model_id)
        self._model = ClapModel.from_pretrained(model_id).to(self._device).eval()

        projection = getattr(self._model.config, "projection_dim", None)
        self.info = EncoderInfo(
            key="clap",
            model_id=model_id,
            dimensions=int(projection) if projection else -1,
            sample_rate=48000,
            deliverable=True,
            license_note="code CC0 / HF weights Apache-2.0",
        )

    def _to_tensor(self, features: object) -> object:
        """取出向量，兼容 transformers v4 与 v5。

        v4 的 ``get_text_features`` 直接返回张量；v5 改为返回
        ``BaseModelOutputWithPooling``，投影后的向量在 ``pooler_output`` 里
        （``modeling_clap.py``：``text_outputs.pooler_output =
        F.normalize(self.text_projection(...))``）。

        两个版本都要支持：Colab 已经是 v5，而本地环境可能仍是 v4。
        用属性探测而不是判版本号 —— 前者直接对应我们真正依赖的东西。
        """
        if hasattr(features, "pooler_output"):  # v5
            return features.pooler_output
        if isinstance(features, tuple):  # return_dict=False
            return features[0]
        return features  # v4：本身就是张量

    def encode_raw(self, texts: list[str]) -> np.ndarray:
        out: list[np.ndarray] = []
        for start in range(0, len(texts), self._batch_size):
            batch = texts[start : start + self._batch_size]
            inputs = self._tokenizer(batch, padding=True, truncation=True, return_tensors="pt")
            inputs = {key: value.to(self._device) for key, value in inputs.items()}
            with self._torch.no_grad():
                features = self._to_tensor(self._model.get_text_features(**inputs))
            out.append(features.detach().cpu().float().numpy())
        return np.concatenate(out, axis=0)


class MuQMuLanTextEncoder(_BaseTextEncoder):
    """MuQ-MuLan —— 参考上界，**不可交付**。

    权重为 CC-BY-NC-4.0，禁止商业使用。按 ADR 与调研报告 §4 的自我约束，
    它的产物只能出现在评测报告里，绝不写入任何会被上游消费的 collection。
    这里只做文本编码，不提供任何入库路径。
    """

    def __init__(
        self,
        model_id: str = "OpenMuQ/MuQ-MuLan-large",
        *,
        device: str | None = None,
    ) -> None:
        try:
            import torch
            from muq import MuQMuLan
        except ImportError as exc:  # pragma: no cover
            raise RuntimeError("缺少依赖：pip install muq torch") from exc

        self._torch = torch
        self._device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        self._model = MuQMuLan.from_pretrained(model_id).to(self._device).eval()
        self.info = EncoderInfo(
            key="muq_mulan",
            model_id=model_id,
            dimensions=512,  # 论文："the embedding dimension d=512"
            sample_rate=24000,  # 与 CLAP 不同，M2b 须独立重采样
            deliverable=False,
            license_note="weights CC-BY-NC-4.0 — 仅评测，不可交付",
        )

    def encode_raw(self, texts: list[str]) -> np.ndarray:
        with self._torch.no_grad():
            embeds = self._model(texts=list(texts))
        # 官方示例返回张量，但同样做一次防御 —— 与 CLAP 那侧的理由相同。
        if hasattr(embeds, "pooler_output"):
            embeds = embeds.pooler_output
        elif isinstance(embeds, tuple):
            embeds = embeds[0]
        return embeds.detach().cpu().float().numpy()


def build_encoder(key: str, *, device: str | None = None) -> TextEncoder:
    """按 key 构造编码器。key 与 ``EncoderInfo.key`` 一致。"""
    if key == "clap":
        return ClapTextEncoder(device=device)
    if key == "clap-music-broken":
        # 刻意提供：用于验证自检确实能抓出坍缩的文本塔。
        # 见 docs/surveys/audio-embedding-landscape.md §2。
        return ClapTextEncoder("laion/larger_clap_music", device=device)
    if key == "muq_mulan":
        return MuQMuLanTextEncoder(device=device)
    raise ValueError(f"未知的编码器 key: {key!r}（可选：clap / clap-music-broken / muq_mulan）")
