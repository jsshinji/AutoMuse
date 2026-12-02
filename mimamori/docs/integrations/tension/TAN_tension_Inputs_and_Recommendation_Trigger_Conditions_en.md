# TAN_tension Inputs and Recommendation Trigger Conditions

> Scope note (2026-09-27): TAN_tension sensor/algorithm descriptions below are the 2026-07-27 cross-repository snapshot, not a fresh verification of that repository. For the maintained mimamori bridge and intervention suppression behavior, use the [current implementation](../../specifications/current_implementation_jp.md).

Last updated: 2026-07-27

## 1. Purpose

This document summarizes:

1. the current inputs used by `TAN_tension`;
2. how AU and RRI levels are converted into a Fusion level;
3. which TAN_tension snapshots are accepted by the mimamori bridge;
4. when an accepted snapshot can trigger a music recommendation.

The measurement pipeline and the recommendation trigger are separate:

```text
Camera / OpenFace AU07_r ─┐
                          ├─> AU/RRI levels ─> Fusion level 1-5
External RRI CSV ─────────┘
                                      │
                                      ▼
                         TAN_mimamori tension_bridge
                                      │
                                      ▼
                         POST /poc/music/decision
```

## 2. Current TAN_tension Inputs

### 2.1 OpenFace input

In Realtime mode, TAN_tension runs OpenFace against the selected camera.

The currently selected `tension` matrix profile uses only:

```text
AU07_r
```

Configuration:

```text
TAN_tension/config/matrix_profiles/tension.json
```

The current AU classification table is:

| OpenFace `AU07_r` | AU level |
|---:|---:|
| 0.0 to 1.0 | 1 |
| greater than 1.0 to 1.5 | 2 |
| greater than 1.5 to 2.0 | 3 |
| greater than 2.0 to 2.5 | 4 |
| greater than 2.5 to 5.0 | 5 |

An AU result is exposed as valid through the v1 API only when all of the
following conditions are true:

```text
OpenFace success == 1
confidence >= 0.8
AU source age <= stale_after_sec
AU level is between 1 and 5
```

The current `stale_after_sec` value is 15 seconds.

### 2.2 RRI input

The startup script first tries to read:

```text
C:\RriAnalysis\csv\result\RriAnalysisResult.csv
```

If that file does not exist, it falls back to:

```text
TAN_tension\data\rri.csv
```

The current startup configuration sets:

```text
EMOTION=tensionace
```

Therefore, the primary RRI source field is:

```text
TensionAce Level
```

The current RRI level calculation is:

```text
RRI level = int(round(TensionAce Level))
RRI level is then clamped to 0 through 5
```

Internal level `0` represents an unavailable or invalid level. It is exposed
through the v1 API as `null`, not as a valid level.

An RRI result is valid only when:

```text
a source timestamp exists
source_status is neither "setup" nor "no_data"
the selected RRI value exists
the RRI level exists
RRI source age <= stale_after_sec
```

## 3. Fusion Calculation

Fusion is calculated from:

```text
AU level + RRI level -> Fusion level
```

The current lookup table is:

| AU \ RRI | 1 | 2 | 3 | 4 | 5 |
|---:|---:|---:|---:|---:|---:|
| 1 | 1 | 1 | 2 | 3 | 4 |
| 2 | 1 | 2 | 2 | 3 | 4 |
| 3 | 2 | 2 | 3 | 4 | 4 |
| 4 | 3 | 3 | 4 | 4 | 5 |
| 5 | 3 | 4 | 4 | 5 | 5 |

Configuration:

```text
TAN_tension/config/fusion_table.json
```

Examples:

- AU 1 and RRI 1 produce Fusion 1.
- AU 3 and RRI 4 produce Fusion 4.
- AU 4 and RRI 3 produce Fusion 4.
- AU 4 and RRI 5 produce Fusion 5.
- AU 5 and RRI 4 produce Fusion 5.

Fusion is valid only when both AU and RRI are valid and the calculated Fusion
level is between 1 and 5.

If either input is invalid:

```text
measurement.fusion.level = null
quality.fusion.valid = false
```

TAN_tension does not convert Fusion into a mimamori stress score. That mapping
is owned by the mimamori-side configuration.

## 4. Snapshot Eligibility in the mimamori Bridge

Before applying any pressure trigger, the bridge requires all of the following:

```text
schema_version == "1.0"
source == "TAN_tension"
mode == "realtime"
measurement_status == "valid"
is_live == true
running == true
quality.fusion.valid == true
measurement.fusion.level is not null
freshness is within the accepted age limit
(session_id, sequence) identifies a new snapshot
```

The effective freshness limit is:

```text
min(TAN_tension freshness.stale_after_sec, mimamori local maximum age)
```

Both values currently default to 15 seconds.

The bridge rejects or skips:

- Analysis snapshots;
- `not_started`, `waiting`, `degraded`, `stale`, or `stopped` states;
- invalid or `null` Fusion;
- stale measurements;
- duplicate sequence numbers;
- out-of-order sequence numbers;
- snapshots that do not conform to the frozen v1 schema.

## 5. Current Fusion-to-Stress Mapping

The current local mimamori driver-context file contains:

| Fusion level | `stress.score` |
|---:|---:|
| 1 | 0.00 |
| 2 | 0.25 |
| 3 | 0.50 |
| 4 | 0.75 |
| 5 | 1.00 |

