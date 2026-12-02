# tool

オフライン/運用ツール群です。各サブディレクトリは独立した uv プロジェクトで、それぞれ固有の `pyproject.toml`、依存関係、実行環境を持ち、互いに参照し合いません。

| ディレクトリ | 用途 |
|---|---|
| [lyric_vdb_builder/](lyric_vdb_builder/README.ja.md) | データベース構築ツール：PostgreSQL / Chroma のデプロイ、Spotify と LRCLIB のデータ取り込み、歌詞のチャンク分割と embedding の同期 |
| [audio_vdb_builder/](audio_vdb_builder/readme.ja.md) | 音声ベクトルDB構築ツール：ローカルの音声をメインDBの楽曲に対応付け、CLAP でエンコードして Chroma の音声コレクション（`audio_v1` など）に書き込みます。検索時の CLAP クエリベクトルサービスはここではなく、推薦サービス側にあります（ルートの `scripts/serve_clap_embeddings.py`）。使用手順は [tutorial.ja.md](audio_vdb_builder/docs/tutorial.ja.md) を参照 |
| [settings_ui/](settings_ui/README.ja.md) | 推薦サービスの `.env` 設定管理 GUI（Gradio） |

ツールを実行する際は、まず該当するサブディレクトリに移動してから `uv run ...` を実行してください。
