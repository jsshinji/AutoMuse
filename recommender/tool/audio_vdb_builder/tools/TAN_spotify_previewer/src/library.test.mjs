import test from 'node:test';
import assert from 'node:assert/strict';
import { mergeTracks, countTracks, completedFromEvents, parseJsonl, isPending, SCHEMA } from './library.mjs';

const T0 = '2026-09-01T00:00:00.000Z';
const T1 = '2026-09-10T00:00:00.000Z';

const track = (id, extra = {}) => ({
  id,
  uri: `spotify:track:${id}`,
  name: `song ${id}`,
  duration_ms: 240000,
  playlist_id: 'pl1',
  segments: [{ start_ms: 35000, end_ms: 45000 }],
  ...extra,
});

const library = (tracks) => ({ schema: SCHEMA, generated_at: T0, tracks });
const seen = (at = T0) => ({ first_seen_at: at, last_seen_at: at });
const ids = (tracks) => tracks.map((t) => t.id);

test('首次抓取：全部记为新增，带 first_seen_at', () => {
  const { tracks, diff } = mergeTracks(null, [track('a'), track('b')], { now: T1 });
  assert.deepEqual(diff, { added: ['a', 'b'], removed: [], restored: [] });
  assert.deepEqual(tracks[0].sync, seen(T1));
  assert.ok(tracks.every(isPending));
});

test('新增曲目追加到末尾，已有曲目位置不变', () => {
  const prev = library([track('a', { sync: seen() }), track('b', { sync: seen() })]);
  const { tracks, diff } = mergeTracks(prev, [track('c'), track('b'), track('a')], { now: T1 });
  assert.deepEqual(ids(tracks), ['a', 'b', 'c']);
  assert.deepEqual(diff.added, ['c']);
  assert.equal(tracks[0].sync.first_seen_at, T0);
  assert.equal(tracks[0].sync.last_seen_at, T1);
});

test('从歌单移除的曲目原样保留，只打 removed_at 标记', () => {
  const old = track('a', { sync: seen(), collected_at: T0, name: '原名' });
  const { tracks, diff } = mergeTracks(library([old, track('b', { sync: seen() })]), [track('b')], { now: T1 });

  assert.deepEqual(ids(tracks), ['a', 'b']);
  assert.deepEqual(diff.removed, ['a']);
  const { sync, ...data } = tracks[0];
  const { sync: _, ...oldData } = old;
  assert.deepEqual(data, oldData, '曲目数据一个字段都不能变');
  assert.equal(sync.removed_at, T1);
  assert.equal(sync.last_seen_at, T0, 'last_seen_at 停在最后一次见到它的时候');
  assert.equal(isPending(tracks[0]), false);
});

test('已移除的曲目再次同步时不重复计入 removed', () => {
  const prev = library([track('a', { sync: { ...seen(), removed_at: T0 } })]);
  const { tracks, diff } = mergeTracks(prev, [], { now: T1 });
  assert.deepEqual(diff.removed, []);
  assert.equal(tracks[0].sync.removed_at, T0);
});

test('移除后又加回歌单：计为 restored，清掉 removed_at', () => {
  const prev = library([track('a', { sync: { ...seen(), removed_at: T0 } })]);
  const { tracks, diff } = mergeTracks(prev, [track('a')], { now: T1 });
  assert.deepEqual(diff.restored, ['a']);
  assert.deepEqual(diff.added, []);
  assert.equal(tracks[0].sync.removed_at, undefined);
  assert.ok(isPending(tracks[0]));
});

test('已采集的曲目冻结：新元数据与片段不覆盖它', () => {
  const prev = library([track('a', { sync: seen(), collected_at: T0 })]);
  const fresh = track('a', { name: '新名字', segments: [{ start_ms: 1, end_ms: 2 }] });
  const { tracks } = mergeTracks(prev, [fresh], { now: T1 });
  assert.equal(tracks[0].name, 'song a');
  assert.deepEqual(tracks[0].segments, [{ start_ms: 35000, end_ms: 45000 }]);
  assert.equal(tracks[0].collected_at, T0);
});

test('未采集的曲目跟随最新元数据，但保留 sync 历史', () => {
  const prev = library([track('a', { sync: seen() })]);
  const { tracks } = mergeTracks(prev, [track('a', { name: '新名字' })], { now: T1 });
  assert.equal(tracks[0].name, '新名字');
  assert.equal(tracks[0].sync.first_seen_at, T0);
});

