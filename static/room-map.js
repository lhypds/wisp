// Room coordinates are in metres. Column A starts at x=0 and row 1 at y=0.
const ink = '#111', paper = '#fff';
const clamp = (n, min, max) => Math.min(max, Math.max(min, n));
const column = i => String.fromCharCode(65 + i);
const cellName = (i, j) => column(i) + (j + 1);
const font = '"Fira Code VF", "Fira Code", ui-monospace, "SFMono-Regular", Menlo, Consolas, monospace';

function positioned({x, y, z}) {
  return [x, y, z].every(Number.isFinite);
}

function insideFloor(room, {x, y}) {
  return x >= 0 && x <= room.width && y >= 0 && y <= room.depth;
}

function insideRoom(room, ap) {
  return insideFloor(room, ap) && ap.z >= 0 && ap.z <= 6;
}

function camera(room, w, h, yaw, pitch) {
  const {width, depth, cols, rows} = room;
  const c = Math.cos(yaw), s = Math.sin(yaw), tilt = Math.sin(pitch);
  const vertical = (x, y, z) => (s * x + c * y) * tilt - z * Math.cos(pitch);
  // Only equipment inside the room participates in the camera fit.
  const devices = [room.receiver, ...room.aps.filter(ap => positioned(ap) && insideRoom(room, ap))];
  const top = Math.min(0, ...devices.map(p => vertical(p.x, p.y, p.z)));
  const bottom = vertical(width, depth, 0);
  const scale = Math.min((w - 56) / (c * width + s * depth), (h - 54) / (bottom - top));
  const ox = (w - scale * (c * width - s * depth)) / 2;
  const oy = (h - scale * (top + bottom)) / 2;

  function project(x, y, z = 0) {
    return [ox + scale * (c * x - s * y), oy + scale * vertical(x, y, z)];
  }

  // Invert the orthographic transform on the floor, including the rotation.
  function hit(px, py) {
    const u = (px - ox) / scale, v = (py - oy) / (scale * tilt);
    const i = Math.floor((c * u + s * v) * cols / width);
    const j = Math.floor((c * v - s * u) * rows / depth);
    return i >= 0 && i < cols && j >= 0 && j < rows ? cellName(i, j) : null;
  }

  // Fit a horizontal label into the projected cell, including padding. The
  // inverse transform gives its extents along the two room axes.
  const em = rows >= 10 ? 2.25 : 1.7;
  const labelSize = Math.floor(Math.min(
    width * scale / cols / (c * em + s * 1.4 / tilt),
    depth * scale / rows / (s * em + c * 1.4 / tilt),
  ));
  return {project, hit, scale, tilt, labelSize};
}

function path(ctx, points, fill, stroke, width = 1) {
  ctx.beginPath();
  for (const p of points) ctx.lineTo(...p);
  if (points.length > 2) ctx.closePath();
  if (fill) {
    ctx.fillStyle = fill;
    ctx.fill();
  }
  if (stroke) {
    ctx.strokeStyle = stroke;
    ctx.lineWidth = width;
    ctx.stroke();
  }
}

function dot(ctx, point, radius, color) {
  ctx.beginPath();
  ctx.arc(...point, radius, 0, 2 * Math.PI);
  ctx.fillStyle = color;
  ctx.fill();
}

// Hatch the current cell's path in screen space for a consistent printed weight.
function hatch(ctx, corners) {
  const x = corners.map(p => p[0]), y = corners.map(p => p[1]);
  const top = Math.min(...y), bottom = Math.max(...y);
  ctx.save();
  ctx.clip();
  ctx.beginPath();
  for (let i = Math.min(...x); i < Math.max(...x) + bottom - top; i += 7) {
    ctx.moveTo(i, top);
    ctx.lineTo(i - (bottom - top), bottom);
  }
  ctx.strokeStyle = '#11111132';
  ctx.lineWidth = 0.8;
  ctx.stroke();
  ctx.restore();
}

