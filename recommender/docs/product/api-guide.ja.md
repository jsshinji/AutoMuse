# API ガイド

確認日：2026-09-27、コードの基準コミット：`565836c`。正確なフィールドと制約は [Pydantic モデル](../../src/tan_recommender/schemas/recommender_service_models.py) を参照してください。稼働中のサービスの `/docs` と `/openapi.json` で、完全なインターフェース定義を確認できます。

## インターフェース一覧

| インターフェース | 用途 |
|---|---|
| `GET /healthz` | アプリケーションの稼働確認。DB・モデル・Chroma の完全な準備状態は確認しない |
| `GET /v1/spotify/login` | `driver_id` を指定して OAuth を開始し、302 でリダイレクト |
| `GET /v1/spotify/callback` | OAuth コールバック |
| `GET /v1/spotify/status` | driver の認可状態の確認 |
| `GET /v1/spotify/player-token` | 再生用トークンの取得 |
| `POST /v1/recommendations/decide` | 推薦候補の返却 |
| `POST /v1/recommendations/feedback` | ユーザーによる受け入れ、スキップ、手動での楽曲変更のフィードバックを保存 |
| `POST /v1/recommendations/effect-outcome` | 上流サービスによる再生効果の観測データを保存 |
| `GET /v1/debug/effect-outcomes` | 観測データ、評価区分の分布、baseline band の統計を確認 |
| `GET /v1/debug/effect-scores` | 楽曲ごとの効果の集計とエビデンスを確認 |
| `GET /v1/debug/dashboard/summary` | デバッグ用の集計情報 |
| `GET /v1/debug/db/tables`、`GET /v1/debug/db/table/{table_name}` | データベースの閲覧（許可リスト内の 6 テーブル。`music_spotify_token` の `access_token` と `refresh_token` は `***redacted***` として返却） |
| `GET /v1/debug/chroma/rows` | ベクトルレコードの閲覧 |
| `GET /dashboard`、`GET /db-viewer` | デバッグ用ページ |

連携時は、まずサービスを起動してヘルス状態を確認します。再生が必要な場合は Spotify の認可を完了し、その後 decide、フィードバック、効果観測の各インターフェースを呼び出します。ローカルのメタデータだけを使用する候補取得では、事前の Spotify トークン取得は不要です。本番環境でのデバッグ用インターフェースの公開方針は、デプロイ担当者が決定する必要があります。

## 推薦リクエスト

最小構成の例（JSON として保存してから送信）：

```json
{
  "request_id": "req-doc-example",
  "context_id": "ctx-doc-example",
  "driver_id": "driver_001",
  "target_effect": "calm_down",
  "state_summary": {
    "emotion_label": "anxious",
    "emotion_score": 0.7,
    "fatigue_score": 0.2,
    "stress_score": 0.7,
    "heart_rate_bpm": 90
  },
  "driving_summary": {
    "road_type": "urban",
    "traffic_density": "moderate",
    "speed_kmh": 30,
    "continuous_drive_min": 25,
    "weather": "clear",
    "cabin_mode": "normal",
    "local_time": "18:00"
  }
}
```

必須フィールドは、`request_id`、`context_id`、`driver_id`、`target_effect`、`state_summary`、`driving_summary` です。目標は `calm_down` または `refresh_up` です。`safety_context`、`music_preferences`、`candidate_policy` にはデフォルト値があり、デフォルトのイベントは `manual_request` です。

`candidate_policy.limit` のデフォルト値は 3、範囲は 1–20 です。`allowed_sources` は従来の列挙値を維持しています。Chroma 検索を実行するには、少なくとも `item_cf` または `cf_seed_fallback` を含める必要があります。これらの値は、item-CF が現在も稼働していることを示すものではありません。`spotify_search_fallback` だけを許可すると `semantic_not_allowed` となり、Spotify 検索は開始されません。

