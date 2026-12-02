# サービス概要

確認日：2026-09-27、コードの基準コミット：`565836c`。

`TAN_recommender` は、運転コンテキストを受け取り、楽曲候補を返す FastAPI サービスです。現在、歌詞の意味検索、オプションの CLAP 音声検索、パーソナライズと効果に基づくリランキング、Spotify OAuth、および評価に必要なデータ記録に対応しています。

## サービスの責務範囲

「読み取り専用の検索」とは、オンラインリクエストで主となる楽曲ライブラリの構築や Chroma への一括書き込みを行わないことを意味します。**サービス全体がデータベースへの書き込みを行わないという意味ではありません**。サービスは、OAuth トークン、フィードバック、効果の観測データ、推薦用カタログ、候補検索のスナップショット、クエリベクトルのスナップショットを保存します。

歌詞の収集、チャンク分割、楽曲ライブラリのベクトル構築は、独立したツールが担当します。リポジトリ内の `tool/lyric_vdb_builder/` は、単独で実行するデータベース構築アプリケーションです。ルートディレクトリの `scripts/rebuild_vector_index.py` は、運用担当者が明示的に実行する歌詞インデックスの再構築ツールです。音声素材と音声インデックスの構築は、リポジトリ内の独立したツール `tool/audio_vdb_builder/` が担当します（旧・外部リポジトリ `TAN_audio_VDBBuilder`。2026-11-12 に統合）。クエリ時に必要な CLAP テキストベクトルサービスは本リポジトリの `src/tan_recommender/clap_service/` にあり、独立したプロセスとして動作します（`clap_start.bat`）。旧 ingest/build HTTP ルートは、引き続き 410 を返します。

上流の `TAN_mimamori` は、運転状態の観測、再生制御、介入のステートマシン、効果測定を担当します。本サービスはコンテキストと outcome を受け取りますが、このリポジトリだけを根拠に、サービス間の閉ループ全体の受け入れ検証が完了したと断言することはできません。

## コンポーネントとデータ

| コンポーネント | 現在の責務 | ソースコード |
|---|---|---|
| API / 互換レイヤー | リクエストの検証と、推薦、フィードバック、outcome、OAuth、デバッグ用ルートの提供 | [main.py](../../src/tan_recommender/app/main.py) |
| Orchestrator | 実験群の割り当て、候補取得、リランキング、フィルタリング、永続化、処理時間の計測 | [orchestrator.py](../../src/tan_recommender/application/recommendation_v2/orchestrator.py) |
| Context / Query Builder | 運転シーンの書き換え、歌詞 embedding、効果に対応した固定の音声検索用テキストとキャッシュ | [profile.py](../../src/tan_recommender/application/recommendation_v2/profile.py) |
| Retriever / Chroma | 2 系統の並列クエリ、楽曲単位の重複排除、重み付き統合、メタデータの補完 | [retrieval.py](../../src/tan_recommender/application/recommendation_v2/retrieval.py) |
| Reranker | フィードバックに基づく親和度、オプションの効果・探索項、同一介入内の反復に対するペナルティ | [reranker.py](../../src/tan_recommender/application/recommendation_v2/reranker.py) |
| Effect scoring | 残差化、減衰、縮約、楽曲・アーティスト・ジャンル単位のエビデンスと探索項 | [effect_scoring.py](../../src/tan_recommender/application/recommendation_v2/effect_scoring.py) |
| CLAP クエリサービス（独立プロセス） | OpenAI 互換の `/v1/embeddings` で CLAP テキストベクトルを提供し、音声側の検索に使用 | [clap_service/api.py](../../src/tan_recommender/clap_service/api.py) |

モデルは、OpenAI 互換の HTTP アダプターを介して呼び出します。チャットと embedding は個別に設定します。ローカル環境の構成例では、チャットに llama.cpp、embedding に Ollama を使用します。OpenAI を利用する構成や、両方に Ollama を使用する構成も可能です。

メタデータ補完の優先順位は、Chroma の metadata/document → PostgreSQL の `music.tracks/songs/albums` → 限定的な Spotify クエリです。OAuth トークンは、優先的に `public.music_spotify_token` に保存します。データベースへの保存に失敗した場合はプロセス内への保存にフォールバックしますが、再起動すると失われます。

ルートディレクトリのマイグレーションは、9 個の `public.music_*` テーブルを管理し、head は `20260922_0003` です。`tool/lyric_vdb_builder/` の独立したマイグレーションは `music` スキーマを管理します。両者は異なるバージョン管理テーブルを使用します。詳細は[デプロイ手順](../operations/deployment.ja.md)を参照してください。

## 実装済みの機能と有効化状態の区別

コード上のデフォルトでは、音声検索と効果に基づくリランキングは無効で、通常のリランキングと検索スナップショットは有効です。実際の設定値によって、これらのデフォルト値が上書きされる場合があります。ハイブリッド RAG の評価ツールは利用可能ですが、業務上の効果と段階的なリリースについては、実データによる受け入れ検証が引き続き必要です。

関連資料：[推薦フロー](recommendation-flow.ja.md)、[仕様の基準文書](../specifications/software-specification.ja.md)、[計画の状況](../README.md)。
