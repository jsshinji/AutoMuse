# バイタルフィードバックによる自己改善型 Reranker 設計書

> 本書は過去の設計と実施フェーズの記録を保持しています。現在の配備・migration・設定は[実装概要](../../specifications/current_implementation_jp.md)を参照してください。

> 状態（2026-09-27 確認）：実装済み。2026-08-15 にシミュレーター PoC の受け入れを完了。実機・実走行のカバレッジと効果のチューニングは延期中。
> 本書の外部リポジトリ詳細は当時の設計記録であり、今回再検証していません。
> 対象リポジトリ：`TAN_mimamori`（計測）、`TAN_recommender`（学習）、`TAN_tension`（読み取り専用データソース、変更なし）。

---

## 1. 本書の目的

`TAN_mimamori` は `TAN_tension` との接続を完了し、外部センサー由来の Fusion Level（1〜5 の整数）を取得できるようになった。

本書は**自己改善型 reranker** を設計する。推薦曲の再生（自動再生またはユーザーによる手動再生）が開始された後、fusion 値を継続的に取得し、その曲が目標とする調整効果を達成したかを観測する。観測結果に基づいて曲にスコアを付け、recommender が一定の履歴採点ウィンドウのもとでそのスコアを用いて再ランキングを行うことで、推薦精度を継続的に改善する。

本書が扱う範囲：要件評価、ルールの補完、データモデル、アルゴリズム、サービス設計、実施フェーズ、受け入れ基準。

---

## 2. 現状の棚卸し

本要件はゼロからの出発ではなく、以下の土台が既に存在する。

| 既存のもの | 場所 | 本要件における意味 |
|---|---|---|
| 既存の reranker | `TAN_recommender/src/tan_recommender/application/recommendation_v2/reranker.py` | セマンティックスコア + track/artist 親和度の加重。重みはすべて settings にあり、`min_feedback_events` の下限と artist 除外閾値を持つ。新スコアはここに**接続する**べきであり、別建てにしない |
| イベント基盤 | テーブル `music_user_track_event`（`event_key` 冪等 / `event_weight` / `event_source` / `event_at` / `metadata_json`） | 冪等書き込みとソース区別の能力を既に備える |
| スコア集約 | `interaction_repository.rebuild_user_track_scores()` | **現状は全履歴の総和 + 全表再構築であり、時間ウィンドウが無い**。「直近 1 週間 / 1 か月」を実現するには改修が必須 |
| フィードバック経路 | mimamori `POST /poc/music/observation/ingest` → `FeedbackEngine` → recommender `POST /v1/recommendations/feedback` | 経路は開通済み。`state_delta`（心拍 / ストレス / 感情の delta）フィールドは存在するが、**現在まで消費側が存在しない** |
| tension インターフェース | `GET /healthz` と `GET /api/v1/driver-state/latest` のみ | **履歴照会 API が無い**。再生中の時系列を得るには、自前でポーリングし自前で保存するしかない |
| 既存のポーラー | `TAN_mimamori/backend/tools/tension_bridge.py` | 5 秒ポーリング + `is_actionable()` 品質ゲート + session/sequence 重複排除。判定ロジックを再利用可能 |
| 既存の自動観測 | `player_test.html` のブラウザ JS、30s/120s で打点 | タブを閉じると欠測。自動モードでは `state_delta` が空 |
| 目標効果 | `TargetEffect = Literal["calm_down", "refresh_up"]` | 「改善」の方向はこれに依存し、**単方向ではない** |

---

## 3. 要件評価：当初の 4 分類における不備

当初のルール：

| 分類 | 条件 | スコア |
|---|---|---|
| 良い | バイタル・感情推定レベルが改善し、曲の早期スキップなし | +1 |
| 普通 | バイタル・感情推定レベルに変化がほとんどなく、曲の早期スキップなし | 0 |
| 悪い | バイタル・感情推定レベルが悪化し、曲の早期スキップなし | −1 |
| 早期スキップ | 30 秒以内にスキップ | −2 |

方向性は正しいが、実装可能な仕様としては以下の欠落がある。

### 3.1 定義の補完が必須の項目

**(1) 「改善」の方向が未定義であり、かつ単方向ではない**
`target_effect` には `calm_down` と `refresh_up` の 2 値がある。calm_down では fusion の低下が改善だが、refresh_up（疲労・眠気による起動）では fusion の低下がむしろ悪化になり得る。採点レコードには必ず `target_effect` を持たせ、判定符号をそれに従って取る。

**(2) 比較基準と観測ウィンドウが未定義**
何と何を比較するのか。再生開始の瞬間か、曲の終端か。baseline ウィンドウと effect ウィンドウを明確にする必要がある。

**(3) fusion は 1〜5 の整数であり、点対点比較はノイズが大きすぎる**
3 分の曲を 5 秒間隔でサンプリングすると約 36 点だが、レベルは 5 段階しかない。単点比較では、一度の深呼吸や一言の会話でも判定が反転し得る。

**(4) 第 5 の分類「判定不能（unknown）」が欠けている**
再生中に顔が検出できなくなる、RRI が途切れる、スナップショットが stale になると、契約上 `measurement.fusion.level` は `null` になる。有効サンプルが不足する場合に**「普通(0)」として計上してはならない**。それはノイズを中性シグナルとしてモデルに流し込む行為である。

**(5) 中断 ≠ スキップ**
一時停止、降車、Bluetooth 切断、走行終了、ブラウザを閉じる——これらはデータ上すべてスキップと同じ形に見える。一律に −2 を与えるのは曲に対して不当である。

**(6) 30 秒より後のスキップにルールが無い**
曲は通常 3〜4 分ある。90 秒での曲送りをどう採点するか、当初ルールは網羅していない。

### 3.2 方法論上のリスク

**(7) 平均への回帰と交絡変数（最重要）**
推薦のトリガー条件そのものが「fusion が高位閾値を越えたこと」であるため、その後の一定時間は自然に低下する確率が高い。**どの曲でも +1 を獲得してしまう**。この場合に学習されるのは「効果のある曲」ではなく「たまたまピーク時に再生された曲」である。バイアス除去が必須。

