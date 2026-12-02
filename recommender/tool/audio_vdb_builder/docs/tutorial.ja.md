# 使用手順書：ローカル音声から利用可能な音声ベクトルDBまで

本書は、`TAN_recommender` のメインDB（および歌詞ベクトルDB）が構築済みの環境を対象とします。お客様が WAV / MP3 を用意し、各ファイルをメインDBの楽曲に対応付けてから構築します。曲名・アーティストなどの楽曲情報はメインDBから読み取るため、手入力は不要です。コマンドはすべて Windows の **PowerShell** で実行します。本ツールはモノレポ `prompt-generation-app` の `recommender\tool\audio_vdb_builder` ディレクトリにあります。本書の「リポジトリのルート」は推薦サービスのディレクトリ `recommender\` を指します。特に記載がない限り、作業ディレクトリはこのディレクトリ（本ツールの `pyproject.toml` があるディレクトリ）です。手順 8 と 9 はリポジトリのルートで実行します（該当箇所で説明します）。

流れ：**環境準備 → 設定 → 音声の配置 → 楽曲の対応付け → manifest の生成 → 構築 → クエリサービス → 受入確認**

## 1. 環境を準備する

PowerShell を開いて本ツールのディレクトリに移動します。リポジトリが `C:\prompt-generation-app` にある場合の例：

```powershell
cd C:\prompt-generation-app\recommender\tool\audio_vdb_builder
uv --version
```

期待される結果：uv のバージョンが表示されます。uv が未インストールの場合は、PowerShell でインストールしてからウィンドウを開き直してください。

```powershell
irm https://astral.sh/uv/install.ps1 | iex
```

同梱の Chroma を使う場合は、Docker Desktop もインストールして起動しておきます。`docker version` でクライアントとサーバーの両方の情報が表示されれば準備完了です。これらのインストールにはネットワーク接続が必要で、お客様のマシンのソフトウェア導入ルールに従ってください。

Python と依存関係を準備します（初回はネットワーク接続が必要です）。

```powershell
uv sync --locked --extra text-eval --extra audio
```

期待される結果：正常終了し、本ツールのディレクトリに `.venv/` が作成されます。本ツールは独立した実行環境を持ち、推薦サービスの環境とは互いに影響しません。CPU のみで動作し、GPU は不要です。CUDA が使える場合は自動的に GPU を使います。

`TAN_recommender` のメインDBに接続できることを確認し、接続先アドレス、データベース名、アカウント、パスワードを控えておきます。メインDBは `music` スキーマ（楽曲、アーティスト、アルバム、プレイリスト、歌詞ベクトルの記録）を含む PostgreSQL データベースで、`TAN_recommender` の `DATABASE_URL` が指すデータベースと同じものです。本ソフトウェアは：

- `music` スキーマの楽曲情報を読み取るだけで、メインDBのデータは変更しません。
- 同じデータベース内に、ビルド台帳用のスキーマ（手順 2 の `LEDGER_SCHEMA`）を別途作成し、登録済みの音声を記録します。

使用するアカウントには、`music` スキーマの読み取り権限と、ビルド台帳スキーマでのテーブル作成・読み書き権限が必要です。新しいスキーマを使う場合は、スキーマの作成権限も必要です。アカウントは導入担当者が払い出します。

## 2. 設定ファイルを作成する

初回はテンプレートをコピーします。既に `.env` がある場合は、そのファイルを編集し、接続情報はそのまま残してください。

```powershell
Copy-Item .env.example .env
```

テキストエディタで `.env` を開き、実際の接続先と今回のデータの名前を記入します。

```ini
DATABASE_URL=postgresql+asyncpg://ユーザー名:パスワード@DBアドレス:5432/データベース名
AUDIO_COLLECTION=audio_customer_v1
LEDGER_SCHEMA=audio_customer_v1
CHROMA_NAMESPACE=default
AUDIO_ROOT=./audio
```

`DATABASE_URL` にはメインDBの接続先を記入します。接頭辞は `postgresql+asyncpg://` でなければならず、形式は `TAN_recommender` の `DATABASE_URL` と同じです。ユーザー名やパスワードに `@`、`:`、`/` などの特殊文字が含まれる場合は URL エンコードしてください。

