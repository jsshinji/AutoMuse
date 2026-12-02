# TAN 音楽推薦システム 操作ガイド

> 確認日：2026-10-14。基準コード：TAN_mimamori `e7e69db`、TAN_recommender `43752b1`。

> 本ガイドは「このプロジェクトに初めて触れる人」向けです。コードを読んだことがなくても、コマンドをターミナルにコピーし、ブラウザでページを開ける方であれば利用できます。
>
> 操作は Windows 環境を前提にしています。配置先フォルダはお客様環境ごとに異なるため、環境依存の絶対パスは使わず、起動は原則として `.bat` ファイルのダブルクリックで行います。

---

## 0. このシステムで何ができるか

これは「車内音楽レコメンド」のシステムです。

1. 運転中のドライバーの状態（ストレス・疲労・路況など）を受け取ります。PoC では実車センサーの代わりにモック画面を使うか、状態推定サービス TAN_tension の緊張度（Fusion 値）を使います。
2. その状態から、音楽を「落ち着かせる（`calm_down`）」方向にするか「気分を上げる（`refresh_up`）」方向にするかを判断し、推薦サービス（TAN_recommender）から候補曲を受け取ります。
3. プレイヤー画面で推薦曲を再生し、ドライバーの反応（受け入れ・スキップ）を記録します。
4. 発展機能として、再生中の緊張度の変化（効果）を観測し、目標に近づかない場合に曲を切り替える「継続介入」を行えます。

**状態認識 → 推薦 → 再生／フィードバック → 効果の観測** というループであり、単なる音楽再生ツールではありません。

### 0.1 登場する画面とサービス

| 名称 | アドレス | 役割 | 所属 |
|---|---|---|---|
| バックエンド（backend） | `http://127.0.0.1:18080` | 判断・推薦の取得・フィードバック受付・観測・介入 | TAN_mimamori |
| モック画面（Mock Event Trigger UI） | `http://127.0.0.1:17860` | 運転状態を模擬してバックエンドへ送る | TAN_mimamori |
| プレイヤー画面（Player Test） | `http://127.0.0.1:18080/poc/music/player/test` | 推薦曲の確認・再生・フィードバック | TAN_mimamori |
| 設定画面（設定エディタ） | `http://127.0.0.1:17861` | `backend/.env` の編集、運用モード切り替え、デプロイ前チェック | TAN_mimamori |
| 推薦サービス（TAN_recommender） | `http://127.0.0.1:18090` | 曲の検索と並べ替え、Spotify ログイン管理 | TAN_recommender |
| 状態推定サービス（TAN_tension） | `http://127.0.0.1:18081` | ドライバーの緊張度（Fusion 値）の推定 | TAN_tension |
| PostgreSQL（backend 用） | `127.0.0.1:5432`（DB 名 `eos_music`） | 推薦・フィードバック・観測・介入の記録 | TAN_mimamori |

TAN_recommender はさらに専用の PostgreSQL（`5431`）、ベクトルデータベース Chroma、AI サービスを使います（第 5 節）。

### 0.2 デモの段階

必要なものは、どこまで動かすかで変わります。自分の目的の段階まで準備してください。

| 段階 | できること | 必要なもの | 本書の節 |
|---|---|---|---|
| ① 基本デモ | 状態 → 判断 → フィードバックの流れ（推薦曲は空） | backend とモック画面のみ。DB・Spotify は不要 | 第 2〜4 節 |
| ② 実楽曲の推薦 | 実在の曲が推薦される | ① ＋ TAN_recommender（曲データ構築済み） | 第 5 節 |
| ③ 実再生 | プレイヤー画面で曲を再生する | ② ＋ Spotify 開発者アプリと Premium アカウント | 第 6 節 |
| ④ 記録の保存 | 再起動しても推薦・フィードバックが残る。フィードバックが TAN_recommender へ転送される | ① ＋ backend 用 PostgreSQL | 第 7 節 |
| ⑤ 再生観測・継続介入 | 緊張度の変化を観測し、効果を記録・送信する。曲を自動で切り替える | ③ ＋ ④ ＋ TAN_tension | 第 9〜11 節 |

