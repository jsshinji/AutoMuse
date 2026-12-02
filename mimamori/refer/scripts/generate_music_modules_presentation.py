from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.util import Inches, Pt


OUTPUT_PATH = Path("docs/design/music-poc/min_eos_music_poc_music_modules_architecture_ja_presentation.pptx")


def set_text_style(paragraph, size=24, bold=False, color=(34, 34, 34)):
    run = paragraph.runs[0] if paragraph.runs else paragraph.add_run()
    run.font.name = "Yu Gothic"
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = RGBColor(*color)


def add_title_slide(prs, title, subtitle):
    slide = prs.slides.add_slide(prs.slide_layouts[0])
    slide.shapes.title.text = title
    slide.placeholders[1].text = subtitle

    set_text_style(slide.shapes.title.text_frame.paragraphs[0], size=40, bold=True)
    set_text_style(slide.placeholders[1].text_frame.paragraphs[0], size=20, color=(80, 80, 80))


def add_bullet_slide(prs, title, bullets):
    slide = prs.slides.add_slide(prs.slide_layouts[1])
    slide.shapes.title.text = title
    set_text_style(slide.shapes.title.text_frame.paragraphs[0], size=30, bold=True)

    body = slide.shapes.placeholders[1].text_frame
    body.clear()
    for i, item in enumerate(bullets):
        p = body.paragraphs[0] if i == 0 else body.add_paragraph()
        p.text = item
        p.level = 0
        set_text_style(p, size=20)


def add_flow_slide(prs):
    slide = prs.slides.add_slide(prs.slide_layouts[6])

    title = slide.shapes.add_textbox(Inches(0.6), Inches(0.3), Inches(12), Inches(0.6))
    title_tf = title.text_frame
    title_tf.text = "PoC全体フロー（イベントから観測まで）"
    set_text_style(title_tf.paragraphs[0], size=28, bold=True)

    flow_labels = [
        "Event Trigger",
        "Context Builder",
        "Policy / Rule Evaluator",
        "LLM Agent Orchestrator",
        "Spotify Gateway",
        "Playback Controller",
        "Observation Logger",
    ]

    left = 0.7
    top = 1.3
    width = 1.7
    height = 0.9
    gap = 0.12

    for i, label in enumerate(flow_labels):
        x = Inches(left + i * (width + gap))
        rect = slide.shapes.add_shape(
            MSO_SHAPE.ROUNDED_RECTANGLE,
            x,
            Inches(top),
            Inches(width),
            Inches(height),
        )
        rect.fill.solid()
        rect.fill.fore_color.rgb = RGBColor(234, 242, 255)
        rect.line.color.rgb = RGBColor(84, 130, 181)
        tf = rect.text_frame
        tf.text = label
        set_text_style(tf.paragraphs[0], size=13, bold=True, color=(32, 64, 96))

        if i < len(flow_labels) - 1:
            arrow = slide.shapes.add_shape(
                MSO_SHAPE.RIGHT_ARROW,
                Inches(left + (i + 1) * width + i * gap + 0.02),
                Inches(top + 0.28),
                Inches(0.12),
                Inches(0.32),
            )
            arrow.fill.solid()
            arrow.fill.fore_color.rgb = RGBColor(110, 110, 110)
            arrow.line.color.rgb = RGBColor(110, 110, 110)

    note = slide.shapes.add_textbox(Inches(0.8), Inches(2.7), Inches(12), Inches(1.7))
    note_tf = note.text_frame
    note_tf.text = "狙い:"
    set_text_style(note_tf.paragraphs[0], size=18, bold=True)
    for line in [
        "・PoCでは閉ループ（トリガー→推論→再生→観測）を最短で成立させる",
        "・安全制約はRule層が先に判定し、LLMは探索・説明・順位付けに限定する",
        "・実再生はPlayback Controllerで最終確認して実行する",
    ]:
        p = note_tf.add_paragraph()
        p.text = line
        set_text_style(p, size=16)