初回の構築では、**新しいコレクションと独立したビルド台帳スキーマ**を使います。連携先システムとの取り決めがある場合は、コレクション名と namespace はその値を使ってください。1 つのコレクション内ではクリップの切り出しルールを統一します。連続 30 秒など、既存データと異なる切り出し方をする場合は新しいコレクションを使います。

現在のビルド台帳は「楽曲 ID ＋ モデル ＋ モデルバージョン」単位で記録します。同じモデルの新しいコレクションが既存のスキーマを共用すると、既存コレクションの台帳記録が上書きされます。そのため、新バージョンの構築でも独立したスキーマを使い、切り替えが完了するまで旧DBと旧台帳を残してください。

ポートを確認します。Chroma の既定は `127.0.0.1:8001`、クエリサービスの既定は `127.0.0.1:8091` です。Windows では、予約済みポートを先に確認できます。

```powershell
netsh interface ipv4 show excludedportrange protocol=tcp
```

Chroma を 8101 に変更する場合は、`.env` で次の 2 項目を同時に設定します。

```ini
CHROMA_PORT=8101
CHROMA_COSINE_PORT=8101
```

`CHROMA_PORT` は構築時の接続先、`CHROMA_COSINE_PORT` は Compose のホスト側ポートを決めます。プロセスの環境変数は `.env` より優先されます。PowerShell に古い値が残っている場合は、そちらも修正してください。

クエリサービスは推薦サービスが提供し、ポートは**リポジトリのルート**の `.env` の `CLAP_SERVICE_PORT` で設定します（手順 8 を参照）。変更した場合は、以降の例の URL も読み替えてください。音声とサービスのモデルは、どちらも `laion/larger_clap_general`・512 次元のままにします。設定の一覧は手順 11 を参照してください。

## 3. 音声を配置する

1 曲につき 1 ファイルを `audio/` 直下に置きます。ファイル名の付け方は 2 通りあり、混在できます。

```text
audio/
├── 4uLU6hMCjMI75M1A2tKUQC.wav   ← Spotify 楽曲 ID のファイル名：自動で対応付け、CSV の記入は不要
├── 楽曲1.wav                    ← その他のファイル名：手順 4 の CSV に対応する楽曲を記入
└── song002.mp3
```

- WAV / MP3 に対応しています。生成ツールはサブディレクトリを検索しません。
- ID をファイル名にする場合、拡張子を除いたファイル名がメインDBの 22 文字の楽曲 ID と一致している必要があります（大文字・小文字を区別します）。
- 既定では **25～35 秒**のクリップを受け付けます。楽曲全体からの切り出しは事前に行ってください。ツールは自動で切り出しや結合をしません。
- ファイルは最後まで正常にデコードできる必要があります。構築時に自動でモノラルに変換し、48 kHz にリサンプリングします。
- 1 つの楽曲 ID に 1 ファイルが対応します。音声の内容がその楽曲と一致していることは、お客様側でご確認ください。

ファイルを確認します。

```powershell
Get-ChildItem audio -File | Where-Object { $_.Extension -in '.wav', '.mp3' }
```

期待される結果：今回対象とするすべての音声が表示されます。

## 4. 楽曲を対応付ける

すべての音声が楽曲 ID のファイル名になっている場合は、この手順を飛ばして手順 5 に進みます。

その他のファイル名がある場合は、次を実行します。

```powershell
uv run --extra audio python scripts/generate_manifest.py --init-mapping
```

期待される結果：`Catalog ready` と `CSV ready` が表示され、次の 2 ファイルが生成されます。