---

## 1. 事前準備（一度だけ実施）

1. **Git**（コードがすでに本機にある場合は不要）
2. **uv**（Python と依存関係の管理ツール）。PowerShell で一度実行します。

   ```powershell
   powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
   ```

   ターミナルを開き直し、`uv --version` でバージョンが表示されれば成功です。Python（3.11 以上）は uv が必要に応じて用意します。
3. **Docker Desktop**（段階②以降で必要）。WSL 2 を有効にし、Linux コンテナで起動しておきます。`docker version` でクライアントとサーバーの両方が表示されれば利用できます。

段階①の基本デモだけなら、Docker も PostgreSQL も不要です。

---

## 2. 基本デモの起動（DB・Spotify 不要）

エクスプローラーで TAN_mimamori の `backend` フォルダを開きます。アドレスバーに `powershell` と入力して Enter を押すと、そのフォルダで PowerShell を開けます。

### 2.1 依存関係のインストール（初回のみ）

```powershell
uv sync --extra dev --extra mock-ui
```

### 2.2 設定ファイルの準備（初回のみ）

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

既定値は基本デモ用で、観測や介入などの発展機能はすべてオフです。既存の `.env` は上書きせず残してください。

画面で編集したい場合は、`settings_ui_start.bat` をダブルクリックして `http://127.0.0.1:17861` を開きます（第 8 節）。`.env` がない場合は「.env.example から作成」ボタンで作成できます。

### 2.3 バックエンドの起動

`backend_start.bat` をダブルクリックします。コマンドで起動する場合は次のとおりです（bat と同じ内容です）。

```powershell
uv run uvicorn app.main:app --port 18080
```

`--reload` や `--workers` は付けないでください。再生観測や継続介入をオンにしたとき、複数のプロセスが観測ループを奪い合い、記録が正しく残りません。

ブラウザで `http://127.0.0.1:18080/healthz` を開き、`{"status":"ok"}` が表示されれば起動しています。**このウィンドウは閉じずに**残してください。

### 2.4 モック画面の起動

`mock_event_trigger_ui.bat` をダブルクリックし、ブラウザで次のアドレスを開きます。

```text
http://127.0.0.1:17860
```

> 以前の資料には `7860` と記載されていたものがありますが、誤りです。現在のモック画面は `17860` で起動します。

ページが表示されれば準備完了です。このウィンドウも閉じないでください。

---

## 3. 基本デモの操作（約 3 分）

### 3.1 モック画面から運転状態を送る

1. `http://127.0.0.1:17860` を開きます。
2. **Preset** から `stress_high_calm_down`（ストレスが高い場面）を選び、**Load Preset** をクリックします。
3. **Backend URL** が `http://127.0.0.1:18080` であることを確認します（既定のままで変更不要）。
4. **Send to Backend** をクリックします。
5. 結果欄の **Decision Summary** で次を確認します。

   | 項目 | 意味 |
   |---|---|
   | `target_effect` | 判断した音楽の方向（`calm_down` は落ち着かせる、`refresh_up` は気分を上げる） |
   | `confidence` | 判断の確からしさの目安 |
   | `playback` | 再生の扱いと、自動再生してよいか（`autoplay`） |
   | `selected_track` | 自動再生の対象曲（推薦がない場合は空） |
   | `degraded` | 推薦サービスから曲を受け取れなかった場合に `true` |
   | **Recommendations** | 推薦曲の一覧（空の場合は第 4 節を参照） |

   `context_id`（今回の判断の識別番号）はこの要約には表示されません。同じ画面下部の **Backend Response JSON** に表示されます。

モック画面には **Generate JSON**（送信内容の確認のみ）ボタンや、運転状態を細かく変える入力欄（Basic Event / Driver State / Driving Context / Music Preferences）もあります。

### 3.2 プレイヤー画面で確認する

