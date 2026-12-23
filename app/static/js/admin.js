/* Interaksi halaman admin: konfirmasi, cegah klik ganda, draft & selisih harga. */
(function () {
  'use strict';

  // ---- Konfirmasi sebelum submit (pembatalan, nonaktifkan model) ----
  document.querySelectorAll('form[data-confirm]').forEach(function (form) {
    form.addEventListener('submit', function (e) {
      if (!window.confirm(form.getAttribute('data-confirm'))) {
        e.preventDefault();
        return;
      }
      lockSubmit(form, e.submitter);
    });
  });

  // ---- Cegah klik ganda: kunci tombol yang diklik setelah submit dimulai ----
  function lockSubmit(form, submitter) {
    var btn = submitter || form.querySelector('button[type="submit"]');
    if (!btn) return;
    // Tunda sedikit agar nama/value tombol tetap terkirim dalam data form.
    window.setTimeout(function () {
      btn.disabled = true;
      btn.setAttribute('aria-busy', 'true');
    }, 0);
  }

  document.querySelectorAll('form').forEach(function (form) {
    if (form.hasAttribute('data-confirm')) return;
    form.addEventListener('submit', function (e) {
      var submitter = e.submitter;
      if (submitter && submitter.disabled) { e.preventDefault(); return; }
      lockSubmit(form, submitter);
    });
  });

  // ---- Harga akhir: hitung selisih & wajib alasan bila > toleransi ----
  var diffForm = document.querySelector('[data-diff-form]');
  if (diffForm) {
    var estimasi = Number(diffForm.dataset.estimasi || 0);
    var toleransi = Number(diffForm.dataset.toleransi || 10);
    var hargaInput = document.getElementById('harga_akhir');
    var alasanInput = document.getElementById('alasan_selisih');
    var hint = document.getElementById('diff-hint');
    var draftKey = diffForm.dataset.draftKey || 'tradein-draft';

    var fmt = function (n) {
      return 'Rp ' + Math.abs(Math.round(n)).toLocaleString('id-ID');
    };

    var updateHint = function () {
      var raw = hargaInput.value.trim();
      if (raw === '') {
        hint.textContent = 'Masukkan harga akhir untuk melihat selisih terhadap estimasi.';
        hint.className = 'diff-hint';
        return;
      }
      var harga = Number(raw);
      if (!isFinite(harga) || harga < 0) {
        hint.textContent = 'Harga akhir harus berupa bilangan bulat rupiah, minimal 0.';
        hint.className = 'diff-hint is-danger';
        return;
      }
      var selisih = Math.abs(Math.round(harga) - estimasi);
      var persen = estimasi > 0 ? (selisih / estimasi * 100) : (Math.round(harga) === 0 ? 0 : 100);
      var teks = 'Selisih ' + fmt(selisih) + ' (' + persen.toFixed(2) + '%) dari estimasi. ';
      if (persen > toleransi) {
        hint.textContent = teks + 'Melebihi toleransi ' + toleransi + '% — alasan perubahan harga wajib diisi.';
        hint.className = 'diff-hint is-danger';
      } else {
        hint.textContent = teks + 'Dalam toleransi ' + toleransi + '%.';
        hint.className = 'diff-hint is-warning';
      }
    };

    var saveDraft = function () {
      try {
        sessionStorage.setItem(draftKey, JSON.stringify({
          harga: hargaInput.value,
          alasan: alasanInput.value
        }));
      } catch (e) { /* sessionStorage tidak tersedia */ }
    };

    var clearDraft = function () {
      try { sessionStorage.removeItem(draftKey); } catch (e) { /* noop */ }
    };

    // Pulihkan isian terakhir bila sebelumnya gagal (mis. sesi habis lalu login ulang).
    try {
      var saved = sessionStorage.getItem(draftKey);
      if (saved) {
        var draft = JSON.parse(saved);
        if (draft && typeof draft === 'object') {
          if (typeof draft.harga === 'string' && draft.harga !== '') hargaInput.value = draft.harga;
          if (typeof draft.alasan === 'string' && draft.alasan !== '') alasanInput.value = draft.alasan;
        }
      }
    } catch (e) { /* abaikan draft rusak */ }

    hargaInput.addEventListener('input', function () { updateHint(); saveDraft(); });
    alasanInput.addEventListener('input', saveDraft);
    diffForm.addEventListener('submit', function () {
      // Jangan hapus draft di sini: server mungkin menolak validasi dan mengembalikan halaman.
    });
    updateHint();

    // Hapus draft setelah operasi berhasil (server menampilkan flash sukses).
    var flash = document.querySelector('.flash-stack');
    if (flash && /(^|\s)success(\s|$)/.test(flash.dataset.flashCategories || '')) {
      clearDraft();
    }
  }
})();