**(8) スパース性**
track 粒度 + 1 週間ウィンドウでは、大半の曲のサンプル数が 0 または 1 になる。track スコアだけでは何も並べ替えられない。

**(9) 単一サンプルによるオーバーシュート**
一度の −2 で曲を永久に沈めるのは不合理。さらに累積和は、再生回数の多い曲を良否にかかわらず極端な値へ押しやる。

**(10) フィードバックループの自己ロック**
スコア順に並べ替えるだけでは、負のスコアが付いた曲は二度と現れず、名誉回復の機会も新曲の流入も無い。楽曲カバレッジは収縮し続け、「自己改善」が「自己固化」に退化する。

**(11) ハードな時間ウィンドウは低頻度利用ではしばしば空になる**

**(12) 生サンプル時系列の保存が必須**
最終スコアだけを保存すると、ルール変更時に遡って再計算できない。約 36 行/曲と量は無視できるほど小さいが、これがあって初めて異なる採点ルールのオフライン再現とルールの A/B が可能になる。

### 3.3 エンジニアリングとコンプライアンス

**(13) 誰が取得し、誰が判定し、どこで動かすか**
recommender は tension を知らない。tension を取得できるのは mimamori のみ。実際の再生状態は Spotify（ブラウザ SDK または Web API）にある。現行の自動観測はブラウザ JS 上で動いており、長時間・車載シナリオでは信頼できない。

**(14) driver 次元**
既存テーブルは `driver_id` で分割されている。PoC は被験者が少なく、純粋な個人化では更にスパースになる。

**(15) `driver_id="unknown"` のフォールバック**
`FeedbackEngine` は metadata を取得できないと `"unknown"` に退化する。このバケットにスコアが溜まっても無意味である。

**(16) 自己評価指標の欠如**
「自己改善」を名乗る以上、on/off の対照指標が必須。

**(17) コンプライアンス**
バイタルデータと楽曲を長期に紐付けて保存するため、被験者同意、保持期間、匿名化の規定が必要。

---

## 4. 確定済みの設計判断

| 判断ポイント | 結論 |
|---|---|
| 観測ループの実行場所 | **mimamori backend のサーバ側タスク**（`PlaybackObservationService` を新設、asyncio バックグラウンドタスク） |
| 「改善 / 悪化」の判定アルゴリズム | **ウィンドウ平均差 + baseline 層別の残差化** |
| スコア集約の粒度 | **track + artist + genre/tag の 3 層、全体事前分布 + 個人残差** |
| 探索機構 | **不確実性ボーナス UCB** |

---

## 5. 責務境界とアーキテクチャ

```
TAN_tension        読み取り専用データソース、変更なし
   │ GET /api/v1/driver-state/latest（5 秒ポーリング）
   ▼
TAN_mimamori       【計測】再生セッション追跡 + fusion サンプリング + 生 measurement 生成
   │ POST /v1/recommendations/effect-outcome
   ▼
TAN_recommender    【学習】残差化 → 等級判定 → ウィンドウ減衰集約 → 多層フォールバック → UCB → rerank
```

**この切り分けの理由**：

- 残差化には全ドライバー横断のベースライン統計が必要であり、これは「学習」に属するため recommender に置く。
- バイタルの生時系列は mimamori のデータ主権に属し、かつオフラインでのルール再現に必要なため mimamori に保存する。
- mimamori は**計測事実**（baseline_mean / effect_mean / skip 情報 / 有効性）のみを産出し、**最終スコアは産出しない**。等級判定と採点はすべて recommender 側で行い、いつでも再計算できる。

**変更しないもの**：`TAN_tension` リポジトリ、`POST /poc/music/decision` のリクエスト／レスポンス契約、`DecisionService`、`RuleEngine`、既存 reranker の track/artist シグナル。

---

## 6. 「改善」の統一定義

`refresh_up` は単方向ではない。眠気時は fusion が低めであり、リフレッシュの目標は中間帯に戻すことであって、高ければ高いほど良いわけではない。したがって単純な差分ではなく、**目標帯への接近量**を用いる。

```
oriented_gain = |baseline_mean − target_level| − |effect_mean − target_level|
```

| target_effect | target_level（既定値、要確認） | 挙動 |
|---|---|---|
| `calm_down` | 2.0 | baseline が高いときは `baseline − effect` に縮退し、直感と一致 |
| `refresh_up` | 3.0 | 低位から中位への上昇も、高位から中位への下降も改善として扱う |

副作用は正しく働く。calm_down だが baseline が元々低い（改善余地が無い）場合、`gain ≈ 0` となり「普通」と判定され、功績を誤って計上しない。

**観測ウィンドウの定義**：

| ウィンドウ | 定義 | 理由 |
|---|---|---|
| `baseline` | 再生開始**前 30 秒**以内の valid サンプル平均（常駐 ring buffer から埋め戻す） | 再生前の真の起点が必要 |
| `effect` | 再生開始**60 秒経過後**から終了までの valid サンプル平均 | 最初の 60 秒は生理的遅延 + 前曲の残留効果の期間であり、破棄する |

---

## 7. 完全な判定ルール（`rule_version = "v1"`）

上から順に短絡評価する。

| # | 条件 | grade | base_score |
|---|---|---|---|
| 0 | `driver_id` が無効または `unknown`、`track_id` が空、推薦曲でない | `discarded` | 計上しない |
| 1 | ユーザーによる明示的スキップ、かつ `skip_at_ms < 30000` | `early_skip` | **−2** |
| 2 | ユーザーによる明示的スキップ、かつ `skip_at_ms ≥ 30000` かつ `completion_ratio < 0.5` | `late_skip` | **−1** |
| 3 | ユーザー主導でない中断：`session_lost` / `error` / `replaced` / `pause_timeout` | `unknown` | **計上しない** |
| 4 | `baseline_n < 3` または `effect_n < 3` または `coverage_ratio < 0.6` | `unknown` | **計上しない** |
| 5 | `residual_gain ≥ +0.5` | `good` | **+1** |
| 6 | `−0.5 < residual_gain < +0.5` | `neutral` | **0** |
| 7 | `residual_gain ≤ −0.5` | `bad` | **−1** |