6. 新しいタブで `http://127.0.0.1:18080/poc/music/player/test` を開きます。開いた時点で直前の推薦結果が表示されます。その後にモック画面から再送信した場合は、「次におすすめ」の **更新** をクリックします。
7. 状態パネルで次を確認できます。
   - **音楽の方向性**：`calm_down` のときは「気持ちを穏やかに」と表示されます（`refresh_up` はそのまま表示されます）。
   - **再生モード**：`Manual`（手動フィードバック）または `Auto`（第 9.1 節）。
   - **次の確認**：自動フィードバックまでの経過秒数。
8. 推薦曲がある場合、一覧の曲をクリックすると選択できます。

### 3.3 フィードバックを送る

**かんたんな方法**：画面中央の「この選曲はいかがですか？」で **心地よい**（受け入れ）または **別の曲へ**（スキップして次の曲へ）をクリックします。再生位置に応じて 30 秒または 120 秒時点の反応として記録されます。

**詳細な方法**（値を指定して送る場合）：

9. 画面下部の **接続・検証用の詳細設定** を開きます。
10. **Track URI** と **Context ID** を確認します。
    - 推薦曲をクリックした場合は、どちらも自動で入力されます。
    - 推薦一覧が空の場合、**Track URI** は既定のテスト値 `spotify:track:001` のままで構いません。**Context ID** には自動生成された `ctx-player-…` が入っているため、**今回の `context_id` に置き換えて**ください。`context_id` は、モック画面の Backend Response JSON か、この詳細設定内の **Context** 欄で確認できます。
11. **Observation** 欄で **User Action** を `accept`（受け入れ）にし、必要なら Observe At（30s／120s）や状態の変化量を入力します。
12. **Submit Observation** をクリックし、**Result** が `accepted` になることを確認します。

`accepted` は「受け付けた」という意味です。DB への保存や TAN_recommender への転送に失敗しても `accepted` が返ります。DB がない段階①では、フィードバックは保存も転送もされません（第 7 節）。

### 3.4 ほかのシナリオ

| Preset | 場面 | 確認ポイント |
|---|---|---|
| `stress_high_calm_down` | ストレスが高い | `target_effect` が `calm_down` |
| `fatigue_high_refresh_up` | 疲労が高い | `target_effect` が `refresh_up` |
| `continuous_drive_long_refresh_up` | 長時間の連続運転（125 分） | `target_effect` が `refresh_up` |
| `unsafe_scene_recommend_only` | 高速道路・悪天候・交通量が多い | `target_effect` は `calm_down`。自動再生は禁止され、推薦のみになる |

`unsafe_scene_recommend_only` の違いは、推薦曲がない段階では Decision Summary だけでは見分けられません（推薦曲がないときは、どのシナリオでも `autoplay` が `False` になるため）。Backend Response JSON の `reason` に `unsafe_scene detected: force recommend_only` が含まれることで確認します。

---

## 4. 推薦曲が空になるのはなぜか

**故障ではなく、意図した縮退（フォールバック）動作です。**

backend は判断のたびに TAN_recommender（`http://127.0.0.1:18090`）へ候補曲を問い合わせます。

- **TAN_recommender が起動していない、または応答が遅い場合**：判断（`target_effect` と理由）は通常どおり返り、`Recommendations` は空、`degraded` は `true` になります。Backend Response JSON の理由欄には `remote recommender error: degraded` または `remote recommender timeout: degraded` が入ります。
- **TAN_recommender が起動し、曲データが構築済みの場合**：曲名・アーティスト・ジャケット画像などが表示されます。

backend が TAN_recommender の応答を待つ時間は `RECOMMENDER_TIMEOUT_MS`（既定 3000＝3 秒）です。TAN_recommender で社内 PC 上の AI（Ollama など）を使うと、3 秒を超えて推薦が空になることがあります。その場合はデモ用に `backend/.env` で値を大きくし（例：`RECOMMENDER_TIMEOUT_MS=30000`）、backend を再起動してください。モック画面の送信は最大 35 秒待つため、それより短い値にします。

---

## 5. TAN_recommender の準備と起動（実楽曲の推薦）

