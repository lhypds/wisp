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

// t translates a key with {name} parameters. The page passes i18n.js's t;
// tests pass a translator built from the English dictionary.
export function progress(state, selected, t = key => key) {
  const {room, trained, running, networks, capture, required, fix, delay, frames} = state;
  const visible = new Set(networks.map(n => n.id));
  const available = room.aps.filter(ap => visible.has(ap.id)).length;
  const baseline = trained.includes('empty');
  const count = trained.length - Number(baseline);
  const step = room.aps.length < 3 ? 1 : !baseline ? 2 : count < 2 ? 3 : 4;
  const describe = (title, hint, action = '', label = '') =>
    ({step, available, count, title, hint, action, label});
  if (state.surveying) return describe(t('guide.surveying'), t('guide.surveyingHint'));
  if (capture) {
    const empty = capture.zone === 'empty';
    const target = empty ? t('room.emptyRoom') : t('room.zone', {zone: capture.zone});
    const hint = empty ? t('guide.leaveHint') : t('guide.zoneHint', {target});
    return describe(capture.wait ? t('guide.captureIn', {n: capture.wait}) : t('guide.capturing', {target}),
      hint, 'cancel', t('guide.cancel'));
  }
  if (!running)
    return describe(state.error ? t('guide.stopped') : t('guide.scanNearby'),
      room.aps.length ? t('guide.savedHint') : t('guide.firstHint'), 'start', t('guide.start'));
  if (state.age == null)
    return describe(t('guide.scanning'), t('guide.scanningHint'));
  if (fix.state === 'stale')
    return describe(t('guide.stale'), t('guide.staleHint'));
  if (room.aps.length < 3) {
    const needed = 3 - room.aps.length;
    if (networks.length === 0)
      return describe(t('guide.noWifi'), t('guide.noWifiHint'));
    return describe(needed === 3 ? t('guide.chooseThree') : t('guide.chooseMore', {n: needed}),
      t('guide.chooseHint'), 'choose', t('guide.choose'));
  }
  if (available < required)
    return describe(t('guide.lowSignals'),
      t('guide.lowSignalsHint', {selected: room.aps.length, available, required}),
      'choose', t('guide.check'));
  if (!baseline || selected === 'empty') {
    return describe(baseline ? t('guide.rerecordEmpty') : t('guide.recordEmpty'),
      t('guide.emptyHint', {delay, frames}),
      'capture', baseline ? t('guide.rerecordEmpty') : t('guide.startEmpty'));
  }
  if (selected && trained.includes(selected))
    return describe(t('guide.zoneDone', {zone: selected}), t('guide.zoneDoneHint', {zone: selected, delay, frames}),
      'capture', t('guide.rerecordZone', {zone: selected}));
  if (step === 4 && !selected)
    return describe(t('guide.located'),
      count === room.cols * room.rows ? t('guide.allDone') : t('guide.moreZones'));
  const target = selected || nextTarget(state);
  const column = target.charCodeAt(0) - 64;
  return describe(step === 4 ? t('guide.extraZone', {zone: target}) : t('guide.nthZone', {n: count + 1}),
    t('guide.zonePlace', {zone: target, row: target.slice(1), col: column, delay, frames}),
    'capture', t('guide.startZone', {zone: target}));
}
