/* Navigasi, animasi reveal, toast, dan util bersama. */
(function () {
  'use strict';

  // ---- Sidebar navigasi (dibuka dari logo Apple di kanan atas) ----
  var menuBtn = document.getElementById('apple-menu-btn');
  var sidebar = document.getElementById('apple-sidebar');
  var overlay = document.getElementById('sidebar-overlay');
  var sidebarClose = document.getElementById('sidebar-close');
  if (menuBtn && sidebar && overlay) {
    var setSidebar = function (open) {
      sidebar.classList.toggle('is-open', open);
      overlay.classList.toggle('is-open', open);
      document.body.classList.toggle('sidebar-locked', open);
      sidebar.setAttribute('aria-hidden', open ? 'false' : 'true');
      overlay.setAttribute('aria-hidden', open ? 'false' : 'true');
      menuBtn.setAttribute('aria-expanded', open ? 'true' : 'false');
      menuBtn.setAttribute('aria-label', open ? 'Tutup menu navigasi' : 'Buka menu navigasi');
      if (open) {
        var first = sidebar.querySelector('.apple-sidebar__nav a');
        if (first) window.setTimeout(function () { first.focus(); }, 120);
      }
    };
    var closeSidebar = function (returnFocus) {
      var wasOpen = sidebar.classList.contains('is-open');
      setSidebar(false);
      if (wasOpen && returnFocus !== false) menuBtn.focus();
    };

    menuBtn.addEventListener('click', function () {
      setSidebar(!sidebar.classList.contains('is-open'));
    });
    if (sidebarClose) sidebarClose.addEventListener('click', function () { closeSidebar(true); });
    overlay.addEventListener('click', function () { closeSidebar(true); });
    sidebar.addEventListener('click', function (e) {
      if (e.target.closest('.apple-sidebar__nav a')) closeSidebar(false);
    });
    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape' && sidebar.classList.contains('is-open')) {
        closeSidebar(true);
      }
    });
    // Jaga fokus keyboard tetap di dalam sidebar saat terbuka.
    sidebar.addEventListener('keydown', function (e) {
      if (e.key !== 'Tab' || !sidebar.classList.contains('is-open')) return;
      var focusables = Array.prototype.slice.call(
        sidebar.querySelectorAll('a[href], button:not([disabled])')
      );
      if (!focusables.length) return;
      var firstEl = focusables[0];
      var lastEl = focusables[focusables.length - 1];
      if (e.shiftKey && document.activeElement === firstEl) {
        e.preventDefault(); lastEl.focus();
      } else if (!e.shiftKey && document.activeElement === lastEl) {
        e.preventDefault(); firstEl.focus();
      }
    });
  }

  // ---- Reveal on scroll ----
  // Penting: jangan memakai `return` lebih awal di sini, karena fungsi toast & salin
  // di bawah harus tetap terdefinisi di halaman yang tidak memiliki elemen .reveal.
  (function initReveal() {
    var reveals = Array.prototype.slice.call(document.querySelectorAll('.reveal'));
    if (!reveals.length) return;
    var reduced = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    if (reduced || !('IntersectionObserver' in window)) {
      reveals.forEach(function (el) { el.classList.add('is-visible'); });
      return;
    }
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        if (entry.isIntersecting) {
          entry.target.classList.add('is-visible');
          io.unobserve(entry.target);
        }
      });
    }, { threshold: 0.12, rootMargin: '0px 0px -40px 0px' });
    reveals.forEach(function (el) { io.observe(el); });
  })();

  // ---- Toast / notifikasi pop-up kecil di bagian atas ----
  var toastTimer = null;
  var toastHideTimer = null;
  window.showToast = function (message, kind) {
    var toast = document.getElementById('toast');
    if (!toast) return;
    window.clearTimeout(toastTimer);
    window.clearTimeout(toastHideTimer);
    toast.textContent = message;
    toast.dataset.kind = kind || 'info';
    toast.hidden = false;
    // Paksa reflow agar animasi masuk selalu berjalan saat toast dipanggil beruntun.
    void toast.offsetWidth;
    toast.classList.add('is-visible');
    toastTimer = window.setTimeout(function () {
      toast.classList.remove('is-visible');
      toastHideTimer = window.setTimeout(function () { toast.hidden = true; }, 280);
    }, 2800);
  };

  // ---- Salin teks ke clipboard ----
  // Metode sinkron (execCommand) dijalankan lebih dulu di dalam gestur klik pengguna
  // karena paling andal di berbagai browser/HTTP; Clipboard API menjadi cadangan.
  window.copyText = function (text) {
    var value = String(text == null ? '' : text).trim();
    if (!value) return Promise.resolve(false);

    if (legacyCopy(value)) return Promise.resolve(true);

    if (navigator.clipboard && typeof navigator.clipboard.writeText === 'function') {
      return navigator.clipboard.writeText(value).then(function () {
        return true;
      }).catch(function () {
        return false;
      });
    }
    return Promise.resolve(false);
  };

  function legacyCopy(text) {
    var ta = null;
    try {
      ta = document.createElement('textarea');
      ta.value = text;
      ta.setAttribute('readonly', '');
      ta.setAttribute('aria-hidden', 'true');
      ta.style.position = 'fixed';
      ta.style.top = '0';
      ta.style.left = '-9999px';
      ta.style.opacity = '0';
      ta.style.fontSize = '12pt';
      document.body.appendChild(ta);
      ta.focus();
      ta.select();
      ta.setSelectionRange(0, text.length);
      var ok = document.execCommand('copy');
      return ok;
    } catch (e) {
      return false;
    } finally {
      if (ta && ta.parentNode) ta.parentNode.removeChild(ta);
    }
  }

  // ---- Format rupiah (tidak dipakai jika halaman punya sendiri) ----
  window.formatRupiah = function (n) {
    if (n === null || n === undefined || isNaN(n)) return '—';
    var num = Math.round(Number(n));
    var sign = num < 0 ? '−' : '';
    return sign + 'Rp ' + Math.abs(num).toLocaleString('id-ID');
  };
})();
