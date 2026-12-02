# ローカル開発

確認日：2026-10-05、コードの基準コミット：`c6df780`。コマンドはリポジトリのルートディレクトリから実行します。

## 1. 依存関係と設定

推薦サービスには Python >=3.11 が必要です。`tool/lyric_vdb_builder/` も使用する場合は >=3.12 が必要です。いずれかの設定を選択してください。すでに `.env` がある場合は必要な値をマージし、ローカルの認証情報やポートを上書きしないようにします。

```powershell
# ローカル：Ollama によるチャット + Ollama による embedding
Copy-Item .env.local.example .env
# または OpenAI を使用：Copy-Item .env.openai.example .env
uv sync --extra dev
```

設定は [settings.py](../../src/tan_recommender/infrastructure/settings.py) がプロジェクトのルートディレクトリにある `.env` から読み込み、プロセスの環境変数で上書きできます。相対パスの `CHROMA_PERSIST_PATH` はプロジェクトのルートディレクトリを基準に解決します。設定を変更したらサービスを再起動します。`recommender_start.bat` で起動する場合は `--reload-include .env` が指定されているため、`.env` を保存すると自動的に再起動します（コンソールウィンドウ内で実行する必要があります）。

- すべてのキー、デフォルト値、説明は、生成された [.env.example](../../.env.example) を参照してください（`uv run python scripts/gen_env_example.py` で再生成できます。内容が古い場合はユニットテストが失敗します）。
- GUI で `.env` を確認・変更することもできます：[tool/settings_ui](../../tool/settings_ui/README.md)（Gradio。各キーの有効な値とその取得元を表示し、保存前に検証とバックアップを行います。接続確認、プリセット、バックアップからの復元にも対応しています）。

| 用途 | 設定 |
|---|---|
| データベース | `DATABASE_URL` |
| 歌詞ベクトルデータベース | `CHROMA_HOST/PORT/COLLECTION/NAMESPACE` |
| シーンの書き換え | `LLM_ENABLED/PROVIDER/BASE_URL/API_KEY/MODEL`、タイムアウト、出力トークン数の上限 |
| 歌詞検索用クエリベクトル | `EMBEDDING_PROVIDER/BASE_URL/API_KEY/MODEL/MODEL_VERSION/DIMENSIONS/PROMPT_VERSION` |
| 音声検索用クエリベクトル | `AUDIO_RETRIEVAL_ENABLED`、`AUDIO_EMBEDDING_*`、`AUDIO_PROMPT_VERSION`、`AUDIO_COLLECTION` |
| スコア統合と実験 | `FUSION_WEIGHT_LYRICS/AUDIO`、`AUDIO_RETRIEVAL_AB_*` |
| 検証と帰属情報 | `VECTOR_COLLECTION_STRICT_VALIDATION`、`RETRIEVAL_SNAPSHOT_ENABLED` |
| Spotify | OAuth 設定、redirect URI、scope、market |

新しい設定では汎用の `LLM_*` / `EMBEDDING_*` を使用します。旧 `OPENAI_*` へのフォールバックも引き続き利用できます。モデルの識別情報と次元数は、実際の collection と一致している必要があります。付属の設定例では厳密な検証を有効にしています。音声検索はデフォルトで無効、スナップショットはデフォルトで有効です。

## 2. ローカルモデル

現在の `.env.local.example` は[デプロイ手順](deployment.ja.md)と同じく、チャットと embedding の両方を Ollama（`11434`）で提供します。

```powershell
docker compose -f .\docker-compose.llm.yml up -d
docker compose -f .\docker-compose.llm.yml exec ollama ollama pull qwen3:4b-instruct
docker compose -f .\docker-compose.llm.yml exec ollama ollama pull qwen3-embedding:4b
docker compose -f .\docker-compose.llm.yml exec ollama ollama list
```

