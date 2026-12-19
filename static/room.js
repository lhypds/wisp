import {t, lang, onLangChange, serverText} from './i18n.js';
import {RoomMap} from './room-map.js';
import {cells, nextTarget, progress} from './guide.mjs';

const $ = id => document.getElementById(id);
const preview = new URLSearchParams(location.search).has('preview');
const endpoint = preview ? '/api/preview' : '/api/room';
const map = new RoomMap($('floor'), select);
const inputs = $('layout').querySelector('form').elements;
const options = $('selection').querySelector('form');
let state, selected, action, draft, tableKey, controlError;
let pending = false, connected = false, revision = 0;

function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text != null) node.textContent = text;
  if (className) node.className = className;
  return node;
}

function message(node, text) {
  node.hidden = !text;
  if (node.textContent !== (text || '')) node.textContent = text || '';
}

// Errors are kept untranslated, as {key} for page text or {server} for server
// messages, so a language switch can show them again in the new language.
const errorText = error => !error ? '' : error.key ? t(error.key) : serverText(error.server);
const zoneName = id => id === 'empty' ? t('room.emptyRoom') : t('room.zone', {zone: id});
const zoneTitle = id => id === 'empty' ? t('room.emptyRoomTitle') : t('room.zoneTitle', {zone: id});

function select(id) {
  if (!state || state.capture || state.surveying || pending || preview) return;
  if (!state.trained.includes('empty') && id !== 'empty') return;
  controlError = '';
  selected = id;
  render();
}

function quality(issue) {
  if (!issue) return '';
  if (issue.reason === 'overlap')
    return t('room.quality.overlap', {count: issue.count, required: issue.required});
  return t('room.quality.similar', {names: issue.pair.map(zoneName).join(t('room.and'))});
}

function result(guide) {
  const {error, running, capture, fix, age, required} = state;
  const pair = name => [t(`room.result.${name}`), t(`room.result.${name}Detail`)];
  if (!connected) return pair('offline');
  if (state.surveying) return pair('surveying');
  if (error) return pair('error');
  if (!running) return pair('idle');
  if (capture) return pair('capture');
  if (fix.state === 'stale') return pair('stale');
  if (age == null) return pair('scanning');
  if (guide.step === 1) return pair('unset');
  if (guide.available < required) return [t('room.result.weak'), t('room.result.weakDetail', {required})];
  if (guide.step === 2) return pair('needEmpty');
  if (guide.step === 3) return [t('room.result.needZones'), t('room.result.needZonesDetail', {n: 2 - guide.count})];
  switch (fix.state) {
    case 'located': return [zoneTitle(fix.zone), t('room.result.locatedDetail', {n: fix.support})];
    case 'uncertain': return pair('uncertain');
    case 'insufficient': return [t('room.result.weak'), t('room.result.insufficientDetail')];
    case 'empty': return pair('empty');
    default: return pair('analyzing');
  }
}

function guideView(guide, blocked) {
  const {room, trained, capture, repeated, fix} = state;
  const zones = cells(room);
  $('guide-title').textContent = t(preview ? 'room.guideTitlePreview' : 'room.guideTitle');
  $('trained-count').textContent = t('room.trainedCount', {count: guide.count, total: zones.length});
  Array.from($('steps').children).forEach((li, i) => {
    const done = i + 1 < guide.step;
    li.classList.toggle('done', done);
    if (i + 1 === guide.step) li.setAttribute('aria-current','step');
    else li.removeAttribute('aria-current');
    li.firstElementChild.textContent = done ? '✓' : i + 1;
  });
  action = guide.action;
  const title = preview ? t('room.previewOn') : guide.title;
  message($('task'), connected ? title : t('room.reconnecting'));
  $('hint').textContent = !connected ? t('room.offlineHint') : preview ? t('room.previewHint') : guide.hint;
  $('next').hidden = preview || !action;
  $('next').disabled = blocked;
  $('next').textContent = guide.label;
  $('next').classList.toggle('primary', action !== 'cancel');
  $('progress').parentElement.hidden = !capture;
  if (capture) {
    $('progress').max = capture.target;
    $('progress').value = capture.count;
    $('amount').textContent = t('room.scanCount', {count: capture.count, target: capture.target});
  }
  message($('delay'), !capture ? '' : repeated ? t('room.repeated') :
    ['insufficient', 'stale'].includes(fix.state) ? t('room.waitingScan') : '');
  const key = [lang, room.cols, room.rows, ...trained].join();
  if ($('zone').dataset.key !== key) {
    const options = [new Option(t('room.chooseZone'), ''), ...['empty', ...zones].map(id => {
      return new Option(zoneTitle(id) + (trained.includes(id) ? '  ✓' : ''), id);
    })];
    options[0].disabled = guide.step < 4;
    $('zone').replaceChildren(...options);
    $('zone').dataset.key = key;
  }
  $('zone').value = selected || '';
  $('zone').parentElement.hidden = preview || !!capture || !trained.includes('empty');
  $('zone').disabled = blocked;
  $('forget').hidden = !trained.includes(selected);
  $('forget').disabled = blocked;
}

