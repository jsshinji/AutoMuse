# TAN_mimamori 現行実装の説明

確認日：2026-10-14。コード基準：`e7e69db`（最新のコードコミット日 2026-10-07）。本書は本リポジトリのコード、マイグレーション、コミット済みの受け入れ記録に基づいており、開発サーバーへの再接続や、隣接リポジトリの現行バージョンの確認は行っていません。

## 1. システム境界とデータフロー

```mermaid
flowchart LR
    T[TAN_tension v1 スナップショット] --> B[独立 tension_bridge]
    M[Mock UI / コックピットからのリクエスト] --> D[DecisionService]
    B --> D
    D <--> R[外部 TAN_recommender]
    D --> DB[(PostgreSQL)]
    D --> P[プレーヤー / Spotify]
    T --> O[PlaybackObservation]
    P --> O
    O --> DB
    O --> F[outcome forwarder]
    F --> R
    O --> I[InterventionCoordinator]
    I --> P
    I --> R
```

- **本リポジトリ**は、ルール判定、外部推薦の呼び出し、推薦スナップショット、Spotify 再生プロキシ、行動フィードバック、Fusion による再生効果の観測、継続介入を担当します。エントリーポイントは [main.py](../../backend/app/main.py)、オーケストレーションは [decision_service.py](../../backend/app/services/decision_service.py) を参照してください。
- **TAN_recommender** は、推薦コア、Spotify のユーザー認可と token サービス、効果の集計と再ランキングを担当します。`RECOMMENDER_BASE_URL` の既定値は `http://127.0.0.1:18090` です。本リポジトリには、初期のローカル LLM ツールオーケストレーション、CF モデル、ローカルのユーザープロファイル学習の実装はもう含まれていません。ローカルの Spotify OAuth クライアント、プロセス内 token ストア、`SPOTIFY_REDIRECT_URI` は `e7e69db` で削除されたため、古い `.env` に残っているこのキーは削除して構いません。
- **TAN_tension** は読み取り専用のスナップショットを提供します。bridge と再生観測はそれぞれ独立にポーリングします。Fusion のマッピングはローカル設定に由来し、本人識別、嗜好、道路状況などはセンサーによる測定結果ではありません。入力とトリガー条件は[TAN_tension の入力と推薦トリガー条件（英語）](../integrations/tension/TAN_tension_Inputs_and_Recommendation_Trigger_Conditions_en.md)を参照してください。
- **設定エディタ** [tools/settings_ui.py](../../backend/tools/settings_ui.py)（`backend/settings_ui_start.bat`、`http://127.0.0.1:17861`）は `backend/.env`（tension bridge のキーを含む）だけを編集し、読み取り専用のデプロイ前チェック（データベースのマイグレーション、TAN_recommender、TAN_tension、driver の Spotify ログイン、driver context ファイル、`backend_start.bat`、backend プロセス）を提供します。ランタイムコンポーネントではなく、どのプロセスも再起動しません。実装は [config_editor/](../../backend/app/infra/config_editor/) を参照してください。
- 推薦サービスが利用できない場合、Decision はルールの結論を保持したまま、空の候補と縮退フラグを返します。データベースへの書き込みに失敗した場合はプロセス内の最新推薦に縮退できますが、観測、介入、履歴もデータベースなしで動作できるという意味ではありません。

## 2. 実装済みおよび検証済みの範囲

| 機能 | 実装の根拠 | コミット済みの証跡と制約 |
|---|---|---|
| tension bridge、厳格な v1 検証、ゲーティングと重複排除 | `cef8607`；[tools/tension_bridge.py](../../backend/tools/tension_bridge.py) | ローカルの schema と模擬経路でテスト可能。実ハードウェアでの有効性はシミュレーターでは代替できない |
| 再生観測と outcome の転送 | `3d2eb54`、`a70be21`；[playback_observation/](../../backend/app/services/playback_observation/) | 8 月 15 日の受け入れ記録：シミュレーター PoC の Phase 2–4、A/B、ロールバックは合格。実走行での検証は延期 |
| Phase A：shadow 評価 | `0ee3aaa` | 8 月 30 日 PASS |
| Phase B：lease、候補キュー、実際の曲切り替え、監査 | `e1700e0`、`b01b0f6`、`52d0219`、`10c7bb9` | 9 月 1 日 PASS |
| Phase C：実行中の再推薦、ハードタイムアウトとキューへのフォールバック | `5cef254`；[rerecommender.py](../../backend/app/services/intervention/rerecommender.py) | 9 月 7 日 PASS、OpenAI プロファイルで `/decide` 10 回の p95 = 2473 ms。ローカル Qwen や実走行での効果についての結論ではない |
| 設定エディタとデプロイ前チェック | `a8bf4e4`、`27ff87a`、`e7e69db`；[config_editor/](../../backend/app/infra/config_editor/) | `test/test_config_editor_*.py`、`test/test_settings_ui.py` の単体テスト。開発サーバー上での受け入れ記録はない |
| Phase D：方策の校正、因果検証、適用範囲の拡大 | 未着手 | 完了記録はまだない。A–C の工学的な受け入れを、介入の有効性の証明と解釈してはならない |