チャットモデルを llama.cpp で提供し、embedding は Ollama のままとすることもできます。llama.cpp には、準備済みの server と GGUF ファイルを使用します。リポジトリの[起動テンプレート](../../start_llama_server_vulkan.bat)は `llama-server.exe` と同じディレクトリに配置する必要があります。また、`MODEL_PATH` は過去のマシン上のパスのままなので、使用前に必ず置き換えてください。`--alias` は `LLM_MODEL` と一致させます。provider には `openai_compatible` を使用します。現在、`llama_cpp` 専用の別名はありません。llama.cpp の例のポート `8080` は lyric_vdb_builder コンソールのデフォルトと同じため、同時に実行する場合は異なるポートを選び、設定も合わせて変更します。設定は次のとおりです（`.env.local.example` にもコメントとして記載しています）。

```dotenv
LLM_PROVIDER=openai_compatible
LLM_BASE_URL=http://127.0.0.1:8080/v1
LLM_API_KEY=not-needed
LLM_MODEL=qwen3-4b-instruct-2507
```

`LLM_ENABLED=false` を設定すると書き換えを省略できますが、歌詞 embedding サービスは引き続き必要です。チャットモデルだけを変更する場合は、歌詞インデックスを再構築する必要はありません。

### CLAP 音声クエリサービス（音声検索を使う場合のみ）

音声検索用のクエリベクトルは、本リポジトリの [clap_service](../../src/tan_recommender/clap_service/api.py) が生成します。独立したプロセスとして動作し、推薦サービスは `AUDIO_EMBEDDING_BASE_URL` を通じて OpenAI 互換インターフェースで呼び出します。音声インデックス `audio_v1` は、リポジトリ内の独立したツール [tool/audio_vdb_builder](../../tool/audio_vdb_builder/readme.ja.md) が構築します（旧・外部リポジトリ `TAN_audio_VDBBuilder`。独自の実行環境と `.env` を持ち、手順は[使用手順書](../../tool/audio_vdb_builder/docs/tutorial.ja.md)を参照）。このツールはクエリサービスを提供せず、クエリには本節のプロセスだけを使います。

```powershell
uv sync --extra clap
.\clap_start.bat
# 次と同等：uv run --extra clap python .\scripts\serve_clap_embeddings.py
Invoke-RestMethod http://127.0.0.1:8091/healthz
```

- サービスはプロジェクトの `.env` を読み込みます。モデルと次元数は `AUDIO_EMBEDDING_MODEL` と `AUDIO_EMBEDDING_DIMENSIONS` をそのまま使用し、`CLAP_SERVICE_API_KEY` が未設定の場合は `AUDIO_EMBEDDING_API_KEY` を API Key として使用します。待ち受けアドレスは `CLAP_SERVICE_HOST` / `CLAP_SERVICE_PORT`（デフォルト `127.0.0.1:8091`）で指定し、`AUDIO_EMBEDDING_BASE_URL` と一致させる必要があります。その他の `CLAP_SERVICE_*` キーは [.env.example](../../.env.example) の末尾を参照してください。
- モデルは最初のリクエスト時に読み込まれます（約 60 秒）。それまで `/healthz` の `model_loaded` は `false` です。`AUDIO_EMBEDDING_TIMEOUT_SECONDS` は `120` を推奨します。
- `clap` 依存グループはデフォルトで CPU 版 torch をインストールします。GPU を使う場合は、uv に CUDA 版 torch のインデックスを別途設定してください。`CLAP_SERVICE_DEVICE` で `cpu` / `cuda` を強制指定できます。transformers は `audio_v1` 構築時のバージョンに合わせて `<4.58` に制限しています。
- CLAP を推薦サービスのプロセス内で読み込まないのは、本体が torch に依存しないようにするためと、`--reload-include .env` による再起動のたびにモデルを再読み込みしないようにするためです。

## 3. データベースと collection

まず[デプロイ手順](deployment.ja.md)に従って主となる楽曲データベースと推薦用テーブルを作成します。新規データベース、またはすでに現在のマイグレーションチェーンに属するデータベースでは、次を実行します。

```powershell
uv run alembic upgrade head
uv run alembic current
```

現在の head は `20260922_0003` で、`public.music_*` テーブルは合計 9 個です。バージョンを 8 月の 7 テーブルの基準バージョンに留めないでください。squash 前の旧データベースでは、デプロイ手順の第 6 節に従って構造を確認し、基準バージョンを stamp してから upgrade します。ツール側のマイグレーションチェーンは、独立して `music` スキーマを管理します。