function render() {
  const {room, trained, running, capture, networks, period, age, demo, fix} = state;
  const signals = new Map(networks.map(n => [n.id, n]));
  const guide = progress(state, selected, t);
  const blocked = !connected || pending || preview || state.surveying;
  $('moving').hidden = !state.surveying;
  guideView(guide, blocked);
  const [title, detail] = result(guide);
  message($('location'), title);
  $('detail').textContent = detail;
  $('location').parentElement.classList.toggle('match', connected && fix.state === 'located');
  $('preview').textContent = t(preview ? 'room.backLive' : 'common.preview');
  $('preview').href = preview ? '/' : '/?preview';
  $('preview').hidden = demo && !preview;
  message($('banner'), preview ? t('room.bannerPreview') : demo ? t('room.bannerDemo') : '');
  const reason = state.error?.startsWith('Allow Wisp Scanner') ? t('room.allowScanner') : serverText(state.error);
  message($('warning'), connected ? reason || errorText(controlError) : t('room.offlineRetry'));
  message($('quality'), quality(state.issue));
  $('stop').hidden = preview || !running || state.surveying;
  $('stop').disabled = blocked;
  $('scanner').textContent = t('room.badge.' + (!connected ? 'offline' : state.surveying ? 'surveying' :
    demo ? 'demo' : running ? 'scanning' : 'idle'));
  $('scanner').classList.toggle('active', connected && running);
  $('size').textContent = t('room.size', {width: room.width, depth: room.depth, cols: room.cols, rows: room.rows});
  const movement = $('flat').getAttribute('aria-pressed') === 'true' ? '' : t('room.gesture.rotate');
  const click = preview ? '' : t(trained.includes('empty') ? 'room.gesture.pick' : 'room.gesture.afterEmpty');
  $('gesture').textContent = [movement, click].filter(Boolean).join(' · ');
  $('found').textContent = connected && age != null && fix.state !== 'stale' ? networks.length : '—';
  $('usable').textContent = connected ? `${guide.available}/${room.aps.length}` : '—';
  $('period').textContent = connected && period != null ? period.toFixed(1) + ' s' : '—';
  $('stamp').textContent = connected && age != null ?
    (state.repeated ? t('room.skipped') : '') + t('room.updated', {n: Math.floor(age)}) : '';
  $('selected-count').textContent = t('room.selectedCount', {n: room.aps.length});
  $('settings').hidden = $('choose').hidden = preview;
  $('settings').disabled = blocked || !!capture;
  $('choose').disabled = blocked || !!capture || !(networks.length || room.aps.length);
  const missing = room.aps.filter(ap => ap.x == null).length;
  const outside = room.aps.some(({x,y,z}) =>
    x < 0 || x > room.width || y < 0 || y > room.depth || z < 0 || z > 6);
  message($('map-note'), [
    missing ? t('room.missingCoords', {n: missing}) : '',
    outside ? t('room.outsideArrows') : '',
  ].filter(Boolean).join(' '));
  map.update({room, trained, selected: preview ? null : selected, scores: connected ? fix.scores : {},
    zone: connected ? fix.zone : null,
    signals: connected ? Object.fromEntries(networks.map(n => [n.id, n.rssi])) : {}});
  renderTable(room, signals);
}