`completion_ratio ≥ 0.5` 以降の曲送りは正常な聴取終了とみなし、第 4〜7 条のバイタル判定に進む。

### 7.1 残差化は等級判定の前に置く

当初の 4 分類ルールはそのまま維持され、「改善」の意味が「絶対的な低下」から「同じ起点帯の全体平均より良い結果」へ変わるのみである。これにより平均への回帰の寄与が差し引かれる。

```
residual_gain_i = oriented_gain_i − mean{ oriented_gain | 同じ target_effect、同じ baseline_band }
baseline_band   = clamp(round(baseline_mean), 1, 5)
```

当該 band の全体サンプル数が `RESIDUALIZE_MIN_N`（既定 20）未満のときは残差化せず、生の `oriented_gain` に縮退する（コールドスタート時の挙動）。

### 7.2 オンラインとオフラインの分担

mimamori は再生終了の瞬間に全体ベースライン統計を知り得ない。したがって：

- mimamori は `oriented_gain`、skip 情報、有効性フラグを算出・保存し、加えて `provisional_grade` を**運用ダッシュボード参照専用**として保存する（provisional である旨を明示）。
- recommender は集約クエリの中で残差化と等級判定を行い、正式な `grade` と `base_score` を得る。ルールパラメータ変更後は全履歴を再計算できる。

---

## 8. データモデル

### 8.1 mimamori に新設する 3 テーブル

**`music_playback_session`** — 1 回の再生 = 1 行

| カラム | 型 | 説明 |
|---|---|---|
| `play_session_id` | UUID PK | |
| `context_id` / `driver_id` / `track_id` / `recommendation_id` | TEXT | |
| `target_effect` | TEXT | `calm_down` / `refresh_up` |
| `started_at_utc` / `ended_at_utc` | TIMESTAMPTZ | |
| `start_reason` | TEXT | `autoplay` / `manual_play` / `switch` |
| `end_reason` | TEXT | `completed` / `user_skip` / `pause_timeout` / `replaced` / `session_lost` / `error` |
| `track_duration_ms` / `played_ms` / `skip_at_ms` | INT | |
| `completion_ratio` | DOUBLE | `played_ms / track_duration_ms` |
| `prev_track_id` | TEXT | 連続再生時の残留効果を統制するための変数 |
| `tension_session_id` | UUID | |
| `is_recommended` | BOOL | 推薦曲でない場合は監査のみで計上しない |
| `state` | TEXT | `running` / `scoring` / `scored` / `discarded` |

**`music_playback_tension_sample`** — 時系列、約 36 行/曲、オフラインでのルール再現に使用

| カラム | 型 | 説明 |
|---|---|---|
| `id` | BIGSERIAL PK | |
| `play_session_id` | UUID FK | |
| `offset_ms` | INT | 再生開始からの相対値。**負値 = pre-roll baseline** |
| `sampled_at_utc` | TIMESTAMPTZ | |
| `fusion_level` | SMALLINT NULL | |
| `au_level` / `rri_level` / `rri_value` | | |
| `measurement_status` / `fusion_valid` / `age_sec` | | |
| `tension_sequence` / `tension_session_id` | | |
| `actionable` / `reason` | BOOL / TEXT | `is_actionable()` の判定結果を再利用 |

インデックス：`(play_session_id, offset_ms)`

**`music_playback_outcome`** — 計測結果、1 セッション 1 行

| カラム | 説明 |
|---|---|
| `play_session_id` | PK |
| `driver_id` / `track_id` / `context_id` / `target_effect` | |
| `baseline_mean` / `baseline_n` / `effect_mean` / `effect_n` / `coverage_ratio` | |
| `oriented_gain` | **残差化前**の生値 |
| `skip_at_ms` / `completion_ratio` / `end_reason` | |
| `driving_context_json` | 速度・道路・時間帯のスナップショット。交絡分析用 |
| `provisional_grade` | ダッシュボード参照専用、provisional と明示 |
| `rule_version` / `scored_at` / `forwarded_at` | `forwarded_at IS NULL` は再送待ちを意味する |

### 8.2 recommender に新設する 1 テーブル

**`music_track_effect_event`** — 学習用の元帳

**`music_user_track_event` は再利用しない**。同テーブルの既存の重みスケールは `LIKE=4.0 / DISLIKE=−3.0 / SKIP=−1.0` であり −2〜+1 と互換性が無く、混入すると既存 reranker の track/artist シグナルを汚染する。また `baseline_band` と `target_effect` は SQL 集約のグルーピングキーとして使うため、JSONB に押し込むと照会が煩雑になる。

| カラム | 説明 |
|---|---|
| `event_key` | UNIQUE、`outcome:{play_session_id}`、冪等性を保証 |
| `driver_id` / `track_id` / `target_effect` | |
| `baseline_band` | SMALLINT、残差化のグルーピングキー、第一級カラム |
| `oriented_gain` | DOUBLE NULL、`unknown` のときは NULL |
| `grade` / `completion_ratio` / `skip_at_ms` | |
| `occurred_at_utc` | TIMESTAMPTZ |
| `metadata_json` | JSONB |

インデックス：`(driver_id, occurred_at_utc)`、`(track_id, occurred_at_utc)`、`(target_effect, baseline_band)`

ベースライン統計と集約スコアはすべて **on-the-fly の SQL CTE** で計算し、マテリアライズドテーブルは作らない（PoC 規模では十分）。マテリアライズ化の余地はコードコメントに残す。

---

## 9. 集約とランキングのアルゴリズム

### 9.1 ウィンドウ減衰

```
w_i    = exp(−Δt_i · ln2 / half_life_days)      かつ Δt_i ≤ window_days（ハード上限）
n_ℓ    = Σ w_i
mean_ℓ = Σ (w_i · base_score_i) / (n_ℓ + k)     -- 収縮平均、k は既定 3、0 方向へ収縮
```

