# TAN Recommender ドキュメント索引

推薦サービス（TAN_recommender）の文書です。制御サービスの文書は [mimamori/docs](../../mimamori/docs/README.md)、2 つのサービスの関係は[リポジトリの README](../../README.md) を参照してください。

## 目的別の入口

| 目的 | 文書 |
|---|---|
| 機能と提供範囲を把握する（非エンジニア向け） | [ソフトウェア仕様書](specifications/TAN_recommender_software_spec_ja_v1.0.docx) |
| 責務とコンポーネントを把握する | [サービス概要](architecture/service-overview.ja.md) |
| 検索・融合・リランキング・帰属を理解する | [推薦フロー](architecture/recommendation-flow.ja.md) |
| API を組み込む | [API ガイド](product/api-guide.ja.md) |
| ゼロからデプロイし、データベースを初期化する | [デプロイ手順](operations/deployment.ja.md) |
| モデルを設定してローカルで実行する | [ローカル開発](operations/local-development.ja.md) |
| 現行の仕様と実装範囲を確認する | [ソフトウェア仕様](specifications/software-specification.ja.md) |
| ソースコードの構成を確認する | [ソースコード説明書](specifications/source_code_description_jp.md) |

## ディレクトリ構成

| ディレクトリ | 内容 |
|---|---|
| `architecture/` | サービスの構成と推薦フロー |
| `product/` | API ガイド |
| `operations/` | デプロイとローカル開発の手順 |
| `specifications/` | 仕様書とソースコード説明書 |
| `evaluation/` | オフライン評価スクリプト用の合成サンプル（`audio-retrieval-example.json`） |

## 関連ツールの文書

- 音声ベクトルDBの構築ツールは `tool/audio_vdb_builder/` にあり、文書は同ディレクトリの [docs/](../tool/audio_vdb_builder/docs/README.md) にあります。[ソースコード説明書](specifications/source_code_description_jp.md)と仕様書（docx）は同ツールの統合前に作成したもので、同ツールを外部リポジトリとして記述しています。
- 設定画面は `tool/settings_ui/`、歌詞DB構築ツールは `tool/lyric_vdb_builder/` にあります。概要は [tool/README](../tool/README.ja.md) を参照してください。

## 文書を読むときの約束

- 本プロジェクトはモノレポ `prompt-generation-app` の `recommender/` ディレクトリにあります。文中の「リポジトリのルート」「本リポジトリ」はこのディレクトリを指します。
- 設定のデフォルト値は `src/tan_recommender/infrastructure/settings.py` を正とします。
- 各文書の冒頭に確認日と基準コードを記載しています。ポート、楽曲ライブラリの件数、レイテンシは記載日時点の環境の記録です。
- 「コード実装済み」「ローカルで検証済み」「実際の効果を受け入れ済み」は別の事項として記載しています。