| ファイル | 内容 | 用途 |
|---|---|---|
| `audio/catalog.csv` | メインDBの全楽曲：ID、曲名、アーティスト、アルバム、所属プレイリスト、歌詞ベクトルで使われている ID かどうか | 楽曲 ID の検索用。編集は不要です |
| `audio/tracks.csv` | 対応付けが必要な音声ファイル（1 ファイル 1 行） | 対応関係を記入します |

`named_by_track_id` は、ID のファイル名になっていて記入が不要なファイルの数です。

`catalog.csv` を Excel で開き、曲名やアーティストで音声に対応する楽曲を探して `spotify_track_id` をコピーし、`tracks.csv` の該当ファイルの行に貼り付けます。

| 列 | 要件 | 記入方法 |
|---|---|---|
| `audio_file` | 自動記入済み。変更しないでください | `audio/` 直下の音声ファイル名（拡張子を含む） |
| `spotify_track_id` | 必須 | 楽曲 ID。楽曲 URI や Spotify の楽曲リンクも使えます |

ID 以外の 2 つの書き方：

```text
spotify:track:4uLU6hMCjMI75M1A2tKUQC
https://open.spotify.com/track/4uLU6hMCjMI75M1A2tKUQC
```

上記は書式の例です。音声に実際に対応する楽曲を記入してください。リンクには共有パラメータや `/intl-ja/` などの言語パスが付いていても構いません。アルバム、プレイリスト、短縮リンクは使えません。楽曲はメインDBに存在する必要があります。`catalog.csv` に見つからない楽曲は、先にメインDB側で登録してください。

同じ曲でも、メインDBにはシングル版やアルバム版など複数の ID がある場合があります。候補が複数あるときは、`lyrics_vectors` 列が `yes` の行（歌詞ベクトルで使われている ID）を選んでください。それ以外の ID を選ぶと、手順 5 で注意が表示されます。

**CSV UTF-8（コンマ区切り）** 形式で、ファイル名は `tracks.csv` のまま保存してください。`.xlsx` で保存しないでください。

音声を追加した場合は、`--init-mapping` を再度実行します。記入済みの内容は保持したまま新しいファイルの行が追加され、`catalog.csv` もメインDBの最新内容で書き直されます。古い行は自動で削除されません。ファイルを削除した場合は、CSV の行も削除してください。編集前に CSV をバックアップしておくと安心です。

## 5. 検証して manifest を生成する

CSV を保存して閉じてから、次を実行します。

```powershell
uv run --extra audio python scripts/generate_manifest.py
```

ツールは `.env` の `DATABASE_URL` でメインDBに接続し、音声ごとに次を検証します。

- 対応付け：CSV の行がある、または楽曲 ID のファイル名になっている。ID の書式が正しく、メインDBに存在する。ファイルも ID も重複していない。
- 音声：ファイルが存在し、最後まで読み取れ、長さが範囲内である。
- 歌詞との対応：選んだ ID が、その曲の歌詞ベクトルで使われている ID と異なる場合は WARN を表示します。

| 出力 | 意味 | 次の作業 |
|---|---|---|
| `Manifest: PASS` | 検証に合格し、生成済み | 手順 6 へ |
| `Manifest: WARN` | 検証に合格。注意あり | 注意を読み、必要なら修正して再実行。不要なら手順 6 へ |
| `Manifest: FAIL` / `ERROR` | 終了コード 2 | 問題を修正して再実行 |

よくある WARN は次の 2 つです。

- **リサンプリングが必要**：音声が 48 kHz ではありません。構築時に自動変換するため、対応は不要です。
- **歌詞側の ID と異なる**：注意文に歌詞ベクトルで使われている ID が表示されます。推薦システムは楽曲 ID で歌詞と音声の検索結果を統合するため、ID が異なると同じ曲の両方の結果が統合されません。意図してその版を使う場合を除き、表示された ID に修正してください。

成功すると `audio/manifest.jsonl` が生成されます。1 行が 1 曲で、楽曲 ID、メインDBから読み取った曲名 / アーティスト / アルバム / プレイリスト、実際の長さなどを含みます。検証結果は `audio/manifest-report.json` に出力されます。