累積和ではなく収縮平均を用いる。累積和は再生回数の多い曲を良否にかかわらず極端化させるうえ、収縮平均であれば一度の −2 が致命傷にならない。

「直近 1 週間 / 1 か月」は `WINDOW_DAYS` + `HALF_LIFE_DAYS` で設定する。ハードウィンドウは上限、減衰が主役——低頻度利用ではハードウィンドウがしばしば空になるが、減衰はシグナルを保持できる。

### 9.2 3 層 × 2 スコープ

| 層 | キー | データソース |
|---|---|---|
| L0 track | `track_id` | 直接 |
| L1 artist | 筆頭アーティスト小文字（既存の `_artist_key` を踏襲） | `music_track_catalog.artist` |
| L2 genre/tag | genres ∪ tags の集合平均 | `music_track_feature.genres_json` / `tags_json` |

スコープ：`personal`（当該 driver）と `global`（全体）。

```
conf_ℓ  = n_ℓ / (n_ℓ + k_ℓ)
blend_ℓ = β · personal_ℓ + (1 − β) · global_ℓ,   β = n_personal / (n_personal + k_p)

effect_mean = Σ_ℓ (conf_ℓ · prior_ℓ · blend_ℓ) / Σ_ℓ (conf_ℓ · prior_ℓ)
prior: track 1.0 / artist 0.6 / genre 0.3
```

下位層にデータが無ければ `conf_ℓ → 0` となり自動的に上位層へフォールバックする。3 層すべてが空なら `effect_mean = 0`（初期状態で全曲庫 0 点、当初要件と一致）。

**さらに**：集約クエリは当該 decision の `target_effect` で絞り込む。calm_down で有効な曲と refresh_up で有効な曲は同一ではない。

### 9.3 UCB による探索

```
n_eff = track 層の有効加重サンプル数（personal + global）
bonus = c · sqrt( ln(1 + N_total_window) / (1 + n_eff) )
```

未観測の曲は `n_eff = 0` で満額のボーナスを得る。観測が増えるほどボーナスは小さくなり、自然に収束する。これは単一サンプルのオーバーシュートとループの自己ロックを同時に解消する。負のスコアの曲も時間減衰とボーナス回復により再試行の機会を得るため、ハードな配分枠は不要。

**effect に基づくハード除外は行わない**（既存の artist exclude は維持し、effect 側はソフトペナルティのみ）。行えば自己ロックを再び持ち込むことになる。

任意の短期抑制：同一曲の直近 3 回で `early_skip` が 2 回以上 → 7 日間クールダウン。これは cooldown であって永久除外ではない。

### 9.4 既存 reranker への接続

`PersonalizationReranker._blend()` を拡張する：

```python
raw = (w_sem     * candidate.score
     + w_track   * tanh(track_score / track_scale)      # 既存
     + w_artist  * tanh(artist_score / artist_scale)    # 既存
     + w_effect  * tanh(effect_mean / effect_scale)     # 新規
     + w_explore * ucb_bonus)                           # 新規
```

**併せて必ず修正すべき点**：既存の `_clamp01()` は blend 結果を `[0, 1]` に切り詰めるため、複数候補がいずれも 1.0 を超えると同点に潰され、順序が壊れる。effect 項と bonus 項を加えるとこの問題は即座に顕在化する。

修正方針：**並べ替えには切り詰め前の raw 値を使い**、外部へ出力する `score` は別途正規化する。

追跡のため `score_detail` に以下を追加：`effect_mean`、`effect_n`、`effect_layer`（実際に効いた層）、`ucb_bonus`。

---

## 10. mimamori 観測サービスの設計

`PlaybackObservationService` — FastAPI の lifespan で起動するシングルトン supervisor。内部に `asyncio.Task` のメインループを 1 本持ち、間隔は 5 秒（tension の更新ペースに合わせる）。

各 tick で：

1. `TensionClient.get_latest_state()` を呼び、`tension_bridge_policy.is_actionable()` を再利用して品質ゲートを通す。
2. Spotify `GET /me/player` → `is_playing` / `track_id` / `progress_ms` / `duration_ms`（トークンは TAN_recommender の `/v1/spotify/player-token` から取得）。
3. tension サンプルを無条件に 60 秒の ring buffer へ積む（再生開始時に baseline サンプルとして埋め戻す）。
4. 状態機械を進める（下表）。
5. セッション終了 → measurement を算出 → outcome を保存 → recommender へ forward。失敗時は `forwarded_at = NULL` のまま残し、再送タスクが定期的に再投入する。

### 10.1 状態機械

| 現在の状態 | イベント | アクション |
|---|---|---|
| idle | 推薦リスト内の track の再生開始を検知 | セッション開始、pre-roll baseline を埋め戻す |
| running | 同一曲を再生中 | サンプルを 1 行記録 |
| running | `progress_ms ≈ duration_ms` | 終了、`end_reason = completed` |
| running | track_id が変化 | 終了、`end_reason = user_skip`、`skip_at_ms = played_ms` |
| running | `is_playing = false` が 20 秒以上継続 | 終了、`end_reason = pause_timeout` → unknown |
| running | player または tension が 30 秒以上到達不能 | 終了、`end_reason = session_lost` → unknown |

### 10.2 主要な取り決め

- **「推薦曲かどうか」の判定**：`track_id` を直近の decision スナップショット（`RecommendationRepository` に既存）と照合する。推薦曲でない場合は既定で観測セッションを開始しない。明示的に `OBSERVATION_INCLUDE_UNRECOMMENDED` を有効化した場合のみ対象にする（§13 の実装時の逸脱を参照）。
- **ブラウザの行動フィードバックと Fusion 観測は別経路**：30s/120s の自動送信は `/observation/ingest` 向けであり、サーバ側の Spotify 状態サンプリングを代替しない。トークンがない場合は再生状態を捏造せず到達不能として扱う。
- **単一プロセス前提**：Phase B で DB owner lease を導入し、保持者のみが観測する。ただしメモリ内状態と再生の冪等制御が残るため、単一 worker・reload なしで運用する。

