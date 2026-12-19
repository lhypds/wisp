import {t, onLangChange} from './i18n.js';
import {surface, trace} from './charts.js';

const $ = id => document.getElementById(id);
const canvas = $('landscape');
const levels = document.querySelectorAll('[data-level]');
const clock = t => new Date(t * 1000).toTimeString().slice(0, 8);
const wave = {
  quiet: 'M1 19h9l4-6 6 12 6-13 4 7h17',
  motion: 'M1 19h6l4-9 5 16 7-23 7 32 6-22 4 6h7',
  calibrating: 'M1 19h8v-8h8v16h8V11h8v8h14',
};
let data, paused = false, use3D = true, online = false, polled = false, failed = false;
let yaw = 0.49, pitch = 0.39;

function drawSignal() {
  if (!data?.history.length) return;
  if (use3D) surface(canvas, data.history, yaw, pitch);
  else trace(canvas, data.history, 'rssi', 30);
}

function draw() {
  if (!data?.history.length) return;
  drawSignal();
  trace($('activity'), data.history, 'variation', 60);
  trace($('rssi-mini'), data.history, 'rssi', 12, true);
  trace($('variation-mini'), data.history, 'variation', 12, true);
}

function displayEvents(events) {
  $('no-events').hidden = events.length > 0;
  $('events').replaceChildren(...events.map(({start, end}) => {
    const row = document.createElement('li');
    const time = document.createElement('time');
    time.textContent = clock(start);
    time.dateTime = new Date(start * 1000).toISOString();
    const duration = document.createElement('span');
    duration.textContent = end === null ? t('signal.events.ongoing') :
      t('signal.events.seconds', {n: (end - start).toFixed(1)});
    duration.classList.toggle('ongoing', end === null);
    row.append(time, duration);
    return row;
  }));
}

function controls() {
  const state = data?.history.at(-1)?.state;
  const disabled = !online || paused || !state || data.surveying;
  $('source').textContent = t('signal.source.' + (paused ? 'paused' : !online ? 'offline' : data.surveying ? 'surveying'
    : data.demo ? 'demo' : state === 'disconnected' ? 'waiting' : 'live'));
  $('source').className = disabled || state === 'disconnected' ? '' : data.demo ? 'demo' : 'live';
  $('pause').disabled = !data?.history.length || data.surveying;
  $('calibrate').disabled = disabled || state === 'calibrating' || state === 'disconnected';
  for (const btn of levels) {
    btn.disabled = disabled;
    btn.setAttribute('aria-pressed', btn.dataset.level === data?.sensitivity);
  }
}

function render() {
  controls();
  const surveying = online && data.surveying;
  $('survey-note').hidden = !surveying;
  $('monitor').hidden = surveying;
  if (surveying) {
    $('clock').textContent = '';
    $('error').hidden = true;
    failed = false;
    return;
  }
  const current = data?.history.at(-1);
  const state = online ? current?.state ?? 'waiting' : 'offline';
  if (document.body.dataset.state !== state) {
    document.body.dataset.state = state;
    $('wave').setAttribute('d', wave[state] ?? 'M1 19h46');
  }
  $('state').textContent = t('signal.state.' + state);
  $('connection').textContent = t(data?.demo ? 'signal.connection.demo' : 'signal.connection');
  const recent = data?.events[0];
  const details = {
    calibrating: t('signal.detail.calibrating', {n: Math.max(1, Math.ceil(data?.remaining))}),
    motion: t(current?.t - recent?.start > 45 ? 'signal.detail.motionLong' : 'signal.detail.motion'),
    quiet: recent ? t('signal.detail.quietSince', {time: clock(recent.start)}) : t('signal.detail.quiet'),
    disconnected: t('signal.detail.disconnected'),
    offline: t('signal.detail.offline'),
    waiting: t('signal.detail.waiting'),
  };
  $('detail').textContent = details[state];
  $('signal').textContent = online ? current?.rssi ?? '—' : '—';
  $('variation').textContent = online ? current?.variation?.toFixed(2) ?? '—' : '—';
  $('limit').textContent = online && current?.threshold != null ?
    t('signal.activity.thresholdValue', {value: current.threshold.toFixed(2)}) : t('signal.activity.threshold');
  if (!online || !current) {
    $('empty').hidden = false;
    $('empty').textContent = details[state];
    return;
  }
  $('clock').textContent = clock(current.t);
  $('empty').textContent = t('signal.empty.wifi');
  $('empty').hidden = data.history.some(s => current.t - s.t <= 30 && s.rssi !== null);
  document.querySelector('.calibration').hidden =
    !data.history.some(s => current.t - s.t <= 30 && s.state === 'calibrating');
  displayEvents(data.events);
  draw();
}

