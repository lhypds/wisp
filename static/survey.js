import {SurveyMap} from './survey-map.js';

const $ = id => document.getElementById(id);
const preview = new URLSearchParams(location.search).has('preview');
const endpoint = preview ? '/api/survey-example' : '/api/survey';
const map = new SurveyMap($('floor'), setPoint);
const axes = [$('x'), $('y')];
const number = i => String(i + 1).padStart(2, '0');
let state, selected = 0, action, tableKey, requestError;
let busy = false, online = false, revision = 0;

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
  if (state) renderMap();
}

function candidate() {
  if (state.recording) return state.recording;
  if (preview || !state.active || !state.targets.length || !axes.every(el => el.value && el.validity.valid)) return null;
  return {x: $('x').valueAsNumber, y: $('y').valueAsNumber};
}

function locked() {
  return !online || preview || busy || !state.active || !state.running || !!state.recording || !state.targets.length;
}

function renderMap() {
  const {points, estimates} = state;
  map.update({points, estimates, candidate: candidate(), selected, locked: locked()});
}

function instructions() {
  const {active, running, error, targets, points, networks, recording, blocked} = state;
  if (preview) return ['八个测点的示例', '点下方编号查看各站读数。即使使用相同的测点，有些路由器也可能因为数据不足而无法确定位置。'];
  if (!online) return ['连接中断', '正在重新连接本机服务。'];
  if (blocked) return ['空间定位正在采集', '请先在「空间定位」中完成或取消当前采集，再开始测绘。'];
  if (error && !active) return ['暂时无法测绘', '请先处理上方的文件提示。'];
  if (!active) return [points.length ? '继续上次测绘' : '移动 Mac，估算路由器位置',
    points.length ? '沿用上次的原点和方向，继续添加测点。如果环境或目标位置已经改变，请开始后清空旧测点。' :
      '只需一个固定 Wi-Fi。把第一站当作原点，在四角和中间分别停下测量。每站输入真实位置，无需设置房间大小。',
    'start', points.length ? '继续测绘' : '开始测绘'];
  if (!running) return ['扫描暂停', '已保存的测点不会丢失。请检查 Wi-Fi 和定位权限后重试。', 'start', '重试扫描'];
  if (recording) return [`正在采集 P${points.length + 1}`,
    '请留在这个位置，保持 Mac 静止。完成后会提示你移到下一站。', 'cancel', '取消本次采集'];
  if (!targets.length) {
    if (!networks.length) return ['正在扫描附近的 Wi-Fi', '请打开 Wi-Fi，若系统询问，请允许 Wisp Scanner 使用定位服务。'];
    return ['选择固定路由器', `附近有 ${networks.length} 个信号。选择一台或多台位置不变的路由器，无需输入密码。`, 'targets', '选择 Wi-Fi'];
  }
  if (!targets.some(id => networks.some(n => n.id === id)))
    return ['等待所选信号', '当前没有收到所选 Wi-Fi。请在可收到信号的位置停下，等待下一轮扫描。'];
  if (points.length >= 32) return ['已记录 32 个测点', '已达上限。可删除不合适的测点后继续。'];
  const help = points.length === 0 ? '把这里定为 (0, 0)。放稳 Mac，开始采集。每站会扫描 4 次。' :
    points.length === 1 ? '移动至少 2 米后停下。点击地图或填入相对第一站的位置，例如向右走 3 米填 (3, 0)。' :
    points.length === 2 ? '换个方向走，避免三个测点在同一直线上。X 向右，Y 向下，始终从第一站算起。' :
    points.length === 3 ? '选择另一个角落。保持 Mac 与前几站的高度和朝向一致。' :
    points.length === 4 ? '在前几个测点围成的区域内选一处。满 5 个有效测点后自动尝试估算。' :
    '可继续在不同方向补测。检查下方结果表，结束前记得把 Mac 放回原位。';
  return [`标记第 ${points.length + 1} 站`, help, 'measure', `采集 P${points.length + 1}`];
}

