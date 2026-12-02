# スマートコックピット EOS
# Music Mood Regulation PoC 最小データ構造仕様

## 1. 目的

本仕様は、スマートコックピットにおいて「ユーザー情報」と「外部情報」を AI Agent に渡し、音楽推薦によって車内の雰囲気を調整する PoC を最短で検証するための最小データ構造を定義する。

PoC の主目的は、以下の閉ループが成立するかを素早く検証することである。

- ドライバー状態を取得する
- AI Agent が状態に応じた調整目標を判断する
- 音楽推薦を返す
- 推薦後の状態変化を観測する

本仕様では、元の EOS コンテキスト仕様から以下を意図的に削減する。

- Open/Close の完全分離実装
- マルチオキュパント管理
- 長期履歴の厳密管理
- V2X や詳細な車両診断
- 高度な privacy policy の属性単位制御

## 2. 設計方針

PoC では、AI Agent の判断に最低限必要な情報だけを扱う。

- `user_profile`: 何を好むか
- `current_state`: 今どういう状態か
- `driving_context`: 今の運転負荷はどうか
- `environment`: 外部条件として何を考慮すべきか
- `agent_output`: 何を目的に、どの音楽を、なぜ勧めるか

## 3. 最小システム構造

```text
Sensors / App Input
  -> MinimalContext
  -> AI Agent
  -> MusicRecommendation
  -> Player / HMI
  -> Observation
```

## 4. 入力データ構造

```json
{
  "context_id": "string",
  "timestamp_utc": "string",
  "intent": "music_mood_regulation",
  "user_profile": {
    "driver_id": "string",
    "age_band": "string",
    "music_preferences": {
      "preferred_genres": ["string"],
      "disliked_genres": ["string"],
      "familiar_artists": ["string"]
    },
    "driving_preferences": {
      "prefers_calm_voice": true,
      "music_during_highway": true
    }
  },
  "current_state": {
    "emotion": {
      "label": "string",
      "score": 0.0
    },
    "fatigue": {
      "score": 0.0
    },
    "stress": {
      "score": 0.0
    },
    "vitals": {
      "heart_rate_bpm": 0
    }
  },
  "driving_context": {
    "road_type": "string",
    "speed_kmh": 0,
    "traffic_density": "string",
    "continuous_drive_min": 0
  },
  "environment": {
    "weather": "string",
    "local_time": "string",
    "cabin_mode": "string"
  }
}
```

### 4.1 Top-Level Fields

| Field | Type | Description |
|---|---|---|
| `context_id` | string | 1 回の判断要求を識別する ID。 |
| `timestamp_utc` | string | コンテキスト作成時刻。 |
| `intent` | string | PoC では固定値 `music_mood_regulation`。 |
| `user_profile` | object | 音楽推薦に必要な最小ユーザー属性。 |
| `current_state` | object | 現在の感情・疲労・ストレス・簡易バイタル。 |
| `driving_context` | object | 現在の走行シーン。 |
| `environment` | object | 外部環境と車内モード。 |

### 4.2 user_profile

| Field | Type | Description |
|---|---|---|
| `driver_id` | string | ドライバー識別子。PoC では仮 ID でよい。 |
| `age_band` | string | 年齢帯。例: `30-39`。 |
| `music_preferences.preferred_genres` | string[] | 好みのジャンル。 |
| `music_preferences.disliked_genres` | string[] | 避けたいジャンル。 |
| `music_preferences.familiar_artists` | string[] | 馴染みのあるアーティスト。 |
| `driving_preferences.prefers_calm_voice` | boolean | 落ち着いた介入トーンを好むか。 |
| `driving_preferences.music_during_highway` | boolean | 高速走行中の音楽再生を許容するか。 |

### 4.3 current_state

| Field | Type | Description |
|---|---|---|
| `emotion.label` | string | 例: `calm`, `anxious`, `drowsy`, `irritated`。 |
| `emotion.score` | number | 感情ラベルの強さ。0.0-1.0。 |
| `fatigue.score` | number | 疲労度。0.0-1.0。 |
| `stress.score` | number | 緊張・ストレス度。0.0-1.0。 |
| `vitals.heart_rate_bpm` | number | 心拍数の簡易値。 |

### 4.4 driving_context

| Field | Type | Description |
|---|---|---|
| `road_type` | string | 例: `highway`, `urban`, `local`。 |
| `speed_kmh` | number | 現在速度。 |
| `traffic_density` | string | 例: `low`, `moderate`, `high`。 |
| `continuous_drive_min` | number | 連続運転時間。 |

### 4.5 environment

| Field | Type | Description |
|---|---|---|
| `weather` | string | 例: `clear`, `rain`, `light_rain`, `snow`。 |
| `local_time` | string | ローカル時刻。例: `19:20`。 |
| `cabin_mode` | string | 例: `normal`, `quiet`, `focus`。 |

## 5. Agent 出力データ構造

```json
{
  "context_id": "string",
  "decision": {
    "target_effect": "string",
    "reason": ["string"],
    "confidence": 0.0
  },
  "music_strategy": {
    "tempo_bpm_range": [0, 0],
    "energy_level": "string",
    "valence": "string",
    "genre_bias": ["string"],
    "avoid": ["string"]
  },
  "recommendations": [
    {
      "track_id": "string",
      "title": "string",
      "artist": "string",
      "why": "string"
    }
  ],
  "ui_action": {
    "message": "string",
    "autoplay": true
  }
}
```