---

## 11. API 設計

### mimamori 新規

| メソッド | パス | 用途 |
|---|---|---|
| `POST` | `/poc/music/playback/observation/start` | 観測セッションの明示的開始（手動再生シナリオ。`playback/execute` 成功後はサービス内部から自動呼び出し） |
| `POST` | `/poc/music/playback/observation/stop` | フロントエンドからのスキップ／停止通知（任意。サーバ側ポーリングでも検知可能） |
| `GET` | `/poc/music/playback/observation/{play_session_id}` | デバッグとダッシュボード |
| `GET` | `/poc/music/playback/observation/recent?driver_id=` | ダッシュボード：直近 N 回の再生の grade 分布 |

### recommender 新規

| メソッド | パス | 用途 |
|---|---|---|
| `POST` | `/v1/recommendations/effect-outcome` | outcome を受領。`play_session_id` で冪等 |
| `GET` | `/v1/recommendations/effect-scores?driver_id=&window=` | デバッグとダッシュボード |

---

## 12. 設定項目

すべて既定で無効。既存の `TENSION_BRIDGE_ENABLED` / `AUTO_OBSERVATION_ENABLED` と同じ保守的なスタイルを踏襲する。

### mimamori `.env`

```
PLAYBACK_OBSERVATION_ENABLED=false
OBSERVATION_POLL_INTERVAL_SEC=5
OBSERVATION_PRE_ROLL_SEC=60
OBSERVATION_BASELINE_WINDOW_SEC=30
OBSERVATION_EFFECT_START_SEC=60
OBSERVATION_MIN_BASELINE_SAMPLES=3
OBSERVATION_MIN_EFFECT_SAMPLES=3
OBSERVATION_MIN_COVERAGE_RATIO=0.6
OBSERVATION_EARLY_SKIP_SEC=30
OBSERVATION_LATE_SKIP_COMPLETION=0.5
OBSERVATION_PAUSE_GRACE_SEC=20
OBSERVATION_LOST_GRACE_SEC=30
OBSERVATION_TARGET_LEVEL_CALM_DOWN=2.0
OBSERVATION_TARGET_LEVEL_REFRESH_UP=3.0
OBSERVATION_SAMPLE_RETENTION_DAYS=90
```

### recommender `.env`

```
RECOMMENDER_EFFECT_RERANK_ENABLED=false
RECOMMENDER_EFFECT_WINDOW_DAYS=30
RECOMMENDER_EFFECT_HALF_LIFE_DAYS=10
RECOMMENDER_EFFECT_SHRINKAGE_K=3
RECOMMENDER_EFFECT_GRADE_THRESHOLD=0.5
RECOMMENDER_EFFECT_RESIDUALIZE_MIN_N=20
RECOMMENDER_EFFECT_WEIGHT=0.35
RECOMMENDER_EFFECT_SCALE=1.0
RECOMMENDER_EXPLORE_WEIGHT=0.15
RECOMMENDER_EXPLORE_C=1.0
RECOMMENDER_EFFECT_LAYER_PRIOR_TRACK=1.0
RECOMMENDER_EFFECT_LAYER_PRIOR_ARTIST=0.6
RECOMMENDER_EFFECT_LAYER_PRIOR_GENRE=0.3
RECOMMENDER_EFFECT_PERSONAL_K=5
```

---

## 13. 実施フェーズ

### Phase 0 —— 事前検証（ブロッカー、最初に必ず実施）

**状況：ツール実装済み。** プローブ `backend/tools/fusion_coverage_probe.py`（読み取り専用。Decision は一切送信しない）と実施手順書 [phase0_fusion_coverage_runbook_jp.md](phase0_fusion_coverage_runbook_jp.md)。2026-08-15、プロジェクト全権責任者は、現在の PoC には実機ハードウェアも車両も無く、シミュレーターのみでロジックを検証することを確認した。実走行のカバレッジ測定と閾値チューニングは、ハードウェアが揃った後の実施に延期する。シミュレーターのレポートは実走行での有効性の結論を代替できない。

```bash
cd backend && uv run python ./tools/fusion_coverage_probe.py --duration-min 30
```

契約上、fusion が生成されるのは AU の `confidence ≥ 0.8` **かつ** RRI が valid のときのみである。運転中は顔の角度、照明、遮蔽のいずれもが AU を落とし得る。

**主指標は素の `quality.fusion.valid` ではない。** 凍結された契約は `analysis` モードでも `stopped` 状態でも `fusion.valid = true` と実際の level を返す（`docs/contracts/tension/v1/examples/` 参照）。Start を押し忘れたまま記録を開始すると、素のカバレッジは 100% と表示されるが利用可能なデータは 0 件である。したがってゲートは以下に対して適用する：

```
usable = quality.fusion.valid ∧ is_actionable(snapshot)
```

`is_actionable()` は realtime / is_live / running / measurement_status / 鮮度のゲートをすべて含み、ツールは既存実装を再利用している。

**判定ゲート（2 段）**：

| ゲート | 閾値 | 意味 |
|---|---|---|
| usable カバレッジ | 50% 以上 | これを下回ると unknown 率が高くなりすぎ、方式全体が S/N 比を確保できない |
| 模擬再生の採点可能率 | 50% 以上 | 3 分の再生ウィンドウをトレース全体にスライドさせ、Phase 1 のルールで採点可能となる割合（unknown に落ちない割合） |

素のカバレッジと採点可能率は別物である。40% の欠測が均等に散っていれば使えるが、40% が effect ウィンドウを跨ぐ 1 本のブラックアウトであれば使えない。両ゲート通過 → `GO`、第 1 ゲートのみ通過 → `MARGINAL`（`--analyze` でパラメータを緩めて阻害要因を特定）、第 1 ゲート未達 → `NO_GO`（代替案は RRI level のみへの縮退）。

**これは実環境での検証がまだ残っているリスクである。Phase 1 は実装済みだが、シミュレーターでの検証は実走行のカバレッジを代替できない。**

プローブの付加成果物：

