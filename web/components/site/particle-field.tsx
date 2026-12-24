"use client";

import { useEffect, useRef } from "react";

/**
 * Campo de partículas "observatório" — inspirado no estilo Aaru (styles.refero.design):
 * centenas de traços e pontos nítidos, brancos/cinza, sem glow. Aqui eles formam uma nuvem 3D
 * (casca esférica deformada + órbitas) que gira devagar; cada traço aponta na direção do movimento,
 * a profundidade define o tom de cinza e o cursor empurra as partículas, que voltam por mola.
 * Pouquíssimos pontos usam as cores da marca, como "agentes" atravessando o campo.
 */

type P = {
  // posição base em 3D (unidade ~1)
  x: number;
  y: number;
  z: number;
  // deslocamento em tela causado pelo cursor (px) + velocidade
  ox: number;
  oy: number;
  vx: number;
  vy: number;
  kind: 0 | 1 | 2; // 0 = traço, 1 = ponto, 2 = agente (cor)
  hue: string;
  len: number;
  phase: number;
};

// Monocromático; só um punhado de partículas com as cores da marca (Reactor Lime / Plasma Blue).
const ACCENTS = ["#ebfb10", "#1019ec", "#ebfb10"];

function rand(seed: number) {
  // PRNG determinístico (mulberry32) — mesma constelação em toda renderização
  return () => {
    seed |= 0;
    seed = (seed + 0x6d2b79f5) | 0;
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function build(count: number): P[] {
  const r = rand(7);
  const out: P[] = [];
  for (let i = 0; i < count; i++) {
    const shell = r() < 0.72;
    let x: number, y: number, z: number;
    if (shell) {
      // casca esférica com ruído radial (distribuição de Fibonacci + jitter)
      const t = i / count;
      const inc = Math.PI * (3 - Math.sqrt(5));
      const yy = 1 - 2 * t;
      const rad = Math.sqrt(1 - yy * yy);
      const th = inc * i;
      const k = 0.86 + r() * 0.28;
      x = Math.cos(th) * rad * k;
      y = yy * k;
      z = Math.sin(th) * rad * k;
    } else {
      // anel orbital inclinado
      const a = r() * Math.PI * 2;
      const rr = 1.35 + (r() - 0.5) * 0.22;
      x = Math.cos(a) * rr;
      y = (r() - 0.5) * 0.06;
      z = Math.sin(a) * rr;
      const tilt = 0.42;
      const y2 = y * Math.cos(tilt) - z * Math.sin(tilt);
      z = y * Math.sin(tilt) + z * Math.cos(tilt);
      y = y2;
    }
    const roll = r();
    out.push({
      x,
      y,
      z,
      ox: 0,
      oy: 0,
      vx: 0,
      vy: 0,
      kind: roll < 0.006 ? 2 : roll < 0.45 ? 1 : 0,
      hue: ACCENTS[Math.floor(r() * ACCENTS.length)],
      len: 3 + r() * 6,
      phase: r() * Math.PI * 2,
    });
  }
  return out;
}

export function ParticleField({
  className = "",
  count = 1100,
  /** posição horizontal do centro da nuvem (0–1 da largura) */
  centerX = 0.7,
  scale = 0.36,
}: {
  className?: string;
  count?: number;
  centerX?: number;
  scale?: number;
}) {
  const ref = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = ref.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const parts = build(window.innerWidth < 768 ? Math.round(count * 0.55) : count);
    let w = 0;
    let h = 0;
    let dpr = 1;
    let raf = 0;
    let visible = true;
    const mouse = { x: -9999, y: -9999, tx: 0, ty: 0, sx: 0, sy: 0 };

    const resize = () => {
      const rect = canvas.getBoundingClientRect();
      dpr = Math.min(window.devicePixelRatio || 1, 2);
      w = rect.width;
      h = rect.height;
      canvas.width = Math.round(w * dpr);
      canvas.height = Math.round(h * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    };

    const onMove = (e: PointerEvent) => {
      const rect = canvas.getBoundingClientRect();
      mouse.x = e.clientX - rect.left;
      mouse.y = e.clientY - rect.top;
      mouse.tx = (mouse.x / Math.max(w, 1) - 0.5) * 2;
      mouse.ty = (mouse.y / Math.max(h, 1) - 0.5) * 2;
    };
    const onLeave = () => {
      mouse.x = mouse.y = -9999;
      mouse.tx = mouse.ty = 0;
    };

    const draw = (time: number) => {
      const t = time * 0.001;
      ctx.clearRect(0, 0, w, h);

      // inclinação suave seguindo o cursor
      mouse.sx += (mouse.tx - mouse.sx) * 0.04;
      mouse.sy += (mouse.ty - mouse.sy) * 0.04;
      const rotY = t * 0.12 + mouse.sx * 0.5;
      const rotX = -0.18 + mouse.sy * 0.25;
      const cy = Math.cos(rotY), sy = Math.sin(rotY);
      const cx = Math.cos(rotX), sx = Math.sin(rotX);

      const isMobile = w < 768;
      const R = Math.min(w, h) * (isMobile ? scale * 1.15 : scale);
      const ox = w * (isMobile ? 0.5 : centerX);
      const oy = h * (isMobile ? 0.54 : 0.5);
      const focal = 2.6;

      for (const p of parts) {
        // leve "respiração" radial
        const br = 1 + Math.sin(t * 0.8 + p.phase) * 0.015;
        const x0 = p.x * br, y0 = p.y * br, z0 = p.z * br;
        // rotação Y depois X
        const x1 = x0 * cy + z0 * sy;
        const z1 = -x0 * sy + z0 * cy;
        const y1 = y0 * cx - z1 * sx;
        const z2 = y0 * sx + z1 * cx;

        const persp = focal / (focal + z2);
        let px = ox + x1 * R * persp;
        let py = oy + y1 * R * persp;

        // repulsão do cursor com mola de volta
        const dx = px + p.ox - mouse.x;
        const dy = py + p.oy - mouse.y;
        const d2 = dx * dx + dy * dy;
        const radius = 110;
        if (d2 < radius * radius) {
          const d = Math.sqrt(d2) || 1;
          const f = (1 - d / radius) * 2.2;
          p.vx += (dx / d) * f;
          p.vy += (dy / d) * f;
        }
        p.vx += -p.ox * 0.03;
        p.vy += -p.oy * 0.03;
        p.vx *= 0.86;
        p.vy *= 0.86;
        p.ox += p.vx;
        p.oy += p.vy;
        px += p.ox;
        py += p.oy;

        // profundidade: frente branca, fundo cinza escuro
        const depth = (1 - z2) / 2; // 0 (fundo) .. 1 (frente)
        const alpha = 0.12 + depth * 0.78;

        if (p.kind === 2) {
          ctx.fillStyle = p.hue;
          ctx.globalAlpha = 0.5 + depth * 0.5;
          const s = 1.6 + depth * 1.6;
          ctx.fillRect(px - s / 2, py - s / 2, s, s);
          continue;
        }

        const shade = depth > 0.55 ? "#ffffff" : depth > 0.3 ? "#bababa" : "#6b6b6b";
        ctx.globalAlpha = alpha;
        if (p.kind === 1) {
          ctx.fillStyle = shade;
          const s = 0.8 + depth * 0.9;
          ctx.fillRect(px, py, s, s);
        } else {
          // traço tangente à rotação: d(x1, y1)/d(rotY) projetado = (z1, x1·sin(rotX))
          const ang = Math.atan2(x1 * sx, z1) + p.vx * 0.02;
          const L = p.len * (0.5 + depth);
          ctx.strokeStyle = shade;
          ctx.lineWidth = 0.6 + depth * 0.6;
          ctx.beginPath();
          ctx.moveTo(px - Math.cos(ang) * L * 0.5, py - Math.sin(ang) * L * 0.5);
          ctx.lineTo(px + Math.cos(ang) * L * 0.5, py + Math.sin(ang) * L * 0.5);
          ctx.stroke();
        }
      }
      ctx.globalAlpha = 1;
    };

    const loop = (time: number) => {
      if (visible) draw(time);
      raf = requestAnimationFrame(loop);
    };

    resize();
    const ro = new ResizeObserver(resize);
    ro.observe(canvas);
    const io = new IntersectionObserver(([e]) => (visible = e.isIntersecting));
    io.observe(canvas);

    if (reduce) {
      draw(8000);
    } else {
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

  return <canvas ref={ref} aria-hidden className={`pointer-events-none h-full w-full ${className}`} />;
}
