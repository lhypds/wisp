// A fixed scale on all axes keeps distances and estimated radii in metres.
// The top view takes clicks. The 3D view adds the measured and fitted heights.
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

// A small router: a box with two antennas and a signal arc. Its centre is the
// estimated position.
function router(ctx, x, y) {
  ctx.lineCap = 'round';
  for (const [color, extra] of [[paper, 2.4], [ink, 0]]) {
    ctx.strokeStyle = ctx.fillStyle = color;
    ctx.lineWidth = 1.6 + extra;
    ctx.beginPath();
    ctx.moveTo(x - 6, y - 1);
    ctx.lineTo(x - 8, y - 9);
    ctx.moveTo(x + 6, y - 1);
    ctx.lineTo(x + 8, y - 9);
    ctx.stroke();
    ctx.beginPath();
    ctx.arc(x, y - 2, 5, Math.PI * 1.25, Math.PI * 1.75);
    ctx.stroke();
    ctx.beginPath();
    ctx.roundRect(x - 9 - extra / 2, y - 2 - extra / 2, 18 + extra, 8 + extra, 2);
    ctx.fill();
  }
  ctx.fillStyle = paper;
  for (const led of [-5, -1]) ctx.fillRect(x + led - 1, y + 1, 2, 2);
  ctx.lineCap = 'butt';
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
// the actual measured point or inferred AP position. A router's label goes
// just right of its dot when there is room.
function annotation(point, half, ctx, occupied, beside) {
  const {clientWidth: w, clientHeight: h} = ctx.canvas;
  const fits = (x, y) => x > half + 5 && y > 14 && x < w - half - 5 && y < h - 14 &&
    !occupied.some(p => Math.abs(p.x - x) < half + p.w + 3 && Math.abs(p.y - y) < 14 + p.h);
  const spots = beside ? [{x: point.x + beside, y: point.y, beside: true}] : [];
  // Try successively wider rings in case several markers are close together.
  for (let ring = 1; ring <= 4; ring++) {
    const count = 6 * ring;
    for (let i = 0; i < count; i++) {
      const angle = i * Math.PI * 2 / count;
      spots.push({x: point.x + Math.sin(angle) * ring * 30, y: point.y - Math.cos(angle) * ring * 26});
    }
  }
  const spot = spots.find(p => fits(p.x, p.y));
  if (!spot) return null;
  occupied.push({x: spot.x, y: spot.y, w: half, h: 11});
  return {...spot, half};
}

function markers(ctx, points, scale, ruler, framed = true) {
  const w = ctx.canvas.clientWidth, h = ctx.canvas.clientHeight;
  for (const {x, y, radius, selected} of points) {
    if (!radius) continue;
    ctx.setLineDash([5, 5]);
    circle(ctx, x, y, radius * scale, '#11111108', selected ? ink : '#888', selected ? 1.5 : 1);
    ctx.setLineDash([]);
  }
  const visible = points.filter(p => p.x >= 0 && p.x <= w && p.y >= 0 && p.y <= h);
  const occupied = framed ? [
    {x: 0, y: h / 2, w: 26, h}, {x: w / 2, y: 0, w, h: 19},
    {x: w, y: h, w: w - ruler + 7, h: 34},
  ] : [];
  for (const p of visible) occupied.push({x: p.x, y: p.y, w: p.kind === 'ap' ? 11 : 6, h: p.kind === 'ap' ? 10 : 6});
  ctx.font = 'bold 11px ' + font;
  for (const p of visible) {
    const {x, y, kind, selected} = p;
    let label;
    if (kind === 'ap') {
      // Number and network name as one label. Drop the name if it cannot fit.
      for (const caption of p.ssid ? [p.name + ' ' + p.ssid, p.name] : [p.name]) {
        const half = ctx.measureText(caption).width / 2 + 2;
        label = annotation(p, half, ctx, occupied, half + 17);
        if (label) { p.caption = caption; break; }
      }
    } else {
      label = annotation(p, kind === 'mac' ? 17 : 12, ctx, occupied);
    }
    if (label && !label.beside) {
      // End the leader at the edge of the label so it never crosses the text.
      const reach = Math.max(0, label.half - 4);
      const side = Math.abs(y - label.y) < 8 ? 0 : y > label.y ? 8 : -8;
      line(ctx, x, y, clamp(x, label.x - reach, label.x + reach) + (side ? 0 : Math.sign(x - label.x) * 4),
           label.y + side, '#555');
    }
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
      // A ring marks the selected router.
      if (selected) circle(ctx, x, y - 1, 14, paper, ink, 1.5);
      router(ctx, x, y);
    }
    p.label = label;
  }
  for (const {label, name, kind, caption} of visible) {
    if (!label) continue;
    const {x, y} = label;
    if (kind === 'mac') {
      ctx.fillStyle = ink;
      ctx.fillRect(x - 17, y - 10, 34, 20);
      ctx.fillStyle = paper;
      ctx.fillText(name, x, y);
    } else {
      text(ctx, kind === 'ap' ? caption : name, x, y);
    }
  }
}

