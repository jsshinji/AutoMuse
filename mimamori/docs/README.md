# TAN_mimamori ドキュメント索引

制御サービス（TAN_mimamori）の文書です。推薦サービスの文書は [recommender/docs](../../recommender/docs/README.md)、2 つのサービスの関係は[リポジトリの README](../../README.md) を参照してください。

## 目的別の入口

| 目的 | 文書 |
|---|---|
| システムの機能と提供範囲を把握する（非エンジニア向け） | [ソフトウェア仕様書](specifications/TAN_software_spec_ja_v1.0.docx) |
| システムの概要を紹介する | [システム概要資料](presentations/TAN_system_overview_ja_v1.0.pptx) |
| 画面を操作してデモ・評価を行う | [取扱説明書](manual/TAN_user_manual_ja_v1.0.docx) |
| 環境を準備し、起動から継続介入までを実行する | [操作ガイド](guides/operation_guide_jp.md) |
| 再生観測と継続介入を有効にして運用する | [再生観測・継続介入の運用ガイド](guides/intervention_operation_guide_jp.md) |
| 現在の実装範囲、API、受け入れ状況を確認する | [現行実装の説明](specifications/current_implementation_jp.md) |
| データベースのテーブルとマイグレーションを確認する | [データベース構成](specifications/database_schema_jp.md) |
| ソースコードの構成を確認する | [ソースコード説明書](specifications/source_code_description_jp.md) |
| API を組み込む | [API 契約（JSON Schema とサンプル、英語）](contracts/README.md) |
| TAN_tension の入力と推薦のトリガー条件を確認する | [入力と推薦トリガー条件（英語）](integrations/tension/TAN_tension_Inputs_and_Recommendation_Trigger_Conditions_en.md) |
| 自己改善型 Reranker の設計を理解する | [設計書](design/self-improving-reranker/self_improving_reranker_design_jp.md)、[Fusion カバレッジ実測の手順書](design/self-improving-reranker/phase0_fusion_coverage_runbook_jp.md) |

## ディレクトリ構成

| ディレクトリ | 内容 |
|---|---|
| `specifications/` | 仕様書、現行実装の説明、データベース構成、ソースコード説明書 |
| `manual/` | 取扱説明書 |
| `presentations/` | システム概要資料 |
| `guides/` | 起動・操作・運用の手順 |
| `design/` | 設計書 |
| `contracts/` | テストが直接参照する API 契約（JSON Schema とサンプル） |
| `integrations/` | 外部システム（TAN_tension）との連携 |

## 文書を読むときの約束

- 本プロジェクトはモノレポ `prompt-generation-app` の `mimamori/` ディレクトリにあります。文中の「リポジトリのルート」「本リポジトリ」はこのディレクトリを指します。
- `TAN_mimamori/...`、`TAN_recommender/...` 形式のパスは、それぞれ `mimamori/...`、`recommender/...` に対応します。
- 設定項目は `backend/app/infra/settings.py` と `backend/.env.example`、API のルートは `backend/app/api/` を正とします。完全な API は起動中のサービスの `/openapi.json` で確認できます。
- 各文書の冒頭に確認日と基準コードを記載しています。「コード実装済み」「工学的な受け入れ合格」「実走行での有効性の検証」は別の事項として記載しています。
