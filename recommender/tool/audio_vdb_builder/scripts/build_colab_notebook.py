"""从 src/ 生成一个自包含的 Colab notebook。

为什么要生成而不是手写：notebook 里的检查逻辑必须与仓库里的**完全一致**，
否则 Colab 上跑出来的结论不能代表本仓库的代码。手写副本一定会漂移。
本脚本把 src/ 下的模块原样嵌进 notebook，因此两者永远同步 ——
改了 src/ 就重新生成一次即可。

为什么自包含（不 git clone）：本仓库是私有的，
在 Colab 里 clone 需要 token，而把 token 贴进 notebook 是个糟糕的习惯。
自包含的 notebook 可以直接上传运行，不涉及任何凭据。

用法：

    python scripts/build_colab_notebook.py
    # -> notebooks/m2a_text_tower_colab.ipynb
"""

from __future__ import annotations

import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src" / "tan_audio_vdb"
OUT = ROOT / "notebooks" / "m2a_text_tower_colab.ipynb"

# 嵌入顺序即依赖顺序：scene_texts 无依赖，text_tower_checks 依赖前两者。
EMBEDDED_MODULES = (
    ("scene_texts", SRC / "eval" / "scene_texts.py"),
    ("text_encoders", SRC / "embedding" / "text_encoders.py"),
    ("text_tower_checks", SRC / "eval" / "text_tower_checks.py"),
)


def _markdown(text: str) -> dict:
    return {"cell_type": "markdown", "metadata": {}, "source": text.splitlines(keepends=True)}


def _code(text: str) -> dict:
    return {
        "cell_type": "code",
        "execution_count": None,
        "metadata": {},
        "outputs": [],
        "source": text.splitlines(keepends=True),
    }


def _inline_module(name: str, path: Path) -> str:
    """把一个模块的源码转成可在 notebook 中执行的形式。

    改写两件事：
    1. 去掉包内 import —— notebook 里所有符号都在同一个命名空间；
    2. 保留其余一切，包括注释与 docstring，这样 notebook 读起来
       和仓库里的代码是同一份东西。
    """
    source = path.read_text(encoding="utf-8")
    kept: list[str] = []
    for line in source.splitlines():
        stripped = line.strip()
        # 包内 import 在 notebook 中无意义（符号已在全局命名空间里）
        if stripped.startswith("from tan_audio_vdb"):
            continue
        # __future__ 必须位于文件首行，逐段拼接时会违反该限制
        if stripped.startswith("from __future__"):
            continue
        kept.append(line)
    body = "\n".join(kept).strip()
    return f"# ===== 来自 src/{path.relative_to(ROOT / 'src')} =====\n{body}\n"


