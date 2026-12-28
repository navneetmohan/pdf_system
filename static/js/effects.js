/**
 * Subtle, editorial motion helpers for PDF System:
 * - Gradual Blur sticky navbar on scroll
 * - Single-shot Scroll Reveal
 * - Split Text gentle reveal on hero heading
 */
(function () {
  const prefersReducedMotion =
    window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  function initStickyHeader() {
    const topbar = document.getElementById('topbar');
    if (!topbar) return;
    const onScroll = () => topbar.classList.toggle('scrolled', window.scrollY > 12);
    window.addEventListener('scroll', onScroll, { passive: true });
    onScroll();
  }

  function initScrollReveal() {
    const els = document.querySelectorAll('.reveal');
    if (!els.length) return;
    if (prefersReducedMotion || !('IntersectionObserver' in window)) {
      els.forEach((el) => el.classList.add('is-visible'));
      return;
    }
    const io = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting) {
            entry.target.classList.add('is-visible');
            io.unobserve(entry.target);
          }
        });
      },
      { threshold: 0.1 }
    );
    els.forEach((el) => io.observe(el));
  }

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
        span.style.animationDelay = `${idx * 65}ms`;
        if (highlight && word.toLowerCase().includes(highlight.toLowerCase())) {
          const em = document.createElement('em');
          em.textContent = word;
          span.appendChild(em);
        } else {
          span.textContent = word;
        }
        el.appendChild(span);
        if (idx < words.length - 1) el.appendChild(document.createTextNode(' '));
      });
    });
  }

  document.addEventListener('DOMContentLoaded', () => {
    initStickyHeader();
    initScrollReveal();
    initSplitText();
  });
})();
