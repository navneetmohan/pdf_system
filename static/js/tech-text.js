/**
 * TechText — Canvas-based interactive editorial wordmark
 * Preserves metrics intro, dashed letter outlines, selection frame,
 * pixel specks, slow idle sweep, ResizeObserver, IntersectionObserver,
 * DPR cap (<= 2), and prefers-reduced-motion support.
 */
(function () {
  function initTechText(containerId, userConfig = {}) {
    const container = document.getElementById(containerId);
    if (!container) return;

    const canvas = container.querySelector('canvas');
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    const cfg = {
      text: 'PDF System',
      fontWeight: 400,
      fontSize: 112,
      fontFamily: '"Cormorant Garamond", Georgia, "Times New Roman", serif',
      letterSpacing: -0.035,
      color: '#2c1f1c',
      accentColor: '#977c58',
      speckColor: '#baa788',
      dashLength: 4,
      dashGap: 3,
      strokeWidth: 1.15,
      specks: 5,
      selection: true,
      intro: 'metrics',
      introDuration: 2.4,
      sweep: true,
      speed: 0.45,
      ...userConfig,
    };

    const reducedMotion =
      window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

    let width = 0;
    let height = 0;
    let dpr = 1;
    let rafId = null;
    let isVisible = true;
    let startTime = null;
    let pointer = { x: -9999, y: -9999, active: false };
    let letters = [];
    let activeIdx = -1;
    let speckSeeds = [];

    for (let s = 0; s < cfg.specks; s++) {
      speckSeeds.push({
        angle: (Math.PI * 2 * s) / cfg.specks,
        dist: 0.55 + (s % 3) * 0.16,
        phase: s * 1.3,
      });
    }

    function computeLayout() {
      const rect = container.getBoundingClientRect();
      dpr = Math.min(window.devicePixelRatio || 1, 2);
      width = Math.max(1, Math.floor(rect.width));
      height = Math.max(1, Math.floor(rect.height));
      canvas.width = Math.floor(width * dpr);
      canvas.height = Math.floor(height * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

      // Scale fontSize responsively so text never clips horizontally or vertically
      let size = Math.min(cfg.fontSize, height * 0.74);
      ctx.font = `${cfg.fontWeight} ${size}px ${cfg.fontFamily}`;

      const chars = [...cfg.text];
      const measureTotal = (sz) => {
        ctx.font = `${cfg.fontWeight} ${sz}px ${cfg.fontFamily}`;
        const spacingPx = sz * cfg.letterSpacing;
        let total = 0;
        chars.forEach((ch, idx) => {
          total += ctx.measureText(ch).width + (idx < chars.length - 1 ? spacingPx : 0);
        });
        return total;
      };

      let totalW = measureTotal(size);
      const maxAllowed = width * 0.92;
      if (totalW > maxAllowed && totalW > 0) {
        size = size * (maxAllowed / totalW);
        totalW = measureTotal(size);
      }

      ctx.font = `${cfg.fontWeight} ${size}px ${cfg.fontFamily}`;
      const spacingPx = size * cfg.letterSpacing;
      const startX = (width - totalW) / 2;
      const baselineY = height * 0.68;

      letters = [];
      let cursorX = startX;
      chars.forEach((ch) => {
        const w = ctx.measureText(ch).width;
        letters.push({
          ch,
          x: cursorX,
          y: baselineY,
          w,
          h: size * 0.74,
          size,
        });
        cursorX += w + spacingPx;
      });
    }

    function drawFrame(now) {
      if (startTime === null) startTime = now;
      const elapsedSec = (now - startTime) / 1000;
      ctx.clearRect(0, 0, width, height);
      if (!letters.length) return;

      const first = letters[0];
      const last = letters[letters.length - 1];
      const wordLeft = first.x;
      const wordRight = last.x + last.w;
      const baselineY = first.y;
      const capY = baselineY - first.h;

      const inIntro = !reducedMotion && cfg.intro === 'metrics' && elapsedSec < cfg.introDuration;
      const introProgress = inIntro ? Math.min(1, elapsedSec / cfg.introDuration) : 1;

      // Subtle typographic guide lines during metrics intro
      if (inIntro) {
        const guideAlpha = Math.sin(introProgress * Math.PI) * 0.45;
        ctx.save();
        ctx.strokeStyle = `rgba(151, 124, 88, ${guideAlpha.toFixed(3)})`;
        ctx.lineWidth = 0.75;
        ctx.setLineDash([3, 4]);
        [capY, baselineY].forEach((gy) => {
          ctx.beginPath();
          ctx.moveTo(Math.max(8, wordLeft - 24), gy);
          ctx.lineTo(Math.min(width - 8, wordRight + 24), gy);
          ctx.stroke();
        });
        ctx.restore();
      }

      // Determine targeted letter (pointer hover or slow idle sweep)
      let targetIdx = -1;
      if (!reducedMotion && pointer.active) {
        let bestDist = Infinity;
        letters.forEach((l, idx) => {
          if (l.ch === ' ') return;
          const cx = l.x + l.w / 2;
          const cy = l.y - l.h / 2;
          const d = Math.hypot(pointer.x - cx, pointer.y - cy);
          if (d < Math.max(l.w * 0.9, 36) && d < bestDist) {
            bestDist = d;
            targetIdx = idx;
          }
        });
      } else if (!reducedMotion && !inIntro && cfg.sweep) {
        const nonSpace = letters.map((l, i) => (l.ch !== ' ' ? i : -1)).filter((i) => i >= 0);
        if (nonSpace.length) {
          const cycle = (elapsedSec * cfg.speed) % (nonSpace.length + 5);
          if (cycle < nonSpace.length) {
            targetIdx = nonSpace[Math.floor(cycle)];
          }
        }
      }
      activeIdx = targetIdx;

      // Render each letter
      letters.forEach((l, idx) => {
        if (l.ch === ' ') return;
        ctx.font = `${cfg.fontWeight} ${l.size}px ${cfg.fontFamily}`;

        const letterGate = idx / Math.max(1, letters.length);
        const isOutlined =
          (inIntro && introProgress < letterGate + 0.18) ||
          idx === activeIdx;

        if (isOutlined) {
          ctx.save();
          ctx.strokeStyle = cfg.accentColor;
          ctx.lineWidth = cfg.strokeWidth;
          ctx.setLineDash([cfg.dashLength, cfg.dashGap]);
          ctx.strokeText(l.ch, l.x, l.y);
          ctx.restore();
        } else {
          ctx.fillStyle = cfg.color;
          ctx.fillText(l.ch, l.x, l.y);
        }

        // Selection frame + pixel specks on targeted letter
        if (cfg.selection && idx === activeIdx) {
          const padX = 5;
          const padY = 6;
          const rx = l.x - padX;
          const ry = l.y - l.h - padY;
          const rw = l.w + padX * 2;
          const rh = l.h + padY * 2;

          ctx.save();
          ctx.strokeStyle = cfg.accentColor;
          ctx.lineWidth = 0.9;
          ctx.strokeRect(rx, ry, rw, rh);

          // Corner ticks
          const c = 4;
          ctx.fillStyle = cfg.accentColor;
          ctx.fillRect(rx - 1, ry - 1, c, 1.5);
          ctx.fillRect(rx + rw - c + 1, ry - 1, c, 1.5);
          ctx.fillRect(rx - 1, ry + rh - 0.5, c, 1.5);
          ctx.fillRect(rx + rw - c + 1, ry + rh - 0.5, c, 1.5);

          // Pixel specks
          const cx = rx + rw / 2;
          const cy = ry + rh / 2;
          ctx.fillStyle = cfg.speckColor;
          speckSeeds.forEach((sp) => {
            const a = sp.angle + elapsedSec * 0.6 + sp.phase * 0.1;
            const sx = cx + Math.cos(a) * (rw * sp.dist);
            const sy = cy + Math.sin(a) * (rh * sp.dist);
            ctx.fillRect(Math.round(sx), Math.round(sy), 2, 2);
          });
          ctx.restore();
        }
      });
    }

    function loop(now) {
      if (!isVisible || reducedMotion) {
        rafId = null;
        return;
      }
      drawFrame(now);
      rafId = requestAnimationFrame(loop);
    }

    container.addEventListener(
      'pointermove',
      (e) => {
        if (e.pointerType === 'touch') return;
        const rect = container.getBoundingClientRect();
        pointer.x = e.clientX - rect.left;
        pointer.y = e.clientY - rect.top;
        pointer.active = true;
      },
      { passive: true }
    );

    container.addEventListener(
      'pointerleave',
      () => {
        pointer.active = false;
      },
      { passive: true }
    );

    let ro = null;
    if ('ResizeObserver' in window) {
      ro = new ResizeObserver(() => {
        computeLayout();
        if (reducedMotion) drawFrame(performance.now());
      });
      ro.observe(container);
    } else {
      window.addEventListener('resize', computeLayout, { passive: true });
    }

    let io = null;
    if ('IntersectionObserver' in window) {
      io = new IntersectionObserver(
        (entries) => {
          isVisible = entries[0].isIntersecting;
          if (isVisible && !rafId && !reducedMotion) {
            rafId = requestAnimationFrame(loop);
          }
        },
        { threshold: 0.05 }
      );
      io.observe(container);
    }

    window.addEventListener('pagehide', () => {
      if (rafId) cancelAnimationFrame(rafId);
      if (ro) ro.disconnect();
      if (io) io.disconnect();
    });

    // Wait for fonts so Cormorant Garamond metrics are accurate
    const start = () => {
      computeLayout();
      if (reducedMotion) {
        drawFrame(performance.now());
      } else {
        rafId = requestAnimationFrame(loop);
      }
    };

    if (document.fonts && document.fonts.ready) {
      document.fonts.ready.then(start);
    } else {
      start();
    }
  }

  document.addEventListener('DOMContentLoaded', () => {
    initTechText('techTextWordmark');
  });
})();