- `tracks`：各音声に対応する楽曲 ID、曲名、アーティスト。**音声の内容と曲名が一致しているか、1 件ずつ確認してください。**
- `tracks_without_audio`：メインDBにあって、まだ音声がない楽曲。カバー範囲の確認に使えます。

メインDBに接続できない、CSV の書式が不正、ファイルが開けないといった場合はその場でエラーになり、レポートが生成されないことがあります。

**検証エラーが 1 件でもあると manifest は生成されません。一部だけの manifest を出力したり、既存の manifest を上書きしたりすることもありません。** 失敗時に残っているファイルは古いデータの可能性があるため、修正してから再生成してください。

## 6. Chroma を起動してドライランする

既存の Chroma を使う場合は、接続先を確認するだけで構いません。同梱のインスタンスを使う場合：

```powershell
docker compose -f docker-compose.chroma-cosine.yml up -d
docker compose -f docker-compose.chroma-cosine.yml ps
```

期待される結果：`chroma-cosine` が起動しており、ポートが `.env` と一致しています。データは Docker volume `tan_audio_vdb_chroma_cosine_data` に保存されます。

構築のドライラン：

```powershell
uv run --extra text-eval --extra audio python scripts/build_index.py --dry-run --report audio/build-plan.json
```

期待される結果：正常終了し、`status: dry_run`、`track_count` が今回の manifest の曲数と一致し、`unique_vector_ids` も同じ値になります。

ドライランは `.env` 全体、manifest、音声を読み込んでハッシュを計算しますが、モデルの読み込みやデータベースへの接続は行いません。実際の接続と書き込みの確認の代わりにはなりません。

## 7. 本番の構築

```powershell
uv run --extra text-eval --extra audio python scripts/build_index.py --resume --report audio/build-report.json
```

初回のエンコード時にモデルを読み込み（未取得の場合はダウンロードし）、1 曲ずつ進捗を表示します。`--resume` は初回から付けたままで構いません。既にベクトルがある場合は必須です。台帳上のコンテンツハッシュとベクトル ID が一致し、かつ Chroma にベクトルが存在する楽曲だけがスキップされます。

期待される結果：正常終了し、レポートに次が含まれます。

- `collection.verified_vector_count`：今回計画したすべてのベクトルが存在する。
- `collection.ending_count`：コレクション内の総数。今回の計画数以上。
- `build.encoded` / `cache_hits` / `resume_skips`：新規エンコード数、キャッシュヒット数、スキップ数。
- `smoke_queries.calm_down` / `refresh_up`：検索結果があり、各結果に `metadata.spotify_track_id` がある。

100 曲未満の場合、レポートには `warn` と件数の注意が表示されますが、書き込みの失敗ではありません。受入の曲数はプロジェクトの取り決めに従ってください。

失敗した場合、今回のレポートは書き込まれておらず、以前のレポートが残っている可能性があります。まず今回の実行が正常終了したことを確認してから、レポートを確認してください。修正後は同じ設定で `--resume` を再実行します。

## 8. クエリサービスを起動してウォームアップする

クエリサービスは推薦サービスの一部（`src/tan_recommender/clap_service`）で、**リポジトリのルート**で、ルートの実行環境を使って起動します。別の PowerShell を開いてサービスを起動します。このウィンドウは開いたままにしてください。

```powershell
cd C:\prompt-generation-app\recommender
uv run --extra clap python scripts/serve_clap_embeddings.py
```

初回実行時に `clap` の依存関係がインストールされます。ルートの `clap_start.bat` をダブルクリックして起動することもできます。サービスは**リポジトリのルート**の `.env`（推薦サービスの設定ファイル。プロセス環境変数が優先）を読み込みます。モデルと次元数はその中の `AUDIO_EMBEDDING_MODEL` / `AUDIO_EMBEDDING_DIMENSIONS` を使うため、本ツールの `.env` の同名の項目と一致させてください。ポートなどは手順 11 を参照してください。さらに別のウィンドウで確認します（ポートを変更した場合は URL を読み替えてください）。

