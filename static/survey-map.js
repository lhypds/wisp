// A fixed scale on both axes keeps distances and estimated radii in metres.
const ink = '#111', paper = '#fff', limit = 500;
const font = '"Fira Code VF", "Fira Code", ui-monospace, Menlo, Consolas, monospace';
const clamp = (value, min, max) => Math.max(min, Math.min(max, value));
const valid = p => p && [p.x, p.y].every(v => Number.isFinite(v) && Math.abs(v) <= limit);
const snap = v => Math.round(v * 10) / 10 || 0;

function line(ctx, x, y, x2, y2, color, width = 1) {
  ctx.beginPath();
  ctx.moveTo(x, y);
  ctx.lineTo(x2, y2);
  ctx.strokeStyle = color;
  ctx.lineWidth = width;
  ctx.stroke();
}

function circle(ctx, x, y, r, fill, stroke, width = 1) {
  ctx.beginPath();
  ctx.arc(x, y, r, 0, Math.PI * 2);
  ctx.fillStyle = fill;
  ctx.fill();
  ctx.strokeStyle = stroke;
  ctx.lineWidth = width;
  ctx.stroke();
}

function text(ctx, value, x, y, color = ink) {
  ctx.strokeStyle = paper;
  ctx.lineWidth = 4;
  ctx.strokeText(value, x, y);
  ctx.fillStyle = color;
  ctx.fillText(value, x, y);
}

// Use a 1, 2, 5 progression. Never subdivide below the 0.1 m input precision.
function grid(ctx, w, h, origin, scale) {
  // The view can extend past the allowed survey coordinates at a wide zoom.
  const range = limit * scale;
  ctx.fillStyle = '#f4f4f4';
  ctx.fillRect(0, 0, w, h);
  ctx.fillStyle = paper;
  ctx.fillRect(origin.x - range, origin.y - range, 2 * range, 2 * range);
  const unit = 10 ** Math.floor(Math.log10(48 / scale));
  const major = [1, 2, 5, 10].find(n => n * unit * scale >= 48) * unit;
  const divisions = Math.min(Math.round(major * 10), major === unit * 2 ? 4 : 5);
  const minor = major / divisions;
  const step = minor * scale;
  const ticks = [];
  function axis(offset, length, horizontal) {
    for (let i = Math.ceil(-offset / step); i <= (length - offset) / step; i++) {
      const position = offset + i * step;
      const bold = i % divisions === 0;
      const color = !i ? '#666' : bold ? '#d4d4d4' : '#eee';
      if (horizontal) line(ctx, position, 0, position, h, color);
      else line(ctx, 0, position, w, position, color);
      if (bold && position > 30 && position < length - 40) {
        ticks.push([String(snap(i * minor)), horizontal ? position : 16, horizontal ? 13 : position]);
      }
    }
  }
  axis(origin.x, w, true);
  axis(origin.y, h, false);
  ctx.font = '11px ' + font;
  for (const tick of ticks) text(ctx, ...tick, '#555');
  ctx.font = 'bold 11px ' + font;
  text(ctx, 'X →', w - 20, 13);
  text(ctx, 'Y ↓', 17, h - 14);
  const x = w - 14 - major * scale;
  ctx.fillStyle = paper;
  ctx.fillRect(x - 7, h - 34, w - x, 34);
  text(ctx, snap(major) + ' m', (x + w - 14) / 2, h - 24);
  line(ctx, x, h - 10, w - 14, h - 10, ink, 1.5);
  for (const end of [x, w - 14]) line(ctx, end, h - 15, end, h - 9, ink, 1.5);
  return x;
}

// Relocate only the label when markers overlap. Keep an anchor and leader at
// the actual measured point or inferred AP position.
function annotation(point, half, ctx, occupied) {
  const {clientWidth: w, clientHeight: h} = ctx.canvas;
  const fits = (x, y) => x > half + 5 && y > 14 && x < w - half - 5 && y < h - 14 &&
    !occupied.some(p => Math.abs(p.x - x) < half + p.w + 3 && Math.abs(p.y - y) < 14 + p.h);
  // Try successively wider rings in case several APs are close together.
  for (let ring = point.kind === 'ap' ? 0 : 1; ring <= 4; ring++) {
    const count = Math.max(1, 6 * ring);
    for (let i = 0; i < count; i++) {
      const angle = i * Math.PI * 2 / count;
      const x = point.x + Math.sin(angle) * ring * 30;
      const y = point.y - Math.cos(angle) * ring * 26;
      if (!fits(x, y)) continue;
      occupied.push({x, y, w: half, h: 11});
      return {x, y};
    }
  }
  return null;
}