// Orthographic 3D view with one scale on all axes. The grid is only the
// zero-height reference level. Signals pass through walls and floors, so no
// room is drawn and markers may sit beyond the grid, above it or below it.
function scene(ctx, w, h, marks, {yaw, pitch, zoom}) {
  const c = Math.cos(yaw), s = Math.sin(yaw), tilt = Math.sin(pitch), rise = Math.cos(pitch);
  const flat = (x, y, z) => [c * x - s * y, (s * x + c * y) * tilt - z * rise];
  const span = (values, least) => {
    let low = Math.floor(Math.min(0, ...values) - 1), high = Math.ceil(Math.max(0, ...values) + 1);
    const extra = Math.max(0, least - (high - low)) / 2;
    return [low - Math.ceil(extra), high + Math.ceil(extra)];
  };
  const [x0, x1] = span(marks.map(p => p.x), 4), [y0, y1] = span(marks.map(p => p.y), 4);
  const heights = marks.filter(p => Number.isFinite(p.z));
  const reach = p => p.radius ? p.vertical || 0 : 0;
  const base = Math.floor(Math.min(0, ...heights.map(p => p.z - reach(p))));
  const top = Math.ceil(Math.max(base + 2, ...heights.map(p => p.z + reach(p))));

  const box = [x0, x1].flatMap(x => [y0, y1].flatMap(y => [base, top].map(z => flat(x, y, z))));
  const us = box.map(p => p[0]), vs = box.map(p => p[1]);
  const left = Math.min(...us), right = Math.max(...us), high = Math.min(...vs), low = Math.max(...vs);
  const scale = Math.min(120, (w - 110) / (right - left), (h - 90) / (low - high)) * zoom;
  const ox = w / 2 - scale * (left + right) / 2, oy = h / 2 - scale * (high + low) / 2;
  const project = (x, y, z = 0) => {
    const [u, v] = flat(x, y, z);
    return {x: ox + scale * u, y: oy + scale * v};
  };
  const join = (a, b, color, width) => line(ctx, a.x, a.y, b.x, b.y, color, width);
  const pace = pixels => [1, 2, 5, 10, 20, 50, 100, 200, 500].find(n => n * pixels >= 1) || 1000;
  const steps = (low, high, step) => {
    const values = [];
    for (let v = Math.ceil(low / step) * step; v <= high; v += step) values.push(v);
    return values;
  };

  ctx.fillStyle = paper;
  ctx.fillRect(0, 0, w, h);
  // One line weight and a spacing that depends only on zoom, so nothing
  // appears, fades or vanishes while the view is rotated.
  const step = pace(scale / 35);
  for (const x of steps(x0, x1, step)) join(project(x, y0), project(x, y1), '#d4d4d4');
  for (const y of steps(y0, y1, step)) join(project(x0, y), project(x1, y), '#d4d4d4');
  // The view turns all the way round, so the labelled edges follow the camera:
  // the two grid edges nearest the viewer, and the corner at the far left.
  const nearY = c >= 0 ? y1 : y0, nearX = s >= 0 ? x1 : x0;
  const leftX = c >= 0 ? x0 : x1, leftY = s >= 0 ? y1 : y0;
  join(project(leftX, leftY, base), project(leftX, leftY, top), '#888');

  ctx.font = '11px ' + font;
  const along = (dx, dy) => { const n = Math.hypot(dx, dy); return [dx / n, dy / n, n]; };
  const [ax, ay, alen] = along(c, s * tilt), [bx, by, blen] = along(-s, c * tilt);
  // Unit screen offsets pointing away from the grid at each labelled edge.
  const outX = [bx, by].map(v => v * (c >= 0 ? 1 : -1)), outY = [ax, ay].map(v => v * (s >= 0 ? 1 : -1));
  const xstep = pace(scale * alen / 30), ystep = pace(scale * blen / 30), zstep = pace(scale * rise / 16);
  for (const x of steps(x0, x1, xstep)) {
    const p = project(x, nearY);
    text(ctx, String(x), p.x + outX[0] * 13, p.y + outX[1] * 13, '#555');
  }
  for (const y of steps(y0, y1, ystep)) {
    const p = project(nearX, y);
    text(ctx, String(y), p.x + outY[0] * 13, p.y + outY[1] * 13, '#555');
  }
  for (const z of steps(base, top, zstep)) {
    const p = project(leftX, leftY, z);
    join(p, {x: p.x - 4, y: p.y}, '#888');
    text(ctx, String(z), p.x - 14, p.y, '#555');
  }
  ctx.font = 'bold 11px ' + font;
  const mx = project((x0 + x1) / 2, nearY), my = project(nearX, (y0 + y1) / 2), mz = project(leftX, leftY, top);
  text(ctx, 'X', mx.x + outX[0] * 30, mx.y + outX[1] * 30);
  text(ctx, 'Y', my.x + outY[0] * 30, my.y + outY[1] * 30);
  text(ctx, 'Z ↑', mz.x - 14, mz.y - 13);

  // Farther markers first. Stations float at their height with no drop line.
  // Only routers and the Mac get a faint one, to show the spot beneath them.
  const depth = p => s * p.x + c * p.y;
  const placed = [];
  for (const p of [...marks].sort((a, b) => depth(a) - depth(b))) {
    const known = Number.isFinite(p.z);
    const ground = project(p.x, p.y), spot = known ? project(p.x, p.y, p.z) : ground;
    if (!known) {
      // A top-view fit has no height. Mark the whole column as possible.
      ctx.setLineDash([2, 4]);
      join(project(p.x, p.y, base), project(p.x, p.y, top), '#999', 1);
      ctx.setLineDash([]);
    } else if (p.kind !== 'station') {
      join(ground, spot, '#b0b0b0', 1);
    }
    if (p.kind !== 'station') circle(ctx, ground.x, ground.y, 1.8, '#999', paper);
    if (p.radius) {
      ctx.beginPath();
      for (let i = 0; i < 48; i++) {
        const angle = i * Math.PI / 24;
        const edge = project(p.x + p.radius * Math.cos(angle), p.y + p.radius * Math.sin(angle), known ? p.z : 0);
        ctx.lineTo(edge.x, edge.y);
      }
      ctx.closePath();
      ctx.setLineDash([5, 5]);
      ctx.fillStyle = '#11111108';
      ctx.fill();
      ctx.strokeStyle = ink;
      ctx.lineWidth = p.selected ? 1.5 : 1;
      ctx.stroke();
      ctx.setLineDash([]);
      if (known && p.vertical) {
        const ends = [project(p.x, p.y, p.z - p.vertical), project(p.x, p.y, p.z + p.vertical)];
        join(...ends, ink, 2.2);
        for (const end of ends) line(ctx, end.x - 4, end.y, end.x + 4, end.y, ink, 1.5);
      }
    }
    placed.push({...p, ...spot, radius: 0});
  }
  markers(ctx, placed, scale, w, false);
}

