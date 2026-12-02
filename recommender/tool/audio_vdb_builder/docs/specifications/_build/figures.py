"""Figures for the Japanese end-user specification of TAN_audio_VDBBuilder.

Palette, fonts and helpers follow TAN_recommender/docs/specifications/_build/figures.py so the
specifications read as one set.
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch, Rectangle

OUT = Path(__file__).parent / "fig"
OUT.mkdir(exist_ok=True)

FONT = "C:/Windows/Fonts/YuGothM.ttc"
FONT_B = "C:/Windows/Fonts/YuGothB.ttc"
font_manager.fontManager.addfont(FONT)
font_manager.fontManager.addfont(FONT_B)
plt.rcParams["font.family"] = font_manager.FontProperties(fname=FONT).get_name()

INK = "#1F2A37"
MUTED = "#5B6675"
ACCENT = "#1F5FA8"
ACCENT_BG = "#E6EEF8"
NEUTRAL_BG = "#F2F4F7"
LINE = "#8A94A3"
GOOD_BG, GOOD = "#E7F4EC", "#2E7D4F"


def box(ax, x, y, w, h, title, body=None, fill=NEUTRAL_BG, edge=LINE, lw=1.2, title_color=INK, tsize=11.5):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.08",
                                fc=fill, ec=edge, lw=lw))
    if body:
        ax.text(x + w / 2, y + h * 0.70, title, ha="center", va="center", fontsize=tsize,
                color=title_color, fontweight="bold")
        ax.text(x + w / 2, y + h * 0.33, body, ha="center", va="center", fontsize=9,
                color=MUTED, linespacing=1.4)
    else:
        ax.text(x + w / 2, y + h / 2, title, ha="center", va="center", fontsize=tsize,
                color=title_color, fontweight="bold")


def arrow(ax, p, q, label=None, color=LINE, style="-|>", ls="-", label_offset=(0, 0.12), ha="center"):
    ax.add_patch(FancyArrowPatch(p, q, arrowstyle=style, mutation_scale=14, color=color, lw=1.4,
                                 linestyle=ls))
    if label:
        mx, my = (p[0] + q[0]) / 2 + label_offset[0], (p[1] + q[1]) / 2 + label_offset[1]
        ax.text(mx, my, label, ha=ha, va="center", fontsize=8.5, color=MUTED, linespacing=1.3)


def fig_flow():
    """Figure 2-1: the four steps from a playlist to a usable audio feature collection."""
    fig, ax = plt.subplots(figsize=(10, 3.4), dpi=200)
    ax.set_xlim(-0.15, 10.15)
    ax.set_ylim(0, 3.4)
    ax.axis("off")
    steps = [
        ("① 採集する", "曲の一部を再生し\nPC の音を録音する"),
        ("② 突き合わせる", "録音と曲を対応付け\n不備を検査する"),
        ("③ 作成する", "音の特徴データを作り\nデータベースに登録"),
        ("④ 提供する", "推薦サービスの検索に\n特徴の計算を提供"),
    ]
    w, h, gap, y = 2.15, 1.55, 0.38, 1.35
    x0 = (10 - (4 * w + 3 * gap)) / 2
    for i, (t, b) in enumerate(steps):
        x = x0 + i * (w + gap)
        last = i == 3
        box(ax, x, y, w, h, t, b, tsize=11, fill=ACCENT_BG if last else NEUTRAL_BG,
            edge=ACCENT if last else LINE)
        if i < 3:
            arrow(ax, (x + w + 0.03, y + h / 2), (x + w + gap - 0.03, y + h / 2))
    x1 = x0
    x3 = x0 + 2 * (w + gap)
    ax.add_patch(FancyArrowPatch((x3 + w / 2, y - 0.03), (x1 + w / 2, y - 0.03), arrowstyle="-|>",
                                 mutation_scale=14, color=ACCENT, lw=1.4,
                                 connectionstyle="arc3,rad=-0.32"))
    ax.text((x1 + x3 + w) / 2, 0.42, "曲を追加するときは、新しい曲だけ ①〜③ を繰り返す",
            ha="center", va="center", fontsize=9, color=ACCENT)
    ax.text(x0, 3.15, "①〜③ は運用のご担当者が必要なときに行う作業、④ は常時動かしておくサービス",
            fontsize=9, color=MUTED, va="center")
    fig.savefig(OUT / "fig2_1_flow.png", bbox_inches="tight", facecolor="white")
    plt.close(fig)


def fig_system():
    """Figure 3-1: components and who provides them."""
    fig, ax = plt.subplots(figsize=(10, 6.0), dpi=200)
    ax.set_xlim(-0.15, 10.15)
    ax.set_ylim(0.1, 5.9)
    ax.axis("off")

    # provided scope
    ax.add_patch(FancyBboxPatch((2.6, 0.35), 4.4, 4.9, boxstyle="round,pad=0.02,rounding_size=0.12",
                                fc="none", ec=ACCENT, lw=1.6, ls=(0, (5, 3))))
    ax.text(4.8, 5.55, "本書の提供対象（TAN_audio_VDBBuilder）", ha="center", va="center", fontsize=11,
            color=ACCENT, fontweight="bold")
    box(ax, 2.75, 3.75, 1.85, 1.3, "再生ツール", "曲の 3 か所を\n10 秒ずつ再生", fill=ACCENT_BG, edge=ACCENT,
        tsize=10.5)
    box(ax, 5.0, 3.75, 1.85, 1.3, "録音ツール", "PC の再生音を\n1 曲 1 ファイルに", fill=ACCENT_BG,
        edge=ACCENT, tsize=10.5)
    box(ax, 2.75, 2.0, 4.1, 1.2, "突き合わせ・作成ツール", "録音と曲の対応付けと検査\n音の特徴データの作成と登録",
        fill=ACCENT_BG, edge=ACCENT, lw=1.6, tsize=10.5)
    box(ax, 2.75, 0.5, 4.1, 1.0, "音の特徴サービス（CLAP）", "説明文を、音の特徴と比べられる形に計算",
        fill=ACCENT_BG, edge=ACCENT, lw=1.6, tsize=10.5)

    arrow(ax, (4.63, 4.25), (4.97, 4.25))
    ax.text(4.8, 4.72, "PC\nの音", ha="center", va="center", fontsize=8, color=MUTED, linespacing=1.2)
    arrow(ax, (3.7, 3.72), (3.7, 3.23), "再生の記録", label_offset=(-0.08, 0), ha="right")
    arrow(ax, (5.9, 3.72), (5.9, 3.23), "録音ファイル", label_offset=(0.08, 0), ha="left")

    # left: external services
    box(ax, 0.0, 3.75, 2.0, 1.3, "Spotify", "曲の情報の取得\n曲の再生")
    ax.text(1.0, 3.55, "外部サービス", ha="center", fontsize=8.5, color=MUTED)
    box(ax, 0.0, 1.35, 2.0, 1.3, "AI モデルの配布元", "Hugging Face\n（初回のみ取得）", tsize=10)
    ax.text(1.0, 1.15, "外部サービス", ha="center", fontsize=8.5, color=MUTED)
    arrow(ax, (2.03, 4.4), (2.72, 4.4), style="<|-|>")
    arrow(ax, (2.03, 2.2), (2.72, 2.45), ls=(0, (2, 2)))
    arrow(ax, (2.03, 1.8), (2.72, 1.05), ls=(0, (2, 2)))

    # right: environment-side stores and the consumer
    box(ax, 7.85, 3.95, 2.15, 1.1, "データベース", "PostgreSQL\n構築の記録", tsize=11)
    box(ax, 7.85, 2.35, 2.15, 1.1, "ベクトル DB", "Chroma\n音の特徴データ", tsize=11)
    ax.text(8.92, 5.27, "利用環境側で用意", ha="center", fontsize=8.5, color=MUTED)
    box(ax, 7.85, 0.5, 2.15, 1.3, "推薦サービス", "TAN_recommender\n音の雰囲気で曲を探す", fill=GOOD_BG,
        edge=GOOD, title_color=GOOD, tsize=11)
    ax.text(8.92, 0.28, "連携システム（別途提供）", ha="center", fontsize=8.5, color=MUTED)
    arrow(ax, (6.88, 2.95), (7.82, 4.35))
    ax.text(7.25, 3.85, "記録", ha="center", fontsize=8.5, color=MUTED)
    arrow(ax, (6.88, 2.6), (7.82, 2.85))
    ax.text(7.42, 2.47, "登録", ha="center", fontsize=8.5, color=MUTED)
    arrow(ax, (8.92, 1.83), (8.92, 2.32), style="<|-|>")
    ax.text(9.0, 2.07, "検索", ha="left", va="center", fontsize=8.5, color=MUTED)
    arrow(ax, (7.82, 1.0), (6.88, 1.0), style="<|-|>")
    ax.text(7.37, 1.33, "説明文\n／特徴", ha="center", va="center", fontsize=8, color=MUTED, linespacing=1.2)
    fig.savefig(OUT / "fig3_1_system.png", bbox_inches="tight", facecolor="white")
    plt.close(fig)


def fig_slice():
    """Figure 5-1: what one recorded 'slice' actually contains."""
    fig, ax = plt.subplots(figsize=(10, 3.6), dpi=200)
    ax.set_xlim(-0.3, 10.3)
    ax.set_ylim(0.0, 3.6)
    ax.axis("off")

    # the whole track
    x0, x1, yt, ht = 0.6, 9.4, 2.35, 0.42
    ax.add_patch(Rectangle((x0, yt), x1 - x0, ht, fc=NEUTRAL_BG, ec=LINE, lw=1.2))
    ax.text(x0 - 0.1, yt + ht / 2, "曲全体", ha="right", va="center", fontsize=9.5, color=INK,
            fontweight="bold")
    ax.text(x0, yt + ht + 0.18, "始まり", ha="center", fontsize=8.5, color=MUTED)
    ax.text(x1, yt + ht + 0.18, "終わり", ha="center", fontsize=8.5, color=MUTED)
    L = x1 - x0
    seg_w = 0.62
    labels = ["1/6 の位置", "1/2 の位置", "5/6 の位置"]
    centers = [x0 + L / 6, x0 + L / 2, x0 + 5 * L / 6]
    for c, lab in zip(centers, labels):
        ax.add_patch(Rectangle((c - seg_w / 2, yt), seg_w, ht, fc=ACCENT, ec=ACCENT))
        ax.text(c, yt + ht + 0.18, lab, ha="center", fontsize=8.5, color=ACCENT)

    # the slice
    ys, hs = 0.75, 0.48
    sw = 1.25
    sx = 5.0 - 1.5 * sw
    ax.text(sx - 0.1, ys + hs / 2, "録音ファイル", ha="right", va="center", fontsize=9.5, color=INK,
            fontweight="bold")
    for i, c in enumerate(centers):
        bx = sx + i * sw
        ax.add_patch(Rectangle((bx, ys), sw, hs, fc=ACCENT_BG, ec=ACCENT, lw=1.2))
        ax.text(bx + sw / 2, ys + hs / 2, "10 秒", ha="center", va="center", fontsize=9.5, color=ACCENT,
                fontweight="bold")
        arrow(ax, (c, yt - 0.04), (bx + sw / 2, ys + hs + 0.04), color=ACCENT)
    ax.text(5.0, ys - 0.28, "3 か所を続けて録った約 30 秒（実測 31.0〜32.7 秒）を、1 曲につき 1 ファイルとして保存",
            ha="center", fontsize=9, color=MUTED)
    ax.text(sx + 3 * sw + 0.25, ys + hs / 2, "→ 3 秒の無音 → 次の曲", ha="left", va="center", fontsize=9,
            color=MUTED)
    fig.savefig(OUT / "fig5_1_slice.png", bbox_inches="tight", facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    fig_flow()
    fig_system()
    fig_slice()
    print("ok")
