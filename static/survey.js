import {t, onLangChange, serverText} from './i18n.js';
import {SurveyMap} from './survey-map.js';

const $ = id => document.getElementById(id);
const preview = new URLSearchParams(location.search).has('preview');
const endpoint = preview ? '/api/survey-example' : '/api/survey';
const map = new SurveyMap($('floor'), setPoint);
const axes = [$('x'), $('y'), $('z')];
const number = i => String(i + 1).padStart(2, '0');
let state, selected = 0, action, tableKey, requestError;
let busy = false, online = false, revision = 0;
// What /api/phone last said, or null when Wisp runs without --phone.
let phone = null, phoneAction;

// Remember the chosen view. Positions can only be clicked in the top view.
function setView(solid, remember) {
  $('solid').setAttribute('aria-pressed', String(solid));
  $('flat').setAttribute('aria-pressed', String(!solid));
  for (const [id, key] of [['units', 'survey.mapUnits'], ['gesture', 'survey.legendGesture']]) {
    $(id).dataset.i18n = key + (solid ? '3d' : '');
    $(id).textContent = t($(id).dataset.i18n);
  }
  $('floor').setAttribute('aria-label', t(solid ? 'survey.mapLabel3d' : 'survey.mapLabel'));
  $('floor').dataset.i18nAttr = 'aria-label:survey.mapLabel' + (solid ? '3d' : '');
  map.setView(solid);
  if (remember) try { localStorage.setItem('wisp-survey-view', solid ? '3d' : 'top'); } catch {}
}

function node(tag, text) {
  const el = document.createElement(tag);
  if (text != null) el.textContent = text;
  return el;
}

function message(id, text) {
  const el = $(id);
  el.hidden = !text;
  if (el.textContent !== (text || '')) el.textContent = text || '';
}

function setPoint(position) {
  $('x').value = position?.x ?? '';
  $('y').value = position?.y ?? '';
  // A map click sets only the top-view position. Keep the entered height.
  if (position?.z != null) $('z').value = position.z;
  if (state) renderMap();
}

function candidate() {
  if (state.recording) return state.recording;
  if (preview || !state.active || !state.targets.length || !axes.every(el => el.value && el.validity.valid)) return null;
  return {x: $('x').valueAsNumber, y: $('y').valueAsNumber, z: $('z').valueAsNumber};
}

function locked() {
  return !online || preview || busy || !state.active || !state.running || !!state.recording || !state.targets.length;
}

// Prefer the name from the current scan, then the one saved with the survey.
function routerNames() {
  return state.targets.map((key, i) => state.networks.find(n => n.id === key)?.name || state.names?.[i] || '');
}

function renderMap() {
  const {points, estimates} = state;
  map.update({points, estimates, names: routerNames(), candidate: candidate(), selected, locked: locked()});
}

function instructions() {
  const {active, running, error, targets, points, networks, recording} = state;
  const n = points.length + 1;
  if (preview) return [t('survey.previewTitle'), t('survey.previewHint')];
  if (!online) return [t('survey.offlineTitle'), t('survey.offlineHint')];
  if (error && !active) return [t('survey.errorTitle'), t('survey.errorHint')];
  if (!active) return [t(points.length ? 'survey.resumeTitle' : 'survey.startTitle'),
    t(points.length ? 'survey.resumeHint' : 'survey.startHint'),
    'start', t(points.length ? 'survey.resume' : 'survey.start')];
  if (!running) return [t('survey.pausedTitle'), t('survey.pausedHint'), 'start', t('survey.retry')];
  if (recording) return [t('survey.recordingTitle', {n}), t('survey.recordingHint'), 'cancel', t('survey.cancelRecording')];
  if (!targets.length) {
    if (!networks.length) return [t('survey.scanningTitle'), t('survey.scanningHint')];
    return [t('survey.chooseTitle'), t('survey.chooseHint', {n: networks.length}), 'targets', t('survey.chooseWifi')];
  }
  if (!targets.some(id => networks.some(n => n.id === id)))
    return [t('survey.waitingTitle'), t('survey.waitingHint')];
  if (points.length >= 32) return [t('survey.fullTitle'), t('survey.fullHint')];
  const help = t(points.length < 5 ? `survey.help${points.length}` : 'survey.helpMore');
  return [t('survey.markTitle', {n}), help, 'measure', t('survey.measure', {n})];
}