function markers(ctx, points, scale, ruler) {
  const w = ctx.canvas.clientWidth, h = ctx.canvas.clientHeight;
  for (const {x, y, radius, selected} of points) {
    if (!radius) continue;
    ctx.setLineDash([5, 5]);
    circle(ctx, x, y, radius * scale, '#11111108', selected ? ink : '#888', selected ? 1.5 : 1);
    ctx.setLineDash([]);
  }
  const visible = points.filter(p => p.x >= 0 && p.x <= w && p.y >= 0 && p.y <= h);
  const occupied = [
    {x: 0, y: h / 2, w: 26, h}, {x: w / 2, y: 0, w, h: 19},
    {x: w, y: h, w: w - ruler + 7, h: 34},
  ];
  for (const p of visible) {
    if (p.kind !== 'ap') occupied.push({x: p.x, y: p.y, w: 6, h: 6});
  }
  for (const p of visible) {
    const {x, y, kind, selected} = p;
    const label = annotation(p, kind === 'mac' ? 17 : 12, ctx, occupied);
    if (label && (x !== label.x || y !== label.y)) line(ctx, x, y, label.x, label.y, '#555');
    if (kind === 'mac') {
      ctx.setLineDash([3, 3]);
      circle(ctx, x, y, 10, paper, ink, 1.4);
      ctx.setLineDash([]);
      line(ctx, x - 5, y, x + 5, y, ink, 1.5);
      line(ctx, x, y - 5, x, y + 5, ink, 1.5);
    } else if (kind === 'station') {
      ctx.fillStyle = paper;
      ctx.fillRect(x - 5, y - 5, 10, 10);
      ctx.fillStyle = ink;
      ctx.fillRect(x - 3.5, y - 3.5, 7, 7);
    } else {
      circle(ctx, x, y, 3, ink, paper);
    }
    p.label = label;
  }
  ctx.font = 'bold 11px ' + font;
  for (const {label, name, selected, kind} of visible) {
    if (!label) continue;
    const {x, y} = label;
    if (kind === 'station') {
      text(ctx, name, x, y);
      continue;
    }
    if (kind === 'mac') {
      ctx.fillStyle = ink;
      ctx.fillRect(x - 17, y - 10, 34, 20);
    } else {
      circle(ctx, x, y, 11, selected ? ink : paper, ink, 1.3);
    }
    ctx.fillStyle = selected || kind === 'mac' ? paper : ink;
    ctx.fillText(name, x, y);
  }
}

export class SurveyMap {
  constructor(canvas, onSelect) {
    this.canvas = canvas;
    this.auto = true;
    this.points = [];
    this.x = this.y = 0;
    canvas.style.touchAction = 'none';
    let drag;
    const local = event => {
      const rect = canvas.getBoundingClientRect();
      return {x: event.clientX - rect.left, y: event.clientY - rect.top};
    };
    canvas.onpointerdown = event => {
      if (!event.isPrimary || event.button !== 0 || !this.scale) return;
      canvas.setPointerCapture(event.pointerId);
      drag = {start: local(event), x: this.x, y: this.y};
    };
    canvas.onpointermove = event => {
      if (!event.isPrimary || !this.scale) return;
      const cursor = local(event);
      if (drag) {
        const dx = cursor.x - drag.start.x, dy = cursor.y - drag.start.y;
        if (!drag.moved && Math.hypot(dx, dy) < 5) return;
        this.auto = false;
        drag.moved = true;
        this.x = clamp(drag.x - dx / this.scale, -limit, limit);
        this.y = clamp(drag.y - dy / this.scale, -limit, limit);
        this.hover = null;
        canvas.style.cursor = 'grabbing';
      } else {
        this.hover = this.pick(cursor);
      }
      this.draw();
    };
    canvas.onpointerup = event => {
      if (!drag || !event.isPrimary) return;
      const cursor = local(event), candidate = this.pick(cursor);
      if (!drag.moved && Math.hypot(cursor.x - drag.start.x, cursor.y - drag.start.y) < 5 && candidate) {
        onSelect(candidate);
      }
      drag = this.hover = null;
      canvas.style.cursor = this.locked ? 'grab' : 'crosshair';
      this.draw();
    };
    canvas.onpointercancel = () => {
      drag = this.hover = null;
      canvas.style.cursor = this.locked ? 'grab' : 'crosshair';
      this.draw();
    };
    canvas.onpointerleave = () => {
      this.hover = null;
      this.draw();
    };
    canvas.onwheel = event => {
      event.preventDefault();
      const speed = event.deltaMode === 1 ? 16 : event.deltaMode === 2 ? canvas.clientHeight : 1;
      this.zoom(Math.exp(-event.deltaY * speed * 0.002), local(event));
    };
    new ResizeObserver(() => this.auto ? this.fit() : this.draw()).observe(canvas);
  }

