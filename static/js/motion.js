/**
 * Doc Docs — Centralized Motion & Interaction Controller
 * Provides:
 *   - Live prefers-reduced-motion awareness
 *   - Sliding active navigation indicator
 *   - Accessible top-layer dialog open/close with fallback for Firefox/Safari
 *   - Smooth numeric counter transitions (never misrepresents final values)
 *   - Staggered list/row reveal helper
 *   - Loading button state helper with editorial spinner
 *   - Smooth skeleton-to-content swap
 */
(function (global) {
  'use strict';

  const motionQuery = window.matchMedia
    ? window.matchMedia('(prefers-reduced-motion: reduce)')
    : null;

  function prefersReducedMotion() {
    return Boolean(motionQuery && motionQuery.matches);
  }

  /* ── Top-layer discrete display/overlay feature detection ──────────────── */
  let _supportsDisplayTransition;
  function canTransitionDisplay() {
    if (_supportsDisplayTransition !== undefined) return _supportsDisplayTransition;
    if (!window.CSS?.supports?.('transition-behavior', 'allow-discrete') || !document.body) {
      return false;
    }
    const probe = document.createElement('div');
    probe.style.cssText = 'transition: display 1s allow-discrete !important; display: block;';
    document.body.appendChild(probe);
    getComputedStyle(probe).display;
    probe.style.display = 'none';
    _supportsDisplayTransition = getComputedStyle(probe).display === 'block';
    probe.remove();
    return _supportsDisplayTransition;
  }

  function supportsTopLayerExit() {
    return Boolean(window.CSS?.supports?.('overlay', 'auto') && canTransitionDisplay());
  }

  /**
   * Close a native <dialog> smoothly, awaiting exit animations when needed.
   */
  async function closeDialog(dialog) {
    if (!dialog || !dialog.open) return;

    if (prefersReducedMotion()) {
      dialog.close();
      return;
    }

    if (!supportsTopLayerExit()) {
      dialog.setAttribute('data-closing', '');
      const animations = typeof dialog.getAnimations === 'function'
        ? dialog.getAnimations({ subtree: true })
        : [];
      if (animations.length > 0) {
        await Promise.race([
          Promise.allSettled(animations.map((a) => a.finished)),
          new Promise((r) => setTimeout(r, 400)),
        ]);
      }
      if (!dialog.hasAttribute('data-closing')) return;
      dialog.removeAttribute('data-closing');
    }

    if (dialog.open) dialog.close();
  }

  /**
   * Attach standard Escape + backdrop click dismissal to any <dialog>.
   */
  function enhanceDialog(dialog, onBeforeClose) {
    if (!dialog || dialog.dataset.motionBound) return;
    dialog.dataset.motionBound = '1';

    dialog.addEventListener('cancel', (e) => {
      e.preventDefault();
      if (typeof onBeforeClose === 'function') {
        onBeforeClose(false);
      } else {
        closeDialog(dialog);
      }
    });

    dialog.addEventListener('click', (e) => {
      if (e.target === dialog) {
        if (typeof onBeforeClose === 'function') {
          onBeforeClose(false);
        } else {
          closeDialog(dialog);
        }
      }
    });
  }

  /* ── Sliding Navigation Indicator ──────────────────────────────────────── */
  function initNavIndicator() {
    const nav = document.querySelector('.nav-center');
    if (!nav) return;
    const links = Array.from(nav.querySelectorAll('.nav-link'));
    if (!links.length) return;

    const indicator = document.createElement('span');
    indicator.className = 'nav-indicator';
    indicator.setAttribute('aria-hidden', 'true');
    nav.appendChild(indicator);
    nav.classList.add('has-indicator');

    let activeLink = nav.querySelector('.nav-link.active') || null;

    function moveTo(target) {
      if (!target) {
        indicator.classList.remove('visible');
        return;
      }
      const navRect = nav.getBoundingClientRect();
      const linkRect = target.getBoundingClientRect();
      const x = linkRect.left - navRect.left;
      indicator.style.width = `${linkRect.width}px`;
      indicator.style.transform = `translateX(${x}px)`;
      indicator.classList.add('visible');
    }

    // Position without initial jump
    if (activeLink) {
      requestAnimationFrame(() => moveTo(activeLink));
    }

    links.forEach((link) => {
      link.addEventListener('mouseenter', () => moveTo(link));
      link.addEventListener('focus', () => moveTo(link));
    });

    nav.addEventListener('mouseleave', () => moveTo(activeLink));
    nav.addEventListener('focusout', (e) => {
      if (!nav.contains(e.relatedTarget)) moveTo(activeLink);
    });
    window.addEventListener('resize', () => moveTo(activeLink), { passive: true });
  }

  /* ── Smooth Number Transitions (exact final value guaranteed) ──────────── */
  function animateNumber(el, targetValue, duration = 360) {
    if (!el) return;
    const target = Number(targetValue);
    if (!Number.isFinite(target) || prefersReducedMotion()) {
      el.textContent = String(targetValue);
      return;
    }

    const currentText = (el.textContent || '').replace(/,/g, '').trim();
    const start = Number.isFinite(Number(currentText)) && currentText !== '' && currentText !== '—'
      ? Number(currentText)
      : 0;

    if (start === target) {
      el.textContent = String(target);
      return;
    }

    const startTime = performance.now();
    const easeOutExpo = (t) => (t === 1 ? 1 : 1 - Math.pow(2, -10 * t));

    function frame(now) {
      const elapsed = now - startTime;
      const progress = Math.min(elapsed / duration, 1);
      const value = Math.round(start + (target - start) * easeOutExpo(progress));
      el.textContent = String(value);
      if (progress < 1) {
        requestAnimationFrame(frame);
      } else {
        el.textContent = String(target);
      }
    }

    requestAnimationFrame(frame);
  }

  /* ── Staggered List Reveal ─────────────────────────────────────────────── */
  function staggerElements(elements, { step = 30, maxDelay = 270 } = {}) {
    if (!elements || !elements.length) return;
    const reduced = prefersReducedMotion();
    Array.from(elements).forEach((el, idx) => {
      el.classList.add('animated-list-item');
      if (!reduced) {
        el.style.animationDelay = `${Math.min(idx * step, maxDelay)}ms`;
      }
    });
  }

  /* ── Button Loading State Helper ───────────────────────────────────────── */
  function setButtonLoading(btn, isLoading, loadingLabel = 'Working...') {
    if (!btn) return;
    if (isLoading) {
      if (!btn.dataset.origHtml) {
        btn.dataset.origHtml = btn.innerHTML;
      }
      btn.disabled = true;
      btn.setAttribute('aria-busy', 'true');
      btn.innerHTML = `<span class="dd-spinner" aria-hidden="true"></span><span>${loadingLabel}</span>`;
    } else {
      btn.disabled = false;
      btn.removeAttribute('aria-busy');
      if (btn.dataset.origHtml) {
        btn.innerHTML = btn.dataset.origHtml;
        delete btn.dataset.origHtml;
      }
    }
  }

  /* ── Error Shake Helper ────────────────────────────────────────────────── */
  function shakeElement(el) {
    if (!el || prefersReducedMotion()) return;
    el.classList.remove('is-shaking');
    void el.offsetWidth; // trigger reflow for restart
    el.classList.add('is-shaking');
    el.addEventListener('animationend', () => el.classList.remove('is-shaking'), { once: true });
  }

  /* ── Smooth Skeleton-to-Content Swap ───────────────────────────────────── */
  function hideSkeleton(skeletonEl) {
    if (!skeletonEl) return;
    skeletonEl.style.display = 'none';
    skeletonEl.setAttribute('aria-busy', 'false');
  }

  document.addEventListener('DOMContentLoaded', () => {
    initNavIndicator();
    document.querySelectorAll('dialog.modal-dialog').forEach((dlg) => {
      if (dlg.id !== 'confirmModal') enhanceDialog(dlg);
    });
  });

  global.DocMotion = {
    prefersReducedMotion,
    closeDialog,
    enhanceDialog,
    animateNumber,
    staggerElements,
    setButtonLoading,
    shakeElement,
    hideSkeleton,
  };
})(window);