function render() {
  const {active, running, targets, points, estimates, recording, demo} = state;
  const disabled = busy || !online || preview;
  const [title, hint, next, label] = instructions();
  action = next;
  message('title', title);
  message('hint', hint);
  message('phase', t('survey.phase', {points: points.length, targets: targets.length}));
  message('note', t(preview ? 'survey.notePreview' : active ? 'survey.noteActive' : 'survey.noteIdle'));
  message('banner', preview ? t('survey.bannerPreview') : demo ? t('survey.bannerDemo') : '');
  const reason = state.error?.startsWith('Allow Wisp Scanner') ?
    t('survey.allowScanner') : serverText(state.error);
  message('warning', serverText(requestError) || reason);
  message('notice', recording ? (state.repeated ? t('survey.cachedSkipped') : '') : serverText(state.notice));
  $('end').hidden = !active || preview;
  $('end').disabled = disabled || !!recording;
  $('coords').hidden = next !== 'measure' && !recording;
  axes.forEach(el => el.disabled = locked());
  renderPhone();
  $('bar').hidden = !recording;
  if (recording) {
    $('progress').max = recording.target;
    $('progress').value = recording.count;
    $('amount').textContent = t('survey.scanCount', {count: recording.count, target: recording.target});
  }
  $('next').hidden = !next;
  $('next').disabled = disabled;
  $('next').classList.toggle('primary', next !== 'cancel');
  $('next').textContent = label || '';
  $('targets').hidden = !active || !running || points.length || !targets.length;
  $('targets').disabled = disabled || !!recording;
  $('clear').hidden = !active || !points.length;
  $('clear').disabled = disabled || !running || !!recording;
  $('total').textContent = points.length ? `${points.length} / 32` : '';
  $('empty').hidden = !!points.length;
  $('records').hidden = !points.length;
  $('none').hidden = !!targets.length;
  $('readings').hidden = !targets.length;
  $('uncertainty').hidden = !points.length;
  $('located').textContent = targets.length ?
    t('survey.located', {located: estimates.filter(e => e.state === 'located').length, total: targets.length}) : '';
  message('storage', demo ? '' : t('survey.footerStorage'));
  renderTables();
  renderMap();
}

// Positions come from the phone once it is aligned and tracking well.
function following() {
  return !!phone?.aligned && !!phone.position && action === 'measure' && !locked();
}

function renderPhone() {
  const show = !!phone && !!state?.active && !preview && !$('coords').hidden;
  $('phone').hidden = !show;
  const follow = show && following();
  axes.forEach(el => el.readOnly = follow);
  if (!show) return;
  let text;
  phoneAction = null;
  if (!phone.connected) text = t('survey.phoneWaiting', {address: phone.address, code: phone.code});
  else if (phone.tracking !== 'normal') text = t('survey.phoneLimited');
  else if (!phone.aligned) [text, phoneAction] = [t('survey.phoneAlignHint'), 'align'];
  else [text, phoneAction] = [t(follow ? 'survey.phoneFollowing' : 'survey.phoneAligned'), 'release'];
  message('phone-text', text);
  $('phone-action').hidden = !phoneAction;
  $('phone-action').disabled = locked();
  if (phoneAction) $('phone-action').textContent = t(phoneAction === 'align' ? 'survey.phoneAlign' : 'survey.phoneRelease');
  if (follow) {
    const [x, y, z] = phone.position;
    if (axes.some((el, i) => el.valueAsNumber !== phone.position[i])) setPoint({x, y, z});
  }
}

async function pollPhone() {
  let delay = 400;
  if (!document.hidden) try {
    const response = await fetch('/api/phone', {signal: AbortSignal.timeout(3000)});
    if (response.status === 404) return; // Started without --phone.
    if (response.ok) {
      phone = await response.json();
      if (state) renderPhone();
    }
  } catch { delay = 2000; }
  setTimeout(pollPhone, delay);
}

async function sendPhone(command) {
  requestError = '';
  try {
    const response = await fetch('/api/phone', {
      method: 'POST', headers: {'Content-Type':'application/json','X-Wisp':'1'},
      body: JSON.stringify(command), signal: AbortSignal.timeout(5000),
    });
    if (!response.ok) requestError = (await response.json()).error || t('survey.failed');
  } catch { requestError = t('survey.updateFailed'); }
  render();
}

