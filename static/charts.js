// Draw at the display's pixel density while keeping all coordinates in CSS pixels.
const mint = '#50edcb', orange = '#ffad61', violet = '#b09bff';
const color = state => state === 'motion' ? orange : state === 'calibrating' ? violet : mint;

function prepare(canvas) {
  const w = canvas.clientWidth, h = canvas.clientHeight;
  const scale = Math.min(2, window.devicePixelRatio || 1);
  if (canvas.width !== w * scale || canvas.height !== h * scale) {
    canvas.width = w * scale;
    canvas.height = h * scale;
  }
  const ctx = canvas.getContext('2d');
  ctx.setTransform(scale, 0, 0, scale, 0, 0);
  ctx.clearRect(0, 0, w, h);
  ctx.font = '11px ui-monospace, Menlo, monospace';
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

  ctx.fillStyle = '#91a6ba';
  for (let i = 0; i <= 30; i++) {
    const a = project(i / 30, 0);
    line(ctx, a, project(i / 30, 1), i % 5 ? '#1b2c38' : '#2b4250');
    if (i % (w > 550 ? 5 : 10) === 0) {
      ctx.fillText(i === 30 ? 'Now' : `−${30 - i}s`, a[0], a[1] + 16);
    }
  }
  const step = Math.ceil((high - low) / (w > 450 ? 25 : 15)) * 5;
  for (let i = low; i <= high; i++) {
    const z = (i - low) / (high - low);
    const a = project(1, z);
    const major = (i - low) % step === 0;
    line(ctx, project(0, z), a, major ? '#2b4250' : '#1b2c38');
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
  let recent = [], previous;
  for (const sample of history) {
    if (sample.rssi === null || sample.t - previous > 1) recent = [];
    previous = sample.t;
    if (sample.rssi === null || now - sample.t > 32) continue;
    recent.push(sample);
    while (sample.t - recent[0].t >= 2) recent.shift();
    const x = 1 - (now - sample.t) / 30;
    if (x < 0) continue;
    const weights = recent.map(s => kernel(s.rssi));
    const a = project(x, 0), b = project(x, 1);
    const light = ctx.createLinearGradient(a[0], 0, b[0], 0);
    const tint = color(sample.state);
    ctx.beginPath();
    for (let j = 0; j <= steps; j++) {
      const density = weights.reduce((sum, row) => sum + row[j], 0) / weights.length;
      const z = j / steps;
      ctx.lineTo(...project(x, z, density));
      if (j % 2 === 0 || j === steps) {
        const opacity = Math.round(22 + 233 * Math.min(1, density * 2.8));
        light.addColorStop(z, tint + opacity.toString(16));
      }
    }
    ctx.fillStyle = '#0b1922';
    ctx.fill();
    ctx.strokeStyle = light;
    ctx.lineWidth = Math.max(0.8, Math.min(1.3, w / 580));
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
  const right = mini ? w : w - 16;
  const top = mini ? 1 : 12, bottom = mini ? h - 1 : h - 24;
  const x = t => right - (now - t) * (right - left) / seconds;
  const y = value => bottom - (value - low) * (bottom - top) / (high - low);

  if (!mini) {
    ctx.fillStyle = '#91a6ba';
    ctx.textAlign = 'right';
    const rows = signal ? (high - low) / 5 : high;
    const step = Math.ceil(rows / 4);
    for (let i = 0; i <= rows; i += step) {
      const v = low + (signal ? i * 5 : i);
      ctx.fillText(v + (i ? '' : signal ? ' dBm' : ' dB'), left - 8, y(v));
      line(ctx, [left, y(v)], [right, y(v)], '#263441');
    }
    ctx.textAlign = 'center';
    for (let i = 0; i <= seconds; i += seconds / (w > 470 ? 6 : 3)) {
      const tick = x(now - i);
      ctx.fillText(i ? `−${i}s` : 'Now', tick, bottom + 17);
      line(ctx, [tick, top], [tick, bottom], '#1e2b36');
    }
  }
  let previous;
  for (const sample of samples) {
    if (previous && sample.t - previous.t <= 1) {
      const a = x(previous.t), b = x(sample.t);
      if (!mini && sample.state === 'motion') {
        ctx.fillStyle = '#ffad6115';
        ctx.fillRect(a, top, b - a, bottom - top);
      }
      if (previous[key] !== null && sample[key] !== null) {
        const stroke = mini ? (signal ? '#64cbff' : mint) : color(sample.state);
        line(ctx, [a, y(previous[key])], [b, y(sample[key])], stroke, mini ? 1.5 : 1.9);
      }
    }
    previous = sample;
  }
  if (!mini && !signal) {
    ctx.beginPath();
    let last;
    for (const sample of samples) {
      if (sample.threshold === null) {
        last = null;
        continue;
      }
      const p = [x(sample.t), y(sample.threshold)];
      if (!last || sample.t - last.t > 1) ctx.moveTo(...p);
      else ctx.lineTo(...p);
      last = sample;
    }
    ctx.strokeStyle = '#99acc3';
    ctx.lineWidth = 1.3;
    ctx.setLineDash([5, 5]);
    ctx.stroke();
    ctx.setLineDash([]);
  }
}