embedding のモデル、バージョン、次元数、Prompt を変更した場合は、新しい `CHROMA_COLLECTION` を指定し、明示的に再構築します。

```powershell
uv run python .\scripts\rebuild_vector_index.py --batch-size 4 --max-batches 1
# 小さなバッチで確認した後に続行
uv run python .\scripts\rebuild_vector_index.py --resume
```

スクリプトは空でない `music.lyrics_chunks` を読み込み、ベクトルを生成して `music.embeddings` に書き戻します。設定されたモデルを呼び出し、データを書き込みます。空でない collection には明示的に `--resume` を指定する必要があります。元の collection はロールバック用に保持します。音声データベースは外部 builder が構築するため、歌詞用スクリプトで代用することはできません。

## 4. ポートと起動

付属の設定と起動スクリプトでは、推薦サービスに `18090`、ローカル embedding 用の Chroma に `8100`、CLAP に `8091` を使用する例を示しています。OpenAI の設定例（推薦サービスと lyric_vdb_builder の両方）では Chroma に lyric_vdb_builder 付属の OpenAI 用インスタンス `8000` を使用します（`audio_v1` は含みません。混合検索または音声検索を使う場合は、両方の設定を `tool/audio_vdb_builder` の `8001` インスタンスに変更します）。推薦サービスのデフォルトポートを `18090` にしているのは、ローカルの Windows で除外されている `7995–8094` を避けるためです。2026-09-22 のローカル環境の記録では、同じ理由で Chroma を `8101`、CLAP を `8191` に変更しています。これらはすべての環境に共通するデフォルト値ではありません。今回、実行環境の再調査は行っていません。

バインドに失敗した場合は、まずローカル環境の除外範囲を確認します。

```powershell
netsh interface ipv4 show excludedportrange protocol=tcp
```

使用可能なポートを選び、クライアント、サービス、`.env` の設定を一致させます。例：

```powershell
uv run uvicorn tan_recommender.app.main:app --host 127.0.0.1 --port 18090 --reload
```

`recommender_start.bat`、付属の設定例の `SPOTIFY_REDIRECT_URI`、settings_ui の `--recommender-url`、smoke・調査用スクリプトの `--base-url` は、いずれもデフォルトで `18090` を使用します。別のポートを使用する場合は、これらも合わせて変更します。OAuth を使用する場合は、Spotify アプリに登録されたコールバックアドレスも合わせて変更する必要があります。

## 5. 検証

```powershell
Invoke-RestMethod http://127.0.0.1:18090/healthz
uv run python scripts/contract_smoke_strict.py --base-url http://127.0.0.1:18090 --driver-id driver_001
uv run pytest tests -q
```

ヘルスチェックで確認できるのは、アプリケーションが稼働していることだけです。推薦の smoke テストでは、有効な候補、degraded、各処理段階の所要時間、スナップショットの書き込みも確認する必要があります。HTTP 200 だけで判断しないでください。トークンは優先的にデータベースへ保存します。メモリへのフォールバックを使用した場合は、再起動すると失われます。

音声検索を有効にする前に、設定と一致する 2 つのデータベースを用意し、`clap_start.bat` で CLAP endpoint を起動する必要があります（第 2 節を参照）。A/B テストの control では音声側の処理を呼び出しません。treatment では初回利用時にキャッシュのコールドスタートによるコストが発生する可能性があります。両系統の統合重みの合計は 1 にする必要があります。

既存のヒットだけを再評価し、外部サービスを呼び出さない場合は、次を実行できます。

```powershell
uv run python scripts/evaluate_audio_retrieval.py --input docs/evaluation/audio-retrieval-example.json --output .local/audio-evaluation-example.json --limit 2
```

このサンプルは合成データです。実データの評価には `scripts/export_audio_evaluation_samples.py` と `scripts/evaluate_audio_retrieval.py` を使用します。現在の未完了事項は[ソフトウェア仕様](../specifications/software-specification.ja.md)を参照してください。
