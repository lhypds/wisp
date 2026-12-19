import {t} from './i18n.js';

// Draw at the display's pixel density while keeping all coordinates in CSS pixels.
const ink = '#111111', muted = '#666666', grid = '#dddddd', fine = '#eeeeee';
const style = {
  quiet: {tone: muted, width: 1, dash: []},
  motion: {tone: ink, width: 2.5, dash: []},
  calibrating: {tone: muted, width: 1, dash: [4, 3]},
};
const elapsed = seconds => seconds ? t('signal.axis.ago', {n: seconds}) : t('signal.axis.now');

function prepare(canvas) {
  const w = canvas.clientWidth, h = canvas.clientHeight;
  const scale = Math.min(2, window.devicePixelRatio || 1);
  const width = Math.round(w * scale), height = Math.round(h * scale);
  if (canvas.width !== width || canvas.height !== height) {
    canvas.width = width;
    canvas.height = height;
  }
  const ctx = canvas.getContext('2d');
  ctx.setTransform(scale, 0, 0, scale, 0, 0);
  ctx.clearRect(0, 0, w, h);
  ctx.font = '11px ui-monospace, Menlo, "PingFang SC", monospace';
  ctx.setLineDash([]);
  ctx.lineJoin = 'round';
  ctx.lineCap = 'round';
  ctx.textBaseline = 'middle';
  ctx.textAlign = 'center';
  return {ctx, w, h};
}

function line(ctx, a, b, stroke, width = 1) {
  ctx.beginPath();
  ctx.moveTo(...a);
  ctx.lineTo(...b);
  ctx.strokeStyle = stroke;
  ctx.lineWidth = width;
  ctx.stroke();
}

function signalRange(samples) {
  const values = samples.map(s => s.rssi).filter(v => v !== null);
  if (!values.length) return [-60, -40];
  return [Math.floor((Math.min(...values) - 4) / 5) * 5,
          Math.ceil((Math.max(...values) + 4) / 5) * 5];
}

export function surface(canvas, history, yaw, pitch) {
  const {ctx, w, h} = prepare(canvas);
  const now = history.at(-1).t;
  const [low, high] = signalRange(history.filter(s => now - s.t <= 32));
  const depth = 0.64, height = 0.24;
  const c = Math.cos(yaw), s = Math.sin(yaw), tilt = Math.sin(pitch);
  const width = w - (w > 450 ? 108 : 75);
  const scaleX = width / (c + depth * s);
  const scaleY = (h - 43) / ((s + depth * c) * tilt + height * Math.cos(pitch));

  // Orthographic projection of time, signal strength and local density.
  function project(x, z, y = 0) {
    return [
      (w > 450 ? 42 : 25) + (c * x + depth * s * z) * scaleX,
      h - 28 - (((1 - x) * s + depth * c * z) * tilt + height * Math.cos(pitch) * y) * scaleY,
    ];
  }

  const timeWidth = project(1, 0)[0] - project(0, 0)[0];
  const timeStep = timeWidth > 390 ? 5 : timeWidth > 180 ? 10 : timeWidth > 110 ? 15 : 30;
  ctx.fillStyle = muted;
  for (let i = 0; i <= 30; i++) {
    const a = project(i / 30, 0);
    line(ctx, a, project(i / 30, 1), i % 5 ? fine : grid);
    if (i % timeStep === 0) {
      ctx.fillText(elapsed(30 - i), a[0], a[1] + 16);
    }
  }
  const depthHeight = project(1, 0)[1] - project(1, 1)[1];
  const labels = Math.max(1, Math.min(5, Math.floor(depthHeight / 18)));
  const step = Math.ceil((high - low) / (5 * labels)) * 5;
  for (let i = low; i <= high; i++) {
    const z = (i - low) / (high - low);
    const a = project(1, z);
    const major = (i - low) % step === 0;
    line(ctx, project(0, z), a, major ? grid : fine);
    if (major) {
      ctx.textAlign = 'left';
      ctx.fillText(i + (i === low ? ' dBm' : ''), a[0] + 9, a[1]);
    }
  }

  // A cross-section is a smoothed histogram of the preceding 2 s of RSSI.
  // A 1 dB Gaussian kernel interpolates the radio's integer measurements.
  const steps = Math.min(160, (high - low) * 5);
  const kernels = new Map();
  function kernel(rssi) {
    if (!kernels.has(rssi)) {
      kernels.set(rssi, Array.from({length: steps + 1}, (_, j) => {
        const delta = low + (high - low) * j / steps - rssi;
        return Math.exp(-0.5 * delta * delta);
      }));
    }
    return kernels.get(rssi);
  }

  // Paint far to near. Opaque skirts hide the rear contours of each ridge.
  // Give each visible contour a few pixels, including on small screens.
  // All readings still contribute to the histogram, even between contours.
  const spacing = 30 * 6 / Math.max(1, timeWidth);
  let recent = [], previous;
  for (let i = 0; i < history.length; i++) {
    const sample = history[i], next = history[i + 1];
    if (sample.rssi === null || sample.t - previous > 1) recent = [];
    previous = sample.t;
    if (sample.rssi === null || now - sample.t > 32) continue;
    recent.push(sample);
    while (sample.t - recent[0].t >= 2) recent.shift();
    const x = 1 - (now - sample.t) / 30;
    if (x < 0) continue;
    if (next?.state === sample.state && next.t - sample.t <= 1 &&
        Math.floor(sample.t / spacing) === Math.floor(next.t / spacing)) continue;
    const weights = recent.map(s => kernel(s.rssi));
    const a = project(x, 0), b = project(x, 1);
    const light = ctx.createLinearGradient(a[0], 0, b[0], 0);
    const {tone, width, dash} = style[sample.state];
    ctx.beginPath();
    for (let j = 0; j <= steps; j++) {
      const density = weights.reduce((sum, row) => sum + row[j], 0) / weights.length;
      const z = j / steps;
      ctx.lineTo(...project(x, z, density));
      if (j % 2 === 0 || j === steps) {
        const opacity = Math.round(24 + 231 * Math.min(1, density * 4));
        light.addColorStop(z, tone + opacity.toString(16));
      }
    }
    ctx.fillStyle = '#ffffff';
    ctx.fill();
    ctx.strokeStyle = light;
    ctx.lineWidth = Math.min(width, 1.8);
    ctx.setLineDash(dash);
    ctx.stroke();
  }
}