test('歌单抓取失败时，其中的曲目不判为移除', () => {
  const prev = library([track('a', { sync: seen(), playlist_id: 'broken' }), track('b', { sync: seen() })]);
  const { tracks, diff } = mergeTracks(prev, [], { now: T1, failedPlaylistIds: new Set(['broken']) });
  assert.deepEqual(diff.removed, ['b']);
  assert.equal(tracks[0].sync.removed_at, undefined);
});

test('旧版曲库（无 schema、无 sync）迁移：以 generated_at 为首见时间，按日志补登', () => {
  const prev = { generated_at: T0, tracks: [track('a'), track('b')] };
  const backfill = new Map([['a', { at: '2026-09-05T00:00:00.000Z', session: 's1' }]]);
  const { tracks, diff } = mergeTracks(prev, [track('a'), track('b')], { now: T1, backfill });
  assert.deepEqual(diff, { added: [], removed: [], restored: [] }, '迁移不应把老曲目当新增');
  assert.equal(tracks[0].sync.first_seen_at, T0);
  assert.equal(tracks[0].collected_at, '2026-09-05T00:00:00.000Z');
  assert.equal(tracks[0].collected_session, 's1');
  assert.equal(tracks[1].collected_at, undefined);
});

test('补登不覆盖已有的采集时间', () => {
  const prev = library([track('a', { sync: seen(), collected_at: T0, collected_session: 'first' })]);
  const backfill = new Map([['a', { at: T1, session: 'later' }]]);
  const { tracks } = mergeTracks(prev, [track('a')], { now: T1, backfill });
  assert.equal(tracks[0].collected_session, 'first');
});

test('countTracks', () => {
  const tracks = [
    track('a', { collected_at: T0 }),
    track('b'),
    track('c', { sync: { removed_at: T1 } }),
    track('d', { sync: { removed_at: T1 }, collected_at: T0 }),
  ];
  assert.deepEqual(countTracks(tracks), { total: 4, in_source: 2, removed: 2, collected: 2, pending: 1 });
});

// ---------------------------------------------------------------- 采集判据

const play = (session, index, id, segOutcomes, trackOutcome = 'completed', ts = T1) => [
  { event: 'track_start', session, index, track_id: id, segments: segOutcomes.map(() => [0, 1]) },
  ...segOutcomes.map((outcome, s) => ({ event: 'segment_end', session, index, track_id: id, segment_index: s, outcome })),
  { event: 'track_end', session, index, track_id: id, outcome: trackOutcome, ts },
];

test('全部片段 ok 且 completed 才算采集完成', () => {
  const done = completedFromEvents(play('s', 0, 'a', ['ok', 'ok', 'ok']));
  assert.deepEqual([...done.keys()], ['a']);
  assert.deepEqual(done.get('a'), { at: T1, session: 's' });
});

test('任一片段超时 / 被打断都不算', () => {
  assert.equal(completedFromEvents(play('s', 0, 'a', ['ok', 'timeout', 'ok'])).size, 0);
  assert.equal(completedFromEvents(play('s', 0, 'a', ['ok', 'interrupted'], 'interrupted')).size, 0);
});

test('片段数不足（播到一半日志断了）不算', () => {
  const events = play('s', 0, 'a', ['ok', 'ok', 'ok']);
  events.splice(2, 1); // 丢掉一条 segment_end
  assert.equal(completedFromEvents(events).size, 0);
});

test('没有 track_start 的孤立 track_end 不算', () => {
  assert.equal(completedFromEvents([{ event: 'track_end', session: 's', index: 0, track_id: 'a', outcome: 'completed' }]).size, 0);
});

test('多次完整采集取最早一次；失败的那次不影响', () => {
  const events = [
    ...play('s1', 0, 'a', ['ok', 'timeout']),
    ...play('s2', 3, 'a', ['ok', 'ok'], 'completed', '2026-09-11T00:00:00.000Z'),
    ...play('s3', 0, 'a', ['ok', 'ok'], 'completed', '2026-09-12T00:00:00.000Z'),
  ];
  assert.deepEqual(completedFromEvents(events).get('a'), { at: '2026-09-11T00:00:00.000Z', session: 's2' });
});

test('parseJsonl 跳过半截行', () => {
  assert.deepEqual(parseJsonl('{"a":1}\n{"b":\n\n{"c":3}\n'), [{ a: 1 }, { c: 3 }]);
});
