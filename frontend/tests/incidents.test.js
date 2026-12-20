import { test } from 'node:test';
import assert from 'node:assert/strict';
import { incidentReducer as reduce } from '../src/incidents.js';

const start = { active: [], past: [] };
const sample = (battery, now, source = 'demo') => ({ type: 'sample', now, source, drones: [{id:'A', battery}] });
test('one continuous episode, new alert after recovery', () => {
  let state = reduce(start, sample(25, 100));
  state = reduce(state, { type:'ack', id:state.active[0].id, now:110 });
  state = reduce(state, sample(22, 120));
  assert.equal(state.active[0].openedAt, 100);
  assert.equal(state.active[0].acknowledgedAt, 110);
  state = reduce(state, sample(90, 130));
  assert.equal(state.past[0].endedAt, 130);
  state = reduce(state, sample(20, 140));
  assert.equal(state.active[0].acknowledgedAt, null);
});
test('escalation reopens and switching source isolates reports', () => {
  let state = reduce(start, sample(25, 100));
  state = reduce(state, { type:'ack', id:state.active[0].id, now:110 });
  state = reduce(state, sample(12, 120));
  assert.equal(state.active[0].acknowledgedAt, null);
  assert.equal(state.active[0].severity, 'critical');
  assert.deepEqual(reduce(state, sample(99, 130, 'server')).past, []);
});
test('stale packets suppress stale battery and prioritize timeout', () => {
  const state = reduce(start, {source:'server', now: 100, drones: [
    {id:'A', battery: 25}, {id:'B', status:'OFFLINE', battery:1, proximityThreat:true}]});
  assert.deepEqual(state.active.map(x=>x.type), ['offline', 'battery-low']);
});
test('history is bounded', () => {
  let state = start;
  for (let i=1; i<=250; i++) state = reduce(state, sample(i%2 ? 25 : 90, i));
  assert.equal(state.past.length, 100);
  assert.equal(state.past[0].endedAt, 250);
});
