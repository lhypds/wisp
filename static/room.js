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
    return `各区只有 ${issue.count} 个共同稳定信号，需要 ${issue.required} 个。请检查已选 Wi-Fi，换掉不稳定的信号后重新采集。`;
  const names = issue.pair.map(id => id === 'empty' ? '空房' : id + ' 区');
  return `${names.join(' 与 ')} 的信号过于相似。请重新采集，或尝试更大的分区。`;
}

function result(guide) {
  const {error, running, capture, fix, age, required} = state;
  if (!connected) return ['服务离线', '正在重新连接 Wisp…'];
  if (state.surveying) return ['定位已暂停', '移动 Mac 期间不会推断人员位置。'];
  if (error) return ['扫描已停止', '请根据提示检查系统设置。'];
  if (!running) return ['等待扫描', '开始扫描后会显示可用信号和更新间隔。'];
  if (capture) return ['采集中', '本轮结束后会自动保存记录。'];
  if (fix.state === 'stale') return ['等待更新', '上次扫描已超过 15 秒，位置已隐藏。'];
  if (age == null) return ['正在扫描', '等待第一次扫描结果。'];
  if (guide.step === 1) return ['尚未设置', '空间定位需要至少 3 个不同接入点的信号。'];
  if (guide.available < required) return ['信号不足', `已选 Wi-Fi 中需要至少 ${required} 个可用。`];
  if (guide.step === 2) return ['等待空房记录', '采集无人时的信号，作为判断各区的基准。'];
  if (guide.step === 3) return ['等待分区记录', `空房已采集。再采集 ${2 - guide.count} 个不同分区即可自动定位。`];
  return {
    located: [fix.zone + ' 区', `${fix.support} 个信号参与匹配。黑色区域为当前估计位置。`],
    uncertain: ['尚未确定', '需要连续多次匹配。分区信号相近时，位置会暂时隐藏。'],
    insufficient: ['信号不足', '各区共同可用的信号过少。'],
    empty: ['接近空房', '当前信号与空房记录最相似。'],
  }[fix.state] || ['分析中', '等待下一次完整扫描。'];
}

