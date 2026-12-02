# TAN Recommender ソフトウェア仕様の基準文書

状態：コードと照合した現行実装の説明。確認日：2026-09-27、コミット：`565836c`。パッケージバージョンは引き続き `0.1.0` であり、機能の状態を区別するには不十分なため、Git コミットを基準とします。

本ページでは実装の範囲と受け入れ検証の参照先をまとめています。重複して保守することを避けるため、詳細な動作は各ガイドに集約しています。

## 1. 範囲と機能

| 機能 | 現在の実装 | 検証の根拠 |
|---|---|---|
| 運転コンテキストに基づく推薦 | オプションの LLM による書き換え + 歌詞ベクトル検索 | `test_rag_query_builder.py`、`test_orchestrator.py` |
| 音声による候補取得 | 効果に対応した固定テキストによる CLAP 検索、キャッシュ、独立した collection。歌詞側との楽曲の和集合に対してスコアを統合。CLAP テキストベクトルはリポジトリ内の独立プロセス `clap_service` が提供 | `test_audio_query_adapter.py`、`test_retrieval_context_builder_audio.py`、`test_retrieval.py`、`test_clap_embeddings_api.py` |
| リランキング | フィードバックに基づく親和度、オプションの効果・探索項、同一介入内の反復に対するペナルティ | `test_reranker.py`、`test_effect_scoring.py` |
| フィードバックと効果 | 独立した 2 種類のイベント仕様。効果の書き込みに失敗した場合は 503 を返却 | `test_feedback_recorder.py`、`test_effect_outcome_api.py` |
| 測定可能性 | 音声と効果の独立した A/B テスト、候補とリクエストのスナップショット、各処理段階の所要時間 | `test_ab_bucketing.py`、`test_retrieval_snapshot.py`、`test_query_snapshot.py`、`test_stage_timing.py` |
| オフライン評価 | 識別情報が一致する両系統のベクトルのエクスポート、読み取り専用クエリ、ヒットの再評価、重みの比較 | `test_audio_evaluation*.py` |
| OAuth とデバッグ | トークンを優先的に永続化し、失敗時はプロセス内に保存。dashboard/DB/Chroma/effect のデバッグ | `test_spotify_oauth.py`、`test_token_repository.py`、ルートのコード |
| 互換インターフェース | 従来の source 列挙値を維持し、3 つの ingest/build ルートは 410 を返却 | `tests/contract/`、`test_disabled_endpoints.py` |

上記のユニットテストファイルは `tests/unit/`、API テストは `tests/integration/` にあります。この表を根拠に、すべての環境で受け入れ検証が完了したと判断することはできません。

本システムは、運転状態の収集、Spotify の再生スケジューリング、上流の介入ステートマシンを担当しません。オンライン処理では楽曲ライブラリを構築しません。リポジトリ内の `tool/lyric_vdb_builder/` と明示的に実行する再構築スクリプトが、独立してオフライン処理を担当します。Last.fm タグを使用する方式は、`adadcf2` で廃止済みです。

## 2. 外部向けの契約

- [API ガイド](../product/api-guide.ja.md)に、ルート、リクエスト例、介入コンテキスト、フィードバック/outcome、エラーの仕様を記載しています。
- [リクエスト・レスポンスモデル](../../src/tan_recommender/schemas/recommender_service_models.py)が、フィールド名、デフォルト値、範囲、列挙値のコード上の根拠です。稼働中のサービスの `/openapi.json` で、機械可読な契約を確認できます。
- `candidate_source` は互換性のためのフィールドであり、実際の候補取得アルゴリズムを示しません。スコア統合、リランキング、実験の適用状況は、`score_detail` と trace に記録します。
- `confidence` は、先頭候補のスコアをヒューリスティックに変換した値です：`round(clamp(0.55 + top_score * 0.4, 0.55, 0.95), 2)`。推薦結果が空の場合は 0.55 であり、安全性や効果の確率を示しません。
- 依存先で発生したすべての障害に対して、成功レスポンスを返すことは保証しません。例えば、effect-outcome の永続化に失敗した場合は 503 となり、不正な設定は起動時に拒否される可能性があります。

## 3. データの管理責任

ルートディレクトリの Alembic バージョンテーブルは、`public.alembic_version_recommender` です。

| Revision | 追加テーブル |
|---|---|
| `20260812_0001` | `music_track_catalog`、`music_track_feature`、`music_user_track_event`、`music_user_track_score`、`music_spotify_token`、`music_recommendation_feedback`、`music_track_effect_event` |
| `20260920_0002` | `music_recommendation_retrieval_snapshot` |
| `20260922_0003`（head） | `music_recommendation_query_snapshot` |

`public.music_*` テーブルは合計 9 個です。`music_track_feature` は維持されているオフライン機能に属し、オンラインの build API が復活したことを示すものではありません。`music` スキーマは `tool/lyric_vdb_builder/backend/db/postgres` が管理し、バージョンテーブルは `public.alembic_version`、head は `20260824_0001` です。