9 月 7 日の記録にあるテスト数（mimamori 870、recommender 294）は、その受け入れ時点の過去の数値です。2026-10-14 にこの基準で本リポジトリのテストを再実行した結果は、リポジトリのルートでの `pytest test/` が 1015 passed、`backend/` での `python -m pytest app/tests` が 22 passed でした。recommender は再実行していません。2026-11-11 の未使用コード整理で `backend/app/tests` を `test/` に統合しました（重複する 3 ファイルを削除し、4 ファイルを移動）。以後のテストは `test/` のみで、リポジトリのルートでの `pytest test/` は 1037 passed でした。2026-12-02 に `GET /poc/music/decision/latest` のテスト 6 件を追加し、1043 passed です。`test/` はリポジトリのルートで実行する必要があります。`backend/` で実行するとローカルの `.env` が読み込まれ、観測がオンの場合は「既定でオフ」を確認する 4 件のアサーションが失敗します。

## 3. 3 種類のフィードバック／制御の仕組み

1. `AUTO_OBSERVATION_ENABLED`：ブラウザが 30／120 秒のチェックポイントで行動フィードバックを `/observation/ingest` に送信します。サーバー側の Fusion サンプリングは起動しません。
2. `PLAYBACK_OBSERVATION_ENABLED`：サーバーが Fusion と Spotify の状態を読み取り、session、sample、outcome を保存します。recommender に outcome を送信するかどうかは `OBSERVATION_FORWARD_ENABLED` で決まります。
3. `INTERVENTION_LOOP_ENABLED`：観測の tick を利用して目標を評価します。実際に実行するかどうかは `INTERVENTION_EXECUTE_ENABLED`、曲を切り替える前に候補を更新するかどうかは `INTERVENTION_RERECOMMEND_ENABLED` で決まります。

これらのスイッチは [Settings](../../backend/app/infra/settings.py) と [.env.example](../../backend/.env.example) のいずれでも既定でオフです。デプロイ用のファイルが既定値を上書きしている可能性があり、本書は稼働中のどのサービスについても現在オフであるとは主張しません。設定エディタの「運用モードのプリセット」は[運用ガイド](../guides/intervention_operation_guide_jp.md) §1 の 5 つのモードと一対一に対応し、観測、ループ、実行、再推薦の 4 つのスイッチだけを変更します。

## 4. 継続介入の実際の動作

- [LoopRuntime](../../backend/app/services/loop_runtime.py) はデータベースの owner lease によって駆動され、保持者だけが観測と介入を起動します。standby は重複したサンプリングを行いません。lease は誤操作防止の仕組みであり、再生の冪等性やセッション状態にはプロセス内の部分が残っているため、単一インスタンス・単一 worker で運用してください。
- アクティブな intervention がある間、サーバー側は自動トリガーを抑制します。`manual_request` は元の intervention をキャンセルしたうえで推薦を続行します。bridge 側の事前問い合わせは最適化にすぎません。データベースへの問い合わせが失敗した場合、サーバー側は推薦を通すため、無条件に抑制すると説明してはいけません。
- 既定値は、初回評価まで 90 秒、評価ウィンドウと評価間隔が 30 秒、連続 2 回で確定、最大 3 回の試行、総予算 900 秒です。tick の周期にはネットワークと処理の所要時間も含まれます。
- 目標区間は `calm_down=[1.0, 2.0]`、`refresh_up=[2.5, 3.5]`、目標バージョンは `band-v1` です。これは outcome の単一点の `oriented_gain`（ルール `v1`）とは用途が異なります。PoC のパラメーターは引き続き Phase D での検証が必要です。
- Phase C はまず再推薦を試み、その後に候補を取得します。既定のハード予算は 10000 ms です。タイムアウト、エラー、空の結果、元の `decide_request` が欠けている場合はローカルのキューを使用します。候補は `MAX(rank)+1` で追記され、重複排除のうえ `initial` / `attempt_N` の出所が記録されます。
- `{intervention_id}:attempt:{n}` を使うのは候補の更新に成功した場合だけです。フォールバック時はトリガー時の context を保持します。実際には行われていない推薦について recommendation ID を偽造してはいけません。
- `intervention_id` / `attempt_no` は outcome の metadata とともに転送されます。過去のリポジトリ横断の受け入れでは、recommender の効果集計は attempt 1 だけを使用し、以降の attempt は観測として保持します。外部リポジトリがアップグレードされた場合は、契約を改めて揃える必要があります。
- 手動選曲による引き継ぎのスイッチ `INTERVENTION_OBSERVE_TAKEOVER` は既定でオフです。handoff は状態を記録するだけで、外部システムへ能動的に通知する実装はありません。