```powershell
Invoke-RestMethod http://127.0.0.1:8091/healthz
```

期待される結果：`status=ok`、モデル `laion/larger_clap_general`、`dimensions=512`。`model_loaded` は最初 `False` の場合があります。ヘルスチェックではモデルを読み込みません。続けて実際のリクエストを送り、計算の確認とウォームアップを行います。

```powershell
$body = @{ model = 'laion/larger_clap_general'; input = 'calm acoustic guitar, slow tempo'; encoding_format = 'float' } | ConvertTo-Json
$headers = @{}
# ルートの .env で CLAP_SERVICE_API_KEY または AUDIO_EMBEDDING_API_KEY を設定した場合は、次の行のコメントを外して同じ値を記入します：
# $headers.Authorization = 'Bearer 実際のAPIキー'
$r = Invoke-RestMethod http://127.0.0.1:8091/v1/embeddings -Method Post -ContentType 'application/json' -Body $body -Headers $headers -TimeoutSec 180
$r.data[0].embedding.Count
```

期待される結果：成功して `512` と表示されます。その後 `/healthz` は `model_loaded=True` を返します。最初のリクエストはモデルの読み込みを含むため、時間がかかることがあります。

API は文字列または文字列の配列を受け付け、既定の上限は 64 件です。`model` はサービスの設定と完全一致する必要があり、`dimensions` は省略するか 512 を指定します。`encoding_format` は `float` のみ対応です。空の入力、モデル / 次元の誤り、件数超過は 400、認証失敗は 401、フィールドの欠落や書式誤りは 422 を返します。

## 9. 受入確認と連携先システムとの接続

| 項目 | 受入条件 |
|---|---|
| 対応付け | 今回のコマンドが正常終了し、レポートの `errors` が空で、`tracks` に対象のすべての音声が含まれ、曲名が音声の内容と一致している |
| 構築 | 今回の実行が正常終了し、計画したベクトルがすべて存在し、2 つのスモーククエリに ID 付きの結果がある |
| サービス | 実際のリクエストが成功して 512 個の数値を返し、モデルが読み込まれている |
| 内容 | 音声と ID の対応をお客様側で確認済みで、プロジェクトで取り決めた楽曲をカバーしている |

推薦サービスと接続する際は、連携先システムの設定（リポジトリのルートの `.env`）で次の項目を合わせます。

| 連携先システムの設定 | 対応する値 |
|---|---|
| `CHROMA_HOST` / `CHROMA_PORT` / `CHROMA_NAMESPACE` | 本ソフトウェアの同名の設定。歌詞と音声は、連携先システムの取り決めに従い同じインスタンスを使います |
| `AUDIO_COLLECTION` | 今回のコレクション名 |
| `AUDIO_EMBEDDING_PROVIDER` / `_MODEL` / `_MODEL_VERSION` / `_DIMENSIONS` | 本ソフトウェアの対応する音声設定 |
| `AUDIO_PROMPT_VERSION` | 本ソフトウェアの同名の設定 |
| `AUDIO_EMBEDDING_BASE_URL` | `http://クエリサービスのアドレス:ポート/v1` |
| `AUDIO_EMBEDDING_API_KEY` | クエリサービスのキー。`CLAP_SERVICE_API_KEY` を別途設定しない場合、サービスは本項目をそのまま使います。認証しない場合は両方とも空にします |

`AUDIO_RETRIEVAL_ENABLED=true` と、コレクションの厳密な検証を有効にします。クエリベクトルは同じ CLAP モデルのテキスト側で生成されるため、クエリには音楽の特徴を表す短い記述を使います。

連携先システムのデプロイ手順に従って依存関係を準備した後、**リポジトリのルート**で次を実行します。

```powershell
uv run --env-file .env python scripts/smoke_audio_retrieval.py --target-effect refresh_up --limit 5
```