再推薦時には、`candidate_policy.exclude_track_ids` と、オプションの `intervention_context` を渡せます。後者には `intervention_id` と `attempt_no >= 1` が必要で、Fusion の平均値、目標までの距離、先行する楽曲とその結果、残りの試行回数を含めることもできます。先行結果の列挙値は `achieved/improving/plateau/worsening/unknown` です。新しい試行ごとに新しい `context_id` を使用し、同じ試行の再送時には元の値を維持します。`recommendation_id` は `rec-{context_id}` として生成され、スナップショットも context をキーに重複を排除します。

音声検索の有効・無効と重みは、サーバー側の設定で制御し、リクエストのフィールドには含まれません。LLM モデルも `LLM_MODEL` などの設定で決まるため、固定のモデルを前提にしないでください。

## レスポンスとフォールバック

`request_id`、`recommendation_id`、`candidate_source`、`degraded`、`confidence`、`recommendations`、`trace` を返します。候補には、Spotify track URI、表示用のメタデータ、0–1 の `score`、`score_detail`、`why` が含まれます。

`candidate_source` は引き続き互換性のための列挙値を使用します。実際の 2 系統のスコア統合情報は `score_detail` で確認してください。`trace.strategy` は TOP_N、RERANKED、RERANKED_EFFECT を区別します。`retrieval.audio_arm` には実験群と `audio_used` が含まれます。各処理段階の所要時間は `trace.tool_calls` で確認できます。

候補がない場合は `degraded=true` となり、`fallback_reason` は通常 `semantic_empty` または `semantic_not_allowed` です。一方の分岐が失敗しても推薦結果がある場合は、false になることがあります。`confidence` は、先頭候補のスコアを変換したヒューリスティックな値であり、実測された成功確率ではありません。

## ユーザーフィードバック

`context_id`、`driver_id`、`track_id`、`user_action`、`observe_at_sec`、`state_delta` が必須です。オプションとして、recommendation ID、再生スナップショット、UTC 時刻を指定できます。`observe_at_sec` に指定できるのは 30 または 120 のみです。state delta には心拍数、ストレス、感情の変化を含めます。

対応関係は `accept → LIKE`、`manual_change → DISLIKE`、`skip → SKIP` です。イベントは context/track/観測秒数/action をキーに冪等に処理します。初回のレスポンスは `accepted`、重複時は `duplicate` です。新規イベントではユーザーごとの楽曲集計スコアを更新し、完全な詳細は別途フィードバックテーブルに保存します。通常の親和度に基づくリランキングには、デフォルトで同一 driver に少なくとも 20 件のフィードバックと有効なシグナルが必要です。効果と同一介入内の順位付けには、それぞれ独立した適用条件があります。

## 再生効果の観測

`effect-outcome` では、`play_session_id`、`context_id`、`driver_id`、`track_id`、`provisional_grade`、`rule_version`、`occurred_at_utc` が必須です。目標、baseline/effect の平均値とサンプル数、coverage、`oriented_gain`、終了理由、再生完了情報も付加できます。

評価区分は `good/neutral/bad/early_skip/late_skip/unknown/discarded` です。サービスは baseline の平均値から band を導出し、`outcome:<play_session_id>` をキーに冪等に更新します。`accepted` または `duplicate`、event key、band を返します。データベースへの書き込みに失敗した場合は、明示的に 503 を返し、呼び出し元は再試行できます。観測時の評価区分は最終的な生理的効果スコアではありません。後続の集計で残差化し、再計算します。

## エラーと無効化されたルート

不正なリクエストには、FastAPI/Pydantic の 422 を返します。OAuth callback のパラメーターまたは state が不正な場合は 400 を返します。認可設定やトークン交換に失敗した場合は、503 を返すことがあります。その他のエラーの詳細は、[ルートの実装](../../src/tan_recommender/app/main.py)を参照してください。

以下のルートでは、有効なリクエストであっても `410` と `detail.code=INGEST_MOVED_TO_EXTERNAL_PIPELINE` を返します。

- `POST /v1/users/{driver_id}/spotify/sync`
- `POST /v1/debug/users/{driver_id}/spotify/sync`
- `POST /v1/track-features/build`

データ構築には独立したツールを使用します。本サービスは、Spotify の自動再生や上流サービスの安全ステートマシンを制御しません。