function floor(ctx, view, data, hover, flat) {
  const {room, trained, scores, selected, zone} = data;
  const {width, depth, cols, rows} = room;
  const {project, scale, tilt, labelSize} = view;
  const dx = width / cols, dy = depth / rows;
  const rect = (x, y, w, h) => [
    project(x, y), project(x + w, y), project(x + w, y + h), project(x, y + h),
  ];
  const corners = rect(0, 0, width, depth);
  const [back, right, front, left] = corners;
  if (!flat) {
    const lower = ([x, y]) => [x, y + 8];
    path(ctx, [left, front, lower(front), lower(left)], '#f5f5f5', ink);
    path(ctx, [right, front, lower(front), lower(right)], '#e2e2e2', ink);
  }
  path(ctx, corners, paper);

  const gap = Math.min(4 / (scale * tilt), dx * 0.12, dy * 0.12);
  const occupied = [], labels = [];
  const size = clamp(labelSize, 10, 14);
  for (let i = 0; i < cols; i++) {
    for (let j = 0; j < rows; j++) {
      const name = cellName(i, j);
      const cell = rect(i * dx, j * dy, dx, dy);
      const center = project((i + 0.5) * dx, (j + 0.5) * dy);
      const known = trained.includes(name);
      const focus = name === selected, hot = name === zone, over = name === hover;
      const tone = Math.round(242 - 72 * clamp(scores[name] ?? 0, 0, 1));
      let fill = over ? '#f5f5f5' : paper;
      if (known) fill = `rgb(${tone}, ${tone}, ${tone})`;
      if (hot) fill = ink;
      path(ctx, cell, fill);
      if (known && !hot) hatch(ctx, cell);
      if (focus || over) {
        const inset = rect(i * dx + gap, j * dy + gap, dx - 2 * gap, dy - 2 * gap);
        if (focus) ctx.setLineDash([6, 4]);
        path(ctx, inset, null, hot ? paper : ink, focus ? 1.8 : 1);
        ctx.setLineDash([]);
      }
      if (labelSize >= 10 || hot || focus || over) {
        labels.push({name, center, fill, hot, bold: hot || focus || over, size});
        occupied.push([...center, size * name.length * 0.32, size / 2]);
      }
    }
  }

  // Dotted metre marks and solid cell boundaries carry different line weights.
  ctx.setLineDash([1, 5]);
  const step = Math.max(1, Math.ceil(15 / (scale * tilt)));
  for (let x = step; x < width; x += step)
    path(ctx, [project(x, 0), project(x, depth)], null, '#11111130');
  for (let y = step; y < depth; y += step)
    path(ctx, [project(0, y), project(width, y)], null, '#11111130');
  ctx.setLineDash([]);
  for (let i = 1; i < cols; i++)
    path(ctx, [project(i * dx, 0), project(i * dx, depth)], null, '#929292');
  for (let j = 1; j < rows; j++)
    path(ctx, [project(0, j * dy), project(width, j * dy)], null, '#929292');
  path(ctx, corners, null, ink, 1.25);

  // Align the two axes to the outward normals of the far edges.
  function axis(edge, count, text, side) {
    const x = edge[0] - back[0], y = edge[1] - back[1];
    const length = Math.hypot(x, y);
    const every = Math.ceil(11 * count / length);
    for (let i = 0; i < count; i += every) {
      const t = (i + 0.5) / count;
      const point = [back[0] + t * x + side * 15 * y / length,
                     back[1] + t * y - side * 15 * x / length];
      ctx.fillStyle = '#666';
      ctx.fillText(text(i), ...point);
      occupied.push([...point, 7, 6]);
    }
  }
  axis(right, cols, column, 1);
  axis(left, rows, i => i + 1, -1);
  return {occupied, labels};
}

// Exterior radios indicate direction, never distance. Intersect the projected
// bearing from the middle of the floor with the inset viewport boundary.
function edgePin(canvas, room, project, ap, radius) {
  const [x, y] = project(room.width / 2, room.depth / 2);
  const [ax, ay] = project(ap.x, ap.y);
  const [dx, dy] = insideFloor(room, ap) ? [0, ap.z < 0 ? 1 : -1] : [ax - x, ay - y];
  const length = Math.hypot(dx, dy);
  const pad = radius + 10;
  const tx = dx ? ((dx < 0 ? pad : canvas.clientWidth - pad) - x) / dx : Infinity;
  const ty = dy ? ((dy < 0 ? pad : canvas.clientHeight - pad) - y) / dy : Infinity;
  const t = Math.min(tx, ty);
  return {point: [x + t * dx, y + t * dy], direction: [dx / length, dy / length]};
}

