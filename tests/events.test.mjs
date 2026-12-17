import test from 'node:test';
import assert from 'node:assert/strict';
import {align,displayTime,eventMarkers} from '../frontend/src/events.js';

const bars=['2026-12-10','2026-12-11','2026-12-14'].map(date=>({date}));
const item={source:'巨潮资讯网',security_id:'CN_A:SSE:600519',time_precision:'millisecond'};
const make=published_at=>({...item,published_at});
test('pre-open, intraday, after close, midnight, weekend, no later session',()=>{
  const input=['2026-12-11T01:29:00Z','2026-12-11T01:30:00Z','2026-12-11T10:00:00Z',
    '2026-12-10T16:00:00Z','2026-12-12T01:30:00Z','2026-12-14T09:00:00Z'].map(make);
  assert.equal(displayTime(input[3]),'2026-12-11（仅日期）');
  const dates=align(input,bars,item.security_id);
  assert.equal(dates.find(e=>e.item===input[0]).anchor,'2026-12-11');
  assert.equal(dates.find(e=>e.item===input[5]).anchor,null);
  assert.deepEqual(eventMarkers(dates).map(e=>e.text),['公告','公告 4']);
});
test('wrong stock, unknown time and pre-history',()=>{
  const input=[make(null),make('2020-01-01T00:00:00Z'),{...item,security_id:'HK:HKEX:00700'}];
  assert.deepEqual(align(input,bars,item.security_id).map(e=>e.anchor),[null,null]);
});