### 5.1 decision

| Field | Type | Description |
|---|---|---|
| `target_effect` | string | 調整目標。PoC では `calm_down` または `refresh_up` を推奨。 |
| `reason` | string[] | 判断根拠の短い列挙。 |
| `confidence` | number | 推薦判断の確信度。0.0-1.0。 |

### 5.2 music_strategy

| Field | Type | Description |
|---|---|---|
| `tempo_bpm_range` | number[] | 推奨 BPM 範囲。 |
| `energy_level` | string | 例: `low`, `medium`, `high`。 |
| `valence` | string | 例: `positive`, `neutral`。 |
| `genre_bias` | string[] | 優先したいジャンル。 |
| `avoid` | string[] | 避けるべきジャンルや刺激方向。 |

### 5.3 recommendations

| Field | Type | Description |
|---|---|---|
| `track_id` | string | 楽曲識別子。外部音楽サービス ID でも仮 ID でも可。 |
| `title` | string | 曲名。 |
| `artist` | string | アーティスト名。 |
| `why` | string | 推薦理由。 |

### 5.4 ui_action

| Field | Type | Description |
|---|---|---|
| `message` | string | HMI 表示メッセージ。 |
| `autoplay` | boolean | 自動再生の有無。 |

## 6. 推奨する最小判断ロジック

PoC では目標状態を 2 種類に限定すると実装が安定する。

| target_effect | 想定状態 | 推奨方針 |
|---|---|---|
| `calm_down` | 緊張、不安、苛立ち、心拍上昇 | 低 BPM、低刺激、馴染みのある曲を優先 |
| `refresh_up` | 疲労、眠気、長時間運転 | 中 BPM、明瞭なリズム、過刺激を避けた覚醒寄与 |

簡易ルール例:

- `stress.score >= 0.6` または `emotion.label == "anxious"` のとき `calm_down`
- `fatigue.score >= 0.6` または `continuous_drive_min >= 90` のとき `refresh_up`
- `road_type == "highway"` かつ `weather != "clear"` の場合は刺激の強い曲を避ける

## 7. 入力サンプル

```json
{
  "context_id": "ctx-20260419-0001",
  "timestamp_utc": "2026-04-19T10:15:00Z",
  "intent": "music_mood_regulation",
  "user_profile": {
    "driver_id": "driver_001",
    "age_band": "30-39",
    "music_preferences": {
      "preferred_genres": ["jazz", "lofi", "pop"],
      "disliked_genres": ["hard_metal"],
      "familiar_artists": ["artist_a", "artist_b"]
    },
    "driving_preferences": {
      "prefers_calm_voice": true,
      "music_during_highway": true
    }
  },
  "current_state": {
    "emotion": {
      "label": "anxious",
      "score": 0.72
    },
    "fatigue": {
      "score": 0.31
    },
    "stress": {
      "score": 0.68
    },
    "vitals": {
      "heart_rate_bpm": 92
    }
  },
  "driving_context": {
    "road_type": "highway",
    "speed_kmh": 96,
    "traffic_density": "moderate",
    "continuous_drive_min": 85
  },
  "environment": {
    "weather": "light_rain",
    "local_time": "19:20",
    "cabin_mode": "normal"
  }
}
```

## 8. 出力サンプル

```json
{
  "context_id": "ctx-20260419-0001",
  "decision": {
    "target_effect": "calm_down",
    "reason": [
      "emotion.anxious score is high",
      "stress score is elevated",
      "highway plus rain requires non-intrusive intervention"
    ],
    "confidence": 0.84
  },
  "music_strategy": {
    "tempo_bpm_range": [60, 85],
    "energy_level": "low",
    "valence": "positive",
    "genre_bias": ["jazz", "lofi"],
    "avoid": ["hard_metal", "high_arousal_edm"]
  },
  "recommendations": [
    {
      "track_id": "track_001",
      "title": "Evening Drive",
      "artist": "artist_a",
      "why": "low tempo and familiar style to reduce tension"
    },
    {
      "track_id": "track_002",
      "title": "Soft Rain",
      "artist": "artist_c",
      "why": "stable rhythm and low cognitive load"
    }
  ],
  "ui_action": {
    "message": "切り替え先の音楽は、運転負荷を上げずに緊張を和らげることを目的とする",
    "autoplay": true
  }
}
```

## 9. PoC 範囲外

以下は PoC の最小構成からは外す。

- 長期ベースラインと個人適応モデル
- 同乗者コンテキスト
- 詳細な車両状態と V2X
- 生体 raw データや attachment 管理
- 厳密な Open/Close 自動マスキング
- ハードリアルタイム安全制御との統合

## 10. 実装メモ

- まずは JSON で十分であり、JSON Schema で必須フィールドだけ縛るのが妥当。
- `emotion`, `fatigue`, `stress` は実測値でも擬似生成値でもよい。PoC では入力品質より推薦ロジック検証を優先する。
- 楽曲そのものを返せない場合は、`music_strategy` のみ返し、プレイリスト生成は別サービスに委譲してよい。
- 評価指標は「推薦受容率」「推薦後の心拍/感情スコア変化」「運転継続性」の 3 つ程度に絞るとよい。

---
作成日: 2026-04-19
対象: Music Mood Regulation PoC