def build() -> dict:
    cells: list[dict] = []

    cells.append(
        _markdown(
            "# M2a — 文本端自检（Colab）\n"
            "\n"
            "验证 audio embedding 候选模型的**文本塔**是否可用。**不需要任何音频文件**。\n"
            "\n"
            "本 notebook 由 `scripts/build_colab_notebook.py` 从 `src/` 自动生成，\n"
            "检查逻辑与仓库代码完全一致。**不要手工修改** —— 改 `src/` 后重新生成。\n"
            "\n"
            "## 怎么用\n"
            "\n"
            "1. 上传到 [Colab](https://colab.research.google.com/)（`文件 → 上传笔记本`）\n"
            "2. **建议切到 GPU**：`代码执行程序 → 更改运行时类型 → T4 GPU`\n"
            "   （CPU 也能跑完，16 条文本大约多花一两分钟）\n"
            "3. `代码执行程序 → 全部运行`\n"
            "4. 把最后一个单元格输出的表格贴回 `docs/surveys/spike-m2a-text-tower.md`\n"
            "\n"
            "## 四项检查\n"
            "\n"
            "| # | 检查项 | 判据 | FAIL 意味着 |\n"
            "|---|---|---|---|\n"
            "| 1 | 文本塔健康度 | 两两 cosine < 0.95 | checkpoint 坏了，换掉 |\n"
            "| 2 | 场景文本适配 | cosine 跨度 ≥ 0.15 | 读不懂场景段落，方案 B 前提不成立 |\n"
            "| 3 | 归一化 | 永不 fail，只报告 | — |\n"
            "| 4 | 唤醒度可分性 | 组内 > 组间 | M2b 检索预计会失败 |\n"
            "\n"
            "> **第 4 项判 warn 不代表方案不成立。** 文本侧分不开而音频侧分得开，\n"
            "> 恰恰是引入音频模态的理由 —— warn 时应继续做 M2b，而不是停下。\n"
        )
    )

    cells.append(_markdown("## 0. 环境\n\nColab 已预装 `torch` 与 `transformers`，通常无需安装。"))
    cells.append(
        _code(
            "import sys\n"
            "\n"
            "import torch\n"
            "import transformers\n"
            "\n"
            'print(f"python       {sys.version.split()[0]}")\n'
            'print(f"torch        {torch.__version__}")\n'
            'print(f"transformers {transformers.__version__}")\n'
            'print(f"cuda         {torch.cuda.is_available()}", '
            'f"({torch.cuda.get_device_name(0)})" if torch.cuda.is_available() else "(CPU)")\n'
        )
    )

    cells.append(
        _markdown(
            "## 1. 检查逻辑\n"
            "\n"
            "以下三个单元格直接来自 `src/tan_audio_vdb/`，未作改动"
            "（仅去掉了包内 import）。"
        )
    )
    cells.append(_code("from __future__ import annotations\n\nimport numpy as np\n"))
    for name, path in EMBEDDED_MODULES:
        if not path.exists():
            raise SystemExit(f"缺少源文件：{path}")
        cells.append(_code(_inline_module(name, path)))

    cells.append(
        _markdown(
            "## 2. 语料自检\n"
            "\n"
            "先确认语料本身符合上游 `rag_query_prompt.py` 要求的形态"
            "（英文单段、60–140 词、不出现字段名）。\n"
            "\n"
            "用人工编的 `calm piano music` 去测，测到的是 CLAP 的舒适区，"
            "不是我们真实检索时的输入分布。"
        )
    )
    cells.append(
        _code(
            'counts = [len(s.text.split()) for s in SCENE_TEXTS]\n'
            'banned = ("emotion_score", "fatigue_score", "stress_score", "target_effect")\n'
            'leaked = [s.scene_id for s in SCENE_TEXTS\n'
            '          if any(b in s.text.lower() for b in banned)]\n'
            '\n'
            'print(f"样本数        {len(SCENE_TEXTS)}")\n'
            'print(f"  calm_down   {len(by_effect(\'calm_down\'))}")\n'
            'print(f"  refresh_up  {len(by_effect(\'refresh_up\'))}")\n'
            'print(f"词数范围      {min(counts)}-{max(counts)}  (上游要求 60-140)")\n'
            'print(f"越界样本      {[s.scene_id for s in SCENE_TEXTS '
            'if not 60 <= len(s.text.split()) <= 140] or \'无\'}")\n'
            'print(f"字段名泄漏    {leaked or \'无\'}")\n'
            '\n'
            'print("\\n--- 样例 ---")\n'
            'print(SCENE_TEXTS[0].scene_id, "|", SCENE_TEXTS[0].target_effect)\n'
            'print(SCENE_TEXTS[0].text)\n'
        )
    )

    cells.append(
        _markdown(
            "## 3. 先验证自检本身有效 ⚠️\n"
            "\n"
            "**在信任任何「通过」结论之前先跑这一格。**\n"
            "\n"
            "`laion/larger_clap_music` 是已知文本塔坍缩的 checkpoint"
            "（MTEB issue #5069：两两 cosine 均值 0.9993，检索表现低于随机基线）。\n"
            "\n"
            "**它必须 FAIL。** 若它通过了，说明阈值有问题，"
            "后续所有「通过」的结论都不可信。\n"
            "\n"
            "> 下载约 780 MB，需要一两分钟。"
        )
    )
    cells.append(
        _code(
            "broken = ClapTextEncoder('laion/larger_clap_music')\n"
            "broken_report = run_all_checks(broken)\n"
            "\n"
            "for r in broken_report.results:\n"
            '    print(f"[{r.status.upper():4}] {r.name}")\n'
            '    print(f"        {r.summary}")\n'
            "\n"
            'health = broken_report.results[0]\n'
            'print("\\n" + "=" * 60)\n'
            'if health.status == "fail":\n'
            '    print("自检有效：坏 checkpoint 被正确识别，可以信任后续结论。")\n'
            "else:\n"
            '    print("!! 自检失效：坏 checkpoint 竟然通过了，阈值需要重新校准。")\n'
            '    print("!! 在修好之前，不要相信任何 PASS 结论。")\n'
        )
    )

    cells.append(
        _markdown(
            "## 4. 主候选：`laion/larger_clap_general`\n"
            "\n"
            "M1 选定的主候选，512 维 / 48 kHz，唯一同时满足"
            "「许可证可商用 + 权重可下载 + 集成成本近零」的成熟选项。"
        )
    )
    cells.append(
        _code(
            "clap = ClapTextEncoder('laion/larger_clap_general')\n"
            "clap_report = run_all_checks(clap)\n"
            "\n"
            'print(f"{clap.info.model_id}  |  dim={clap.info.dimensions}  '
            '|  {clap_report.elapsed_seconds:.2f}s\\n")\n'
            "for r in clap_report.results:\n"
            '    print(f"[{r.status.upper():4}] {r.name}")\n'
            '    print(f"        {r.summary}")\n'
            "    for k, v in r.detail.items():\n"
            '        print(f"          - {k}: {v}")\n'
            "    print()\n"
            'print(f"=> 总体：{clap_report.worst_status.upper()}")\n'
        )
    )

    cells.append(
        _markdown(
            "## 5.（可选）参考上界：MuQ-MuLan\n"
            "\n"
            "**权重为 CC-BY-NC-4.0，不可进入交付**，仅用于量化"
            "「选 CLAP 我们放弃了多少」。\n"
            "\n"
            "自我约束：只出现在评测报告里，绝不写入任何会被上游消费的 collection，"
            "不进入 M4 全量构建，不分发其权重或产出的向量。\n"
            "\n"
            "> `muq` 自 2024-12 未更新且未声明依赖，在较新的 Python 上"
            "**可能装不上**。装不上不影响主候选的结论 —— 跳过本节即可。"
        )
    )
    cells.append(_code("!pip install -q muq 2>&1 | tail -5\n"))
    cells.append(
        _code(
            "muq_report = None\n"
            "try:\n"
            "    muq = MuQMuLanTextEncoder()\n"
            "    muq_report = run_all_checks(muq)\n"
            '    print(f"{muq.info.model_id}  |  dim={muq.info.dimensions}  '
            '|  {muq_report.elapsed_seconds:.2f}s\\n")\n'
            "    for r in muq_report.results:\n"
            '        print(f"[{r.status.upper():4}] {r.name}")\n'
            '        print(f"        {r.summary}")\n'
            "    print()\n"
            '    print(f"=> 总体：{muq_report.worst_status.upper()}")\n'
            "except Exception as exc:\n"
            '    print(f"跳过 MuQ-MuLan：{type(exc).__name__}: {exc}")\n'
            '    print("这不影响主候选的结论。")\n'
        )
    )

    cells.append(
        _markdown(
            "## 6. 汇总 —— 把这段输出贴回文档\n"
            "\n"
            "贴到 `docs/surveys/spike-m2a-text-tower.md` 的「结果记录」表。"
        )
    )
    cells.append(
        _code(
            "import datetime\n"
            "\n"
            "rows = [\n"
            '    ("laion/larger_clap_general", clap_report),\n'
            '    ("laion/larger_clap_music (对照,应FAIL)", broken_report),\n'
            "]\n"
            "if muq_report is not None:\n"
            '    rows.append(("OpenMuQ/MuQ-MuLan-large (参考上界)", muq_report))\n'
            "\n"
            'device = torch.cuda.get_device_name(0) if torch.cuda.is_available() else "CPU"\n'
            'print(f"日期 {datetime.date.today()}  |  {device}  |  '
            'transformers {transformers.__version__}\\n")\n'
            "\n"
            'names = ["健康度", "场景适配", "归一化", "唤醒度可分"]\n'
            'print(f"| {\'模型\':<42} | " + " | ".join(f"{n:<10}" for n in names) + " | 耗时 |")\n'
            'print("|" + "-" * 44 + "|" + ("-" * 12 + "|") * 4 + "------|")\n'
            "for label, rep in rows:\n"
            '    cells_ = " | ".join(f"{r.status.upper():<10}" for r in rep.results)\n'
            '    print(f"| {label:<42} | {cells_} | {rep.elapsed_seconds:.1f}s |")\n'
            "\n"
            'print("\\n--- 关键数字 ---")\n'
            "for label, rep in rows:\n"
            "    h = rep.results[0].detail\n"
            "    s = rep.results[3].detail\n"
            '    print(f"{label}:")\n'
            '    print(f"  两两 cosine 均值 {h[\'mean_pairwise_cosine\']}  '
            '(坍缩参考 0.9993 / 正常 0.2-0.3)")\n'
            '    print(f"  唤醒度 separation {s[\'separation\']:+.6f}")\n'
            '    print(f"  已归一化 {rep.results[2].detail[\'already_normalized\']}")\n'
        )
    )

    return {
        "cells": cells,
        "metadata": {
            "colab": {"provenance": [], "toc_visible": True},
            "kernelspec": {"display_name": "Python 3", "name": "python3"},
            "language_info": {"name": "python"},
            "accelerator": "GPU",
        },
        "nbformat": 4,
        "nbformat_minor": 0,
    }


def main() -> int:
    notebook = build()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(notebook, ensure_ascii=False, indent=1), encoding="utf-8")
    code_cells = sum(1 for c in notebook["cells"] if c["cell_type"] == "code")
    print(f"已生成 {OUT.relative_to(ROOT)}")
    print(f"  {len(notebook['cells'])} 个单元格（{code_cells} 个代码格）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