function renderTables() {
  const {targets, points, estimates, networks, active} = state;
  const names = routerNames();
  const key = JSON.stringify([names, targets, points, estimates, selected, active, locked()]);
  if (key === tableKey) return;
  tableKey = key;
  const advice = {
    few: t('survey.adviceFew'),
    geometry: t('survey.adviceGeometry'),
    weak: t('survey.adviceWeak'),
    uncertain: t('survey.adviceUncertain'),
    located: t('survey.adviceLocated'),
  };
  $('column').textContent = number(selected) + ' · dBm';
  $('routers').replaceChildren(...estimates.map((fit, i) => {
    const row = node('tr');
    const choose = node('button', number(i));
    choose.classList.toggle('primary', selected === i);
    choose.setAttribute('aria-pressed', String(selected === i));
    choose.setAttribute('aria-label', t('survey.viewRouter', {n: number(i)}));
    choose.onclick = () => {
      selected = i;
      render();
      map.fit();
      $('routers').children[i].querySelector('button').focus({preventScroll:true});
    };
    const button = node('td');
    button.append(choose);
    const title = node('td', names[i] || targets[i]);
    if (names[i]) title.append(node('small', targets[i]));
    const found = fit.state === 'located';
    // Height is reported only when stations at several levels resolve it.
    const solid = found && fit.z != null;
    row.append(button, title, node('td', `${fit.count} / ${points.length}`),
      node('td', found ? `(${fit.x.toFixed(1)}, ${fit.y.toFixed(1)}, ${solid ? fit.z.toFixed(1) : '—'})` : t('survey.unresolved')),
      node('td', !found ? '—' : solid ? t('survey.radius3d', {r: fit.radius.toFixed(1), v: fit.vertical.toFixed(1)}) :
        t('survey.radius', {r: fit.radius.toFixed(1)})),
      node('td', found && !solid ? t('survey.adviceFlat') : advice[fit.state]));
    return row;
  }));
  $('points').replaceChildren(...points.map(({x,y,z,levels}, i) => {
    const row = node('tr');
    const cell = node('td');
    if (active) {
      const remove = node('button', t('survey.remove'));
      remove.disabled = locked();
      remove.setAttribute('aria-label', t('survey.removeLabel', {n: i + 1}));
      remove.onclick = () => {
        ask(t('survey.removeConfirm', {n: i + 1}), t('survey.remove'), () => send({action:'remove', x, y, z}), document.querySelector('.stations'));
      };
      cell.append(remove);
    }
    row.append(node('td', 'P' + (i+1)), node('td', `${x} / ${y} / ${z}`), node('td', levels[selected] ?? '—'), cell);
    return row;
  }));
}

function choices() {
  buildList(state.targets);
  $('search').value = '';
  message('pick-error','');
  updateList();
  $('selection').showModal();
  $('list').scrollTop = 0;
}

// Rebuilds the option list, keeping the given ids checked.
function buildList(checked) {
  const entries = new Map(state.targets.map(id => [id, {id}]));
  for (const ap of [...state.networks].sort((a,b) => b.seen - a.seen)) entries.set(ap.id, ap);
  const labels = Array.from(entries.values(), ap => {
    const label = node('label');
    const box = node('input');
    box.type = 'checkbox';
    box.value = ap.id;
    box.checked = checked.includes(ap.id);
    box.onchange = updateList;
    const info = node('span', ap.name || t('survey.unnamed'));
    info.append(node('small', ap.id), node('small', ap.rssi ?
      t('survey.seenRecently', {rssi: ap.rssi, seen: ap.seen, total: ap.total}) : t('survey.notReceived')));
    label.append(box, info);
    return label;
  });
  $('list').replaceChildren(...labels);
}

function updateList() {
  const search = $('search').value.trim().toLowerCase();
  let count = 0;
  for (const label of $('list').children) {
    const checked = label.firstChild.checked;
    if (checked) count++;
    label.hidden = !checked && !label.textContent.toLowerCase().includes(search);
  }
  $('count').textContent = t('survey.selectedCount', {count});
  $('save').disabled = count === 0 || count > 16 || busy;
}

async function refresh() {
  const id = ++revision;
  try {
    const response = await fetch(endpoint, {signal:AbortSignal.timeout(5000)});
    if (!response.ok) throw Error();
    const next = await response.json();
    if (id !== revision) return;
    const changed = !state || next.points.length !== state.points.length;
    const entering = !state || !state.active && next.active;
    if (state?.targets.join() !== next.targets.join()) selected = 0;
    state = next;
    online = true;
    if (state.recording) setPoint(state.recording);
    else if (changed || entering) setPoint(state.points.length ? {z: state.points.at(-1).z} : {x:0,y:0,z:0});
    render();
    if (changed) map.fit();
  } catch {
    if (id !== revision) return;
    online = false;
    if (state) render();
    message('warning', t('survey.offlineWarning'));
  }
}

