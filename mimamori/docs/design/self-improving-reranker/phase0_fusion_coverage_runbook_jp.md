# Phase 0 実施手順書：Fusion カバレッジ実測

> 対応する設計書：[self_improving_reranker_design_jp.md](self_improving_reranker_design_jp.md) 第 13 章 Phase 0。
> ツール：`backend/tools/fusion_coverage_probe.py`（読み取り専用。Decision は一切送信しない）

---

## 1. この工程で検証すること

自己改善型 reranker の大前提は、**実際の運転姿勢において fusion 値が利用可能な時間が十分にあり、1 回の再生を採点できること**である。

契約上、fusion が生成されるのは AU の `confidence ≥ 0.8` **かつ** RRI が valid のときのみである。運転中は顔の角度、照明、遮蔽のいずれもが AU を落とし得る。利用可能率が低すぎれば大半の再生が `unknown` に落ち、方式全体が S/N 比を確保できない。

**状態更新（2026-09-27）：Phase 1 は実装済みでシミュレーター PoC の受け入れも完了。実機・実走行でのカバレッジ測定は 2026-08-15 のクローズ記録に基づき延期中。本手順書は実環境での測定を後から補完するために使用し、シミュレーター GO は実環境での有効性の代わりにはならない。**

### 踏みやすい落とし穴

`quality.fusion.valid` それ自体は利用可能性の指標**ではない**。凍結された契約は `analysis` モードでも `stopped` 状態でも `fusion.valid = true` と実際の level を返す（`docs/contracts/tension/v1/examples/` のサンプルで確認できる）。Start を押し忘れたまま記録を開始すると、素のカバレッジは 100% と表示されるが、利用可能なデータは 1 件も無い。

そのため本ツールの主指標は **usable = `fusion.valid` ∧ `is_actionable()`** とする。後者は realtime / is_live / running / measurement_status / 鮮度のゲートをすべて含む。

---

## 2. 前提条件

| # | 条件 |
|---|---|
| 1 | RRI と OpenFace の環境が準備できていること |
| 2 | `TAN_tension` が起動し、`GET /healthz` が `ok` を返すこと |
| 3 | PyQt 画面で **Start** が押され、**Realtime** モードであること（Analysis ではない） |
| 4 | 被験者が**実際の運転姿勢**であること。これが本実測の意義そのものであり、机に座って取ったデータには参考価値が無い |
| 5 | 被験者のバイタルデータ同意書が取得済みであること |

mimamori backend の起動は不要。`TENSION_BRIDGE_ENABLED` も不要。プローブは読み取り専用である。

---

## 3. 実行

標準の 30 分記録：

```bash
cd backend && uv run python ./tools/fusion_coverage_probe.py --duration-min 30
```

Windows では `backend/fusion_coverage_probe_start.bat` のダブルクリックでも同じ。

本番の前に 1 分間の疎通確認を行う：

```bash
cd backend && uv run python ./tools/fusion_coverage_probe.py --duration-min 1 --label smoke
```

tension が既定アドレス以外にある場合：

```bash
cd backend && uv run python ./tools/fusion_coverage_probe.py --duration-min 30 --tension-base-url http://127.0.0.1:18081
```

途中で `Ctrl+C` を押すと記録は停止するが、**レポートは生成される**。それまでに採取した分は失われない。

---

## 4. 成果物

既定で `backend/phase0_reports/` に出力される（被験者バイタルデータの派生物であるため `.gitignore` 済み）。

| ファイル | 内容 |
|---|---|
| `fusion_coverage_<タイムスタンプ>.jsonl` | 各ポーリングの生記録、1 行 1 件 |
| `fusion_coverage_<タイムスタンプ>.summary.json` | 機械可読の集計指標 |
| `fusion_coverage_<タイムスタンプ>.md` | 人間向けレポート、判定を含む |

### 運転し直さずにパラメータを変えて再計算する

`.jsonl` は何度でも再計算できる。「カバレッジ下限を 40% に緩めたらどうなるか」を見るには：

```bash
cd backend && uv run python ./tools/fusion_coverage_probe.py \
  --analyze ./phase0_reports/fusion_coverage_20260803_101500.jsonl \
  --min-coverage-ratio 0.4 --label relaxed
```

