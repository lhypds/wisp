// Progress is derived from saved fingerprints so a reload resumes the right step.
export function cells(room) {
  return Array.from({length: room.cols * room.rows}, (_, i) =>
    String.fromCharCode(65 + i % room.cols) + (Math.floor(i / room.cols) + 1));
}

export function nextTarget(state) {
  if (state.capture) return state.capture.zone;
  if (!state.trained.includes('empty')) return 'empty';
  if (state.trained.length >= 3) return null;
  return cells(state.room).find(z => !state.trained.includes(z)) ?? null;
}

export function progress(state, selected) {
  const {room, trained, running, networks, capture, required, fix, delay, frames} = state;
  const visible = new Set(networks.map(n => n.id));
  const available = room.aps.filter(ap => visible.has(ap.id)).length;
  const baseline = trained.includes('empty');
  const count = trained.length - Number(baseline);
  const step = room.aps.length < 3 ? 1 : !baseline ? 2 : count < 2 ? 3 : 4;
  const describe = (title, hint, action = '', label = '') =>
    ({step, available, count, title, hint, action, label});
  if (state.surveying) return describe('正在测绘路由器', '将 Mac 放回固定位置后，结束测绘即可继续。已采集的记录保持不变。');
  if (capture) {
    const target = capture.zone === 'empty' ? '空房' : capture.zone + ' 区';
    const hint = capture.zone === 'empty' ? '请离开房间，采集结束前保持空房。' :
      `请到 ${target}，在区内轻微走动，直到采集完成。`;
    return describe(capture.wait ? `${capture.wait} 秒后开始采集` : `正在采集${target}`, hint, 'cancel', '取消采集');
  }
  if (!running)
    return describe(state.error ? '扫描已停止' : '扫描附近的 Wi-Fi',
      room.aps.length ? '已保存你的设置。开始扫描后，按提示继续。' :
        '固定好 Mac。定位需要至少 3 台不同位置的路由器，无需连接它们或输入密码。', 'start', '开始扫描');
  if (state.age == null)
    return describe('正在扫描附近的 Wi-Fi', '首次扫描可能需要几秒。若系统询问，请允许 Wisp Scanner 使用定位服务。');
  if (fix.state === 'stale')
    return describe('等待新的扫描结果', '超过 15 秒没有新数据。已暂停定位，保留已采集的记录。');
  if (room.aps.length < 3) {
    const needed = 3 - room.aps.length;
    if (networks.length === 0)
      return describe('还没有发现 Wi-Fi', '请确认 Wi-Fi 已打开。扫描会自动重试。');
    return describe(needed === 3 ? '选择至少 3 个 Wi-Fi' : `再选 ${needed} 个 Wi-Fi`,
      '优先选位置不同、经常能扫到的路由器。每台只选一个信号，坐标可以稍后填。', 'choose', '选择 Wi-Fi');
  }
  if (available < required)
    return describe('可用信号不足', `已选 ${room.aps.length} 个信号，本轮可用 ${available} 个，需要至少 ${required} 个。可等待下一次扫描，或更换不稳定的信号。`,
      'choose', '检查已选 Wi-Fi');
  if (!baseline || selected === 'empty') {
    return describe(baseline ? '重新采集空房' : '采集空房信号',
      `先确认房间大小和 Mac 位置。点击后请在 ${delay} 秒内离开房间，等待 ${frames} 次有效扫描完成。`,
      'capture', baseline ? '重新采集空房' : '开始采集空房');
  }
  if (selected && trained.includes(selected))
    return describe(`${selected} 区已采集`, `重新采集将替换该区的记录。点击后请在 ${delay} 秒内进入 ${selected} 区，等待 ${frames} 次有效扫描完成。`,
      'capture', `重新采集 ${selected} 区`);
  if (step === 4 && !selected)
    return describe('定位已开启', count === room.cols * room.rows ?
      '所有分区均已采集。保持 Mac 不动，查看地图上的估计位置。' :
      '保持 Mac 不动。选中地图上的其他分区，继续采集以扩大覆盖范围。');
  const target = selected || nextTarget(state);
  const column = target.charCodeAt(0) - 64;
  return describe(step === 4 ? `补充采集 ${target} 区` : `采集第 ${count + 1} 个分区`,
    `${target} 在俯视图第 ${target.slice(1)} 行、第 ${column} 列。点击后请在 ${delay} 秒内走到该区，在区内轻微走动，等待 ${frames} 次有效扫描完成。`,
    'capture', `开始采集 ${target} 区`);
}