- **生の `.jsonl` 記録は何度でも再計算できる**（`--analyze`）。判定パラメータの変更に運転のやり直しは不要。
- **AU の near-miss 率**：拒否された AU のうち confidence が 0.6〜0.8 に収まる割合。高い場合は 0.8 という契約線で落ちており、ハードウェアではなく tension チームとの契約の議論になる。
- **閾値校正データ**：模擬ウィンドウ上での `effect_mean − baseline_mean` の分布。第 16 章第 2 項（±0.5 閾値）に実測の根拠を与える。記録時は音楽を再生しないため、ここでの変動は自然なドリフトであり、残差化が差し引こうとしている量そのものである。

併せて第 16 章の業務パラメータ確認を完了させる。

### Phase 1 —— 観測データ収集（mimamori、読み取りのみ、推薦に影響しない）

**状況：実装済み。2026-08-15 にシミュレーター PoC の結合受け入れを完了。実走行での有効性は引き続き検証待ち。**

| 構成要素 | 場所 |
|---|---|
| 3 テーブルの migration | `backend/migrations/versions/20260812_initial_schema.py`（旧 `20260803_playback_observation.py`。squash 後の initial に統合済み） |
| 採点ルール（純関数） | `backend/app/services/playback_observation/scoring.py` |
| セッション状態機械（純関数） | `backend/app/services/playback_observation/session_state.py` |
| supervisor | `backend/app/services/playback_observation/service.py` |
| 永続化 | `backend/app/infra/repositories/playback_observation_repository.py` |
| API | `backend/app/api/routes_playback_observation.py` |
| 再生状態の取得 | `SpotifyClient.get_player_state()`（`GET /me/player`） |

スイッチ `PLAYBACK_OBSERVATION_ENABLED` は既定 off。無効時は lifespan がバックグラウンドタスクを一切起動せず、エンドポイントは `enabled: false` を返すため、挙動は改修前と完全に同一である。

実装時に本書から意図的に逸脱した 2 点。いずれもコードのコメントに理由を記載している。

1. **`SpotifyClient.get_player_state()` には mock フォールバックを設けていない。** 同クラスの他メソッドはトークン不在時に mock を返すが、再生状態を捏造することは測定結果を捏造することと同義であるため、トークン不在時は `reachable=false` を返す。
2. **非推薦曲は既定で観測しない**（`OBSERVATION_INCLUDE_UNRECOMMENDED=false`）。本書 10.2 節では当初「非推薦曲もセッションを開始し、監査のみ」としていたが、採点に一切用いられない個人の聴取行動に対してバイタル時系列を長期保存することは目的のないデータ収集であり、第 17 項のコンプライアンス方針と衝突する。設定可能とし、既定を無効にした。

受け入れ：1 時間連続稼働し、サンプルが欠測なく連続すること、セッション境界が正しいこと、`unknown` 率とその理由分布を照会できること（`GET /playback/observation/recent`）。

### Phase 2 —— データ経路（recommender 側で受領、まだ順序には影響しない）

**状況：実装済み。2026-08-15 にシミュレーター PoC の結合受け入れを完了。実走行での有効性は引き続き検証待ち。**

| 構成要素 | 場所 |
|---|---|
| 契約モデル（両リポジトリで一字一句同一） | `recommender_service_models.py` の `RecommendationEffectOutcomeRequest/Response` |
| recommender のテーブル | `TAN_recommender/alembic/versions/20260803_01_add_music_track_effect_event.py`（`sql/schema.sql` も同期更新） |
| recommender の受領 | `POST /v1/recommendations/effect-outcome` + `effect_outcome_recorder.py` + `track_effect_event_repository.py` |
| recommender のダッシュボード | `GET /v1/debug/effect-outcomes` |
| mimamori の配信 | `forwarder.py` + supervisor 内の定期 sweep |
| mimamori の配信状態カラム | `TAN_mimamori/backend/migrations/versions/20260812_initial_schema.py`（旧 `20260803_02_playback_outcome_forwarding.py`。squash 後の initial に統合済み） |

スイッチ `OBSERVATION_FORWARD_ENABLED` は `PLAYBACK_OBSERVATION_ENABLED` とは独立で既定 off。したがって Phase 1 は recommender 不在でも単独で収集できる。

設計上の要点：

- **配信と計測を分離している。** outcome はまずローカル DB に書き、配信は `forwarded_at IS NULL` を走査する独立した再試行ループが行う。recommender の停止・遅延・再起動によって計測を失わない。
- **冪等キーは `outcome:{play_session_id}`。** タイムアウトで結果が不明なときの再送が安全であり、recommender は `duplicate` を返し、mimamori はそれを配信成功として扱う。
- **書き込み失敗は必ず 503 を返す。** 成功を返してはならない。送信側はステータスコードで再試行を判断するため、計測を黙って捨てるのはエラーより悪い。
- **`baseline_band` は recommender 側が `baseline_mean` から導出する。** 送信側の値を受け取らないことで、グルーピングキーがそれを消費する集約ロジックと常に一致する。生の `baseline_mean` も保持して再導出できるようにしている。
- **`GET /v1/debug/effect-outcomes` は `baseline_band_stats` を先行して公開する**（`(target_effect, baseline_band)` ごとの `oriented_gain` の平均・標準偏差）。これは Phase 3 の残差化が差し引く量そのものであり、観察期間のうちに平均への回帰バイアスの大きさを確認できる。

本書 8.2 節からの逸脱 2 点：

1. **カラム名を `grade` ではなく `provisional_grade` とした。** skip / unknown / discarded は終局だが、good / neutral / bad は Phase 3 で残差を用いて再計算される。`grade` という名前は最終結論だと誤読させる。
2. **配信カウンタ列を追加した**（`forward_attempts` / `forward_error` / `forward_last_attempt_at`、mimamori 側 2 番目の migration）。キューは `scored_at ASC` 順であり、決して配信できない 1 行（計測値が範囲外で契約に拒否される等）が後続すべてを永久に塞ぐ。`OBSERVATION_FORWARD_MAX_ATTEMPTS` に達した行は諦め、エラー文面は DB に残り、`GET /playback/observation/status` の `forward_backlog.exhausted` で可視化される。

