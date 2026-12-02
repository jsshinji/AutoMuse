import test from 'node:test';
import assert from 'node:assert/strict';
import { computeSegments, totalSegmentMs } from './segments.mjs';

test('常规曲目（240s）取三段，各 10s', () => {
  const segs = computeSegments(240000);
  assert.equal(segs.length, 3);
  assert.deepEqual(
    segs.map((s) => [s.start_ms, s.end_ms]),
    [
      [35000, 45000],
      [115000, 125000],
      [195000, 205000],
    ],
  );
  assert.equal(totalSegmentMs(segs), 30000);
  assert.ok(segs.every((s) => s.kind === 'normal'));
});

test('片段按时间递增，可用 seek 顺序推进', () => {
  const segs = computeSegments(222586);
  for (let i = 1; i < segs.length; i++) {
    assert.ok(segs[i].start_ms > segs[i - 1].end_ms, '段之间不应重叠');
  }
});

test('段尾不会碰到曲尾（留 tailGuard）', () => {
  const L = 31000; // 5L/6 + 5s = 30833 < L，但接近尾部
  const segs = computeSegments(L);
  assert.ok(segs.every((s) => s.end_ms <= L - 250));
});

test('恰好 30s 走三段分支', () => {
  const segs = computeSegments(30000);
  assert.equal(segs.length, 3);
  assert.equal(segs[0].kind, 'normal');
});

test('不足 30s 退化为单段', () => {
  const segs = computeSegments(29999);
  assert.equal(segs.length, 1);
  assert.equal(segs[0].kind, 'single');
  assert.equal(segs[0].center_ms, 15000);
  assert.equal(segs[0].start_ms, 10000);
  assert.equal(segs[0].end_ms, 20000);
});

test('12s 以下整首播放', () => {
  const segs = computeSegments(12000);
  assert.equal(segs.length, 1);
  assert.equal(segs[0].kind, 'whole');
  assert.equal(segs[0].start_ms, 0);
  assert.equal(segs[0].end_ms, 11750);
});

test('极短曲目（< minSegment + tailGuard）不产生片段', () => {
  assert.deepEqual(computeSegments(900), []);
  assert.deepEqual(computeSegments(1200), []);
});

test('非法时长返回空数组', () => {
  assert.deepEqual(computeSegments(0), []);
  assert.deepEqual(computeSegments(-1), []);
  assert.deepEqual(computeSegments(null), []);
  assert.deepEqual(computeSegments(undefined), []);
  assert.deepEqual(computeSegments(NaN), []);
});

test('centers 可覆盖（四等分的三个内部点）', () => {
  const segs = computeSegments(240000, { centers: [0.25, 0.5, 0.75] });
  assert.deepEqual(
    segs.map((s) => s.center_ms),
    [60000, 120000, 180000],
  );
});

test('halfWidth 可覆盖', () => {
  const segs = computeSegments(240000, { halfWidthMs: 3000 });
  assert.ok(segs.every((s) => s.end_ms - s.start_ms === 6000));
});
