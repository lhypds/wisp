import {surface, trace} from './charts.js';

const $ = id => document.getElementById(id);
const canvas = $('landscape');
const levels = document.querySelectorAll('[data-level]');
const clock = t => new Date(t * 1000).toTimeString().slice(0, 8);
const connection = $('connection').textContent;
const distribution = $('explanation').textContent;
const description = canvas.getAttribute('aria-label');
const label = {
  quiet: '信号平稳', motion: '明显波动', disconnected: '未连接 Wi-Fi',
  calibrating: '校准中', offline: '连接中断', waiting: '等待读数',
};
const wave = {
  quiet: 'M1 19h9l4-6 6 12 6-13 4 7h17',
  motion: 'M1 19h6l4-9 5 16 7-23 7 32 6-22 4 6h7',
  calibrating: 'M1 19h8v-8h8v16h8V11h8v8h14',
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
    time.textContent = clock(start);
    time.dateTime = new Date(start * 1000).toISOString();
    const duration = document.createElement('span');
    duration.textContent = end === null ? '持续中' : (end - start).toFixed(1) + ' 秒';
    duration.classList.toggle('ongoing', end === null);
    row.append(time, duration);
    return row;
  }));
}

function controls() {
  const state = data?.history.at(-1)?.state;
  const disabled = !online || paused || !state || data.surveying;
  $('source').textContent = paused ? '已暂停' : !online ? '离线' : data.surveying ? '测绘中' : data.demo ? '模拟数据'
    : state === 'disconnected' ? '等待连接' : '实时';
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
    return;
  }
  const current = data?.history.at(-1);
  const state = online ? current?.state ?? 'waiting' : 'offline';
  if (document.body.dataset.state !== state) {
    document.body.dataset.state = state;
    $('state').textContent = label[state];
    $('wave').setAttribute('d', wave[state] ?? 'M1 19h46');
  }
  $('connection').textContent = data?.demo ? '正在展示模拟数据，未读取真实 Wi-Fi 信号。' : connection;
  const recent = data?.events[0];
  const details = {
    calibrating: `请保持周围静止，还需 ${Math.max(1, Math.ceil(data?.remaining))} 秒`,
    motion: current?.t - recent?.start > 45 ? '如果周围静止，请重新校准。' : '信号强度出现连续起伏。',
    quiet: recent ? '上次波动发生在 ' + clock(recent.start) : '暂未发现持续的明显波动。',
    disconnected: '请检查 Wi-Fi 连接，连上后将自动校准。',
    offline: '正在重新连接 Wisp…',
    waiting: '正在等待第一条信号读数…',
  };
  $('detail').textContent = details[state];
  $('signal').textContent = online ? current?.rssi ?? '—' : '—';
  $('variation').textContent = online ? current?.variation?.toFixed(2) ?? '—' : '—';
  $('limit').textContent = online && current?.threshold != null ?
    `阈值 ${current.threshold.toFixed(2)} dB` : '阈值';
  if (!online || !current) {
    $('empty').hidden = false;
    $('empty').textContent = details[state];
    return;
  }
  $('clock').textContent = clock(current.t);
  $('empty').textContent = '等待 Wi-Fi 连接…';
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
  setTimeout(poll, online && !data.surveying ? 200 : 1000);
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
    $('error').textContent = '设置未生效，请重试。';
    $('error').hidden = false;
  }
}

for (const btn of levels) btn.onclick = () => configure({sensitivity: btn.dataset.level});
$('calibrate').onclick = () => configure({calibrate: true});
$('pause').onclick = () => {
  paused = !paused;
  $('pause').lastElementChild.textContent = paused ? '恢复显示' : '暂停显示';
  $('pause').title = paused ? '恢复实时显示' : '暂停画面，后台继续监测';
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
  canvas.setAttribute('aria-label', use3D ? description : '近 30 秒的信号强度曲线，单位为 dBm。');
  $('explanation').textContent = use3D ? distribution : '曲线显示每次测量的信号强度。数值越接近 0，信号越强。';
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