本フェーズは**純粋な観察期間**であり、reranker はこれらの行を一切消費しない。残差化に必要な全体ベースライン統計を蓄積することが目的である。

### Phase 3 —— 採点と集約

**状況：2026-08-15 にシミュレーター PoC の採点・集約を検証済み。外部リポジトリの現行コードは今回再検証していません。**

| 構成要素 | 場所 |
|---|---|
| 採点の算術（純関数） | `TAN_recommender/src/tan_recommender/application/recommendation_v2/effect_scoring.py` |
| データ読み取り | `infrastructure/repositories/effect_score_repository.py` |
| 組み立て | `application/recommendation_v2/effect_score_service.py` |
| 追跡用エンドポイント | `GET /v1/debug/effect-scores?track_ids=&driver_id=` |
| オフライン再現スクリプト | `TAN_recommender/scripts/effect_score_replay.py` |

**算術はすべて SQL ではなく Python に置いた。** PoC 規模ではコストにならず、代わりにテスト可能性・パラメータの差し替え・手作業で照合できる trace が得られる。本フェーズの受け入れ基準が求めているのはまさにこの 3 点である。イベント数が単一プロセスで保持すべき量を超えた場合に SQL へ押し下げるべきなのは残差化と減衰の 2 ステップで、その旨はモジュールの docstring に記載した。

**パイプライン 6 段**（各段の存在理由は `effect_scoring.py` 冒頭に記載）：残差化 → 等級判定と採点 → 指数減衰 → 収縮平均 → 3 層フォールバック → UCB ボーナス。

実装上の要点：

- **`provisional_grade` は参考値であり、残差が決める。** mimamori が `bad` と記録した行でも gain が強く正なら `good` に再計算される。送信側の結論を信用しないことの意義がここにある。
- **band 統計は leave-one-out にしていない。** `residualize_min_n ≥ 20` のゲートがあるため 1 イベントが自身の参照値に占める割合は 5% 未満であり、「同一 band が 1 つの参照値を共有する」方が手作業での照合が格段に容易である。
- **等級判定はウィンドウから独立。** ウィンドウ外のイベントは重み 0（集約に寄与しない）だが等級は付ける。そうしないと再現スクリプトの grade 分布が実行時のウィンドウ設定に依存し、比較できなくなる。
- **複数ジャンルの曲が余分な証拠を積み上げない。** genre 層は候補曲の複数ジャンルを合算ではなく平均する。合算するとタグの多い曲ほど証拠が厚いように見えてしまう。
- **クロックスキュー対策。** 2 つのサービス間で時刻がずれている場合、未来のタイムスタンプの重みは 1.0 で打ち切り、満額を超える重みを得られないようにしている。
- **`grade_shift_from_residualisation`** は残差化が実際に何段階を動かしたかを報告する。何も動かないなら、この脱バイアス処理は自らの複雑さに見合っていない。残差化を維持すべきかの直接的な判断材料になる。

オフライン再現：

```bash
uv run python scripts/effect_score_replay.py --grade-threshold 0.25
uv run python scripts/effect_score_replay.py --residualize-min-n 5 --json
```

読み取り専用で、DB には一切書き込まない。既定では全履歴を再計算し、現行設定と候補パラメータの grade 分布を並べて出力する。

本書からの逸脱 1 点：**追跡用エンドポイントのパスは第 11 節の `/v1/recommendations/effect-scores` ではなく `/v1/debug/effect-scores` とした。** 検査用途であり、当該リポジトリ既存の `/v1/debug/*` の慣例に合わせている（Phase 2 の `/v1/debug/effect-outcomes` も同様）。

受け入れ：いくつかのセッションについて、生サンプルから最終スコアまでの経路を手作業で照合できること。経路は
`music_playback_tension_sample` → `music_playback_outcome`（mimamori）→ `music_track_effect_event`（recommender）→ `GET /v1/debug/effect-scores` の `layers` と `trace.baseline_bands`。

### Phase 4 —— reranker への接続

**状況：実装済み、既定は無効。推薦結果を実際に変える最初のフェーズである。**

変更は `TAN_recommender/src/tan_recommender/application/recommendation_v2/reranker.py` に集中している。

```
raw = w_sem     * semantic
    + w_track   * tanh(track_affinity / scale)      # 既存
    + w_artist  * tanh(artist_affinity / scale)     # 既存
    + w_effect  * tanh(effect_mean / effect_scale)  # 新規
    + w_explore * ucb_bonus                         # 新規
```

**並べ替えには切り詰め前の `raw` を使い、外部に出す `score` は `raw` のロジスティック写像とした。** 従来の `_clamp01()` は混合値を [0,1] に切り詰めるため、複数の強い候補がいずれも 1.0 を超えると同点に潰れ、順序はソートの偶然に委ねられていた。min-max 正規化は採用していない。それでは top が常に 1.0 となり、orchestrator が top score から導く `confidence` も常に最大値になり、さらに同じ混合値が候補集合によって別のスコアになってしまう。ロジスティックは厳密に単調かつ候補集合に依存せず、`score_detail` には `rerank_raw` と `rerank_score` の双方を残している。

**2 系統のシグナルのゲートを互いに独立にした。** 従来は `count < min_feedback_events` で再ランキング全体をスキップしていたが、legacy な accept/skip 履歴の不足が effect 再ランキングを阻害しないようにし、逆も同様とした。`reason` の値として `personalized` / `personalized_with_effect` / `effect_only` / `effect_disabled` を追加している。

**A/B はランダムではなく決定的な分桶とした。** `sha256(context_id)` でバケットを決める。再試行された同一 decide は同じ群に入らなければならず、割り当ては再現可能である必要があるためである。`context_id` が無い場合は `driver_id` にフォールバックし、両方無ければ control に留まる。割り当て結果は decide ごとに trace の `reranker.effect_arm` に記録する。スイッチが無効なときも記録するので、後から保存済みスナップショットで群比較ができる。

