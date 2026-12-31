/**
 * Shared frontend utilities for PDF Search & Management System
 */

function escapeHtml(str) {
  if (str === null || str === undefined) return '';
  return String(str).replace(/[&<>'"]/g, (tag) => ({
    '&': '&amp;',
    '<': '&lt;',
    '>': '&gt;',
    "'": '&#39;',
    '"': '&quot;',
  }[tag] || tag));
}

function getCsrfToken() {
  const meta = document.querySelector('meta[name="csrf-token"]');
  return meta ? meta.getAttribute('content') : '';
}

// Automatically attach X-CSRF-Token on same-origin state-changing fetch requests
(function () {
  const origFetch = window.fetch;
  window.fetch = function (input, init = {}) {
    const method = (init.method || 'GET').toUpperCase();
    const url = typeof input === 'string' ? input : (input && input.url) || '';
    const isSameOrigin = !url.startsWith('http') || url.startsWith(window.location.origin);
    if (isSameOrigin && ['POST', 'PUT', 'PATCH', 'DELETE'].includes(method)) {
      const token = getCsrfToken();
      if (token) {
        const headers = new Headers(init.headers || {});
        if (!headers.has('X-CSRF-Token')) {
          headers.set('X-CSRF-Token', token);
        }
        init = { ...init, headers };
      }
    }
    return origFetch.call(this, input, init);
  };
})();

function _toastIconSvg(type) {
  if (type === 'success') {
    return '<svg class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"/><polyline points="22 4 12 14.01 9 11.01"/></svg>';
  }
  if (type === 'error') {
    return '<svg class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><line x1="12" y1="8" x2="12" y2="12"/><line x1="12" y1="16" x2="12.01" y2="16"/></svg>';
  }
  return '<svg class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><line x1="12" y1="16" x2="12" y2="12"/><line x1="12" y1="8" x2="12.01" y2="8"/></svg>';
}

function showToast(message, type = 'info', duration = 4000) {
  let container = document.getElementById('toast-container');
  if (!container) {
    container = document.createElement('div');
    container.id = 'toast-container';
    container.className = 'toast-container';
    container.setAttribute('aria-live', 'polite');
    document.body.appendChild(container);
  }

  const toast = document.createElement('div');
  toast.className = `toast ${type}`;
  toast.setAttribute('role', 'status');

  const iconWrap = document.createElement('span');
  iconWrap.innerHTML = _toastIconSvg(type);

  const msgSpan = document.createElement('span');
  msgSpan.textContent = message;

  toast.appendChild(iconWrap);
  toast.appendChild(msgSpan);
  container.appendChild(toast);

  setTimeout(() => {
    toast.classList.add('leaving');
    setTimeout(() => toast.remove(), 190);
  }, duration);
}

function formatBytes(bytes, decimals = 1) {
  if (!bytes || bytes === 0) return '0 B';
  const k = 1024;
  const dm = decimals < 0 ? 0 : decimals;
  const sizes = ['B', 'KB', 'MB', 'GB'];
  const i = Math.floor(Math.log(bytes) / Math.log(k));
  return `${parseFloat((bytes / Math.pow(k, i)).toFixed(dm))} ${sizes[i]}`;
}

function formatDate(isoStr) {
  if (!isoStr) return '—';
  try {
    const d = new Date(isoStr);
    if (isNaN(d.getTime())) return isoStr;
    return d.toLocaleDateString(undefined, {
      year: 'numeric',
      month: 'short',
      day: 'numeric',
    });
  } catch (e) {
    return isoStr;
  }
}

function renderStatusBadge(status, isTemp = false) {
  const safe = escapeHtml(status || 'pending');
  let cls = 'status-pending';
  let label = safe;
  if (status === 'indexed') {
    cls = 'status-ready';
    label = 'Ready';
  } else if (status === 'processing') {
    cls = 'status-processing';
    label = 'Processing';
  } else if (status === 'pending') {
    cls = 'status-pending';
    label = 'Pending';
  } else if (status === 'failed') {
    cls = 'status-failed';
    label = 'Failed';
  }
  let html = `<span class="status-mark ${cls}"><span class="status-dot" aria-hidden="true"></span>${label}</span>`;
  if (isTemp) {
    html += ` <span class="meta-text">(Temp)</span>`;
  }
  return html;
}

function renderLatticeLoader(label = 'Processing...') {
  return `<span class="meta-text">${escapeHtml(label)}</span>`;
}

/**
 * Reusable accessible confirmation dialog using native <dialog>.
 */