期待される結果：`results` に結果があり、各結果に **`track_id`** があります（スクリプトの出力で正規化されたフィールド名です）。既定のパラメータでは音声の検索のみを確認し、LLM は呼び出しません。歌詞クエリのパラメータを追加すると、歌詞側の依存関係も必要になります。

## 10. 更新、停止、バックアップ、復旧

**楽曲の追加：**音声を追加（ID のファイル名にするか、`--init-mapping` 後に CSV の新しい行を記入）→ manifest を生成 → 同じ設定で手順 7 を実行します。変更のない登録済みの楽曲はスキップされます。新しい楽曲は、先にメインDBに登録されている必要があります。

**同じ楽曲の音声の差し替え：**切り出しルールと楽曲 ID はそのままでファイルを差し替え、manifest を再生成して構築します。コンテンツハッシュが変わるため再エンコードされ、同じ ID のベクトルが上書きされます。

**削除または ID の修正：**現在の構築ではベクトルを削除しません。CSV / manifest から楽曲を外す、音声を削除する、ID を変更するといった場合も、古いベクトルが残る可能性があります。楽曲の取り下げ、誤った ID の修正、切り出しルールの変更が必要な場合は、新しいコレクションと独立したスキーマで全体を構築し、受入確認後に連携先システムを切り替えてください。

**メインDBの楽曲情報の変更：**曲名などは manifest の生成時にメインDBから読み取ります。音声に変更がない場合は `--resume` でスキップされることがあり、公開済みのメタデータが更新される保証はありません。更新が必要な場合は、新しいコレクションと独立したスキーマで再構築してください。

**停止と再起動：**サービスのウィンドウで `Ctrl+C` を押すと停止し、手順 8 で再起動できます。OS 起動時の自動起動や、異常時の自動再起動の設定は提供していません。Chroma は次で停止できます。

```powershell
docker compose -f docker-compose.chroma-cosine.yml stop
```

再度 `up -d` で起動します。共有インスタンスを停止すると他の利用者にも影響するため、メンテナンス時間帯に実施してください。

**バックアップ：**`audio/` ディレクトリ全体、特に音声、`tracks.csv`、`manifest.jsonl` を保存してください（`catalog.csv` は `--init-mapping` で再生成できます）。実際の設定と PostgreSQL のビルド台帳も別途保存してください。データベースと Docker volume は、導入環境の取り決めに従ってバックアップします。ローカルデータは Git の管理対象外で、本ソフトウェアに自動バックアップの仕組みはありません。キャッシュは既定で `audio/cache/m4/` にあり、音声があれば再生成できます。

**復旧：**Chroma のデータが失われても音声と manifest が残っていれば、同じ設定で `--resume` を再実行すると不足しているベクトルが書き戻されます。音声が失われた場合は、お客様側で再度ご用意いただく必要があります。volume に歌詞ベクトルDBも保存されている場合、削除すると歌詞側にも影響し、その復旧は連携先システム側で行う必要があります。

## 11. 設定とパラメータのリファレンス

### 設定の読み込み

生成ツールと構築ツールは `--env-file`（既定は本ツールのディレクトリの `.env`）を読み込み、同名のプロセス環境変数が優先されます。生成ツールが使うのは `DATABASE_URL` のみです。Compose は既定で本ツールのディレクトリの `.env` を読み、プロセス環境変数が優先されます。クエリサービスは本ツールの `.env` を読まず、**リポジトリのルート**の `.env` だけを読みます。

構築とサービスのモデル・次元は、2 つの `.env` の `AUDIO_EMBEDDING_MODEL` / `AUDIO_EMBEDDING_DIMENSIONS` によって一致させます。