def build_presentation():
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)

    add_title_slide(
        prs,
        "EOS Music PoC\n音楽モジュール初期アーキテクチャ",
        "発表資料（日本語版）\n元資料: min_eos_music_poc_music_modules_architecture.md",
    )

    add_bullet_slide(
        prs,
        "1. 背景と目的",
        [
            "対象は3モジュール: 音楽検索（Spotify API）/ 推薦判断（LLM+Rule）/ 再生制御",
            "PoC段階で実現したい価値: 走行文脈に応じた安全な音楽介入",
            "最優先は“閉ループ”の成立: 事件検知→判断→実行→結果観測",
        ],
    )

    add_bullet_slide(
        prs,
        "2. PoCスコープ（v0.1）",
        [
            "単一ドライバー・単一デバイス・単一セッション",
            "長期パーソナライズ学習は対象外",
            "複雑な権限管理・クロスドメイン統合は対象外",
        ],
    )

    add_flow_slide(prs)

    add_bullet_slide(
        prs,
        "3. イベント定義（最小セット）",
        [
            "stress_high: stress.score >= 0.6",
            "fatigue_high: fatigue.score >= 0.6",
            "continuous_drive_long: continuous_drive_min >= 90",
            "manual_request: ユーザーが「落ち着く/リフレッシュ」を手動要求",
            "unsafe_scene: 高速 + 悪天候 + 高交通密度（保守モードへ）",
        ],
    )

    add_bullet_slide(
        prs,
        "4. 判断ロジックの分離方針",
        [
            "Rule層: 安全底線とハード制約を確定",
            "LLM層: 候補探索・理由生成・優先順位付け",
            "Execution層: 幂等制御と最終実行判定",
            "目的: LLM越権を防ぎつつ柔軟な推薦を実現",
        ],
    )

    add_bullet_slide(
        prs,
        "5. 推薦優先度と保護戦略",
        [
            "優先順位: 安全制約 > 禁忌ジャンル > シーン適合 > 嗜好適合",
            "unsafe_scene=true かつ再生中: 低刺激曲への切替のみ許可",
            "confidence < 0.55: autoplay禁止、recommend_onlyへ降格",
            "Spotify障害時: 現在再生を維持し強制切替しない",
        ],
    )

    add_bullet_slide(
        prs,
        "6. API契約（Draft v0.1）",
        [
            "POST /poc/music/decision: 文脈入力から decision / strategy / action を返す",
            "POST /poc/music/playback/execute: 再生動作を実行面で分離",
            "POST /poc/music/observation/ingest: 30s/120s観測データを記録",
            "エラー設計: 400/409/422/503 + degraded=true の回復経路",
        ],
    )

    add_bullet_slide(
        prs,
        "7. JSON Schemaの要点",
        [
            "Request: intent=music_mood_regulation を固定",
            "event_type は5種類に限定（PoC安全運用のため）",
            "execution_mode は autoplay / recommend_only",
            "Responseは decision, music_strategy, recommendations, playback_action を必須",
        ],
    )

    add_bullet_slide(
        prs,
        "8. 状態機と障害時遷移",
        [
            "基本遷移: IDLE -> RECOMMENDING -> PLAYING -> OBSERVING",
            "異常遷移: RECOMMENDING -> DEGRADED（依存障害）",
            "安全遷移: PLAYING -> PAUSED_BY_POLICY（危険シーン）",
            "同一event_typeは60秒デバウンス、context_id+actionで幂等化",
        ],
    )

    add_bullet_slide(
        prs,
        "9. LLM Tool呼び出し制約",
        [
            "許可: spotify.search_tracks / get_recommendations / get_track_features",
            "禁止: start_playback / pause_playback / switch_track（LLM直実行不可）",
            "予算: 最大3コール、単発1200ms、総計3000ms",
            "証拠不足時は degraded=true + recommend_only を返す",
        ],
    )

    add_bullet_slide(
        prs,
        "10. 評価指標（PoC閉ループ）",
        [
            "推薦受容率: accept / total",
            "有効調整率: 目的方向へ状態変化した割合",
            "平均判断遅延: 事件発生から再生アクションまで",
            "目標: 閉ループ成功率>=95%、P95<=3.5秒、ログ完全率>=99%",
        ],
    )

    add_bullet_slide(
        prs,
        "11. 開発ロードマップ（2週間）",
        [
            "Phase1: Event Trigger + Context Builder + Rule Evaluator",
            "Phase2: Spotify Gateway（mock先行、後で実API接続）",
            "Phase3: LLM Orchestrator（Tool呼び出し制約付き）",
            "Phase4: Playback Controller + Logger でE2E実行",
            "Phase5: ログに基づく閾値・戦略の調整",
        ],
    )

    add_bullet_slide(
        prs,
        "12. まとめ",
        [
            "本設計は「安全性をRuleで固定し、柔軟性をLLMで担保」する構成",
            "PoCでは最小機能で検証可能な閉ループを優先",
            "v0.2では recommend_only/autoplay の動的切替とA/B検証を拡張",
        ],
    )

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(OUTPUT_PATH))


if __name__ == "__main__":
    build_presentation()