TAN_recommender は別プロジェクトです。値を入力するだけでは動かず、データベース・ベクトルデータベース・AI・曲データを準備する必要があります。**手順の正本は [TAN_recommender デプロイ手順](../../../recommender/docs/operations/deployment.ja.md)（デプロイ手順）**です。ここでは流れだけを示します。

### 5.1 初回の準備（概要）

1. AI の構成を選びます。

   | 構成 | 状況の言い換え | 歌詞の特徴の計算 | Chroma のポート |
   |---|---|---|---|
   | 社内 PC 上の AI | Ollama `qwen3:4b-instruct` | Ollama `qwen3-embedding:4b` | 8100 |
   | OpenAI | `gpt-4.1` | `text-embedding-3-small` | 8000 |

2. 設定ファイルを用意します。リポジトリ直下の `.env` と `tool/db_tool/.env` の 2 つです。ひな形は構成ごとに `.env.local.example`（社内 PC 上の AI）と `.env.openai.example`（OpenAI）があります。`.env.example` は全項目がコメントのため、コピーしても動きません。
3. Docker で PostgreSQL（`5431`）と Chroma を起動します。社内 PC 上の AI の場合は Ollama も起動し、モデルを取得します。
4. 2 つのデータベース移行（`uv run alembic upgrade head`）を実行します。
5. データ構築ツール（`http://127.0.0.1:8080`）で Spotify にログインし、プレイリストの曲と歌詞を取り込みます。
6. `scripts\rebuild_vector_index.py` で歌詞の特徴データ（ベクトル）を構築します。

### 5.2 起動と確認

TAN_recommender フォルダで PowerShell を開き、次のコマンドで起動します。

```powershell
uv run uvicorn tan_recommender.app.main:app --host 127.0.0.1 --port 18090
```

`recommender_start.bat` でも起動できます。bat は `--reload` 付きで、`.env` を保存すると自動で再起動します。

`http://127.0.0.1:18090/healthz` が `status=ok` を返せば起動しています。このウィンドウは閉じないでください。

起動後、モック画面から再度 **Send to Backend** を押すと、**Recommendations** に実在の曲が表示されます。推薦の記録や DB の中身は `http://127.0.0.1:18090/dashboard` でも確認できます。

> TAN_recommender の設定画面（`tool/settings_ui`）は既定で `http://127.0.0.1:7860` を使います。TAN_mimamori のモック画面（17860）、設定画面（17861）とは重なりません。

---

## 6. 実再生（Spotify アカウントの接続）

Spotify の準備がない場合は、この節を飛ばしても推薦とフィードバックのデモは行えます。

