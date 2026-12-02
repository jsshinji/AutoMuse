# 現行のデータベースとマイグレーションの説明

確認日：2026-09-27。[Alembic のマイグレーションディレクトリ](../../backend/migrations/versions/)と [repositories](../../backend/app/infra/repositories/) に基づいており、実際のデータベースには接続していません。実際のデプロイのバージョンは `alembic current` で確認してください。

## マイグレーションチェーン

```text
20260812_initial_schema
  -> 20260901_intervention_loop
  -> 20260902_loop_owner_lease
  -> 20260903_intervention_device
  -> 20260904_intervention_candidate
  -> 20260905_playback_link
  -> 20260906_candidate_source (head)
```

`20260905_playback_link` は revision ID で、対応するファイル名は `20260905_playback_intervention_link.py` です。ファイル名をそのままバージョン番号として扱ってはいけません。

## 現行のテーブル

| テーブル | 用途 | 作成したマイグレーション |
|---|---|---|
| `music_recommendation_snapshot` | 決定レスポンスと trace のスナップショット | initial |
| `music_recommendation_item` | 推薦の明細と順位 | initial |
| `music_feedback_event` | `/observation/ingest` の行動フィードバック | initial |
| `music_playback_session` | 楽曲の再生ごとのセッション。後から intervention/attempt との紐付けを追加 | initial |
| `music_playback_tension_sample` | Fusion のサンプル | initial |
| `music_playback_outcome` | 観測結果と送信リトライの状態 | initial |
| `music_intervention_session` | 介入の状態、目標、予算、元の推薦リクエストの metadata | intervention_loop |
| `music_intervention_transition` | 状態遷移と評価の監査 | intervention_loop |
| `music_loop_owner_lease` | バックグラウンドループの唯一の保持者 | loop_owner_lease |
| `music_intervention_candidate` | 候補キュー、取得状況、バッチの source | intervention_candidate |
| `alembic_version` | Alembic の現在のバージョン（業務テーブルではない） | Alembic が管理 |

10 個のアプリケーションテーブル以外の `music_track_effect_event`、効果の集計、ユーザーモデル、Spotify 認可の永続化は外部の recommender に属しており、mimamori のデータベースに対してそれらのクエリを実行することはできません。初期の `music_user_tag_profile`、`music_spotify_token`、Route A/CF テーブルは現行のマイグレーションチェーンに含まれていません。

## 運用上の制約

`backend` ディレクトリで実行します：

```powershell
uv run alembic current
uv run alembic heads
uv run alembic upgrade head
```

8 月 12 日のマイグレーションは、空のデータベースを起点とする形に圧縮済みです。データベースに、圧縮前の、コード上にはもう存在しない revision が記録されている場合は、そのままアップグレードすることはできず、`stamp head` で完了したように見せかけることもしてはいけません。元のデータベースとバックアップを保持し、新しいデータベースでマイグレーションとデータ移行の方針を検証してください。今回のドキュメント整理ではデータベースの変更は行っていません。