function renderTable(room, signals) {
  const empty = !room.aps.length;
  $('empty-networks').hidden = !empty;
  $('signals').hidden = empty;
  $('empty-networks').firstElementChild.textContent = signals.size ?
    t('room.foundNearby', {n: signals.size}) : t('room.manageHint');
  const body = $('signals').tBodies[0];
  const key = JSON.stringify([lang, room.aps, room.aps.map(a => signals.get(a.id)), connected]);
  if (key === tableKey) return;
  tableKey = key;
  body.replaceChildren(...room.aps.map(({id, x, y, z}, i) => {
    const ap = connected && signals.get(id);
    const row = element('tr');
    const name = element('td', ap?.name || '—');
    name.append(element('small', id));
    const power = element('td', ap ? ` ${ap.rssi} dBm` : t('room.notReceived'));
    if (ap) {
      const bar = element('meter');
      bar.min = -100;
      bar.max = -30;
      bar.value = ap.rssi;
      power.prepend(bar);
    }
    row.append(element('td', String(i+1).padStart(2, '0')), name,
      element('td', ap ? `${ap.seen} / ${ap.total}` : '—'), power, element('td', ap?.channel || '—'),
      element('td', x == null ? t('room.notSet') : `${x} / ${y} / ${z}`));
    return row;
  }));
}

async function refresh() {
  const id = ++revision;
  try {
    const response = await fetch(endpoint, {signal: AbortSignal.timeout(4000)});
    if (!response.ok) throw Error();
    const next = await response.json();
    if (id !== revision) return;
    if (next.capture) selected = next.capture.zone;
    else if (!state || state.capture || next.trained.join() !== state.trained.join() ||
             (selected && selected !== 'empty' && !cells(next.room).includes(selected))) {
      selected = nextTarget(next);
    }
    state = next;
    connected = true;
  } catch {
    if (id !== revision) return;
    connected = false;
  }
  if (state) render();
  else message($('warning'), t('room.reconnectingWisp'));
}

async function send(command) {
  if (pending || preview) return false;
  pending = true;
  controlError = '';
  render();
  revision++;
  let error;
  try {
    const response = await fetch('/api/room', {
      method: 'POST', headers: {'Content-Type': 'application/json', 'X-Wisp': '1'},
      body: JSON.stringify(command), signal: AbortSignal.timeout(4000),
    });
    if (!response.ok) {
      const server = (await response.json()).error;
      error = server ? {server} : {key: 'room.updateFailed'};
    }
  } catch { error = {key: 'room.serviceFailed'}; }
  const formError = document.querySelector('dialog[open] .form-error');
  if (error && formError) message(formError, errorText(error));
  else controlError = error;
  pending = false;
  await refresh();
  return !error;
}

$('help').onclick = () => $('instructions').showModal();
$('stop').onclick = () => {
  if (!state.capture || confirm(t('room.confirmStop'))) send({action: 'stop'});
};
$('next').onclick = () => {
  if (action === 'choose') return choose();
  if (action === 'capture') return send({action, zone: selected});
  if (action) send({action});
};
$('zone').onchange = e => select(e.target.value || null);
$('forget').onclick = () => {
  if (confirm(t('room.confirmForget'))) send({action: 'forget', zone: selected});
};
$('reset').onclick = () => map.reset();
for (const id of ['perspective', 'flat']) $(id).onclick = () => {
  map.topDown(id === 'flat');
  $('flat').setAttribute('aria-pressed', id === 'flat');
  $('perspective').setAttribute('aria-pressed', id !== 'flat');
  if (state) render();
};

async function saveLayout(dialog) {
  if (JSON.stringify(state.room) === JSON.stringify(draft)) return dialog.close();
  const {aps, ...room} = state.room;
  const {aps: next, ...layout} = draft;
  const ids = list => list.map(ap => ap.id).sort().join();
  const clear = state.trained.length > 0 &&
    (ids(aps) !== ids(next) || JSON.stringify(room) !== JSON.stringify(layout));
  if (clear && !confirm(t('room.confirmClear'))) return;
  if (await send({action: 'layout', room: draft, clear})) dialog.close();
}

for (const button of document.querySelectorAll('.close')) button.onclick = () => button.closest('dialog').close();
function edit(dialog) {
  draft = structuredClone(state.room);
  message(dialog.querySelector('.form-error'), '');
  dialog.showModal();
}

$('settings').onclick = () => {
  edit($('layout'));
  for (const key of ['width','depth','cols','rows']) inputs[key].value = draft[key];
  for (const key of ['x','y','z']) inputs[key].value = draft.receiver[key];
};
$('layout').querySelector('form').onsubmit = event => {
  event.preventDefault();
  for (const key of ['width','depth','cols','rows']) draft[key] = inputs[key].valueAsNumber;
  for (const key of ['x','y','z']) draft.receiver[key] = inputs[key].valueAsNumber;
  saveLayout($('layout'));
};

