import assert from 'node:assert/strict';
import test from 'node:test';
import {cells, nextTarget, progress as translated} from '../static/guide.mjs';
import room_ from '../static/i18n/room.js';

const fill = (text, params = {}) => text.replace(/\{(\w+)\}/g, (all, k) => k in params ? String(params[k]) : all);
const t = (key, params) => fill(room_.en[key] ?? key, params);
const progress = (state, selected) => translated(state, selected, t);

const aps = [{id: 'a'}, {id: 'b'}, {id: 'c'}];
const room = {cols: 3, rows: 2, aps};
const base = {
  room, networks: aps, running: true, capture: null, trained: [],
  age: 0, required: 3, frames: 6, delay: 8, fix: {state: 'untrained'},
};
const guide = state => progress(state, nextTarget(state));

test('an unconfigured user can scan, then select nearby Wi-Fi', () => {
  const empty = {...base, room: {...room, aps: []}};
  assert.equal(guide({...empty, running: false}).action, 'start');
  assert.equal(guide({...empty, age: null}).action, '');
  assert.equal(guide(empty).action, 'choose');
  for (const n of [1, 2]) {
    const partial = guide({...base, room: {...room, aps: aps.slice(0, n)}});
    assert.equal(partial.step, 1);
    assert.equal(partial.action, 'choose');
    assert.match(partial.title, new RegExp(String(3 - n)));
  }
});

test('a persisted empty room resumes at A1 and then B1, without asking for another baseline', () => {
  assert.equal(guide(base).label, 'Record empty room');
  const first = {...base, trained: ['empty']};
  assert.equal(guide(first).label, 'Start recording zone A1');
  assert.match(guide(first).hint, /row 1, column 1/);
  assert.equal(guide({...first, trained: ['empty', 'A1']}).label, 'Start recording zone B1');
  assert.equal(guide({...first, trained: ['empty', 'C2']}).label, 'Start recording zone A1');
  assert.equal(guide({...first, trained: ['A1', 'B1']}).step, 2);
});

test('two trained zones enable estimates without prompting to overwrite samples', () => {
  const ready = {...base, trained: ['A1', 'empty', 'B1']};
  assert.equal(nextTarget(ready), null);
  assert.equal(guide(ready).action, '');
  assert.equal(guide(ready).step, 4);
  assert.equal(progress(ready, 'B1').label, 'Record zone B1 again');
  assert.equal(progress(ready, 'C2').label, 'Start recording zone C2');
  assert.match(guide({...base, trained: ['empty', ...cells(room)]}).hint, /All zones/);
});

test('signal loss disables training but a running capture can still be cancelled', () => {
  const state = {...base, trained: ['empty'], networks: aps.slice(0, 2)};
  assert.equal(guide(state).action, 'choose');
  assert.equal(guide({...state, fix: {state: 'stale'}}).action, '');
  const recording = {...state, capture: {zone: 'B2', wait: 4}};
  assert.equal(nextTarget(recording), 'B2');
  assert.equal(guide(recording).action, 'cancel');
  assert.match(guide(recording).title, /4 s/);
});

test('the guide numbers rows and columns across the entire supported grid', () => {
  const state = {...base, trained: ['empty'], room: {...room, cols: 12, rows: 12}};
  assert.equal(cells(state.room).at(-1), 'L12');
  assert.match(progress(state, 'L12').hint, /row 12, column 12/);
});