再計算できるパラメータ：`--baseline-window-sec` `--effect-start-sec` `--track-length-sec` `--min-baseline-samples` `--min-effect-samples` `--min-coverage-ratio` `--grade-threshold`。

⚠️ `--analyze` 時の `--interval-sec` は記録時と一致させること。異なるとウィンドウの換算が狂う。

---

## 5. レポートの読み方

| 章 | 着目点 |
|---|---|
| 2. Validity | **Usable が主指標**。`Fusion valid` が `Usable` より 20 ポイント以上高い場合、センサーではなく記録手順に問題がある。AU と RRI のうち低い方がボトルネック |
| 2. Sampling honesty | 重複 sequence 率が高い = tension の更新より速くポーリングしている。カバレッジは「ポーリング単位」であって「独立した測定単位」ではない |
| 3. Why rejected | `quality.reasons` の分布が根本原因を示す。**AU の near-miss 率が高い**（confidence が 0.6〜0.8）なら 0.8 という基準線で落ちており、ハードウェアではなく tension チームとの契約の議論になる |
| 4. Dropout structure | 総量より構造が重要。40% の欠測が均等に散っていれば使えるが、40% が effect ウィンドウを跨ぐ 1 本のブラックアウトであれば使えない |
| 5. Dynamic range | fusion が終始動かなければ全再生が `neutral` 判定となり、カバレッジが良くても何も学習できない |
| 6. Feasibility | **模擬再生の採点可能率**。素のカバレッジより現実に近い数字 |
| 6. Threshold calibration | 設計書の未確定事項 #2 に直接対応する。本記録は**音楽を再生していない**ため、ここでの変動は自然なドリフトであり、残差化が差し引こうとしている量そのもの |

### 判定値

| 判定 | 意味とアクション |
|---|---|
| `GO` | 2 つのゲートを通過。数値を記録し、実走行での次の検証に進む |
| `MARGINAL` | 利用可能率は通過したが採点可能率が不足。`--analyze` でパラメータを緩め、実際に効いている制約を特定する |
| `NO_GO` | 利用可能率が 50% 未満。**実走行での利用拡大を見送る**。レポート第 3 章を持って tension チームと協議する。代替案は RRI level のみへの縮退 |
| `INVALID_RUN` | 記録自体が無効（多くは analysis モードまたは Start 未押下）。確認のうえ再記録 |
| `INCONCLUSIVE` | 記録長が 1 再生ウィンドウに満たない。より長く記録する |

---

## 6. よくある問題

| 症状 | 原因と対処 |
|---|---|
| `no samples collected; is TAN_tension running at ...` | tension 未起動またはアドレス誤り。まず `curl http://127.0.0.1:18081/healthz` |
| 判定が `INVALID_RUN` で `not_realtime` が多い | PyQt が Analysis モード。Realtime に切り替えて再記録 |
| 判定が `INVALID_RUN` で `status_not_valid` が多い | Start を押していない、または測定が停止している |
| `poll_error` が多い | tension プロセスが不安定、またはタイムアウトが短すぎる。`TENSION_API_TIMEOUT_MS` で調整 |
| Distinct fusion levels = 1 | 終始 1 段階のみ。被験者の状態が平坦すぎるか、fusion テーブル設定に問題がある可能性。tension チームに確認 |

---

## 7. 結果の取り扱い

1. `.md` レポートの主要数値（usable rate / scorable rate / 判定）を設計書第 16 章の第 6 項に記入する。
2. `.jsonl` と `.summary.json` は研究データ保持ポリシーに従って保管し、**git にコミットしない**。
3. 判定が `NO_GO` または `MARGINAL` の場合、レポート第 3 章を tension チームとの打ち合わせに持ち込む。`quality.reasons` の分布が最も有効な材料になる。

---

## 8. 最低 2 回の記録を推奨

1 回 30 分では 1 条件しか代表できない。少なくとも以下を網羅することを推奨する：

- 昼間 1 回 / 夜間 1 回（照明差が AU に直接影響する）
- 市街地の低速 1 回 / 高速巡航 1 回（振動と姿勢の差が RRI に影響する）

複数回の記録は `--label` で区別し、それぞれレポートを出したうえで総合的に判断する。