// Keep nearby radios distinct, even if several share a physical location.
function badgePosition(canvas, point, avoid, half, radius, external) {
  const fits = (x, y) => !avoid.some(([ax, ay, aw, ah]) =>
    Math.abs(ax - x) < half + aw + 2 && Math.abs(ay - y) < radius + ah + 2);
  if (fits(...point)) return point;
  let best = point, distance = Infinity;
  const pad = external ? 10 : 2;
  const left = half + pad, top = radius + pad;
  const right = canvas.clientWidth - left, bottom = canvas.clientHeight - top;
  const cols = Math.max(1, Math.floor((right - left) / (2 * half + 4)));
  const rows = Math.max(1, Math.floor((bottom - top) / (2 * radius + 4)));
  for (let i = 0; i <= cols; i++) {
    const x = left + (right - left) * i / cols;
    for (let j = 0; j <= rows; j++) {
      const y = top + (bottom - top) * j / rows;
      // When several APs share a bearing, prefer spreading them along the edge.
      const inset = external ? Math.min(x - left, right - x, y - top, bottom - y) : 0;
      const d = (x - point[0]) ** 2 + (y - point[1]) ** 2 + 16 * inset ** 2;
      if (d < distance && fits(x, y)) {
        best = [x, y];
        distance = d;
      }
    }
  }
  return best;
}

function drawDevices(ctx, project, {room, signals}, {occupied, labels}, compact) {
  const radius = compact ? 10 : 12;
  const badges = [room.receiver, ...room.aps].map((device, i) => {
    // Preserve the numbering in the AP list even when some positions are unknown.
    if (!positioned(device)) return null;
    const {x, y, z, id} = device;
    const external = i > 0 && !insideRoom(room, device);
    const {point, direction} = external ? edgePin(ctx.canvas, room, project, device, radius)
      : {point: project(x, y, z)};
    const level = signals[id];
    const color = i && level == null ? '#777' : ink;
    const text = !i ? 'Mac' : String(i).padStart(2, '0');
    const half = i ? radius : 18;
    const badge = badgePosition(ctx.canvas, point, occupied, half, radius, external);
    occupied.push([...badge, half, radius]);
    return {badge, point, direction, color, half, text, level, device};
  }).filter(Boolean);
  ctx.setLineDash([4, 6]);
  for (const {level, color, point, direction, badge} of badges.slice(1)) {
    const line = [direction ? badge : point, badges[0].point];
    ctx.globalAlpha = level == null ? 0.4 : clamp((level + 110) / 70, 0.45, 1);
    path(ctx, line, null, paper, 2.4);
    path(ctx, line, null, color, 1.1);
  }
  ctx.globalAlpha = 1;
  ctx.setLineDash([]);
  for (const {badge, point, device, color, direction} of badges) {
    if (direction) continue;
    const ground = project(device.x, device.y);
    const stem = badge === point ? [ground, point] : [ground, point, badge];
    for (let i = 1; i < stem.length; i++) {
      const segment = [stem[i - 1], stem[i]];
      path(ctx, segment, null, paper, 2.6);
      path(ctx, segment, null, color, 1.1);
    }
    dot(ctx, ground, 4, paper);
    dot(ctx, ground, 2.8, color);
  }
  // Clear a narrow halo around cell names wherever a link crosses the text.
  for (const {name, center, fill, hot, bold, size} of labels) {
    ctx.font = (bold ? '700 ' : '500 ') + size + 'px ' + font;
    ctx.strokeStyle = fill;
    ctx.lineWidth = 4;
    ctx.strokeText(name, ...center);
    ctx.fillStyle = hot ? paper : bold ? ink : '#444';
    ctx.fillText(name, ...center);
  }
  ctx.font = 'bold 11px ' + font;
  badges.forEach(({badge: [px, py], direction, half, color, text}, i) => {
    if (direction) {
      const [dx, dy] = direction;
      const tip = (distance, side) => [px + dx * distance - dy * side, py + dy * distance + dx * side];
      path(ctx, [tip(radius + 9, 0), tip(radius + 2, -4), tip(radius + 2, 4)], color);
    }
    ctx.beginPath();
    ctx.roundRect(px - half, py - radius, 2 * half, 2 * radius, i ? radius : 0);
    ctx.fillStyle = i ? paper : ink;
    ctx.fill();
    ctx.lineWidth = 1.4;
    ctx.strokeStyle = i ? color : paper;
    ctx.stroke();
    ctx.fillStyle = i ? color : paper;
    ctx.fillText(text, px, py);
  });
}