export function trace(canvas, history, key, seconds, mini = false) {
  const {ctx, w, h} = prepare(canvas);
  const now = history.at(-1).t;
  const samples = history.filter(s => now - s.t <= seconds);
  const signal = key === 'rssi';
  let [low, high] = signal ? signalRange(samples) :
    [0, Math.max(3, ...samples.map(s => Math.ceil(Math.max(s.variation, s.threshold) * 1.12)))];
  if (mini) {
    const values = samples.map(s => s[key]).filter(v => v !== null);
    if (!values.length) return;
    low = Math.min(...values) - 0.3;
    high = Math.max(...values) + 0.3;
  }
  const left = mini ? 0 : signal ? 56 : 42;
  const right = mini ? w : w - 18;
  const top = mini ? 1 : 12, bottom = mini ? h - 1 : h - 24;
  const x = t => right - (now - t) * (right - left) / seconds;
  const y = value => bottom - (value - low) * (bottom - top) / (high - low);

  if (!mini) {
    ctx.fillStyle = muted;
    ctx.textAlign = 'right';
    const rows = signal ? (high - low) / 5 : high;
    const step = Math.ceil(rows / 4);
    for (let i = 0; i <= rows; i += step) {
      const v = low + (signal ? i * 5 : i);
      ctx.fillText(v + (i ? '' : signal ? ' dBm' : ' dB'), left - 8, y(v));
      line(ctx, [left, y(v)], [right, y(v)], grid);
    }
    ctx.textAlign = 'center';
    for (let i = 0; i <= seconds; i += seconds / (w > 470 ? 6 : 3)) {
      const tick = x(now - i);
      ctx.fillText(elapsed(i), tick, bottom + 17);
      line(ctx, [tick, top], [tick, bottom], fine);
    }
  }
  if (!mini) {
    ctx.fillStyle = '#e7e7e7';
    for (let i = 1; i < samples.length; i++) {
      const a = samples[i - 1], b = samples[i];
      if (b.state !== 'motion' || b.t - a.t > 1) continue;
      const start = Math.floor(x(a.t));
      ctx.fillRect(start, top, Math.ceil(x(b.t)) - start, bottom - top);
    }
  }
  function series(field, tone, width, dash = [], state) {
    ctx.beginPath();
    let last = null;
    for (let i = 1; i < samples.length; i++) {
      const a = samples[i - 1], b = samples[i];
      if (a[field] === null || b[field] === null || b.t - a.t > 1 || (state && b.state !== state)) continue;
      if (a !== last) ctx.moveTo(x(a.t), y(a[field]));
      ctx.lineTo(x(b.t), y(b[field]));
      last = b;
    }
    ctx.strokeStyle = tone;
    ctx.lineWidth = width;
    ctx.setLineDash(dash);
    ctx.stroke();
  }

  if (mini) series(key, ink, 1.2);
  else if (signal) {
    for (const [state, {tone, width, dash}] of Object.entries(style)) {
      series(key, tone, width, dash, state);
    }
  } else {
    series(key, ink, 1.6);
    series('threshold', muted, 1.2, [5, 4]);
  }
}