Configuration:

```text
backend/config/tension_driver_context.json
```

However, the current trigger policy still contains:

```json
{
  "enter_fusion_level": null,
  "exit_fusion_level": null,
  "consecutive_samples": 2,
  "cooldown_sec": 60,
  "emit_on_startup_high": false,
  "emit_on_escalation": true
}
```

Therefore, the current effective behavior is:

```text
No Fusion level can trigger a recommendation.
```

Dry-run processing reports:

```text
trigger=trigger_not_configured
```

Send mode also refuses to start until both entry and exit levels are set.

In addition, actual network sending requires:

```text
TENSION_BRIDGE_ENABLED=true
and the explicit --send command-line option
```

## 6. Example Trigger Policy

The following is a technically valid example, but it must not be treated as a
final business or algorithm decision without approval:

```json
{
  "enter_fusion_level": 4,
  "exit_fusion_level": 2,
  "consecutive_samples": 2,
  "cooldown_sec": 60,
  "emit_on_startup_high": false,
  "emit_on_escalation": true
}
```

With this example, one recommendation trigger requires:

1. the bridge is running in enabled `--send` mode;
2. the snapshot passes all Realtime, status, quality, freshness, and schema
   gates;
3. `(session_id, sequence)` is new;
4. two consecutive new snapshots have Fusion 4 or 5;
5. the trigger is not blocked by the 60-second cooldown;
6. the snapshot is not the startup or new-session baseline.

Example:

```text
new sequence N:     Fusion >= 4
new sequence N + 1: Fusion >= 4
                    |
                    +--> emit one stress_high Decision event
```

Repeated polling of the same sequence does not count as multiple samples.
TAN_tension must publish two distinct source updates and sequence numbers.

## 7. Startup Baseline

The first snapshot observed after bridge startup is treated as a baseline.
The first snapshot of every new TAN_tension session is also a baseline.

Because the current configuration uses:

```text
emit_on_startup_high = false
```

starting the bridge while Fusion is already 4 or 5 does not immediately emit a
recommendation.

The recommended test sequence is:

```text
start the bridge while Fusion is 1 or 2
establish the low-pressure baseline
produce two new Fusion 4 or 5 snapshots
observe one recommendation trigger
```

## 8. Hysteresis and Recovery

With the example entry level 4 and exit level 2:

- Fusion 4 or 5 is the high-pressure region.
- Fusion 3 is the hysteresis hold region.
- Fusion 1 or 2 is the recovery region.

Recovery requires two consecutive new snapshots at or below Fusion 2:

```text
new snapshot: Fusion <= 2
new snapshot: Fusion <= 2
              |
              +--> recovered
```

After recovery, a later pair of Fusion 4 or 5 snapshots can create a new entry
event.

Fusion 3 does not recover the state and does not create another recommendation.

## 9. Cooldown and Escalation

After an entry event, another trigger attempt is blocked for the configured
cooldown period, currently 60 seconds.

If:

```text
emit_on_escalation = true
```

and an already-high state rises from Fusion 4 to Fusion 5, one escalation event
may be emitted after cooldown.

The higher Fusion level must still be present when the escalation becomes
eligible. If the level drops from 5 back to 4 during cooldown, the pending
Fusion 5 escalation is cancelled.

## 10. Decision Request and Recommendation Result

When the bridge emits an event, it builds a request with:

```text
event_type = stress_high
current_state.stress.score = configured Fusion mapping
current_state.emotion.label = anxious
execution_mode = recommend_only
autoplay_allowed = false
```

The current mimamori RuleEngine selects `calm_down` when either:

```text
stress.score >= 0.6
or emotion.label == "anxious"
```

With the current Fusion mapping:

- Fusion 4 maps to stress 0.75.
- Fusion 5 maps to stress 1.00.

Therefore, an event triggered at Fusion 4 or 5 currently produces:

```text
target_effect = calm_down
recommendations are returned
automatic playback remains disabled
```

## 11. Current Operational Summary

| Item | Current value |
|---|---|
| OpenFace input | `AU07_r` |
| RRI input | `TensionAce Level` |
| AU validity confidence | at least 0.8 |
| Fusion calculation | AU/RRI 5x5 lookup table |
| Valid level range | integer 1 through 5 |
| Stale limit | 15 seconds |
| Fusion-to-stress mapping | configured |
| Entry Fusion level | not configured |
| Exit Fusion level | not configured |
| Consecutive samples | 2 |
| Cooldown | 60 seconds |
| Emit startup-high event | no |
| Emit escalation event | yes |
| Bridge enabled by default | no |
| Can currently trigger recommendations | **no** |
| Decision execution mode | `recommend_only` |
| Automatic playback | disabled |

## 12. Required Next Decision

Before enabling real recommendation events, the TAN_tension algorithm owner and
the mimamori product or integration owner must approve:

1. the meaning of Fusion levels 1 through 5;
2. the final Fusion-to-stress mapping;
3. the entry Fusion level;
4. the exit Fusion level;
5. the consecutive-sample requirement;
6. the cooldown and escalation behavior.

With the current stress mapping, entry level 3 is not accepted by send-mode
validation because Fusion 3 maps to 0.50, below the existing high-stress
boundary of 0.60. Entry level 4 or 5 satisfies that validation rule.
