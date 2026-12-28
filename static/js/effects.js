/**
 * Lightweight, accessible visual effects for PDF System:
 * - Circuit Flash hero canvas (dot matrix, tracking boxes, scanning rays, pointer signals)
 * - Gradual Blur sticky header
 * - Spotlight Card pointer tracking
 * - Scroll Reveal & Split Text
 */
(function () {
  const prefersReducedMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  // ── 1. Gradual Blur Sticky Header ─────────────────────────────────────────
  function initStickyHeader() {
    const topbar = document.getElementById('topbar');
    if (!topbar) return;
    const onScroll = () => topbar.classList.toggle('scrolled', window.scrollY > 12);
    window.addEventListener('scroll', onScroll, { passive: true });
    onScroll();
  }

  // ── 2. Spotlight Card Pointer Tracking ────────────────────────────────────
  function initSpotlightCards() {
    if (prefersReducedMotion) return;
    document.addEventListener('pointermove', (e) => {
      if (e.pointerType === 'touch') return;
      const card = e.target.closest('.spotlight-card');
      if (!card) return;
      const rect = card.getBoundingClientRect();
      card.style.setProperty('--spot-x', `${e.clientX - rect.left}px`);
      card.style.setProperty('--spot-y', `${e.clientY - rect.top}px`);
    }, { passive: true });
  }

  // ── 3. Scroll Reveal (single-shot IntersectionObserver) ───────────────────
  function initScrollReveal() {
    const els = document.querySelectorAll('.reveal');
    if (!els.length) return;
    if (prefersReducedMotion || !('IntersectionObserver' in window)) {
      els.forEach((el) => el.classList.add('is-visible'));
      return;
    }
    const io = new IntersectionObserver((entries) => {
      entries.forEach((entry) => {
        if (entry.isIntersecting) {
          entry.target.classList.add('is-visible');
          io.unobserve(entry.target);
        }
      });
    }, { threshold: 0.12 });
    els.forEach((el) => io.observe(el));
  }

  // ── 4. Split Text (single-run word reveal) ────────────────────────────────
  function initSplitText() {
    const targets = document.querySelectorAll('[data-split-text]');
    targets.forEach((el) => {
      if (el.dataset.splitDone) return;
      el.dataset.splitDone = '1';
      if (prefersReducedMotion) return;
      const text = el.textContent.trim();
      const highlight = el.dataset.splitHighlight || '';
      const words = text.split(/\s+/);
      el.textContent = '';
      words.forEach((word, idx) => {
        const span = document.createElement('span');
        span.className = 'split-word';
        if (highlight && word.toLowerCase().includes(highlight.toLowerCase())) {
          span.classList.add('gradient-text');
        }
        span.style.animationDelay = `${idx * 75}ms`;
        span.textContent = word;
        el.appendChild(span);
        if (idx < words.length - 1) el.appendChild(document.createTextNode(' '));
      });
    });
  }

  // ── 5. Circuit Flash Hero Canvas ──────────────────────────────────────────
  function initCircuitFlash(canvasId = 'circuitFlashCanvas') {
    const canvas = document.getElementById(canvasId);
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    let width = 0;
    let height = 0;
    let dpr = 1;
    let rafId = null;
    let isVisible = true;
    let pointer = { x: -9999, y: -9999, active: false };
    let pulses = [];
    let nodes = [];

    const isMobile = () => window.innerWidth < 768;

    function buildNodes() {
      const count = isMobile() ? 6 : (window.innerWidth < 1024 ? 10 : 14);
      nodes = [];
      for (let i = 0; i < count; i++) {
        nodes.push({
          x: Math.random() * width,
          y: Math.random() * height,
          vx: (Math.random() - 0.5) * 0.25,
          vy: (Math.random() - 0.5) * 0.25,
          color: i % 3 === 0 ? '#818CF8' : '#38BDF8',
          boxSize: 18 + (i % 3) * 8,
          showLabel: i < (isMobile() ? 2 : 4),
          phase: Math.random() * Math.PI * 2,
        });
      }
    }

    function resize() {
      const rect = canvas.parentElement.getBoundingClientRect();
      dpr = Math.min(window.devicePixelRatio || 1, 2);
      width = Math.max(1, Math.floor(rect.width));
      height = Math.max(1, Math.floor(rect.height));
      canvas.width = Math.floor(width * dpr);
      canvas.height = Math.floor(height * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      buildNodes();
      if (prefersReducedMotion) drawFrame(0);
    }

    function drawFrame(t) {
      ctx.clearRect(0, 0, width, height);

      // Dot-matrix field
      const step = isMobile() ? 24 : 18;
      for (let x = step / 2; x < width; x += step) {
        for (let y = step / 2; y < height; y += step) {
          let alpha = 0.14;
          if (pointer.active) {
            const dx = x - pointer.x;
            const dy = y - pointer.y;
            const dist = Math.hypot(dx, dy);
            if (dist < 160) {
              alpha += (1 - dist / 160) * 0.45;
            }
          }
          ctx.fillStyle = `rgba(56, 189, 248, ${alpha.toFixed(3)})`;
          ctx.fillRect(x - 1, y - 1, 2, 2);
        }
      }

      // Update and draw nodes + scanning rays
      for (let i = 0; i < nodes.length; i++) {
        const n = nodes[i];
        if (!prefersReducedMotion) {
          n.x += n.vx;
          n.y += n.vy;
          if (n.x < 24 || n.x > width - 24) n.vx *= -1;
          if (n.y < 24 || n.y > height - 24) n.vy *= -1;
        }

        // Connect nearby nodes with restrained rays
        for (let j = i + 1; j < nodes.length; j++) {
          const m = nodes[j];
          const dist = Math.hypot(n.x - m.x, n.y - m.y);
          const maxDist = isMobile() ? 150 : 220;
          if (dist < maxDist) {
            const rayAlpha = (1 - dist / maxDist) * 0.28;
            ctx.strokeStyle = `rgba(56, 189, 248, ${rayAlpha.toFixed(3)})`;
            ctx.lineWidth = 1;
            ctx.beginPath();
            ctx.moveTo(n.x, n.y);
            ctx.lineTo(m.x, n.y); // Orthogonal circuit trace
            ctx.lineTo(m.x, m.y);
            ctx.stroke();
          }
        }

        // Tracking box
        const pulse = 0.45 + 0.3 * Math.sin(t * 0.002 + n.phase);
        const half = n.boxSize / 2;
        ctx.strokeStyle = n.color === '#818CF8'
          ? `rgba(129, 140, 248, ${pulse.toFixed(2)})`
          : `rgba(56, 189, 248, ${pulse.toFixed(2)})`;
        ctx.lineWidth = 1;
        ctx.strokeRect(n.x - half, n.y - half, n.boxSize, n.boxSize);

        // Center signal dot
        ctx.fillStyle = n.color;
        ctx.beginPath();
        ctx.arc(n.x, n.y, 2, 0, Math.PI * 2);
        ctx.fill();

        // Subtle coordinate readout
        if (n.showLabel) {
          ctx.fillStyle = 'rgba(148, 163, 184, 0.55)';
          ctx.font = '10px ui-monospace, SFMono-Regular, monospace';
          ctx.fillText(`${Math.round(n.x)},${Math.round(n.y)}`, n.x + half + 5, n.y + 3);
        }
      }

      // Click signal pulses
      for (let k = pulses.length - 1; k >= 0; k--) {
        const p = pulses[k];
        p.r += 3.5;
        p.alpha -= 0.025;
        if (p.alpha <= 0) {
          pulses.splice(k, 1);
          continue;
        }
        ctx.strokeStyle = `rgba(56, 189, 248, ${p.alpha.toFixed(3)})`;
        ctx.lineWidth = 1.5;
        ctx.beginPath();
        ctx.arc(p.x, p.y, p.r, 0, Math.PI * 2);
        ctx.stroke();
      }
    }

    function loop(ts) {
      if (!isVisible || prefersReducedMotion) {
        rafId = null;
        return;
      }
      drawFrame(ts);
      rafId = requestAnimationFrame(loop);
    }

    const parent = canvas.parentElement;
    parent.addEventListener('pointermove', (e) => {
      if (e.pointerType === 'touch') return;
      const rect = canvas.getBoundingClientRect();
      pointer.x = e.clientX - rect.left;
      pointer.y = e.clientY - rect.top;
      pointer.active = true;
    }, { passive: true });

    parent.addEventListener('pointerleave', () => {
      pointer.active = false;
    }, { passive: true });

    parent.addEventListener('click', (e) => {
      if (prefersReducedMotion) return;
      const rect = canvas.getBoundingClientRect();
      pulses.push({ x: e.clientX - rect.left, y: e.clientY - rect.top, r: 6, alpha: 0.75 });
    }, { passive: true });

    if ('IntersectionObserver' in window) {
      const io = new IntersectionObserver((entries) => {
        isVisible = entries[0].isIntersecting;
        if (isVisible && !rafId && !prefersReducedMotion) {
          rafId = requestAnimationFrame(loop);
        }
      }, { threshold: 0.05 });
      io.observe(parent);
    }

    window.addEventListener('resize', resize, { passive: true });
    window.addEventListener('pagehide', () => {
      if (rafId) cancelAnimationFrame(rafId);
    });

    resize();
    if (!prefersReducedMotion) {
      rafId = requestAnimationFrame(loop);
    }
  }

  document.addEventListener('DOMContentLoaded', () => {
    initStickyHeader();
    initSpotlightCards();
    initScrollReveal();
    initSplitText();
    initCircuitFlash();
  });
})();