function confirmAction({
  title = 'Confirm action',
  message = 'Are you sure you want to proceed?',
  confirmLabel = 'Confirm',
  dangerous = true,
} = {}) {
  const dialog = document.getElementById('confirmModal');
  if (!dialog || typeof dialog.showModal !== 'function') {
    return Promise.resolve(window.confirm(message));
  }

  document.getElementById('confirmModalTitle').textContent = title;
  document.getElementById('confirmModalBody').textContent = message;

  const confirmBtn = document.getElementById('confirmModalOk');
  const cancelBtn = document.getElementById('confirmModalCancel');
  confirmBtn.textContent = confirmLabel;
  confirmBtn.className = dangerous ? 'btn btn-danger-solid btn-sm' : 'btn btn-primary btn-sm';

  return new Promise((resolve) => {
    const prevFocus = document.activeElement;
    const cleanup = async (result) => {
      confirmBtn.removeEventListener('click', onConfirm);
      cancelBtn.removeEventListener('click', onCancel);
      dialog.removeEventListener('cancel', onCancel);
      if (dialog.open) {
        if (window.DocMotion && typeof window.DocMotion.closeDialog === 'function') {
          await window.DocMotion.closeDialog(dialog);
        } else {
          dialog.close();
        }
      }
      if (prevFocus && typeof prevFocus.focus === 'function') {
        prevFocus.focus();
      }
      resolve(result);
    };
    const onConfirm = () => cleanup(true);
    const onCancel = (e) => {
      if (e && e.type === 'cancel') e.preventDefault();
      cleanup(false);
    };

    confirmBtn.addEventListener('click', onConfirm);
    cancelBtn.addEventListener('click', onCancel);
    dialog.addEventListener('cancel', onCancel);
    if (window.DocMotion && typeof window.DocMotion.enhanceDialog === 'function') {
      window.DocMotion.enhanceDialog(dialog, cleanup);
    }
    dialog.showModal();
  });
}

async function logout() {
  try {
    await fetch('/api/auth/logout', {
      method: 'POST',
      credentials: 'same-origin',
    });
  } catch (err) {
    console.error('Logout request failed:', err);
  } finally {
    window.location.href = '/';
  }
}

// Navigation dropdowns, mobile drawer, and "/" search shortcut
document.addEventListener('DOMContentLoaded', () => {
  const accountBtn = document.getElementById('accountMenuBtn');
  const accountPanel = document.getElementById('accountDropdown');
  if (accountBtn && accountPanel) {
    accountBtn.addEventListener('click', (e) => {
      e.stopPropagation();
      const isOpen = accountPanel.classList.toggle('open');
      accountBtn.setAttribute('aria-expanded', String(isOpen));
    });
    document.addEventListener('click', (e) => {
      if (!accountPanel.contains(e.target) && e.target !== accountBtn) {
        accountPanel.classList.remove('open');
        accountBtn.setAttribute('aria-expanded', 'false');
      }
    });
    document.addEventListener('keydown', (e) => {
      if (e.key === 'Escape' && accountPanel.classList.contains('open')) {
        accountPanel.classList.remove('open');
        accountBtn.setAttribute('aria-expanded', 'false');
        accountBtn.focus();
      }
    });
  }

  const mobileBtn = document.getElementById('mobileMenuBtn');
  const mobileDrawer = document.getElementById('mobileDrawer');
  if (mobileBtn && mobileDrawer) {
    const closeMobileDrawer = () => {
      if (!mobileDrawer.classList.contains('open')) return;
      mobileDrawer.classList.remove('open');
      mobileBtn.setAttribute('aria-expanded', 'false');
    };
    mobileBtn.addEventListener('click', () => {
      const open = mobileDrawer.classList.toggle('open');
      mobileBtn.setAttribute('aria-expanded', String(open));
    });
    document.addEventListener('keydown', (e) => {
      if (e.key === 'Escape' && mobileDrawer.classList.contains('open')) {
        closeMobileDrawer();
        mobileBtn.focus();
      }
    });
    mobileDrawer.querySelectorAll('a').forEach((link) => {
      link.addEventListener('click', closeMobileDrawer);
    });
  }

  // "/" keyboard shortcut to focus primary search input if not already typing
  document.addEventListener('keydown', (e) => {
    if (e.key !== '/' || e.ctrlKey || e.metaKey || e.altKey) return;
    const tag = (document.activeElement && document.activeElement.tagName) || '';
    if (['INPUT', 'TEXTAREA', 'SELECT'].includes(tag) || document.activeElement?.isContentEditable) {
      return;
    }
    const target = document.getElementById('quickQuery') || document.getElementById('query');
    if (target) {
      e.preventDefault();
      target.focus();
    }
  });
});