export class SurveyMap {
  constructor(canvas, onSelect) {
    this.canvas = canvas;
    this.auto = true;
    this.solid = false;
    this.yaw = 0.6;
    this.pitch = 0.5;
    this.zoom3 = 1;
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
      drag = {start: local(event), x: this.x, y: this.y, yaw: this.yaw, pitch: this.pitch};
    };
    canvas.onpointermove = event => {
      if (!event.isPrimary || !this.scale) return;
      const cursor = local(event);
      if (drag) {
        const dx = cursor.x - drag.start.x, dy = cursor.y - drag.start.y;
        if (!drag.moved && Math.hypot(dx, dy) < 5) return;
        drag.moved = true;
        if (this.solid) {
          this.yaw = (drag.yaw + dx * 0.006) % (2 * Math.PI);
          this.pitch = clamp(drag.pitch - dy * 0.006, 0.2, 1.3);
          canvas.style.cursor = 'grabbing';
          return this.draw();
        }
        this.auto = false;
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
      this.cursor();
      this.draw();
    };
    canvas.onpointercancel = () => {
      drag = this.hover = null;
      this.cursor();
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

  cursor() {
    this.canvas.style.cursor = this.locked || this.solid ? 'grab' : 'crosshair';
  }

  // The 3D view rotates on drag, so positions are marked in the top view.
  setView(solid) {
    this.solid = solid;
    this.hover = null;
    this.cursor();
    this.draw();
  }

  update({points, candidate, estimates, names = [], selected, locked}) {
    this.locked = locked;
    this.cursor();
    const marks = [];
    if (valid(candidate)) marks.push({x: candidate.x, y: candidate.y, z: candidate.z, kind: 'mac', name: 'Mac'});
    const aps = estimates.map((e, i) => ({
      ...e, kind: 'ap', name: String(i + 1).padStart(2, '0'), selected: selected === i,
      ssid: names[i]?.length > 18 ? names[i].slice(0, 17) + '…' : names[i],
    })).filter(p => p.state === 'located' && valid(p));
    const showAll = selected == null && aps.length <= 3;
    for (const ap of aps.sort((a, b) => b.selected - a.selected)) {
      if (!Number.isFinite(ap.radius) || ap.radius <= 0 || !(showAll || ap.selected)) ap.radius = 0;
      marks.push(ap);
    }
    points.forEach((p, i) => {
      if (valid(p)) marks.push({x: p.x, y: p.y, z: p.z, kind: 'station', name: 'P' + (i + 1)});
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
    this.zoom3 = 1;
    this.hover = null;
    this.draw();
  }

  zoom(factor, anchor) {
    if (!this.scale || !Number.isFinite(factor) || factor <= 0) return;
    if (this.solid) {
      this.zoom3 = clamp(this.zoom3 * factor, 0.4, 6);
      return this.draw();
    }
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
    if (this.locked || this.solid) return null;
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
    if (this.solid) return scene(ctx, w, h, this.points, {yaw: this.yaw, pitch: this.pitch, zoom: this.zoom3});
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
