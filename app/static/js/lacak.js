/* Halaman lacak status pengajuan. */
(function () {
  'use strict';

  var root = document.getElementById('tracker');
  if (!root) return;

  var form = document.getElementById('track-form');
  var kodeInput = document.getElementById('track-kode');
  var kontakInput = document.getElementById('track-kontak');
  var submitBtn = document.getElementById('track-submit');
  var errorBox = document.getElementById('track-error');
  var resultBox = document.getElementById('track-result');

  var STATUS_DESC = {
    diajukan: 'Pengajuan diterima dan menunggu Anda datang ke toko beserta perangkat.',
    diperiksa: 'Admin sedang memeriksa perangkat dan menyiapkan harga akhir.',
    disetujui: 'Harga akhir telah disetujui. Serahkan perangkat Anda di toko untuk menyelesaikan proses.',
    selesai: 'Serah terima perangkat dan harga akhir telah tercatat. Terima kasih.',
    ditolak: 'Pengajuan ditolak atau harga akhir tidak diterima. Lihat alasan di bawah.',
    dibatalkan: 'Pengajuan telah dibatalkan sebelum diperiksa.'
  };

  var STATUS_BADGE = {
    diajukan: 'badge--info',
    diperiksa: 'badge--warning',
    disetujui: 'badge--success',
    selesai: 'badge--dark',
    ditolak: 'badge--error',
    dibatalkan: 'badge--neutral'
  };

  var lastData = null;

  function formatRupiah(n) {
    if (n === null || n === undefined || isNaN(n)) return '—';
    return 'Rp ' + Math.abs(Math.round(Number(n))).toLocaleString('id-ID');
  }

  function formatKapasitas(gb) {
    if (!gb) return '—';
    if (gb >= 1024) {
      var tb = gb / 1024;
      return (Number.isInteger(tb) ? tb : tb.toFixed(1)) + ' TB';
    }
    return gb + ' GB';
  }

  function el(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = text;
    return node;
  }

  function setFieldError(name, msg) {
    var target = document.querySelector('[data-error-for="' + name + '"]');
    if (target) target.textContent = msg || '';
    var input = document.getElementById(name === 'kode' ? 'track-kode' : 'track-kontak');
    if (input) {
      if (msg) input.setAttribute('aria-invalid', 'true');
      else input.removeAttribute('aria-invalid');
    }
  }

  function showError(msg) {
    errorBox.textContent = msg;
    errorBox.hidden = false;
    try { errorBox.focus(); } catch (e) { /* noop */ }
  }

  function hideError() {
    errorBox.hidden = true;
    errorBox.textContent = '';
  }

  function setLoading(loading) {
    submitBtn.disabled = loading;
    if (loading) {
      submitBtn.innerHTML = '<span class="btn__spinner" aria-hidden="true"></span><span>Melacak pengajuan…</span>';
    } else {
      submitBtn.innerHTML = '<span class="btn__label">Lacak pengajuan</span>';
    }
  }

  function addDetail(dl, label, value) {
    var row = el('div');
    row.appendChild(el('dt', null, label));
    row.appendChild(el('dd', null, value));
    dl.appendChild(row);
  }

  var reduceMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  function revealResult() {
    // Langsung tampilkan hasil pelacakan di layar tanpa perlu menggulir manual.
    resultBox.hidden = false;
    resultBox.setAttribute('tabindex', '-1');
    var rect = resultBox.getBoundingClientRect();
    var navH = 60;
    if (rect.top < navH || rect.top > window.innerHeight - 120) {
      resultBox.scrollIntoView({ behavior: reduceMotion ? 'auto' : 'smooth', block: 'start' });
    }
    try { resultBox.focus({ preventScroll: true }); } catch (e) { resultBox.focus(); }
  }

  function render(data) {
    lastData = data;
    resultBox.textContent = '';

    // Kartu status
    var card = el('div', 'card track-status-card');
    var top = el('div', 'track-status-card__top');
    var headWrap = el('div');
    headWrap.appendChild(el('p', 'track-status-card__code', 'Kode pengajuan'));
    headWrap.appendChild(el('h2', 'track-status-card__title', data.kode));
    top.appendChild(headWrap);
    top.appendChild(el('span', 'badge ' + (STATUS_BADGE[data.status] || 'badge--neutral'), data.status_label));
    card.appendChild(top);
    card.appendChild(el('p', 'track-status-card__desc', STATUS_DESC[data.status] || ''));

    var prices = el('div', 'price-pair');
    var tileEst = el('div', 'price-tile');
    tileEst.appendChild(el('div', 'price-tile__label', 'Estimasi awal'));
    tileEst.appendChild(el('div', 'price-tile__value', formatRupiah(data.estimasi)));
    prices.appendChild(tileEst);

    var hasFinal = data.harga_akhir !== null && data.harga_akhir !== undefined;
    var tileFinal = el('div', 'price-tile price-tile--final' + (hasFinal ? '' : ' price-tile--empty'));
    tileFinal.appendChild(el('div', 'price-tile__label', 'Harga akhir'));
    tileFinal.appendChild(el('div', 'price-tile__value', data.harga_akhir !== null && data.harga_akhir !== undefined ? formatRupiah(data.harga_akhir) : 'Menunggu pemeriksaan'));
    prices.appendChild(tileFinal);
    card.appendChild(prices);

    if (data.alasan_selisih) {
      var reason = el('div', 'reason-box');
      var strong = el('strong', null, 'Alasan perubahan / penolakan: ');
      reason.appendChild(strong);
      reason.appendChild(document.createTextNode(data.alasan_selisih));
      card.appendChild(reason);
    }

    var dl = el('dl', 'detail-list');
    addDetail(dl, 'Perangkat', data.nama_model + (data.varian ? ' · ' + data.varian : ''));
    addDetail(dl, 'Kategori', data.kategori);
    addDetail(dl, 'Harga pasar bekas', formatRupiah(data.harga_pasar_bekas));
    addDetail(dl, 'Usia', data.usia_bulan + ' bulan');
    addDetail(dl, 'Kondisi layar', data.kondisi_layar.label);
    addDetail(dl, 'Kondisi bodi', data.kondisi_bodi.label);
    if (data.kategori === 'iPhone' && data.kondisi_kamera) {
      addDetail(dl, 'Kondisi lensa kamera', data.kondisi_kamera.label);
    }
    addDetail(dl, 'Battery health', data.battery_health + '%');
    addDetail(dl, 'Kelengkapan', data.kelengkapan.label);
    addDetail(dl, 'Jadwal kunjungan', data.jadwal.teks);
    addDetail(dl, 'Dibuat pada', data.dibuat_pada.teks);
    card.appendChild(dl);

    if (data.status === 'diajukan') {
      var zone = el('div', 'cancel-zone');
      zone.appendChild(el('p', null, 'Anda dapat membatalkan pengajuan selama statusnya masih Diajukan.'));
      var cancelBtn = el('button', 'btn btn--secondary', 'Batalkan pengajuan');
      cancelBtn.type = 'button';
      cancelBtn.addEventListener('click', function () { cancelTradein(data.kode); });
      zone.appendChild(cancelBtn);
      card.appendChild(zone);
    }

    resultBox.appendChild(card);

    // Riwayat
    var history = el('div', 'card track-status-card');
    var h2 = el('h2', 'subhead', 'Riwayat status');
    h2.style.marginTop = '0';
    history.appendChild(h2);
    var ol = el('ol', 'timeline');
    (data.riwayat || []).forEach(function (item) {
      var li = el('li');
      li.appendChild(el('p', 'timeline__title', item.ke_label));
      li.appendChild(el('p', 'timeline__meta', item.waktu.teks + ' · oleh ' + item.oleh));
      if (item.catatan) li.appendChild(el('p', 'timeline__note', item.catatan));
      ol.appendChild(li);
    });
    history.appendChild(ol);
    resultBox.appendChild(history);

    revealResult();
  }

  function doTrack(e) {
    if (e) e.preventDefault();
    hideError();
    setFieldError('kode', '');
    setFieldError('kontak', '');
    var kode = kodeInput.value.trim().toUpperCase();
    var kontak = kontakInput.value.trim();
    var ok = true;
    if (!kode) { setFieldError('kode', 'Kode pengajuan wajib diisi.'); ok = false; }
    if (!kontak) { setFieldError('kontak', 'Kontak wajib diisi.'); ok = false; }
    if (!ok) {
      (kode ? kontakInput : kodeInput).focus();
      return;
    }
    if (!/^TI-\d{4}-[A-Z0-9]{4,}$/.test(kode)) {
      setFieldError('kode', 'Format kode seperti TI-2026-0042 atau TI-2026-X7K2.');
    }

    setLoading(true);
    fetch(root.dataset.trackUrl, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'Accept': 'application/json' },
      body: JSON.stringify({ kode: kode, kontak: kontak })
    }).then(function (res) {
      return res.json().catch(function () { return {}; }).then(function (data) {
        return { ok: res.ok, status: res.status, body: data };
      });
    }).then(function (r) {
      setLoading(false);
      if (r.ok) {
        render(r.body);
      } else {
        var err = (r.body && r.body.error) || {};
        resultBox.hidden = true;
        showError(err.message || 'Kode atau kontak tidak cocok. Periksa kembali isian Anda.');
      }
    }).catch(function () {
      setLoading(false);
      showError('Tidak dapat terhubung ke server. Periksa koneksi Anda lalu coba lagi.');
    });
  }

  function cancelTradein(kode) {
    if (!window.confirm('Batalkan pengajuan ' + kode + '? Tindakan ini tidak dapat dibatalkan.')) return;
    hideError();
    var url = root.dataset.cancelUrl.replace('__KODE__', encodeURIComponent(kode));
    fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'Accept': 'application/json' },
      body: JSON.stringify({ kontak: kontakInput.value.trim() })
    }).then(function (res) {
      return res.json().catch(function () { return {}; }).then(function (data) {
        return { ok: res.ok, status: res.status, body: data };
      });
    }).then(function (r) {
      if (r.ok) {
        render(r.body);
        window.showToast('Pengajuan berhasil dibatalkan.');
      } else {
        var err = (r.body && r.body.error) || {};
        showError(err.message || 'Pengajuan tidak dapat dibatalkan.');
      }
    }).catch(function () {
      showError('Tidak dapat terhubung ke server. Periksa koneksi Anda lalu coba lagi.');
    });
  }

  form.addEventListener('submit', doTrack);

  // Prefill kode dari ?kode=
  try {
    var params = new URLSearchParams(window.location.search);
    var pre = params.get('kode');
    if (pre) {
      kodeInput.value = pre.toUpperCase();
      if (!kontakInput.value.trim()) kontakInput.focus();
    }
  } catch (e) { /* noop */ }
})();