| 変数 | 用途 | テンプレート値 / 要件 |
|---|---|---|
| `DATABASE_URL` | メインDB：楽曲情報の読み取りとビルド台帳の書き込み | 必須。非同期ドライバの接頭辞 |
| `LEDGER_SCHEMA` | ビルド台帳のスキーマ | テンプレートは `audio_vdb`。本手順では独立した `audio_customer_v1` を推奨 |
| `CHROMA_HOST` / `CHROMA_PORT` | 構築時の接続先 | `127.0.0.1` / `8001`。必ず記入してください（コード上のポート既定値は `8000`） |
| `CHROMA_NAMESPACE` | ベクトルの区分 | `default`。連携先システムと一致させます（コード上の既定値は空） |
| `AUDIO_COLLECTION` | コレクション名 | テンプレートは `audio_v1`。本手順では新しい名前を使います |
| `AUDIO_ROOT` | 構築の入力 | `./audio` |
| `AUDIO_EMBEDDING_PROVIDER` | モデルの識別子 | `laion-clap` |
| `AUDIO_EMBEDDING_MODEL` | 音声モデル | `laion/larger_clap_general` |
| `AUDIO_EMBEDDING_MODEL_VERSION` | バージョンの識別子 | 空文字も可。連携先システムと一致させます |
| `AUDIO_EMBEDDING_DIMENSIONS` | 次元数 | `512` |
| `AUDIO_PROMPT_VERSION` | クエリ方式の識別子 | `v1` |
| `AUDIO_TARGET_SAMPLE_RATE` | 変換先サンプリングレート | `48000` |
| `CHROMA_COSINE_PORT` | Compose のホスト側ポート | 既定 `8001`。`CHROMA_PORT` と合わせます |
| `CHROMA_COSINE_IMAGE` | イメージ | 既定 `chromadb/chroma:1.5.9` |
| `CHROMA_COSINE_CONTAINER_NAME` | コンテナ名 | 既定 `VectorDB_chroma_cosine` |

クエリサービスの設定は**リポジトリのルート**の `.env` に記入します。すべて省略できます。

| 変数 | 用途 | 既定 / 要件 |
|---|---|---|
| `CLAP_SERVICE_HOST` / `CLAP_SERVICE_PORT` | サービスの待ち受け | `127.0.0.1` / `8091` |
| `CLAP_SERVICE_MODEL` | サービスのモデル | 未設定の場合は `AUDIO_EMBEDDING_MODEL` を使います。通常は設定不要です |
| `CLAP_SERVICE_DIMENSIONS` | サービスの次元数 | 未設定の場合は `AUDIO_EMBEDDING_DIMENSIONS` を使います |
| `CLAP_SERVICE_API_KEY` | 認証 | 未設定の場合は `AUDIO_EMBEDDING_API_KEY` を使います。両方とも空なら認証なし |
| `CLAP_SERVICE_MAX_BATCH_SIZE` | 1 回あたりのテキスト上限 | `64` |
| `CLAP_SERVICE_DEVICE` | サービスのデバイス | 省略で自動。`cpu` / `cuda:0` も指定可 |

`AUDIO_ROOT` は構築の入力にのみ影響します。ディレクトリを変える場合は、生成ツールに `--audio-root`、構築ツールに `--cache-root` / `--report` を別途指定してください。本手順では `audio/` に統一しています。

### manifest 生成ツール

| パラメータ | 既定 | 役割 |
|---|---|---|
| `--init-mapping` | オフ | 楽曲一覧を出力し、CSV を作成 / 新しいファイルを追記（記入済みの内容は保持） |
| `--env-file` | `.env` | `DATABASE_URL` を読み取ります |
| `--audio-root` | `audio` | 音声を置くディレクトリ（直下のみ） |
| `--mapping` | `<audio-root>/tracks.csv` | CSV の入力。すべて ID のファイル名の場合はなくても構いません |
| `--catalog` | `<audio-root>/catalog.csv` | 楽曲一覧の出力先 |
| `--manifest` | `<audio-root>/manifest.jsonl` | 検証合格時の出力先 |
| `--report` | `<audio-root>/manifest-report.json` | レポート |
| `--expected-seconds` / `--duration-tolerance` | `30` / `5` | 長さの基準 |

長さの基準は取り決めに応じて変更できます。切り出しルールを変える場合は新しいコレクションを作成してください。mapping、catalog、manifest、report のパスはそれぞれ異なる必要があり、音声ファイルを指定することはできません。