function render() {
  const {active, running, targets, points, estimates, recording, demo} = state;
  const disabled = busy || !online || preview;
  const [title, hint, next, label] = instructions();
  action = next;
  message('title', title);
  message('hint', hint);
  message('phase', `${points.length} 个测点 · ${targets.length} 个目标`);
  message('note', preview ? '示例数据仅用于说明操作，实际误差会受墙壁、遮挡和反射影响。' :
    active ? '测绘期间已暂停固定监测。关闭网页不会结束测绘。' :
    '开始后会暂停信号监测和空间定位。Mac 无法从 RSSI 自动获取自己的坐标。');
  message('banner', preview ? '只读预览 · 使用模拟数据，不会启动扫描或更改你的记录。' :
    demo ? '演示模式 · 读数为模拟数据，测点只保存在内存中。' : '');
  const reason = state.error?.startsWith('Allow Wisp Scanner') ?
    '请在系统设置 → 隐私与安全性 → 定位服务中允许 Wisp Scanner。' : state.error;
  message('warning', requestError || reason);
  message('notice', recording ? (state.repeated ? '已跳过可能来自缓存的快速读数。' : '') : state.notice);
  $('end').hidden = !active || preview;
  $('end').disabled = disabled || !!recording;
  $('coords').hidden = next !== 'measure' && !recording;
  axes.forEach(el => el.disabled = locked());
  $('bar').hidden = !recording;
  if (recording) {
    $('progress').max = recording.target;
    $('progress').value = recording.count;
    $('amount').textContent = `${recording.count} / ${recording.target} 次`;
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
    `已估算 ${estimates.filter(e => e.state === 'located').length} / ${targets.length}` : '';
  message('storage', demo ? '' : '测点和读数保存在本机');
  renderTables();
  renderMap();
}

function renderTables() {
  const {targets, points, estimates, networks, active} = state;
  const names = targets.map(key => networks.find(n => n.id === key)?.name || '');
  const key = JSON.stringify([names, targets, points, estimates, selected, active, locked()]);
  if (key === tableKey) return;
  tableKey = key;
  const advice = {
    few: '至少需要 5 个有效测点',
    geometry: '请换方向或在中间补测',
    weak: '信号差异小，请扩大测量范围',
    uncertain: '多个位置都可能匹配，请补测',
    located: '仅供参考，可继续补测',
  };
  $('column').textContent = number(selected) + ' · dBm';
  $('routers').replaceChildren(...estimates.map((fit, i) => {
    const row = node('tr');
    const choose = node('button', number(i));
    choose.classList.toggle('primary', selected === i);
    choose.setAttribute('aria-pressed', String(selected === i));
    choose.setAttribute('aria-label', '查看路由器 ' + number(i));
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
    row.append(button, title, node('td', `${fit.count} / ${points.length}`),
      node('td', found ? `(${fit.x.toFixed(1)}, ${fit.y.toFixed(1)})` : '暂不确定'),
      node('td', found ? '约 ' + fit.radius.toFixed(1) + ' m' : '—'), node('td', advice[fit.state]));
    return row;
  }));
  $('points').replaceChildren(...points.map(({x,y,levels}, i) => {
    const row = node('tr');
    const cell = node('td');
    if (active) {
      const remove = node('button','移除');
      remove.disabled = locked();
      remove.setAttribute('aria-label', `移除测点 P${i+1}`);
      remove.onclick = () => {
        if (confirm(`删除 P${i+1} 的所有读数并重新估算？`)) send({action:'remove', x, y});
      };
      cell.append(remove);
    }
    row.append(node('td', 'P' + (i+1)), node('td', `${x} / ${y}`), node('td', levels[selected] ?? '—'), cell);
    return row;
  }));
}

function choices() {
  const entries = new Map(state.targets.map(id => [id, {id}]));
  for (const ap of [...state.networks].sort((a,b) => b.seen - a.seen)) entries.set(ap.id, ap);
  const labels = Array.from(entries.values(), ap => {
    const label = node('label');
    const box = node('input');
    box.type = 'checkbox';
    box.value = ap.id;
    box.checked = state.targets.includes(ap.id);
    box.onchange = updateList;
    const info = node('span', ap.name || '未广播名称');
    info.append(node('small', ap.id), node('small', ap.rssi ?
      `${ap.rssi} dBm · 近期可见 ${ap.seen}/${ap.total} 次` : '本轮未收到'));
    label.append(box, info);
    return label;
  });
  $('list').replaceChildren(...labels);
  $('search').value = '';
  message('pick-error','');
  updateList();
  $('selection').showModal();
  $('list').scrollTop = 0;
}

function updateList() {
  const search = $('search').value.trim().toLowerCase();
  let count = 0;
  for (const label of $('list').children) {
    const checked = label.firstChild.checked;
    if (checked) count++;
    label.hidden = !checked && !label.textContent.toLowerCase().includes(search);
  }
  $('count').textContent = `已选 ${count} / 16`;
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
    else if (changed || entering) setPoint(state.points.length ? null : {x:0,y:0});
    render();
    if (changed) map.fit();
  } catch {
    if (id !== revision) return;
    online = false;
    if (state) render();
    message('warning','无法连接 Wisp，正在重试。');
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
      requestError = data.error || '操作失败，请重试。';
    } else if (command.action === 'targets') {
      $('selection').close();
    }
  } catch { requestError = '无法更新，请检查本机服务。'; }
  busy = false;
  if ($('selection').open) {
    message('pick-error',requestError);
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
      requestError = '点击地图或填写 Mac 的 X、Y 坐标，精确到 0.1 米。';
      return render();
    }
    return send({action, ...point});
  }
  if (action) send({action});
};
$('end').onclick = () => {
  if (confirm('请先把 Mac 放回固定位置。现在结束测绘并恢复原先的监测？')) send({action:'end'});
};
$('clear').onclick = () => {
  if (confirm('清空所有测点和路由器估计？空间定位记录会保留。')) send({action:'clear',confirm:true});
};
$('help').onclick = () => $('instructions').showModal();
for (const button of document.querySelectorAll('.close')) button.onclick = () => button.closest('dialog').close();
$('in').onclick = () => map.zoom(1.4);
$('out').onclick = () => map.zoom(1/1.4);
$('fit').onclick = () => map.fit();
for (const input of axes) {
  input.oninput = renderMap;
  input.onchange = () => { if (candidate()) map.fit(); };
}
if (preview) {
  $('example').href = '/survey';
  $('example').textContent = '返回测绘';
}

async function poll() {
  if (!busy && !document.hidden) await refresh();
  if (!preview || !online) setTimeout(poll, 1000);
}
poll();