**説明文は証拠の層を区別する。** effect が track 層由来のときだけ「この曲は実際にあなたに効いた」と述べ、artist / genre 層由来の一般化では「似た曲が効いた」と述べる。一般化された証拠をこの曲の実測として語ってはならない。

**effect スコアが利用できないときはエラーではなく縮退する。** 採点サービスが例外を投げた場合は warning を記録し personalization のみで再ランキングする。スコアストアの不調で `/decide` 自体を失敗させない。

設定（既定値は本書 12 節のもので、**チューニング結果ではない**。観測データが無い状態では調整できない）：

```
RECOMMENDER_EFFECT_RERANK_ENABLED=false
RECOMMENDER_EFFECT_WEIGHT=0.35
RECOMMENDER_EFFECT_SCALE=1.0
RECOMMENDER_EXPLORE_WEIGHT=0.15
RECOMMENDER_EFFECT_AB_ENABLED=false
RECOMMENDER_EFFECT_AB_TREATMENT_RATIO=0.5
```

⚠️ **重みの大きさに関する現実的な制約**：`w_effect=0.35` のもとで effect 項の満額寄与は約 0.27（`tanh` の上限 × 重み）である。0.25 程度のセマンティックスコア差は覆せるが、0.4 の差は覆せない。つまり現在の既定値では effect は主導項ではなく補正項である。これが妥当かは実データで判断するしかない。

### Phase 5 —— 自己評価

既存の dashboard service に接続し、on/off 両群の平均 `oriented_gain`、early_skip 率、完走率、楽曲カバレッジ、unknown 率を可視化。週次レポートを産出する。

---

## 14. 受け入れ基準（Definition of Done）

- [ ] Phase 0 の実走行での usable カバレッジ実測記録が保管され、かつ 50% 以上であること。模擬再生の採点可能率も 50% 以上であること。（現時点ではシミュレーターのレポートのみ。実走行での検証は正式に延期済み）
- [x] `target_level`、判定閾値、バイタルデータ保持期間について、プロジェクト全権責任者の書面確認が得られていること。
- [ ] 再生中の tension サンプリングが、ブラウザを閉じた状態でも継続すること。
- [ ] 早期スキップ、後期スキップ、正常完走、判定不能の 4 境界すべてが自動テストで網羅されていること。
- [ ] ユーザー主導でない中断が −2 を生成しないこと。
- [ ] 有効サンプル不足時に `unknown` として計上されないこと。
- [ ] 同一 `play_session_id` の重複 forward で二重計上が発生しないこと。
- [ ] ルールパラメータ変更後に全履歴をオフライン再計算でき、結果が再現可能であること。
- [ ] reranker のスイッチを再起動なしでロールバックでき、無効化時の挙動が現状と完全に一致すること。
- [ ] ダッシュボードから on/off 両群の対照指標を照会できること。
- [ ] `POST /poc/music/decision` の契約と既存テストがすべて破壊されていないこと。

---

## 15. 既知の制約とリスク

| 項目 | 内容 |
|---|---|
| 単一プロセス前提 | DB owner lease による二重観測防止を実装済み。ただしメモリ内のセッションと再生の冪等制御は active-active に対応しないため、引き続き単一 worker で運用する。 |
| 二重ポーリング | `tension_bridge` も tension をポーリングしている。読み取り専用 API に 5 秒 × 2 の負荷は問題ないが、運用文書に明記が必要。 |
| 連続再生の残留効果 | 前曲の生理的影響が次曲の baseline に染み出す。`prev_track_id` は記録済みで Phase 3 以降に統制可能。Phase 1〜2 では「セッション初曲」のみを高信頼サンプルとして扱うことを推奨。 |
| 統計的検出力が弱い | PoC の被験者数では順序変化の有意性は非常に低い。単週のデータを過大解釈しないこと。 |
| fusion が 5 段階のみ | ウィンドウ平均を用いても分解能の上限は残る。Phase 0 でノイズが過大と判明した場合、代替案は tension 内部の連続量を直接使うことだが、これはリポジトリ横断の契約変更となる。 |
| バイタルデータのコンプライアンス | バイタルデータと楽曲を長期に紐付けて保存するため、被験者同意書、保持期間（既定 90 日）、匿名化の規定が必要。 |

---

## 16. 業務パラメータと実走行検証（実装後の適用範囲）

| # | 事項 | 責任者 | 状態 |
|---|---|---|---|
| 1 | `target_level`：`calm_down` = 2.0、`refresh_up` = 3.0 | プロジェクト全権責任者 | [x] 2026-08-15 確認 |
| 2 | 判定閾値 ±0.5。実データでのチューニングは延期 | プロジェクト全権責任者 | [x] 2026-08-15 確認 |
| 3 | 早期スキップ閾値 30 秒、後期スキップの完走率 0.5 | プロジェクト全権責任者 | [x] 2026-08-15 確認 |
| 4 | 有効性の下限（両側各 3 サンプル以上、カバレッジ 60% 以上） | プロジェクト全権責任者 | [x] 2026-08-15 確認 |
| 5 | バイタルデータの既定保持期間は 90 日。将来、実際の被験者からデータを採取する前に必ず同意書を取得する | プロジェクト全権責任者 | [x] 2026-08-15 確認。現時点で実被験者はいない |
| 6 | Fusion 1〜5 → `stress.score` は候補 A：0.2/0.4/0.6/0.8/1.0 を採用 | プロジェクト全権責任者 | [x] 2026-08-15 確認 |
| 7 | Phase 0 の実機ハードウェア・実走行での usable カバレッジ実測 | プロジェクト全権責任者 / 開発 | [ ] 現時点ではハードウェアも車両も無く、2026-08-15 に正式に延期。シミュレーター #1 はロジック検証のみ |

確認者の記録：プロジェクト全権責任者（今回の Codex 受け入れタスクのユーザーであり、現プロジェクトに全権責任を負うことを表明済み）。上記パラメータはシミュレーター PoC に適用されるものであり、実環境での閾値が最適であることを証明したものではない。
