# 再生観測と継続介入の運用ガイド

確認日：2026-10-14。`e7e69db` に対応。まず[操作ガイド](operation_guide_jp.md)の第 2 節と第 7 節に従って依存関係をインストールし、データベースをマイグレーションしてから、外部の推薦サービス、TAN_tension、Spotify の再生デバイスを確認してください。設定エディタ（`backend/settings_ui_start.bat`）の「デプロイ前チェック」を使うと、データベースが最新までマイグレーション済みか、TAN_recommender と TAN_tension が応答するか、driver が Spotify にログイン済みか、driver context ファイルが有効かを一度に確認できます。このチェックは確認するだけで何も変更しません。再生デバイスは別途確認が必要です。初めてコードを読む場合は[現行実装の説明](../specifications/current_implementation_jp.md)を参照してください。

## 1. 運用モードの選択

下表のスイッチはいずれもプロセスの環境変数または `backend/.env` の設定です。変更後はサービスを再起動してください。以下の例はすべて、データベース、TAN_tension のスナップショット、Spotify の再生が利用可能であることを前提とします。

| モード | PLAYBACK_OBSERVATION_ENABLED | INTERVENTION_LOOP_ENABLED | INTERVENTION_EXECUTE_ENABLED | INTERVENTION_RERECOMMEND_ENABLED |
|---|---|---|---|---|
| 基本デモ（既定） | false | false | false | false |
| 再生観測のみ | true | false | false | false |
| Phase A shadow | true | true | false | false |
| Phase B 固定キューで実行 | true | true | true | false |
| Phase C 実行＋候補の再推薦 | true | true | true | true |

設定エディタ（`backend/settings_ui_start.bat`、`http://127.0.0.1:17861`）の「運用モードのプリセット」でも、この 4 つのスイッチを一括で設定できます。エディタは backend と同じ規則で検証し、後述の「起動はするが動作しない」組み合わせには警告を出しますが、プロセスの再起動は行いません。エディタが変更するのは `.env` だけです。`$env:` で設定したプロセス環境変数は `.env` より優先されるため、エディタは自身の環境に存在する上書きを表示します。

`OBSERVATION_FORWARD_ENABLED` は outcome の送信を独立して制御し、既定は false です。`AUTO_OBSERVATION_ENABLED` はブラウザの行動フィードバックだけを制御します。どちらも介入のスイッチではありません。`INTERVENTION_OBSERVE_TAKEOVER` は、設計で求められているレビューが完了するまで false のままにしてください。

**依存関係の実際の実装**：Settings がエラーにするのは `EXECUTE=true` かつ `LOOP=false` の場合だけです。`LOOP=true` でも観測がオフなら、lifespan は警告をログに出すだけでループを起動しません。RERECOMMEND だけをオンにしても再推薦器は起動しません。再推薦器は実行器の生成時にしか組み込まれないためです。設定が誤っていてもプロセスは起動できるので、起動したことを機能が動いていることと取り違えないでください。

## 2. 起動と確認

`backend` ディレクトリで、shadow の例：

```powershell
$env:PLAYBACK_OBSERVATION_ENABLED = "true"
$env:INTERVENTION_LOOP_ENABLED = "true"
$env:INTERVENTION_EXECUTE_ENABLED = "false"
$env:INTERVENTION_RERECOMMEND_ENABLED = "false"
uv run uvicorn app.main:app --host 127.0.0.1 --port 18080
```

観測・介入の実行時はシングル worker とし、`--reload` を付けません。`backend_start.bat`（`uv run uvicorn app.main:app --port 18080`）はまさにシングル worker・reload なしなので、そのまま使えます。ここに `--reload` や `--workers` を追加しないでください。観測がオンのとき、設定エディタのデプロイ前チェックはこれをエラーとして報告します。状態と冪等性の一部はプロセス内に残っており、owner lease があっても active-active 構成に対応しているわけではありません。

```powershell
Invoke-RestMethod http://127.0.0.1:18080/poc/music/playback/observation/status
Invoke-RestMethod 'http://127.0.0.1:18080/poc/music/intervention/active?driver_id=driver_001'
Invoke-RestMethod 'http://127.0.0.1:18080/poc/music/intervention/metrics?window_hours=24'
```

- `enabled` は設定を、`running` は観測ループが実際に起動していることを表します。`owner`、`last_error`、`forward_backlog` も確認してください。
- `enabled=true, running=false, owner.held=false` は standby の場合もあれば、lease や DB の問題の場合もあります。owner の状態とログを合わせて判断してください。
- active=false は機能の故障を意味しません。介入可能な目標、推薦候補、適切なトリガー・再生条件がそろう必要があります。
- ポート、`API_PREFIX`、driver ID が異なる場合は URL も合わせて変更してください。過去の受け入れテストで使った 15432 などは、その回の環境に固有の値です。

## 3. 実行・フォールバック・停止

Phase B/C は実際に再生を制御します。再推薦の予算は既定で `INTERVENTION_RERECOMMEND_TIMEOUT_MS=10000` です。予算を増やして遅延を隠すべきではありません。失敗時はローカルキューを使い続け、キューと試行の予算を使い切るとステートマシンに従って終了します。理由は transitions で確認してください。

固定キューに戻すときは RERECOMMEND をオフにします。shadow に戻すときは EXECUTE と RERECOMMEND を両方オフにします。完全に停止するときは上記 4 つのスイッチと `OBSERVATION_FORWARD_ENABLED` をオフにし、プロセスを再起動します。データベースのマイグレーションをロールバックする必要はありません。再起動すると未完了の状態は終了または復旧処理されるため、受け入れテストの中断として必ず記録し、再起動前後のデータを中断のない 1 回の実行として扱わないでください。

データを変更しないオフラインのステートマシン再生（実際の再生による受け入れテストではありません）：

```powershell
uv run python -m tools.intervention_replay --repeats 7 --verbose
```

Phase A/B/C の受け入れ状況と、実環境で残っている作業は[現行実装の説明](../specifications/current_implementation_jp.md)にまとめています。