async function send(command) {
  if (busy || !online || preview) return;
  revision++;
  busy = true;
  requestError = '';
  render();
  $('save').disabled = true;
  try {
    const response = await fetch(endpoint, {
      method: 'POST', headers: {'Content-Type':'application/json','X-Wisp':'1'},
      body: JSON.stringify(command), signal: AbortSignal.timeout(5000),
    });
    if (!response.ok) {
      const data = await response.json();
      requestError = data.error || t('survey.failed');
    } else if (command.action === 'targets') {
      $('selection').close();
    }
  } catch { requestError = t('survey.updateFailed'); }
  busy = false;
  if ($('selection').open) {
    message('pick-error', serverText(requestError));
    requestError = '';
    updateList();
  }
  await refresh();
}

$('selection-form').onsubmit = event => {
  event.preventDefault();
  const ids = Array.from($('list').querySelectorAll('input:checked'), el => el.value);
  send({action:'targets',ids});
};
$('search').oninput = updateList;
$('targets').onclick = choices;
$('next').onclick = () => {
  if (action === 'targets') return choices();
  if (action === 'measure') {
    const point = candidate();
    if (!point) {
      const invalid = axes.find(el => !el.value || !el.validity.valid);
      invalid?.focus();
      requestError = t('survey.coordsRequired');
      return render();
    }
    return send({action, ...point});
  }
  if (action) send({action});
};
// In-app replacement for window.confirm; `action` runs only if the user accepts.
// With `anchor`, the dialog opens inside that element and only it is dimmed and
// blocked; the rest of the page stays usable.
function ask(text, label, action, anchor) {
  const dialog = $('confirm');
  if (dialog.open) dialog.close();
  dialog.parentElement.classList.remove('asking');
  (anchor || document.body).append(dialog);
  anchor?.classList.add('asking');
  $('confirm-text').textContent = text;
  $('confirm-ok').textContent = label;
  dialog.returnValue = '';
  dialog.onclose = () => {
    if (dialog.open) return; // Stale event from a dialog that was replaced.
    dialog.parentElement.classList.remove('asking');
    if (dialog.returnValue === 'ok') action();
  };
  dialog.onkeydown = event => { if (event.key === 'Escape') dialog.close(); };
  anchor ? dialog.show() : dialog.showModal();
}
$('phone-action').onclick = () => {
  if (phoneAction === 'release') return sendPhone({action:'release'});
  const point = candidate();
  if (point) return sendPhone({action:'align', ...point});
  axes.find(el => !el.value || !el.validity.valid)?.focus();
  requestError = t('survey.coordsRequired');
  render();
};
const stations = document.querySelector('.stations');
$('end').onclick = () => ask(t('survey.endConfirm'), t('survey.end'), () => send({action:'end'}), document.querySelector('.guide'));
$('clear').onclick = () => ask(t('survey.clearConfirm'), t('survey.clear'), () => send({action:'clear',confirm:true}), stations);
$('help').onclick = () => $('instructions').showModal();
for (const button of document.querySelectorAll('.close')) button.onclick = () => button.closest('dialog').close();
$('in').onclick = () => map.zoom(1.4);
$('out').onclick = () => map.zoom(1/1.4);
$('fit').onclick = () => map.fit();
$('flat').onclick = () => setView(false, true);
$('solid').onclick = () => setView(true, true);
try { if (localStorage.getItem('wisp-survey-view') === '3d') setView(true); } catch {}
for (const input of axes) {
  input.oninput = renderMap;
  input.onchange = () => { if (candidate()) map.fit(); };
}
if (preview) {
  $('example').href = '/survey';
  $('example').dataset.i18n = 'survey.backToSurvey';
  $('example').textContent = t('survey.backToSurvey');
}

onLangChange(() => {
  tableKey = null;
  if ($('selection').open) {
    const checked = Array.from($('list').querySelectorAll('input:checked'), el => el.value);
    buildList(checked);
    updateList();
  }
  if (state) render();
});

async function poll() {
  if (!busy && !document.hidden) await refresh();
  if (!preview || !online) setTimeout(poll, 1000);
}
poll();
if (!preview) pollPhone();
