"use client";

import { useEffect, useRef } from "react";

/**
 * Particles that assemble into a recognizable object: the shopping bag on the landing page, then whatever the open
 * step is about. Changing `shape` makes every particle travel to its place in the next figure. The cursor pushes
 * particles away and a spring brings them back. Colors come from --particle / --particle-accent.
 */
export type Shape = "bag" | "chat" | "browser" | "passkey" | "card" | "shield";

type V3 = [number, number, number];
type Rand = () => number;
/** One piece of a figure: relative weight (share of particles) and a sampler. `accent` pieces use the accent color. */
type Piece = { w: number; at: (r: Rand) => V3; accent?: boolean };

/** Deterministic PRNG (mulberry32): the same figure on every render. */
function rand(seed: number): Rand {
  return () => {
    seed = (seed + 0x6d2b79f5) | 0;
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

const TAU = Math.PI * 2;

const line = (a: V3, b: V3, k = 1): Piece => ({
  w: Math.hypot(b[0] - a[0], b[1] - a[1], b[2] - a[2]) * k,
  at: (r) => {
    const t = r();
    return [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t];
  },
});
const arc = (cx: number, cy: number, rx: number, ry: number, from: number, to: number, z = 0, k = 1): Piece => ({
  w: ((rx + ry) / 2) * Math.abs(to - from) * k,
  at: (r) => {
    const a = from + (to - from) * r();
    return [cx + Math.cos(a) * rx, cy + Math.sin(a) * ry, z];
  },
});
const rect = (x: number, y: number, w: number, h: number, z = 0, k = 0.5): Piece => ({
  w: w * h * k,
  at: (r) => [x + r() * w, y + r() * h, z],
});
const disc = (cx: number, cy: number, rad: number, z = 0, k = 12): Piece => ({
  w: rad * rad * Math.PI * k,
  at: (r) => {
    const a = r() * TAU;
    const d = Math.sqrt(r()) * rad;
    return [cx + Math.cos(a) * d, cy + Math.sin(a) * d, z];
  },
});
const roundRect = (x: number, y: number, w: number, h: number, c: number, z = 0, k = 1): Piece[] => [
  line([x + c, y, z], [x + w - c, y, z], k),
  line([x + c, y + h, z], [x + w - c, y + h, z], k),
  line([x, y + c, z], [x, y + h - c, z], k),
  line([x + w, y + c, z], [x + w, y + h - c, z], k),
  arc(x + c, y + c, c, c, Math.PI, Math.PI * 1.5, z, k),
  arc(x + w - c, y + c, c, c, Math.PI * 1.5, TAU, z, k),
  arc(x + w - c, y + h - c, c, c, 0, Math.PI / 2, z, k),
  arc(x + c, y + h - c, c, c, Math.PI / 2, Math.PI, z, k),
];
const accent = (p: Piece): Piece => ({ ...p, accent: true });

function bag(): Piece[] {
  const top = -0.32, bottom = 0.95, t = 0.68, b = 0.8, d = 0.34;
  const out: Piece[] = [];
  for (const z of [-d, d]) {
    out.push(
      line([-t, top, z], [t, top, z], 1.5),
      line([-b, bottom, z], [b, bottom, z], 1.5),
      line([-t, top, z], [-b, bottom, z], 1.5),
      line([t, top, z], [b, bottom, z], 1.5),
      accent(arc(0, top + 0.06, 0.34, 0.62, Math.PI, TAU, z, 1.7)),
    );
    out.push({
      w: 1.6,
      at: (r) => {
        const v = r();
        const half = t + (b - t) * v;
        return [(r() * 2 - 1) * half, top + (bottom - top) * v, z];
      },
    });
  }
  for (const s of [-1, 1]) {
    out.push(line([s * t, top, -d], [s * t, top, d], 1.5), line([s * b, bottom, -d], [s * b, bottom, d], 1.5));
    // side folds, the detail that makes a box read as a bag
    out.push(line([s * t, top, 0], [s * (t + b) * 0.49, 0.45, 0], 0.7), line([s * (t + b) * 0.49, 0.45, 0], [s * b, bottom, d], 0.6), line([s * (t + b) * 0.49, 0.45, 0], [s * b, bottom, -d], 0.6));
  }
  return out;
}

const SHAPES: Record<Shape, () => Piece[]> = {
  bag,
  chat: () => [
    ...[-0.07, 0.07].flatMap((z) => roundRect(-1, -0.75, 2, 1.25, 0.3, z)),
    line([-0.55, 0.5, 0], [-0.68, 0.92, 0], 1.6),
    line([-0.68, 0.92, 0], [-0.12, 0.5, 0], 1.6),
    ...[-0.45, 0, 0.45].map((x) => accent(disc(x, -0.12, 0.115))),
    rect(-0.95, -0.7, 1.9, 1.15, 0, 0.22),
  ],
  browser: () => [
    ...[-0.05, 0.05].flatMap((z) => roundRect(-1.05, -0.75, 2.1, 1.5, 0.12, z)),
    line([-1.05, -0.48, 0], [1.05, -0.48, 0], 1.4),
    ...[-0.9, -0.77, -0.64].map((x) => accent(disc(x, -0.61, 0.035, 0, 40))),
    ...[-0.88, -0.27, 0.34].flatMap((x) => [...roundRect(x, -0.3, 0.52, 0.52, 0.05, 0, 0.9), line([x, 0.36, 0], [x + 0.52, 0.36, 0]), line([x, 0.5, 0], [x + 0.3, 0.5, 0])]),
    accent(rect(-0.27, -0.3, 0.52, 0.52, 0, 3)),
  ],
  passkey: () =>
    [0.1, 0.25, 0.4, 0.55, 0.7, 0.85].flatMap((rad, i) => {
      const legs = [0.62, 0.7, 0.62, 0.52, 0.38, 0.18][i];
      const p = [
        arc(0, -0.12, rad, rad * 1.08, Math.PI * (i % 2 ? 1.0 : 0.98), Math.PI * (i === 4 ? 1.62 : 2), 0, 1.7),
        line([-rad, -0.12, 0], [-rad * 1.02, -0.12 + legs * (i % 2 ? 0.7 : 1), 0], 1.7),
        line([rad, -0.12, 0], [rad * 0.94, -0.12 + legs * (i % 2 ? 1.15 : 0.85), 0], 1.7),
      ];
      return i === 1 || i === 3 ? p.map(accent) : p;
    }),
  card: () => [
    ...[-0.04, 0.04].flatMap((z) => roundRect(-1.1, -0.69, 2.2, 1.38, 0.13, z, 1.2)),
    rect(-1.08, -0.67, 2.16, 1.34, 0, 0.35),
    ...roundRect(-0.86, -0.32, 0.36, 0.28, 0.05, 0.05).map(accent),
    accent(rect(-0.86, -0.32, 0.36, 0.28, 0.05, 6)),
    ...[0, 1, 2, 3].flatMap((g) => [0, 1, 2, 3].map((n) => disc(-0.83 + g * 0.45 + n * 0.09, 0.2, 0.024, 0.05, 60))),
    line([-0.86, 0.46, 0.05], [-0.2, 0.46, 0.05], 0.9),
    ...[0.68, 0.86].map((x) => arc(x, 0.42, 0.13, 0.13, 0, TAU, 0.05)),
  ],
  shield: () => {
    const edge = (s: number, z: number): Piece[] => [
      line([0, -0.95, z], [s * 0.76, -0.68, z], 1.4),
      line([s * 0.76, -0.68, z], [s * 0.76, 0.02, z], 1.4),
      { w: 1.6, at: (r) => { const t = r(), u = 1 - t; return [s * (u * u * 0.76 + 2 * u * t * 0.74), u * u * 0.02 + 2 * u * t * 0.66 + t * t * 0.98, z]; } },
    ];
    return [
      ...[-0.09, 0.09].flatMap((z) => [...edge(1, z), ...edge(-1, z)]),
      rect(-0.68, -0.6, 1.36, 0.75, 0, 0.4),
      ...[0, 0.05].flatMap((o) => [accent(line([-0.32, 0.02 + o, 0.05], [-0.07, 0.27 + o, 0.05], 3)), accent(line([-0.07, 0.27 + o, 0.05], [0.36, -0.24 + o, 0.05], 3))]),
    ];
  },
};

const DUST = 0.07;

/** Fills [x, y, z, isAccent] for each particle. The first few stay loose around the figure as dust. */
function target(shape: Shape, n: number): Float32Array {
  const r = rand(11);
  const out = new Float32Array(n * 4);
  const pieces = SHAPES[shape]();
  const total = pieces.reduce((s, p) => s + p.w, 0);
  for (let i = 0; i < n; i++) {
    let p: V3;
    let acc = 0;
    if (i < n * DUST) {
      const a = r() * TAU, y = r() * 2 - 1, k = 1.25 + r() * 0.7, q = Math.sqrt(1 - y * y);
      p = [Math.cos(a) * q * k, y * k * 0.85, Math.sin(a) * q * k * 0.6];
    } else {
      let pick = r() * total;
      let piece = pieces[pieces.length - 1];
      for (const c of pieces) {
        pick -= c.w;
        if (pick <= 0) {
          piece = c;
          break;
        }
      }
      const j = 0.022;
      const [x, y, z] = piece.at(r);
      p = [x + (r() - 0.5) * j, y + (r() - 0.5) * j, z + (r() - 0.5) * j];
      acc = piece.accent ? 1 : 0;
    }
    out.set([p[0], p[1], p[2], acc], i * 4);
  }
  return out;
}

export function ParticleField({
  shape,
  className = "",
  count = 2900,
  centerX = 0.5,
  scale = 0.36,
}: {
  shape: Shape;
  className?: string;
  count?: number;
  /** horizontal center of the figure on wide canvases (0 to 1) */
  centerX?: number;
  scale?: number;
}) {
  const ref = useRef<HTMLCanvasElement>(null);
  const setShape = useRef<(s: Shape) => void>(() => undefined);

  useEffect(() => {
    const canvas = ref.current;
    const ctx = canvas?.getContext("2d");
    if (!canvas || !ctx) return;

    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const n = window.innerWidth < 768 ? Math.round(count * 0.6) : count;
    const css = getComputedStyle(canvas);
    const base = css.getPropertyValue("--particle").trim();
    const hot = css.getPropertyValue("--particle-accent").trim();

    // per particle: position (3), cursor offset (2), offset velocity (2), pace, phase
    const r = rand(5);
    const S = 9;
    const p = new Float32Array(n * S);
    for (let i = 0; i < n; i++) {
      const a = r() * TAU, y = r() * 2 - 1, k = 1.2 + r() * 1.4, q = Math.sqrt(1 - y * y);
      p.set([Math.cos(a) * q * k, y * k, Math.sin(a) * q * k, 0, 0, 0, 0, 0.03 + r() * 0.05, r() * TAU], i * S);
    }
    let goal: Float32Array | null = null;
    let w = 0, h = 0, raf = 0, visible = true;
    const mouse = { x: -9999, y: -9999, tx: 0, ty: 0, sx: 0, sy: 0 };

    const draw = (time: number) => {
      if (!goal) return;
      const t = time * 0.001;
      ctx.clearRect(0, 0, w, h);
      mouse.sx += (mouse.tx - mouse.sx) * 0.05;
      mouse.sy += (mouse.ty - mouse.sy) * 0.05;
      // sways instead of spinning, so the figure is always readable
      const rotY = 0.32 + Math.sin(t * 0.35) * 0.2 + mouse.sx * 0.3;
      const rotX = 0.2 - mouse.sy * 0.2;
      const cy = Math.cos(rotY), sy = Math.sin(rotY), cx = Math.cos(rotX), sx = Math.sin(rotX);
      const R = Math.min(w, h) * scale;
      const ox = w * (w < 768 ? 0.5 : centerX);
      const oy = h * 0.5;
      const reach = 100;

      for (let i = 0; i < n; i++) {
        const o = i * S, g = i * 4;
        const ease = reduce ? 1 : p[o + 7];
        for (let k = 0; k < 3; k++) p[o + k] += (goal[g + k] - p[o + k]) * ease;
        const float = reduce ? 0 : Math.sin(t * 0.9 + p[o + 8]) * 0.006;
        const x = p[o], y = p[o + 1] + float, z = p[o + 2];
        const x1 = x * cy + z * sy;
        const z1 = z * cy - x * sy;
        const y1 = y * cx + z1 * sx;
        const z2 = z1 * cx - y * sx;
        const persp = 3.4 / (3.4 + z2);
        const px = ox + x1 * R * persp;
        const py = oy + y1 * R * persp;

        const dx = px + p[o + 3] - mouse.x, dy = py + p[o + 4] - mouse.y;
        const d = Math.hypot(dx, dy);
        if (d < reach && d > 0) {
          const f = (1 - d / reach) * 2;
          p[o + 5] += (dx / d) * f;
          p[o + 6] += (dy / d) * f;
        }
        p[o + 5] = (p[o + 5] - p[o + 3] * 0.03) * 0.86;
        p[o + 6] = (p[o + 6] - p[o + 4] * 0.03) * 0.86;
        p[o + 3] += p[o + 5];
        p[o + 4] += p[o + 6];

        const depth = Math.min(1, Math.max(0, 0.5 - z2 * 0.55));
        const isHot = goal[g + 3] === 1;
        ctx.fillStyle = isHot ? hot : base;
        ctx.globalAlpha = isHot ? 0.55 + depth * 0.45 : 0.22 + depth * 0.7;
        const s = 1.1 + depth * 1.1;
        ctx.fillRect(px + p[o + 3] - s / 2, py + p[o + 4] - s / 2, s, s);
      }
      ctx.globalAlpha = 1;
    };

    const resize = () => {
      const box = canvas.getBoundingClientRect();
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      w = box.width;
      h = box.height;
      canvas.width = Math.round(w * dpr);
      canvas.height = Math.round(h * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      if (reduce) draw(0);
    };
    const onMove = (e: PointerEvent) => {
      const box = canvas.getBoundingClientRect();
      mouse.x = e.clientX - box.left;
      mouse.y = e.clientY - box.top;
      mouse.tx = Math.max(-1, Math.min(1, (mouse.x / Math.max(w, 1) - 0.5) * 2));
      mouse.ty = Math.max(-1, Math.min(1, (mouse.y / Math.max(h, 1) - 0.5) * 2));
    };
    const onLeave = () => {
      mouse.x = mouse.y = -9999;
      mouse.tx = mouse.ty = 0;
    };
    const loop = (time: number) => {
      if (visible) draw(time);
      raf = requestAnimationFrame(loop);
    };

    setShape.current = (s) => {
      goal = target(s, n);
      if (reduce) draw(0);
    };
    resize();
    const ro = new ResizeObserver(resize);
    ro.observe(canvas);
    const io = new IntersectionObserver(([e]) => (visible = e.isIntersecting));
    io.observe(canvas);
    if (!reduce) {
      window.addEventListener("pointermove", onMove, { passive: true });
      document.addEventListener("pointerleave", onLeave);
      raf = requestAnimationFrame(loop);
    }
    return () => {
      cancelAnimationFrame(raf);
      ro.disconnect();
      io.disconnect();
      window.removeEventListener("pointermove", onMove);
      document.removeEventListener("pointerleave", onLeave);
    };
  }, [count, centerX, scale]);

  // Declared after the setup effect: on mount the canvas is ready when the first figure is requested.
  useEffect(() => setShape.current(shape), [shape, count, centerX, scale]);

  return <canvas ref={ref} aria-hidden className={`pointer-events-none h-full w-full ${className}`} />;
}