function updateCount() {
  const count = options.querySelectorAll('input:checked').length;
  $('count').textContent = t('room.chosenCount', {count}) + (count < 3 ? t('room.chosenNeed', {n: 3 - count}) : '');
}

function option(ap, saved) {
  const row = element('div', null, 'choice');
  const label = element('label', null, 'ap-info');
  const box = element('input');
  box.type = 'checkbox';
  box.value = ap.id;
  box.checked = !!saved;
  const details = element('span', ap.name || t('room.unknownNetwork'));
  details.append(element('small', ap.id));
  details.append(element('small', ap.rssi ?
    t('room.apDetail', {rssi: ap.rssi, channel: ap.channel || '—', seen: ap.seen, total: ap.total}) :
    t('room.notReceived')));
  label.append(box, details);
  const placement = element('details');
  placement.hidden = !saved;
  placement.append(element('summary', saved?.x == null ? t('room.addCoords') :
    t('room.coords', {x: saved.x, y: saved.y, z: saved.z})));
  const coords = element('div', null, 'fields coords');
  for (const axis of ['x','y','z']) {
    const field = element('label', axis.toUpperCase());
    const input = element('input');
    input.type = 'number';
    input.min = -500;
    input.max = 500;
    input.step = 'any';
    input.name = axis;
    input.disabled = !saved;
    input.value = saved?.[axis] ?? '';
    field.append(input);
    coords.append(field);
  }
  placement.append(coords);
  row.append(label, placement);
  box.onchange = () => {
    placement.hidden = !box.checked;
    for (const input of coords.querySelectorAll('input')) input.disabled = !box.checked;
    updateCount();
  };
  return row;
}

function choose() {
  edit($('selection'));
  $('filter').value = '';
  $('no-match').hidden = true;
  fillOptions(draft.aps);
  $('options').scrollTop = 0;
}

function fillOptions(saved) {
  $('bounds').textContent = t('room.boundsHint');
  const entries = new Map(saved.map(a => [a.id, a]));
  for (const ap of [...state.networks].sort((a, b) => b.seen - a.seen)) entries.set(ap.id, ap);
  $('options').replaceChildren(...Array.from(entries.values(),
    ap => option(ap, saved.find(a => a.id === ap.id))));
  updateCount();
}

// Rebuild the open Wi-Fi list in the new language, keeping ticks and typed coordinates.
function relabelOptions() {
  const saved = Array.from(options.querySelectorAll('input:checked'), box => {
    const point = {id: box.value};
    for (const input of box.closest('.choice').querySelectorAll('input[type=number]'))
      point[input.name] = input.value === '' ? undefined : input.valueAsNumber;
    return point;
  });
  const top = $('options').scrollTop;
  fillOptions(saved);
  $('filter').dispatchEvent(new Event('input'));
  $('options').scrollTop = top;
}
$('choose').onclick = choose;
$('filter').oninput = event => {
  const term = event.target.value.trim().toLowerCase();
  let matches = 0;
  for (const row of $('options').children) {
    const found = row.querySelector('.ap-info').textContent.toLowerCase().includes(term);
    row.hidden = !row.querySelector('input').checked && !found;
    if (found) matches++;
  }
  $('no-match').hidden = matches > 0;
};
options.onsubmit = event => {
  event.preventDefault();
  const aps = [];
  for (const box of options.querySelectorAll('input:checked')) {
    const row = box.closest('.choice');
    const fields = Array.from(row.querySelectorAll('input[type=number]'));
    const point = {id: box.value};
    if (fields.some(input => input.value !== '')) {
      const missing = fields.find(input => input.value === '');
      if (missing) {
        row.querySelector('details').open = true;
        missing.focus();
        return message(options.querySelector('.form-error'), t('room.coordsIncomplete'));
      }
      for (const field of fields) point[field.name] = field.valueAsNumber;
    }
    aps.push(point);
  }
  draft.aps = aps;
  saveLayout($('selection'));
};

onLangChange(() => {
  if (state) render();
  if ($('selection').open) relabelOptions();
});

async function poll() {
  if (!pending && !document.hidden) await refresh();
  setTimeout(poll, 800);
}
poll();