Chroma は派生インデックスです。歌詞データベースと音声データベースは、それぞれ固有のモデル識別情報と次元数を持ちますが、設定された同じ Chroma サービスアドレスを使用します。厳密な検証を有効にした場合は、モデルのフィンガープリント、Prompt、次元数、cosine 距離などの metadata が一致している必要があります。namespace を指定した検索が、フィルターなしの読み取りにフォールバックすることはありません。設定の問題はデータと設定の整合性を修正して解決し、検証を無効にして隠さないでください。

スナップショットはデフォルトで有効であり、書き込みに失敗した場合は警告のみを出します。クエリスナップショットは context ごとに 1 行、候補スナップショットは返却した候補だけを記録します。冪等キー、NULL とスコア 0、実験群の割り当てと実際の使用の違いについては、[推薦フロー](../architecture/recommendation-flow.ja.md)を参照してください。

## 4. 設定の基準値

以下は [settings.py](../../src/tan_recommender/infrastructure/settings.py) のコード上のデフォルト値であり、デプロイ環境で上書きできます。設定例の `.env` の値とデフォルト値を混同しないでください。

| パラメーター | コード上のデフォルト値 | 意味 |
|---|---|---|
| `AUDIO_RETRIEVAL_ENABLED` | false | 音声検索の全体スイッチ |
| `FUSION_WEIGHT_LYRICS` / `FUSION_WEIGHT_AUDIO` | 0.5 / 0.5 | 音声側の処理を有効にした場合、合計が 1 であることを検証 |
| `AUDIO_RETRIEVAL_AB_ENABLED` | false | 有効にすると、安定したキーに基づいて実験群を割り当て |
| `AUDIO_RETRIEVAL_AB_TREATMENT_RATIO` | 0.5 | 音声検索の treatment の割合 |
| `RETRIEVAL_SNAPSHOT_ENABLED` | true | 2 種類のスナップショットを制御 |
| `RECOMMENDER_RERANKER_ENABLED` | true | リランキングの全体スイッチ |
| `RECOMMENDER_RERANKER_MIN_FEEDBACK_EVENTS` | 20 | 親和度の適用条件。効果の適用条件ではない |
| `RECOMMENDER_EFFECT_RERANK_ENABLED` | false | 効果に基づくリランキングのスイッチ |
| `RECOMMENDER_EFFECT_AB_ENABLED` | false | 効果の実験群の割り当て |
| `RECOMMENDER_EFFECT_AB_TREATMENT_RATIO` | 0.5 | 効果の treatment の割合 |
| `VECTOR_COLLECTION_STRICT_VALIDATION` | false | 付属の local/openai 設定例では true を設定 |
| `LLM_TIMEOUT_SECONDS` / `EMBEDDING_TIMEOUT_SECONDS` / `AUDIO_EMBEDDING_TIMEOUT_SECONDS` | 20 / 30 / 30 | 各種モデルリクエストのタイムアウト。エンドツーエンドの SLA ではない |

`.env.local.example` はチャットと embedding の両方に Ollama を使用し（llama.cpp によるチャットはコメントとして記載）、`.env.openai.example` は OpenAI を使用します。新しい設定には `LLM_*` と `EMBEDDING_*` を使用し、旧 `OPENAI_*` は引き続きフォールバックとして利用できます。チャットモデルだけを変更する場合は、歌詞ベクトルの再構築は不要です。embedding のモデル、バージョン、次元数、Prompt を変更する場合は、それに対応した collection が必要です。

## 5. 非機能要件と受け入れ検証の範囲

- 遅延は処理段階ごとに測定できますが、本リポジトリでは本番環境の SLA を実証していません。過去の特定ハードウェアでの P95 を、現在の保証として扱うことはできません。
- `/healthz` はアプリケーションの応答だけを確認します。実際の依存先の準備状態を確認するには、smoke テストを実行し、有効な候補、trace、collection、スナップショットを確認する必要があります。
- 音声と効果の実験、およびロールバックは、いずれも設定で制御できます。設定変更後はプロセスを再起動します。プロセス内のキャッシュは、インスタンス間で共有しません。
- OAuth のメモリへのフォールバックは永続化されず、インスタンス間でも同期しません。本番環境でのデバッグ用インターフェースの公開方針と、スナップショットの保持・削除周期は、別途決定する必要があります。
- オフライン評価は、リランキングと制約によるフィルタリングの前に行います。合成データや両系統の完全なベクトルがない過去の記録では、実際の業務上の効果を実証できません。

デプロイの参照先：[ローカル開発](../operations/local-development.ja.md)、[データベースのデプロイ](../operations/deployment.ja.md)。

## 6. 未完了事項と本リポジトリだけでは確認できない事項

ハイブリッド RAG の実際のクエリの蓄積、シーンごとの人手による評価、統合重みの調整、段階的なリリースの判定指標は、未完了です。継続的な介入の推薦側の機能は実装済みですが、上流のステートマシンと、サービス間で安全に介入を終了する動作の受け入れ検証は、本サービス単独では確認できません。今回、他のリポジトリやオンラインサービスの確認は行っていません。