### 構築ツール

| パラメータ | 既定 | 役割 |
|---|---|---|
| `--env-file` | `.env` | 設定 |
| `--manifest` | `<AUDIO_ROOT>/manifest.jsonl` | 入力 |
| `--resume` | オフ | 変更がなく登録済みの楽曲をスキップ。本手順では常に指定します |
| `--dry-run` | オフ | 計画のみを作成 |
| `--report` | `audio/m4-build-report.json` | 本手順では計画 / 構築レポートを明示的に指定します |
| `--cache-root` | `audio/cache/m4` | ベクトルのキャッシュ |
| `--batch-size` | `8` | 1 回の書き込み件数（音声は 1 曲ずつエンコード） |
| `--max-tracks` | `0`（無制限） | 先頭 N 曲のみ。試行用 |
| `--device` | 自動 | エンコードに使うデバイス |
| `--seed` | `20260918` | 変更するとキャッシュディレクトリが切り替わります。既存の resume 記録によりスキップされる場合があります |

クエリサービスにはコマンドラインパラメータはありません。

## 12. よくある問題

| 現象 | 対処 |
|---|---|
| 音声が見つからない | `audio/` 直下に置き、作業ディレクトリと WAV / MP3 の拡張子を確認します |
| CSV のヘッダーがない / 列数が違う / `unknown CSV columns` | `audio_file`、`spotify_track_id` の 2 列だけにし、CSV UTF-8（コンマ区切り）で保存します |
| ID がない、または不正 | `catalog.csv` から ID をコピーするか、楽曲 URI / リンクを記入します |
| `not a track in the main music database` | 楽曲がメインDBにありません。ID を確認するか、先にメインDB側で登録します |
| `cannot read tracks from the main music database` | `DATABASE_URL`、メインDBが起動しているか、アカウントが `music` スキーマを読めるかを確認します |
| WARN `lyrics vectors of this song use track ID` | 同じ曲の別の版です。表示された ID に修正します。意図してその版を使う場合は無視して構いません |
| ファイル / ID の重複 | ファイルも楽曲も 1 行ずつにします。複数のクリップは事前にまとめます |
| ファイルがない / パスが不正 | `audio/` 直下のファイル名（拡張子を含む）だけを記入し、絶対パスやサブディレクトリは書きません |
| `no CSV row and is not named by a track ID` | ファイル名を楽曲 ID に変更するか、`--init-mapping` を再実行して新しい行を記入します |
| `cannot decode audio` | ファイルの破損や形式を確認し、有効なファイルを用意し直します。コマンドに `--extra audio` を付けます |
| 長さが許容範囲外 | 25～35 秒のクリップを用意します。基準を変える場合は取り決めに従い新しいDBを構築します |
| `missing settings` | 本ツールのディレクトリの `.env` と必須項目を確認します。別のパスの場合は構築ツールに `--env-file` を指定します |
| PostgreSQL のドライバ / 接続エラー | 非同期ドライバの接頭辞、アドレス、認証情報、データベース名、権限を確認します |
| Chroma に接続できない | コンテナが起動していること、2 つのポート設定が一致していること、プロセス環境変数を確認します |
| `collection metadata mismatch` | 既存のコレクションは残し、一致する設定を使うか、新しいコレクションと独立したスキーマを使います |
| サービスが古いポートを使う | リポジトリのルートの `.env` の `CLAP_SERVICE_PORT` とプロセス環境変数を確認します。設定を変えたら再起動します |
| ヘルスチェックは正常だがクエリが失敗する | 実際のリクエストを送り、モデルのダウンロード、依存関係、サービスのウィンドウのログを確認します |
| HTTP 401 / 400 / 422 | それぞれ、認証、モデル / 次元 / 入力 / 件数、JSON のフィールドと `float` 形式を確認します |
| 連携先システムで検索結果が空 | アドレス、コレクション、namespace、モデル、音声検索の有効化、構築結果を確認します |