1. [Spotify Developer Dashboard](https://developer.spotify.com/dashboard) でアプリを作成し、**Client ID** と **Client Secret** を取得します。
2. アプリの **Redirect URI** に次の 2 つを登録します。

   | 用途 | Redirect URI |
   |---|---|
   | 推薦サービスでのログイン（再生用） | `http://127.0.0.1:18090/v1/spotify/callback` |
   | データ構築ツールでのログイン（曲の取り込み用） | `http://127.0.0.1:8080/auth/spotify/callback` |

   各 `.env` の `SPOTIFY_REDIRECT_URI` と **一字一句同じ**である必要があります。ログインの処理はすべて TAN_recommender 側で行います。TAN_mimamori の backend には `SPOTIFY_REDIRECT_URI` はありません（古い `.env` に残っている場合は、設定画面が「廃止されたキー」として表示します）。
3. Client ID と Client Secret を TAN_recommender の 2 つの `.env` に設定し、TAN_recommender を再起動します。
4. プレイヤー画面の **接続・検証用の詳細設定** で **Spotify Login** をクリックし、Spotify の画面でログイン・許可します（新しいタブが開き、TAN_recommender のログイン画面へ案内されます）。ドライバー識別番号は既定で `driver_001`（`SPOTIFY_DEFAULT_DRIVER_ID`）です。
5. **Refresh Token** をクリックし、トークンが `available` になることを確認します。
6. 中央の再生ボタン（▶）をクリックします。プレーヤーが未接続の場合は自動で接続します（**Connect Player** を押して先に接続しても構いません）。**Device** に端末 ID が表示されれば接続済みです。一時停止中は `Ⅱ` が表示されます。

再生には一般に Spotify Premium のアカウントが必要です。ブラウザが音声の自動再生を止めた場合は「タップして音楽を再生」が表示されるので、クリックしてください。

---

## 7. 記録の保存（backend 用 PostgreSQL）

DB がない場合、推薦の結果はメモリ上の最新 1 件だけが保持され、**再起動で失われます**。また、フィードバックは保存も TAN_recommender への転送もされません。再生観測と継続介入（第 9〜11 節）は DB が必須です。

backend 用の PostgreSQL を Docker で用意します（TAN_recommender の DB とは別のコンテナです）。

```powershell
docker run -d --name eos-postgres --restart unless-stopped `
  -e POSTGRES_USER=postgres `
  -e POSTGRES_PASSWORD=postgres `
  -e POSTGRES_DB=eos_music `
  -p 5432:5432 `
  postgres:16
```

すでにコンテナがある場合は `docker start eos-postgres` で起動します。Docker Desktop の **Containers** で `eos-postgres` が **Running** になっていることを確認してください。

次に、`backend` フォルダでデータベース移行を実行します。

```powershell
uv run alembic upgrade head
uv run alembic current
```

`20260906_candidate_source (head)` と表示されれば完了です。`.env` の `DATABASE_URL` の既定値はこのコンテナ設定と一致しているため、変更は不要です。backend を再起動すると、以降の記録が保存されます。

---

## 8. 設定画面（`backend/.env` の編集と運用モード）

`settings_ui_start.bat` をダブルクリックし、`http://127.0.0.1:17861` を開きます。表示は既定で日本語で、タイトル横の **言語** で中文／English に切り替えられます。この画面は同じ PC からのみ利用できます。

### 8.1 主な機能

- 設定項目を「基本サービス」「Spotify」「推薦とフィードバック」「再生観測」「継続介入」などのグループで表示します。細かな値は「詳細パラメータ」の中にあります。
- **検証して差分を表示** で、保存前に内容の検証と変更点の確認ができます。誤りがあると **保存** できません。
- 保存時には `backend/.env.bak/` に自動でバックアップ（最新 20 件）と変更の記録を残します。
- 実際の再生を伴う変更などの高リスク項目は、「高リスクの変更内容を理解したうえで保存します」にチェックを入れないと保存できません。
- `.env` にないキーがある場合は、「ファイルにないキーも書き込む」にチェックを入れて保存すると、現在の実効値で追記されます。

**設定画面は何も再起動しません。** 保存後に表示される「反映には再起動が必要です」に従い、backend（または TAN_tension ブリッジ、Fusion カバレッジ計測）を再起動してください。

### 8.2 運用モードのプリセット

**運用モード** の **運用モードのプリセット** から選び、**プリセットを適用** を押すと、次の 4 つのスイッチがまとめて切り替わります。

| プリセット | 再生観測 | 継続介入 | 実際に曲を切り替える | 再推薦 |
|---|---|---|---|---|
| 基本デモ（すべてオフ） | オフ | オフ | オフ | オフ |
| 再生観測のみ | オン | オフ | オフ | オフ |
| Phase A shadow（評価のみ） | オン | オン | オフ | オフ |
| Phase B 固定キューで実行 | オン | オン | オン | オフ |
| Phase C 実行＋再推薦 | オン | オン | オン | オン |

それぞれのスイッチは `PLAYBACK_OBSERVATION_ENABLED`、`INTERVENTION_LOOP_ENABLED`、`INTERVENTION_EXECUTE_ENABLED`、`INTERVENTION_RERECOMMEND_ENABLED` に対応します。プリセットは結果の送信（`OBSERVATION_FORWARD_ENABLED`）と自動フィードバック（`AUTO_OBSERVATION_ENABLED`）は変更しません。Phase B と C は実際に再生を制御するため、警告が表示され、保存には高リスクの確認が必要です。

### 8.3 デプロイ前チェック

画面下部の **デプロイ前チェック（.env の外側）** で **チェックを実行** を押すと、次の 7 項目を確認し、問題があれば対処のコマンドを表示します。確認のみで、何も変更しません。

1. データベース（接続、DB の有無、認証、移行が最新か）
2. TAN_recommender（応答するか）
3. Spotify ログイン（`driver_001` のトークンが取得できるか）
4. TAN_tension（応答するか）
5. driver context ファイル（第 11 節）
6. backend 起動スクリプト（`--reload`／`--workers` がないか、ポートが設定と一致するか）
7. backend プロセス（応答するか）

---

## 9. 自動フィードバックと再生観測

### 9.1 自動フィードバック（ブラウザ側）

`backend/.env` で `AUTO_OBSERVATION_ENABLED=true` にして backend を再起動すると、プレイヤー画面の **再生モード** が `Auto` になります。

再生を始めると **次の確認** に経過秒数が表示され（例：`12s (next @30s)`）、30 秒・120 秒の時点で、そのときの再生状態から反応を自動で送ります。

| 再生状態 | 送る反応 |
|---|---|
| 同じ曲を再生中 | `accept` |
| 一時停止中 | `skip` |
| 別の曲を再生中 | `manual_change` |

ドライバーがその時点の反応を **心地よい**／**別の曲へ** ですでに送っている場合は、自動送信はしません。手動の送信ボタンもそのまま使えます。

### 9.2 再生観測（サーバー側）

再生中の緊張度の変化を記録し、曲ごとの効果（改善・変化なし・悪化・判定不能）を判定する機能です。

**前提**：backend 用 PostgreSQL（第 7 節）、TAN_tension（`18081`、Realtime モードで計測中）、Spotify ログイン済み（第 6 節）。

**有効にする**：設定画面で「再生観測のみ」を適用するか、`PLAYBACK_OBSERVATION_ENABLED=true` にして backend を再起動します。既定では、直近 120 分以内に推薦した曲の再生だけを観測します。

**動作の確認**：

- backend のウィンドウに `playback observation started` が表示され、曲が終わるたびに `playback observed session=… grade=…` が表示されます。
- 次のアドレスで状態と結果を確認できます。

  | アドレス | 内容 |
  |---|---|
  | `http://127.0.0.1:18080/poc/music/playback/observation/status` | 動作中か、最後のエラー、送信待ちの件数など |
  | `http://127.0.0.1:18080/poc/music/playback/observation/recent?driver_id=driver_001` | 直近の観測結果と判定の分布 |

### 9.3 効果の結果を TAN_recommender へ送る

`OBSERVATION_FORWARD_ENABLED=true` にすると、観測した効果を TAN_recommender（`/v1/recommendations/effect-outcome`）へ定期的に送ります（既定 60 秒ごと、失敗時は最大 5 回まで再送）。再生観測がオンのときだけ働きます。

確認：上記 status の `forwarding_enabled` が `true` になり、backend のウィンドウに `effect outcome forwarded` が表示されます。

---

## 10. 継続介入（曲の自動切り替え）

推薦後、再生中の緊張度が目標の範囲に近づかない場合に、次の候補曲へ切り替える仕組みです。最初の評価は再生開始 90 秒後、その後は 30 秒ごとに行い、2 回続けて判断が一致したときに切り替えます。

**前提**：第 9.2 節の再生観測がすべて動いていること（DB、TAN_tension、Spotify ログイン）と、推薦に曲が含まれること（TAN_recommender）。

| モード | 動作 | プレイヤー画面での見え方 |
|---|---|---|
| Phase A shadow | 切り替えの判断を記録するだけで、再生は変えない | 変化なし |
| Phase B 固定キュー | 推薦時の候補順に、実際に曲を切り替える | 再生中の曲名が変わる |
| Phase C 再推薦 | 切り替え前に TAN_recommender へ候補を問い合わせ直す。間に合わなければ手元の候補で切り替える | 再生中の曲名が変わる |

**切り替え方**：設定画面のプリセット（第 8.2 節）を適用して保存し、backend を再起動します。Phase B／C で実際に曲を切り替えるには、プレイヤー画面でプレーヤーを接続しておくか、Spotify の別の端末で再生中である必要があります。

**動作の確認**：

- backend 起動時のウィンドウに `intervention loop attached in shadow mode`（Phase A）または `live (playback commands will be sent)`（Phase B／C）が表示されます。
- 次のアドレスで状態を確認できます。

  | アドレス | 内容 |
  |---|---|
  | `http://127.0.0.1:18080/poc/music/intervention/active?driver_id=driver_001` | 実行中の介入（状態、試行回数、目標範囲） |
  | `http://127.0.0.1:18080/poc/music/intervention/metrics?window_hours=24` | 評価・切り替えの回数と履歴 |

**元に戻す**：再推薦だけやめる場合は Phase B、実際の切り替えをやめる場合は Phase A、すべて止める場合は「基本デモ（すべてオフ）」を適用し、`OBSERVATION_FORWARD_ENABLED` もオフにして backend を再起動します。データベースを戻す作業は不要です。

**注意**：

- backend の再起動で、実行中の介入は中断されます。
- Phase C の再推薦も `RECOMMENDER_TIMEOUT_MS` の待ち時間に従います。既定の 3 秒より遅い場合は、手元の候補で切り替えます。
- Phase A〜C は開発環境での動作確認（エンジニアリング上の受け入れ）までです。実際の運転での効果は未検証です。

詳しい設定値と確認手順は[再生観測と継続介入の運用ガイド](intervention_operation_guide_jp.md)を参照してください。

---

## 11. TAN_tension ブリッジ（緊張度からの自動トリガー）

モック画面の代わりに、TAN_tension の緊張度をもとに backend へ推薦を依頼する別プロセスです。

1. driver context ファイル（ドライバーの好みや、緊張度からストレス値への対応表）を作成します（初回のみ、`backend` フォルダで実行）。

   ```powershell
   Copy-Item config\tension_driver_context.example.json config\tension_driver_context.json
   ```

2. `tension_bridge_start.bat` をダブルクリックします。この bat は常に **dry-run**（送信せず、送る予定の内容をウィンドウに表示するだけ）で動きます。`snapshot … fusion_level=… would_emit=…` や `dry-run would_send …` が表示されれば、TAN_tension からの取得はできています。

実際に backend へ送る場合（send モード）は、`TENSION_BRIDGE_ENABLED=true` にしたうえで、次のコマンドで起動します。

```powershell
uv run python tools/tension_bridge.py --send
```

send モードには、driver context ファイルで緊張度 1〜5 すべてのストレス値への対応と、開始・終了の緊張度を設定しておく必要があります。付属の例のファイルは未設定のため、そのままでは send モードは起動を拒否します。**これらのしきい値はまだ決まっていない**ため、評価で使う前に決定してください。

ブリッジの設定を変更した場合は、backend ではなくブリッジのプロセスを再起動します。

---

## 12. Fusion カバレッジ計測（任意）

TAN_tension の緊張度がどの程度安定して取得できるかを、読み取りのみで計測するツールです。backend や推薦には影響しません。

TAN_tension を Realtime モードで計測中にしておき、`fusion_coverage_probe_start.bat` をダブルクリックします（30 分間計測。`Ctrl+C` で途中終了しても結果を出力します）。結果は `backend\phase0_reports\` に出力され、ウィンドウに `verdict=GO` などの判定が表示されます。

詳しくは [Fusion カバレッジ計測の手順書](../design/self-improving-reranker/phase0_fusion_coverage_runbook_jp.md) を参照してください。

---

## 13. 日常の起動と停止

### 13.1 起動の順序

使う段階に応じて、上から順に起動します。

1. Docker Desktop
2. PostgreSQL（`eos-postgres`、TAN_recommender の DB と Chroma、社内 PC 上の AI の場合は Ollama）
3. TAN_recommender（第 5.2 節）
4. TAN_tension（再生観測・介入・ブリッジを使う場合）
5. backend（`backend_start.bat`）
6. プレイヤー画面で Spotify ログイン（必要な場合。トークンは DB に保存されるため、毎回は不要）
7. モック画面（`mock_event_trigger_ui.bat`）または TAN_tension ブリッジ

起動後、設定画面の **デプロイ前チェック** で、まとめて状態を確認できます。

### 13.2 停止

各ウィンドウで `Ctrl+C` を押すか、ウィンドウを閉じます。Docker のコンテナは停止してもデータは残ります。

---

## 14. よくあるトラブルと対処法

**Q. `http://127.0.0.1:18080/healthz` が開かない**
A. backend の起動に失敗しています。`backend_start.bat` のウィンドウでエラーを確認してください。よくある原因は、ポート 18080 が他のプログラムに使われている、依存関係が入っていない（`uv sync --extra dev --extra mock-ui` を再実行）、`.env` の設定の組み合わせが矛盾している（設定画面の **検証して差分を表示** で確認）、のいずれかです。

**Q. `http://127.0.0.1:7860` でモック画面が開かない**
A. 以前の資料に記載されていた誤ったアドレスです。モック画面のアドレスは `http://127.0.0.1:17860` です。

**Q. プレイヤー画面に「まだ推薦がありません」と表示される**
A. まだ一度も判断を送っていません。モック画面で **Send to Backend** を押してから **更新** をクリックしてください。

**Q. 推薦曲が空になる**
A. 第 4 節を参照してください。TAN_recommender が起動しているか、曲データが構築済みか、`RECOMMENDER_TIMEOUT_MS` が短すぎないかを確認します。

**Q. Spotify Login がうまくいかない／再生できない**
A. TAN_recommender が起動していること、Spotify アプリの Redirect URI と TAN_recommender の `.env` の `SPOTIFY_REDIRECT_URI` が完全に一致していることを確認してください。トークンの取得で `SPOTIFY_SCOPE_MISSING` と表示される場合は、再生に必要な許可が不足しています。もう一度 **Spotify Login** を行ってください。解決しない場合は、実再生を飛ばして推薦とフィードバックのデモだけを行えます。

**Q. 再生観測や介入をオンにしたのに動かない**
A. 設定画面の **デプロイ前チェック** を実行してください。DB、TAN_tension、Spotify ログインのいずれかが使えないと動きません。backend のウィンドウに `owner lease acquisition failed` が出ている場合は DB に接続できていません。`loop owner lease held elsewhere` が出ている場合は、backend が 2 つ起動しています。

**Q. 別のパソコンからコピーしたプロジェクトで `.venv` がエラーになる**
A. 古い `.venv` フォルダを削除し、`uv sync --extra dev --extra mock-ui` を再実行してください。

**Q. ウィンドウは開いたままにする必要があるか**
A. はい。backend、モック画面、TAN_recommender、ブリッジはいずれも常駐するプロセスで、ウィンドウを閉じると停止します。

---

## 15. 関連ドキュメント

| 内容 | 資料 |
|---|---|
| 現在の機能と API の範囲 | [実装概要](../specifications/current_implementation_jp.md) |
| 設定項目の正本 | [settings.py](../../backend/app/infra/settings.py)、[.env.example](../../backend/.env.example) |
| 再生観測・継続介入の運用 | [運用ガイド](intervention_operation_guide_jp.md) |
| TAN_tension との連携 | [TAN_tension の入力と推薦トリガー条件（英語）](../integrations/tension/TAN_tension_Inputs_and_Recommendation_Trigger_Conditions_en.md) |
| TAN_recommender の構築 | [TAN_recommender デプロイ手順](../../../recommender/docs/operations/deployment.ja.md) |
| API のリクエスト／レスポンス | [docs/contracts/](../contracts/)、起動中の `http://127.0.0.1:18080/docs` |