export class RoomMap {
  constructor(canvas, onSelect) {
    this.canvas = canvas;
    this.flat = false;
    this.reset();
    canvas.style.touchAction = 'none';
    let drag;
    const hit = e => {
      const rect = canvas.getBoundingClientRect();
      return this.view?.hit(e.clientX - rect.left, e.clientY - rect.top);
    };
    canvas.onpointerdown = e => {
      if (e.button !== 0 || !e.isPrimary) return;
      canvas.setPointerCapture(e.pointerId);
      drag = {x: e.clientX, y: e.clientY, yaw: this.yaw, pitch: this.pitch};
    };
    canvas.onpointermove = e => {
      if (!e.isPrimary) return;
      if (drag) {
        const dx = e.clientX - drag.x, dy = e.clientY - drag.y;
        if (!drag.moved && Math.hypot(dx, dy) < 5) return;
        drag.moved = true;
        if (this.flat) return;
        this.hover = null;
        this.yaw = clamp(drag.yaw + dx * 0.006, 0.08, 1.49);
        this.pitch = clamp(drag.pitch - dy * 0.006, 0.28, 1.22);
        canvas.style.cursor = 'grabbing';
      } else {
        const cell = hit(e);
        if (this.hover === cell) return;
        this.hover = cell;
        canvas.style.cursor = cell ? 'pointer' : this.flat ? 'default' : 'grab';
      }
      this.draw();
    };
    canvas.onpointerup = e => {
      if (!drag || !e.isPrimary) return;
      const cell = hit(e);
      if (!drag.moved && cell) onSelect(cell);
      drag = null;
      canvas.style.cursor = cell ? 'pointer' : this.flat ? 'default' : 'grab';
    };
    canvas.onpointercancel = () => { drag = null; };
    canvas.onpointerleave = () => {
      this.hover = null;
      this.draw();
    };
    new ResizeObserver(() => this.draw()).observe(canvas);
  }

  update(data) {
    this.data = data;
    this.draw();
  }

  reset() {
    this.yaw = 0.55;
    this.pitch = null;
    this.hover = null;
    this.draw();
  }

  topDown(flat) {
    this.flat = flat;
    this.hover = null;
    this.draw();
  }

  draw() {
    const canvas = this.canvas;
    const w = canvas.clientWidth, h = canvas.clientHeight;
    if (!this.data?.room || w < 64 || h < 64) return;
    const scale = Math.min(2, window.devicePixelRatio || 1);
    if (canvas.width !== Math.round(w * scale)) canvas.width = Math.round(w * scale);
    if (canvas.height !== Math.round(h * scale)) canvas.height = Math.round(h * scale);
    const ctx = canvas.getContext('2d');
    ctx.setTransform(scale, 0, 0, scale, 0, 0);
    ctx.clearRect(0, 0, w, h);
    ctx.lineJoin = ctx.lineCap = 'round';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.font = (w < 440 ? '10px ' : '12px ') + font;
    this.pitch ??= clamp(Math.atan(h / w), 0.4, 0.9);
    this.view = camera(this.data.room, w, h, this.flat ? 0 : this.yaw, this.flat ? Math.PI / 2 : this.pitch);
    const annotations = floor(ctx, this.view, this.data, this.hover, this.flat);
    drawDevices(ctx, this.view.project, this.data, annotations, w < 440);
  }
}