運用は[再生観測と継続介入の運用ガイド](../guides/intervention_operation_guide_jp.md)を参照してください。

## 5. HTTP インターフェースの範囲

既定のプレフィックス `/poc/music` は `API_PREFIX` で変更できます。以下のパスは既定値で記載しています。ランタイムの完全な schema は FastAPI の `/openapi.json` と `/docs` から取得できます。

| インターフェース | 用途 / コード |
|---|---|
| `GET /healthz` | プロセスの生存確認。DB、recommender、Spotify、ループの準備完了を示すものではない |
| `POST /poc/music/decision` | ルールと推薦のオーケストレーション；[routes_decision.py](../../backend/app/api/routes_decision.py) |
| `GET /poc/music/decision/latest` | 保存済みの判定結果（`MusicDecisionResponse` 全体）を返す読み取り専用 API。`context_id` を指定するとその判定、省略すると最新。判定理由、音楽戦略、トレースを含む点が `/player/latest-recommendations` と異なる；[routes_decision.py](../../backend/app/api/routes_decision.py) |
| `POST /poc/music/playback/execute` | 再生、一時停止、曲の切り替え；[routes_playback.py](../../backend/app/api/routes_playback.py) |
| `POST /poc/music/observation/ingest` | ユーザーの行動フィードバック；[routes_observation.py](../../backend/app/api/routes_observation.py) |
| `POST /poc/music/player/resolve` | 楽曲の解決；[routes_player.py](../../backend/app/api/routes_player.py) |
| `GET /poc/music/player/{test,config,latest-recommendations,token,login,callback}` | 波かっこは 6 つの独立したパスを表し、それぞれ UI、設定、スナップショット、token、ログイン、コールバック。token はまず recommender の `/v1/spotify/player-token` から取得し、取得できなければ `SPOTIFY_TOKEN` を使う。login は recommender の `/v1/spotify/login` へ 302 リダイレクトする。callback は「認可は移行済み」という案内ページを返すだけ |
| `GET /poc/music/playback/observation/{status,recent}` | 状態／送信の滞留と、直近の outcome；[routes_playback_observation.py](../../backend/app/api/routes_playback_observation.py) |
| `POST /poc/music/playback/observation/{start,stop}` | システムの再生意図を示す／停止を報告する。start が実際の再生セッションを無から作成することはない |
| `GET /poc/music/playback/observation/{play_session_id}` | 指定したセッションの詳細 |
| `GET /poc/music/intervention/{active,metrics}` | アクティブな介入、実行中および過去の指標；[routes_intervention.py](../../backend/app/api/routes_intervention.py) |
| `GET /poc/music/intervention/{intervention_id}/transitions` | 監査用の遷移記録 |

[contracts/](../contracts/README.md) の静的 OpenAPI は 3 つの基本的な POST インターフェースしか網羅しておらず、完全なルート一覧としては使えません。`/observation/recent` は存在せず、正しいパスには `/playback/observation/` が含まれます。観測をオフにしても、recent／detail の問い合わせがデータベースにアクセスしないという意味ではありません。

## 6. データベースと未完了の事項

現在のマイグレーションの head は `20260906_candidate_source` です。テーブルとマイグレーションチェーンは[データベースの説明](database_schema_jp.md)を参照してください。旧版の仕様にあったローカル profile、Spotify token、Route A/CF テーブルの説明はアーカイブ済みで、現行の schema ではありません。

未完了の事項：実ハードウェア／実走行でのカバレッジ、しきい値と効果の重みの校正、Phase D の層別化と因果検証、D8 引き継ぎモードのプライバシーレビュー、適用範囲拡大の判定基準。過去の受け入れで使われた一時的なポート、模擬データ、時間短縮パラメーターは、そのままデプロイ設定として流用できません。