function guideView(guide, blocked) {
  const {room, trained, capture, repeated, fix} = state;
  const zones = cells(room);
  $('guide-title').textContent = preview ? '定位示例' : '定位向导';
  $('trained-count').textContent = `已采集 ${guide.count} / ${zones.length} 区`;
  Array.from($('steps').children).forEach((li, i) => {
    const done = i + 1 < guide.step;
    li.classList.toggle('done', done);
    if (i + 1 === guide.step) li.setAttribute('aria-current','step');
    else li.removeAttribute('aria-current');
    li.firstElementChild.textContent = done ? '✓' : i + 1;
  });
  action = guide.action;
  const title = preview ? '模拟定位已开启' : guide.title;
  message($('task'), connected ? title : '正在重新连接');
  $('hint').textContent = !connected ? '已暂停显示定位结果，恢复连接后会自动更新。' :
    preview ? '示例使用模拟信号。地图斜纹表示采集过的分区，黑色块表示当前匹配的分区。' : guide.hint;
  $('next').hidden = preview || !action;
  $('next').disabled = blocked;
  $('next').textContent = guide.label;
  $('next').classList.toggle('primary', action !== 'cancel');
  $('progress').parentElement.hidden = !capture;
  if (capture) {
    $('progress').max = capture.target;
    $('progress').value = capture.count;
    $('amount').textContent = `${capture.count} / ${capture.target} 次`;
  }
  message($('delay'), !capture ? '' : repeated ? '已跳过重复读数，请等待下一轮扫描。' :
    ['insufficient', 'stale'].includes(fix.state) ? '信号不足，正在等待下一轮有效扫描。' : '');
  const key = [room.cols, room.rows, ...trained].join();
  if ($('zone').dataset.key !== key) {
    const options = [new Option('选择分区…', ''), ...['empty', ...zones].map(id => {
      const label = id === 'empty' ? '空房' : id + ' 区';
      return new Option(label + (trained.includes(id) ? '  ✓' : ''), id);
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
  const guide = progress(state, selected);
  const blocked = !connected || pending || preview || state.surveying;
  $('moving').hidden = !state.surveying;
  guideView(guide, blocked);
  const [title, detail] = result(guide);
  message($('location'), title);
  $('detail').textContent = detail;
  $('location').parentElement.classList.toggle('match', connected && fix.state === 'located');
  $('preview').textContent = preview ? '返回实时页面' : '查看示例';
  $('preview').href = preview ? '/' : '/?preview';
  $('preview').hidden = demo && !preview;
  message($('banner'), preview ? '模拟预览 · 示例信号与真实扫描相互独立，预览不会更改你的设置。' :
    demo ? '演示模式 · 使用模拟信号，设置仅保留到演示结束。' : '');
  const reason = state.error?.startsWith('Allow Wisp Scanner') ?
    '请在 macOS 系统设置 → 隐私与安全性 → 定位服务中允许 Wisp Scanner，然后重新开始扫描。' : state.error;
  message($('warning'), connected ? reason || controlError : '连接中断，正在重试。');
  message($('quality'), quality(state.issue));
  $('stop').hidden = preview || !running || state.surveying;
  $('stop').disabled = blocked;
  $('scanner').textContent = !connected ? '离线' : state.surveying ? '测绘中' : demo ? '模拟信号' : running ? '扫描中' : '未扫描';
  $('scanner').classList.toggle('active', connected && running);
  $('size').textContent = `${room.width} × ${room.depth} m · ${room.cols} 列 ${room.rows} 行`;
  const movement = $('flat').getAttribute('aria-pressed') === 'true' ? '' : '拖动旋转';
  const click = preview ? '' : trained.includes('empty') ? '点击分区选择采集目标' : '采集空房后可选分区';
  $('gesture').textContent = [movement, click].filter(Boolean).join(' · ');
  $('found').textContent = connected && age != null && fix.state !== 'stale' ? networks.length : '—';
  $('usable').textContent = connected ? `${guide.available}/${room.aps.length}` : '—';
  $('period').textContent = connected && period != null ? period.toFixed(1) + ' s' : '—';
  $('stamp').textContent = connected && age != null ?
    (state.repeated ? '已跳过重复读数 · ' : '') + `${Math.floor(age)} 秒前更新` : '';
  $('selected-count').textContent = `${room.aps.length} 个`;
  $('settings').hidden = $('choose').hidden = preview;
  $('settings').disabled = blocked || !!capture;
  $('choose').disabled = blocked || !!capture || !(networks.length || room.aps.length);
  const missing = room.aps.filter(ap => ap.x == null).length;
  const outside = room.aps.some(({x,y,z}) =>
    x < 0 || x > room.width || y < 0 || y > room.depth || z < 0 || z > 6);
  message($('map-note'), [
    missing ? `${missing} 个未填坐标的信号仍参与匹配，地图上只标出已知位置。` : '',
    outside ? '箭头表示房间外的接入点方向。' : '',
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
    `附近发现 ${signals.size} 个信号。点击「选择 Wi-Fi」，每台路由器只选一个稳定信号。` :
    '扫描后可在这里管理已选的 Wi-Fi。无需连接其他路由器或输入密码。';
  const body = $('signals').tBodies[0];
  const key = JSON.stringify([room.aps, room.aps.map(a => signals.get(a.id)), connected]);
  if (key === tableKey) return;
  tableKey = key;
  body.replaceChildren(...room.aps.map(({id, x, y, z}, i) => {
    const ap = connected && signals.get(id);
    const row = element('tr');
    const name = element('td', ap?.name || '—');
    name.append(element('small', id));
    const power = element('td', ap ? ` ${ap.rssi} dBm` : '未收到');
    if (ap) {
      const bar = element('meter');
      bar.min = -100;
      bar.max = -30;
      bar.value = ap.rssi;
      power.prepend(bar);
    }
    row.append(element('td', String(i+1).padStart(2, '0')), name,
      element('td', ap ? `${ap.seen} / ${ap.total}` : '—'), power, element('td', ap?.channel || '—'),
      element('td', x == null ? '未填写' : `${x} / ${y} / ${z}`));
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
  else message($('warning'), '正在重新连接 Wisp…');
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
    if (!response.ok) error = (await response.json()).error || '无法更新设置。';
  } catch { error = '无法更新设置，请检查本机服务。'; }
  const formError = document.querySelector('dialog[open] .form-error');
  if (error && formError) message(formError, error);
  else controlError = error;
  pending = false;
  await refresh();
  return !error;
}

$('help').onclick = () => $('instructions').showModal();
$('stop').onclick = () => {
  if (!state.capture || confirm('停止扫描会取消本次采集，确定停止？')) send({action: 'stop'});
};
$('next').onclick = () => {
  if (action === 'choose') return choose();
  if (action === 'capture') return send({action, zone: selected});
  if (action) send({action});
};
$('zone').onchange = e => select(e.target.value || null);
$('forget').onclick = () => {
  if (confirm('确定删除所选记录？删除后需要重新采集。')) send({action: 'forget', zone: selected});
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
  if (clear && !confirm('更换 Wi-Fi 或修改房间设置会清除已有采集记录，需要重新采集。确定保存？')) return;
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
  $('count').textContent = `已选 ${count} 个` + (count < 3 ? `，还需 ${3 - count} 个` : '');
}

function option(ap, saved) {
  const row = element('div', null, 'choice');
  const label = element('label', null, 'ap-info');
  const box = element('input');
  box.type = 'checkbox';
  box.value = ap.id;
  box.checked = !!saved;
  const details = element('span', ap.name || '未知网络');
  details.append(element('small', ap.id));
  details.append(element('small', ap.rssi ?
    `${ap.rssi} dBm · CH ${ap.channel || '—'} · 近期可见 ${ap.seen}/${ap.total} 次` : '未收到'));
  label.append(box, details);
  const placement = element('details');
  placement.hidden = !saved;
  placement.append(element('summary', saved?.x == null ? '填写坐标（选填）' : `坐标　${saved.x} / ${saved.y} / ${saved.z} m`));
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
  $('bounds').textContent = '每台路由器选一个信号，优先选近期经常可见的。坐标只用于在地图上标记路由器，可稍后补填。以房间左上角为原点，X 向右、Y 向下、Z 向上，单位为米。';
  $('filter').value = '';
  $('no-match').hidden = true;
  const entries = new Map(draft.aps.map(a => [a.id, a]));
  for (const ap of [...state.networks].sort((a, b) => b.seen - a.seen)) entries.set(ap.id, ap);
  $('options').replaceChildren(...Array.from(entries.values(),
    ap => option(ap, draft.aps.find(a => a.id === ap.id))));
  updateCount();
  $('options').scrollTop = 0;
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
        return message(options.querySelector('.form-error'), '请填全 X、Y、Z，或留空这三个坐标。');
      }
      for (const field of fields) point[field.name] = field.valueAsNumber;
    }
    aps.push(point);
  }
  draft.aps = aps;
  saveLayout($('selection'));
};

async function poll() {
  if (!pending && !document.hidden) await refresh();
  setTimeout(poll, 800);
}
poll();