async function poll() {
  if (!paused && !document.hidden) {
    try {
      const response = await fetch('/api/state', {signal: AbortSignal.timeout(3000)});
      if (!response.ok) throw Error();
      const next = await response.json();
      if (!paused) {
        data = next;
        online = true;
      }
    } catch {
      online = false;
    }
    polled = true;
    if (!paused) render();
  }
  setTimeout(poll, online && !data.surveying ? 200 : 1000);
}

async function configure(command) {
  try {
    const response = await fetch('/api/control', {
      method: 'POST', headers: {'Content-Type': 'application/json', 'X-Wisp': '1'},
      body: JSON.stringify(command), signal: AbortSignal.timeout(3000),
    });
    if (!response.ok) throw Error();
    failed = false;
  } catch {
    failed = true;
  }
  showError();
}
function showError() {
  $('error').textContent = t('signal.error.control');
  $('error').hidden = !failed;
}

for (const btn of levels) btn.onclick = () => configure({sensitivity: btn.dataset.level});
$('calibrate').onclick = () => configure({calibrate: true});
function pauseLabel() {
  $('pause').lastElementChild.textContent = t(paused ? 'signal.resume' : 'signal.pause');
  $('pause').title = t(paused ? 'signal.resume.title' : 'signal.pause.title');
}
$('pause').onclick = () => {
  paused = !paused;
  pauseLabel();
  $('pause-icon').setAttribute('d', paused ? 'M7 5l11 7L7 19Z' : 'M8 5v14M16 5v14');
  controls();
};

function changeView(is3D) {
  use3D = is3D;
  $('rotation').hidden = !use3D;
  $('surface').setAttribute('aria-pressed', use3D);
  $('trace').setAttribute('aria-pressed', !use3D);
  canvas.classList.toggle('flat', !use3D);
  canvas.tabIndex = use3D ? 0 : -1;
  viewText();
  drawSignal();
}
function viewText() {
  canvas.setAttribute('aria-label', t(use3D ? 'signal.aria.surface' : 'signal.aria.trace'));
  $('explanation').textContent = t(use3D ? 'signal.explain.surface' : 'signal.explain.trace');
}
$('surface').onclick = () => changeView(true);
$('trace').onclick = () => changeView(false);
$('reset').onclick = () => {
  yaw = 0.49;
  pitch = 0.39;
  drawSignal();
};

function rotate(dx, dy) {
  yaw = Math.min(1.18, Math.max(0.12, yaw + dx * 0.005));
  pitch = Math.min(1, Math.max(0.13, pitch + dy * 0.005));
  drawSignal();
}
let x, y;
canvas.onpointerdown = event => {
  if (!use3D) return;
  canvas.setPointerCapture(event.pointerId);
  x = event.clientX;
  y = event.clientY;
};
canvas.onpointermove = event => {
  if (!canvas.hasPointerCapture(event.pointerId)) return;
  rotate(event.clientX - x, event.clientY - y);
  x = event.clientX;
  y = event.clientY;
};
canvas.onkeydown = event => {
  if (!use3D) return;
  const delta = {ArrowLeft: [-10, 0], ArrowRight: [10, 0], ArrowUp: [0, -10], ArrowDown: [0, 10]};
  if (event.key in delta) {
    event.preventDefault();
    rotate(...delta[event.key]);
  }
};

// Redraw everything built here, including chart axis labels, with the last data.
function relabel() {
  pauseLabel();
  viewText();
  if (polled) {
    render();
  } else {
    $('source').textContent = $('state').textContent = t('signal.source.connecting');
    $('detail').textContent = $('empty').textContent = t('signal.empty');
    $('limit').textContent = t('signal.activity.threshold');
  }
  if (failed) showError();
}
onLangChange(relabel);
relabel();

new ResizeObserver(draw).observe(canvas);
poll();