  update({points, candidate, estimates, selected, locked}) {
    this.locked = locked;
    this.canvas.style.cursor = locked ? 'grab' : 'crosshair';
    const marks = [];
    if (valid(candidate)) marks.push({x: candidate.x, y: candidate.y, kind: 'mac', name: 'Mac'});
    const aps = estimates.map((e, i) => ({
      ...e, kind: 'ap', name: String(i + 1).padStart(2, '0'), selected: selected === i,
    })).filter(p => p.state === 'located' && valid(p));
    const showAll = selected == null && aps.length <= 3;
    for (const ap of aps.sort((a, b) => b.selected - a.selected)) {
      if (!Number.isFinite(ap.radius) || ap.radius <= 0 || !(showAll || ap.selected)) ap.radius = 0;
      marks.push(ap);
    }
    points.forEach((p, i) => {
      if (valid(p)) marks.push({x: p.x, y: p.y, kind: 'station', name: 'P' + (i + 1)});
    });
    const outside = this.scale && marks.some(p => {
      const {x, y} = this.project(p);
      return x < 20 || x > this.canvas.clientWidth - 20 || y < 20 || y > this.canvas.clientHeight - 20;
    });
    this.points = marks;
    if (!this.scale || (this.auto && (!this.initialized || outside))) this.fit();
    else this.draw();
    this.initialized = true;
  }

  fit() {
    const {clientWidth: w, clientHeight: h} = this.canvas;
    if (w < 120 || h < 120) return;
    const xs = [], ys = [];
    for (const {x, y, radius = 0} of this.points) {
      xs.push(x - radius, x + radius);
      ys.push(y - radius, y + radius);
    }
    if (!xs.length) { xs.push(0); ys.push(0); }
    const left = Math.min(...xs), right = Math.max(...xs);
    const top = Math.min(...ys), bottom = Math.max(...ys);
    this.x = (left + right) / 2;
    this.y = (top + bottom) / 2;
    this.scale = Math.min(90, (w - 100) / Math.max(5, right - left), (h - 100) / Math.max(4, bottom - top));
    this.auto = true;
    this.hover = null;
    this.draw();
  }

  zoom(factor, anchor) {
    if (!this.scale || !Number.isFinite(factor) || factor <= 0) return;
    const {clientWidth: w, clientHeight: h} = this.canvas;
    const scale = clamp(this.scale * factor, Math.min(w - 100, h - 100) / 1000, 480);
    // Keep the point below the pointer stationary during wheel zoom.
    if (anchor) {
      this.x = clamp(this.x + (anchor.x - w / 2) * (1 / this.scale - 1 / scale), -limit, limit);
      this.y = clamp(this.y + (anchor.y - h / 2) * (1 / this.scale - 1 / scale), -limit, limit);
    }
    this.scale = scale;
    this.auto = false;
    this.hover = null;
    this.draw();
  }

  project({x, y}) {
    return {x: this.canvas.clientWidth / 2 + (x - this.x) * this.scale,
            y: this.canvas.clientHeight / 2 + (y - this.y) * this.scale};
  }

  pick({x, y}) {
    if (this.locked) return null;
    const point = {x: snap(this.x + (x - this.canvas.clientWidth / 2) / this.scale),
                   y: snap(this.y + (y - this.canvas.clientHeight / 2) / this.scale)};
    return valid(point) ? point : null;
  }

  draw() {
    const canvas = this.canvas;
    const w = canvas.clientWidth, h = canvas.clientHeight;
    if (!this.scale || w < 120 || h < 120) return;
    const ratio = Math.min(2, window.devicePixelRatio || 1);
    if (canvas.width !== Math.round(w * ratio)) canvas.width = Math.round(w * ratio);
    if (canvas.height !== Math.round(h * ratio)) canvas.height = Math.round(h * ratio);
    const ctx = canvas.getContext('2d');
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.lineJoin = 'round';
    const ruler = grid(ctx, w, h, this.project({x: 0, y: 0}), this.scale);
    markers(ctx, this.points.map(p => ({...p, ...this.project(p)})), this.scale, ruler);
    if (this.hover && !this.locked) {
      const {x, y} = this.project(this.hover);
      line(ctx, x - 6, y, x + 6, y, ink);
      line(ctx, x, y - 6, x, y + 6, ink);
      text(ctx, this.hover.x + ', ' + this.hover.y, clamp(x, 52, w - 52), y > 40 ? y - 19 : y + 19);
    }
  }
}
