"""M2a：文本端自检。不需要音频文件。

用法：

    uv run python scripts/check_text_tower.py                     # 主候选
    uv run python scripts/check_text_tower.py --encoder muq_mulan # 参考上界
    uv run python scripts/check_text_tower.py --encoder clap muq_mulan --json out.json

退出码：0 全通过 / 1 有 warn / 2 有 fail。
"""

from __future__ import annotations

# ruff: noqa: E402 -- 必须先把 src/ 加进 sys.path 再导入本包

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path


def _bootstrap_python_path() -> None:
    src_root = (Path(__file__).resolve().parent.parent / "src").resolve()
    if str(src_root) not in sys.path:
        sys.path.insert(0, str(src_root))


def _force_utf8_stdout() -> None:
    """Windows 控制台默认编码可能是 cp932，直接 print 中文会 UnicodeEncodeError。

    本脚本的输出是给人看的报告，不该因为终端编码而崩在第一行。
    """
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except (ValueError, OSError):  # pragma: no cover - 取决于终端
                pass


_bootstrap_python_path()
_force_utf8_stdout()

from tan_audio_vdb.embedding.text_encoders import build_encoder
from tan_audio_vdb.eval.scene_texts import SCENE_TEXTS
from tan_audio_vdb.eval.text_tower_checks import EncoderReport, Thresholds, run_all_checks


_ICON = {"pass": "[PASS]", "warn": "[WARN]", "fail": "[FAIL]"}
_EXIT = {"pass": 0, "warn": 1, "fail": 2}


def _make_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="M2a 文本端自检：文本塔健康度 / 场景文本适配 / 归一化 / 唤醒度可分性",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument(
        "--encoder",
        nargs="+",
        default=["clap"],
        metavar="KEY",
        help="clap（主候选，默认）/ muq_mulan（参考上界，不可交付）/ "
        "clap-music-broken（已知坍缩，用于验证自检本身）",
    )
    parser.add_argument("--device", default=None, help="cuda / cpu，默认自动选择")
    parser.add_argument("--json", type=Path, default=None, metavar="PATH", help="将完整结果写入 JSON")
    parser.add_argument("--verbose", action="store_true", help="打印每项自检的全部指标")
    return parser


def _print_report(report: EncoderReport, *, verbose: bool) -> None:
    info = report.info
    tag = "可交付" if info.deliverable else "不可交付（仅评测）"
    print(f"\n{'=' * 72}")
    print(f"  {info.key}  —  {info.model_id}")
    print(f"  维度 {info.dimensions} | 采样率 {info.sample_rate} Hz | {tag}")
    print(f"  许可证：{info.license_note}")
    print(f"  编码 {len(SCENE_TEXTS)} 条场景文本耗时 {report.elapsed_seconds:.2f}s")
    print(f"{'=' * 72}")

    for result in report.results:
        print(f"\n{_ICON[result.status]} {result.name}")
        print(f"       {result.summary}")
        if verbose:
            for key, value in result.detail.items():
                print(f"         - {key}: {value}")

    print(f"\n  => 总体：{_ICON[report.worst_status]}")


def main() -> int:
    args = _make_parser().parse_args()
    thresholds = Thresholds()

    print(f"场景文本样本：{len(SCENE_TEXTS)} 条")
    print("（模仿 rag_query_prompt.py 要求的形态：英文单段、60-140 词）")

    reports: list[EncoderReport] = []
    failed_to_load: list[tuple[str, str]] = []

    for key in args.encoder:
        print(f"\n加载编码器 {key} ...", flush=True)
        try:
            encoder = build_encoder(key, device=args.device)
        except Exception as exc:
            # 一个编码器加载失败不应让其他的也跑不了 —— 尤其 muq_mulan
            # 是可选依赖，它缺失不该阻断主候选的自检。
            print(f"  跳过：{exc}")
            failed_to_load.append((key, str(exc)))
            continue
        reports.append(run_all_checks(encoder, thresholds=thresholds))

    for report in reports:
        _print_report(report, verbose=args.verbose)

    if not reports:
        print("\n没有任何编码器可用，无法得出结论。")
        return 2

    if len(reports) > 1:
        print(f"\n{'=' * 72}")
        print("  对比汇总")
        print(f"{'=' * 72}")
        header = f"  {'检查项':<22}" + "".join(f"{r.info.key:>18}" for r in reports)
        print(header)
        for idx, result in enumerate(reports[0].results):
            row = f"  {result.name:<22}"
            for report in reports:
                row += f"{_ICON[report.results[idx].status]:>18}"
            print(row)

    if args.json:
        payload = {
            "scene_text_count": len(SCENE_TEXTS),
            "thresholds": asdict(thresholds),
            "failed_to_load": [{"encoder": k, "error": e} for k, e in failed_to_load],
            "reports": [
                {
                    "encoder": asdict(report.info),
                    "elapsed_seconds": round(report.elapsed_seconds, 3),
                    "worst_status": report.worst_status,
                    "results": [asdict(result) for result in report.results],
                }
                for report in reports
            ],
        }
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\n结果已写入 {args.json}")

    worst = max((_EXIT[report.worst_status] for report in reports), default=2)
    if failed_to_load and worst == 0:
        # 主候选全过、但有编码器没加载起来：不是失败，但也不是"全绿"。
        return 1
    return worst


if __name__ == "__main__":
    raise SystemExit(main())
