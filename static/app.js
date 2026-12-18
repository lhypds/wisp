import {surface, trace} from './charts.js';

const $ = id => document.getElementById(id);
const canvas = $('landscape');
const levels = document.querySelectorAll('[data-level]');
const clock = t => new Date(t * 1000).toTimeString().slice(0, 8);
const label = {
  quiet: 'Quiet', motion: 'Motion', disconnected: 'No Wi-Fi',
  calibrating: 'Calibrating', offline: 'Offline',
};
let data, paused = false, use3D = true, online = false;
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
    time.append(document.querySelector('.beacon svg').cloneNode(true), clock(start));
    time.firstChild.setAttribute('width', '17');
    time.firstChild.setAttribute('height', '17');
    const duration = document.createElement('span');
    duration.textContent = end === null ? 'Ongoing' : (end - start).toFixed(1) + ' s';
    duration.classList.toggle('ongoing', end === null);
    row.append(time, duration);
    return row;
  }));
}

function controls() {
  const state = data?.history.at(-1)?.state;
  const disabled = !online || paused || !state;
  $('source').textContent = paused ? 'Paused' : !online ? 'Offline' : data.demo ? 'Demo' : 'Live';
  $('source').className = 'badge ' + (paused || !online ? '' : data.demo ? 'demo' : 'live');
  $('calibrate').disabled = disabled || state === 'calibrating' || state === 'disconnected';
  for (const btn of levels) {
    btn.disabled = disabled;
    btn.setAttribute('aria-pressed', btn.dataset.level === data?.sensitivity);
  }
}

function render() {
  controls();
  const current = data?.history.at(-1);
  if (!current && online) return;
  const state = online ? current.state : 'offline';
  document.body.dataset.state = state;
  $('state').textContent = label[state];
  const recent = data?.events[0];
  const details = {
    calibrating: `Keep still · ${Math.max(1, Math.ceil(data?.remaining))} s left`,
    motion: current?.t - recent?.start > 45 ? 'If the room is still, recalibrate' : 'Signal changes detected',
    quiet: recent ? 'Last motion at ' + clock(recent.start) : 'No motion detected',
    disconnected: 'Waiting for a Wi-Fi link',
    offline: 'Reconnecting to Wisp…',
  };
  $('detail').textContent = details[state];
  $('signal').textContent = online ? current.rssi ?? '—' : '—';
  $('variation').textContent = online ? current.variation?.toFixed(2) ?? '—' : '—';
  $('limit').textContent = online && current.threshold !== null ?
    `Threshold ${current.threshold.toFixed(2)} dB` : 'Threshold';
  if (!online) return;
  $('clock').textContent = clock(current.t);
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
    if (!paused) render();
  }
  setTimeout(poll, online ? 200 : 1000);
}

async function configure(command) {
  try {
    const response = await fetch('/api/control', {
      method: 'POST', headers: {'Content-Type': 'application/json', 'X-Wisp': '1'},
      body: JSON.stringify(command), signal: AbortSignal.timeout(3000),
    });
    if (!response.ok) throw Error();
    $('error').hidden = true;
  } catch {
    $('error').textContent = 'Could not update the detector. Try again.';
    $('error').hidden = false;
  }
}

for (const btn of levels) btn.onclick = () => configure({sensitivity: btn.dataset.level});
$('calibrate').onclick = () => configure({calibrate: true});
$('pause').onclick = () => {
  paused = !paused;
  const action = paused ? 'Resume' : 'Pause';
  $('pause').lastElementChild.textContent = action;
  $('pause').title = action + ' display';
  $('pause').setAttribute('aria-label', action + ' display');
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
  canvas.setAttribute('aria-label', use3D ?
    '3D signal history over 30 seconds. Drag or use arrow keys to rotate.' :
    'Signal strength over the last 30 seconds in dBm.');
  $('explanation').textContent = use3D ?
    'Height shows how often each signal level occurred over 2 seconds.' :
    'Raw signal strength over the last 30 seconds.';
  drawSignal();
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

new ResizeObserver(draw).observe(canvas);
poll();
