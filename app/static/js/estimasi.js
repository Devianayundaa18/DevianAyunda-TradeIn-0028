/* Wizard estimasi trade-in: pilih perangkat -> kondisi -> estimasi -> ajukan. */
(function () {
  'use strict';

  var root = document.getElementById('estimator');
  if (!root) return;

  var $ = function (sel, ctx) { return (ctx || document).querySelector(sel); };
  var $$ = function (sel, ctx) { return Array.prototype.slice.call((ctx || document).querySelectorAll(sel)); };

  var els = {
    kategori: $('#kategori-options'),
    model: $('#model-options'),
    kapasitas: $('#kapasitas-options'),
    kameraField: $('#kamera-field'),
    usiaRange: $('#usia-range'),
    usiaNumber: $('#usia-number'),
    batteryRange: $('#battery-range'),
    batteryNumber: $('#battery-number'),
    sr: $('#sr-status'),
    resultError: $('#result-error'),
    resultErrorText: $('#result-error-text'),
    resultBody: $('#result-body'),
    resultEstimate: $('#result-estimate'),
    resultRange: $('#result-range'),
    resultBadge: $('#result-model-badge'),
    resultRefs: $('#result-refs'),
    hargaAcuan: $('#harga-acuan'),
    resultFactors: $('#result-factors'),
    resultClamped: $('#result-clamped'),
    resultMeta: $('#result-meta'),
    submitPanel: $('#submit-panel'),
    submitError: $('#submit-error'),
    submitForm: $('#submit-form'),
    submitButton: $('#submit-button'),
    successCode: $('#success-code'),
    successSummary: $('#success-summary'),
    successTrackLink: $('#success-track-link')
  };

  var state = {
    kategoriList: [],
    kategori: null,
    model: null,
    variant: null,
    usia: 24,
    layar: null,
    bodi: null,
    kamera: null,
    battery: 85,
    lengkap: null,
    result: null,
    payload: null,
    idemKey: null,
    estimateMs: null
  };

  var reduceMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  // ------------------------------------------------------------------
  // Util
  // ------------------------------------------------------------------
  function formatRupiah(n) {
    if (n === null || n === undefined || isNaN(n)) return '—';
    var num = Math.round(Number(n));
    var sign = num < 0 ? '−' : '';
    return sign + 'Rp ' + Math.abs(num).toLocaleString('id-ID');
  }

  function formatSigned(n) {
    if (n === null || n === undefined || isNaN(n)) return '—';
    var num = Math.round(Number(n));
    if (num === 0) return 'Rp 0';
    return (num < 0 ? '−' : '+') + 'Rp ' + Math.abs(num).toLocaleString('id-ID');
  }

  function formatKapasitas(gb) {
    if (!gb) return '—';
    if (gb >= 1024) {
      var tb = gb / 1024;
      return (Number.isInteger(tb) ? tb : tb.toFixed(1)) + ' TB';
    }
    return gb + ' GB';
  }

  function announce(msg) {
    if (!els.sr) return;
    els.sr.textContent = '';
    window.setTimeout(function () { els.sr.textContent = msg; }, 30);
  }

  function newKey() {
    if (window.crypto && typeof window.crypto.randomUUID === 'function') {
      return 'ti-' + window.crypto.randomUUID();
    }
    var bytes = new Uint8Array(16);
    if (window.crypto && window.crypto.getRandomValues) window.crypto.getRandomValues(bytes);
    else for (var i = 0; i < 16; i++) bytes[i] = Math.floor(Math.random() * 256);
    return 'ti-' + Array.prototype.map.call(bytes, function (b) { return ('0' + b.toString(16)).slice(-2); }).join('');
  }

  function nowWitaLocalInput() {
    try {
      var parts = new Intl.DateTimeFormat('sv-SE', {
        timeZone: 'Asia/Makassar', year: 'numeric', month: '2-digit', day: '2-digit',
        hour: '2-digit', minute: '2-digit', hour12: false
      }).format(new Date());
      return parts.replace(' ', 'T');
    } catch (e) {
      return '';
    }
  }

  // ------------------------------------------------------------------
  // Error helpers
  // ------------------------------------------------------------------
  function setError(name, msg) {
    $$('[data-error-for="' + name + '"]').forEach(function (el) { el.textContent = msg || ''; });
    if (msg) {
      $$('[name="' + name + '"], #' + name).forEach(function (input) {
        if (input.type !== 'radio') input.setAttribute('aria-invalid', 'true');
      });
    } else {
      $$('[name="' + name + '"], #' + name).forEach(function (input) {
        if (input.type !== 'radio') input.removeAttribute('aria-invalid');
      });
    }
  }

  function clearErrors(scope) {
    $$('.field__error', scope || root).forEach(function (el) { el.textContent = ''; });
    $$('[aria-invalid]', scope || root).forEach(function (el) { el.removeAttribute('aria-invalid'); });
    $$('[data-error-summary]', scope || root).forEach(function (el) { el.hidden = true; el.textContent = ''; });
  }

  function showSummary(stepEl, msg) {
    var box = $('[data-error-summary]', stepEl);
    if (!box) return;
    box.textContent = msg;
    box.hidden = false;
    try { box.focus(); } catch (e) { /* noop */ }
  }

  // ------------------------------------------------------------------
  // Stepper & navigasi
  // ------------------------------------------------------------------
  function goToStep(n) {
    $$('[data-step]', root).forEach(function (sec) {
      sec.hidden = Number(sec.dataset.step) !== n;
    });
    $$('[data-indicator]', root).forEach(function (item) {
      var i = Number(item.dataset.indicator);
      item.classList.toggle('is-active', i === n);
      item.classList.toggle('is-done', n === 4 ? true : i < n);
      if (i === n) item.setAttribute('aria-current', 'step');
      else item.removeAttribute('aria-current');
    });
    var panel = $('[data-step="' + n + '"]', root);
    if (panel) {
      var top = root.getBoundingClientRect().top + window.pageYOffset - 70;
      window.scrollTo({ top: Math.max(top, 0), behavior: reduceMotion ? 'auto' : 'smooth' });
      try { panel.focus({ preventScroll: true }); } catch (e) { panel.focus(); }
    }
  }

  // ------------------------------------------------------------------
  // Render pilihan perangkat
  // ------------------------------------------------------------------
  function iconFor(kat) {
    if (kat === 'iPhone') {
      return '<svg width="26" height="26" viewBox="0 0 24 24" fill="none" aria-hidden="true"><rect x="6" y="2.5" width="12" height="19" rx="3" stroke="currentColor" stroke-width="1.6"/><path d="M10.5 18.5h3" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/></svg>';
    }
    if (kat === 'iPad') {
      return '<svg width="26" height="26" viewBox="0 0 24 24" fill="none" aria-hidden="true"><rect x="4" y="2.5" width="16" height="19" rx="2.8" stroke="currentColor" stroke-width="1.6"/><path d="M11 18.6h2" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/></svg>';
    }
    return '<svg width="26" height="26" viewBox="0 0 24 24" fill="none" aria-hidden="true"><rect x="4" y="4.5" width="16" height="11" rx="1.8" stroke="currentColor" stroke-width="1.6"/><path d="M2 18.5h20l-1.4 1.6H3.4L2 18.5Z" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round"/></svg>';
  }

  function renderKategori() {
    els.kategori.textContent = '';
    state.kategoriList.forEach(function (kat) {
      var label = document.createElement('label');
      label.className = 'choice choice--kategori';
      var input = document.createElement('input');
      input.type = 'radio';
      input.name = 'kategori';
      input.value = kat.nama;
      input.checked = state.kategori === kat.nama;
      var body = document.createElement('span');
      body.className = 'choice__body';
      body.innerHTML = iconFor(kat.nama);
      var title = document.createElement('span');
      title.className = 'choice__title';
      title.textContent = kat.nama;
      body.appendChild(title);
      label.appendChild(input);
      label.appendChild(body);
      input.addEventListener('change', function () {
        if (!input.checked) return;
        selectKategori(kat.nama);
      });
      els.kategori.appendChild(label);
    });
  }

  function updateKameraField() {
    if (!els.kameraField) return;
    var isIphone = state.kategori === 'iPhone';
    els.kameraField.hidden = !isIphone;
    if (!isIphone) {
      state.kamera = null;
      setError('kondisi_kamera', '');
    }
  }

  function selectKategori(nama) {
    state.kategori = nama;
    state.model = null;
    state.variant = null;
    setError('model_id', '');
    setError('kategori', '');
    setError('kapasitas_gb', '');
    updateKameraField();
    renderModelOptions();
    renderKapasitas();
    updateSummary();
  }

  function renderModelOptions() {
    els.model.textContent = '';
    var kat = state.kategoriList.find(function (k) { return k.nama === state.kategori; });
    if (!kat) {
      var p = document.createElement('p');
      p.className = 'muted';
      p.textContent = 'Pilih kategori terlebih dahulu.';
      els.model.appendChild(p);
      return;
    }
    kat.models.forEach(function (m) {
      var label = document.createElement('label');
      label.className = 'choice choice--model';
      var input = document.createElement('input');
      input.type = 'radio';
      input.name = 'model_id';
      input.value = m.nama;
      input.checked = state.model && state.model.nama === m.nama;
      var body = document.createElement('span');
      body.className = 'choice__body';
      var title = document.createElement('span');
      title.className = 'choice__title';
      title.textContent = m.nama;
      var desc = document.createElement('span');
      desc.className = 'choice__desc';
      desc.textContent = 'Bekas mulai ' + formatRupiah(m.harga_bekas_min);
      body.appendChild(title);
      body.appendChild(desc);
      label.appendChild(input);
      label.appendChild(body);
      input.addEventListener('change', function () {
        if (!input.checked) return;
        state.model = m;
        state.variant = m.variants.length ? m.variants[0] : null;
        setError('model_id', '');
        setError('kapasitas_gb', '');
        renderKapasitas();
        updateSummary();
      });
      els.model.appendChild(label);
    });
  }

  function renderKapasitas() {
    els.kapasitas.textContent = '';
    if (!state.model) {
      var p = document.createElement('p');
      p.className = 'muted';
      p.textContent = 'Pilih model untuk melihat pilihan kapasitas.';
      els.kapasitas.appendChild(p);
      return;
    }
    state.model.variants.forEach(function (v) {
      var label = document.createElement('label');
      label.className = 'pill';
      var input = document.createElement('input');
      input.type = 'radio';
      input.name = 'kapasitas_gb';
      input.value = String(v.id);
      input.checked = state.variant && state.variant.id === v.id;
      var span = document.createElement('span');
      span.textContent = v.varian;
      label.appendChild(input);
      label.appendChild(span);
      input.addEventListener('change', function () {
        if (!input.checked) return;
        state.variant = v;
        setError('kapasitas_gb', '');
        updateSummary();
      });
      els.kapasitas.appendChild(label);
    });
  }

  // ------------------------------------------------------------------
  // Ringkasan
  // ------------------------------------------------------------------
  function checkedLabel(name) {
    var el = root.querySelector('input[name="' + name + '"]:checked');
    return el ? (el.dataset.label || el.value) : '—';
  }

  function updateSummary() {
    var v = state.variant;
    $('#summary-device').textContent = state.model
      ? state.model.nama + (v ? ' · ' + v.varian : '')
      : 'Belum ada perangkat dipilih';
    $('#sum-model').textContent = state.model ? state.model.nama : '—';
    $('#sum-kategori').textContent = state.kategori || '—';
    $('#sum-kapasitas').textContent = v ? v.varian : '—';
    $('#sum-harga-bekas').textContent = v ? formatRupiah(v.harga_dasar) : '—';
    if (els.hargaAcuan) {
      els.hargaAcuan.textContent = v
        ? 'Harga pasar bekas ' + formatRupiah(v.harga_dasar)
        : 'Pilih model dan kapasitas untuk melihat harga pasar bekas.';
    }
    $('#sum-usia').textContent = (state.usia !== null && !isNaN(state.usia)) ? state.usia + ' bulan' : '—';
    $('#sum-layar').textContent = checkedLabel('kondisi_layar');
    $('#sum-bodi').textContent = checkedLabel('kondisi_bodi');
    $('#sum-kamera').textContent = state.kategori === 'iPhone' ? checkedLabel('kondisi_kamera') : '—';
    $('#sum-battery').textContent = (state.battery !== null && !isNaN(state.battery)) ? state.battery + '%' : '—';
    $('#sum-lengkap').textContent = checkedLabel('kelengkapan');
  }

  // ------------------------------------------------------------------
  // Input range & angka
  // ------------------------------------------------------------------
  function bindNumberPair(rangeEl, numberEl, key, min, max) {
    rangeEl.addEventListener('input', function () {
      var v = Number(rangeEl.value);
      state[key] = v;
      numberEl.value = String(v);
      setError(key === 'usia' ? 'usia_bulan' : 'battery_health', '');
      updateSummary();
    });
    numberEl.addEventListener('input', function () {
      var raw = numberEl.value.trim();
      if (raw === '' || !/^-?\d+$/.test(raw)) {
        state[key] = NaN;
        updateSummary();
        return;
      }
      var v = parseInt(raw, 10);
      state[key] = v;
      if (v >= min && v <= max) rangeEl.value = String(v);
      setError(key === 'usia' ? 'usia_bulan' : 'battery_health', '');
      updateSummary();
    });
  }

  bindNumberPair(els.usiaRange, els.usiaNumber, 'usia', 0, 120);
  bindNumberPair(els.batteryRange, els.batteryNumber, 'battery', 0, 100);

  // Radio kondisi di step 2
  root.addEventListener('change', function (e) {
    var t = e.target;
    if (!t || t.type !== 'radio') return;
    if (t.name === 'kondisi_layar') { state.layar = parseInt(t.value, 10); setError('kondisi_layar', ''); }
    if (t.name === 'kondisi_bodi') { state.bodi = parseInt(t.value, 10); setError('kondisi_bodi', ''); }
    if (t.name === 'kondisi_kamera') { state.kamera = parseInt(t.value, 10); setError('kondisi_kamera', ''); }
    if (t.name === 'kelengkapan') { state.lengkap = parseInt(t.value, 10); setError('kelengkapan', ''); }
    updateSummary();
  });

  // ------------------------------------------------------------------
  // Validasi
  // ------------------------------------------------------------------
  function validateStep1() {
    clearErrors($('[data-step="1"]', root));
    var first = null;
    var msgs = [];
    if (!state.kategori) { first = first || ['kategori', 'Pilih kategori perangkat.']; msgs.push('Pilih kategori perangkat.'); }
    if (!state.model) { setError('model_id', 'Pilih model perangkat.'); first = first || ['model_id', 'Pilih model perangkat.']; msgs.push('Pilih model perangkat.'); }
    if (!state.variant) { setError('kapasitas_gb', 'Pilih kapasitas / konfigurasi.'); first = first || ['kapasitas_gb', 'Pilih kapasitas / konfigurasi.']; msgs.push('Pilih kapasitas / konfigurasi.'); }
    if (state.usia === null || isNaN(state.usia) || state.usia < 0 || state.usia > 120) {
      var um = 'Usia perangkat harus antara 0 dan 120 bulan.';
      setError('usia_bulan', um); first = first || ['usia_bulan', um]; msgs.push(um);
    }
    if (first) {
      showSummary($('[data-step="1"]', root), msgs[0]);
      focusField(first[0]);
      return false;
    }
    return true;
  }

  function validateStep2() {
    clearErrors($('[data-step="2"]', root));
    var firstLabel = null;
    var msgs = [];
    if (state.layar === null) { setError('kondisi_layar', 'Pilih kondisi layar.'); firstLabel = firstLabel || 'kondisi_layar'; msgs.push('Pilih kondisi layar.'); }
    if (state.bodi === null) { setError('kondisi_bodi', 'Pilih kondisi bodi.'); firstLabel = firstLabel || 'kondisi_bodi'; msgs.push('Pilih kondisi bodi.'); }
    if (state.kategori === 'iPhone' && state.kamera === null) {
      setError('kondisi_kamera', 'Pilih kondisi lensa kamera.');
      firstLabel = firstLabel || 'kondisi_kamera';
      msgs.push('Pilih kondisi lensa kamera.');
    }
    if (state.battery === null || isNaN(state.battery) || state.battery < 0 || state.battery > 100) {
      var bm = 'Battery health harus antara 0 dan 100.';
      setError('battery_health', bm); firstLabel = firstLabel || 'battery_health'; msgs.push(bm);
    }
    if (state.lengkap === null) { setError('kelengkapan', 'Pilih kelengkapan perangkat.'); firstLabel = firstLabel || 'kelengkapan'; msgs.push('Pilih kelengkapan perangkat.'); }
    if (firstLabel) {
      showSummary($('[data-step="2"]', root), msgs[0]);
      focusField(firstLabel);
      return false;
    }
    return true;
  }

  function focusField(name) {
    var el = root.querySelector('input[name="' + name + '"]:not([type="radio"])') || root.querySelector('input[name="' + name + '"]');
    if (el) {
      try { el.focus({ preventScroll: false }); } catch (e) { el.focus(); }
    }
  }

  // ------------------------------------------------------------------
  // Estimasi
  // ------------------------------------------------------------------
  function collectPayload() {
    return {
      model_id: state.variant.id,
      usia_bulan: state.usia,
      kapasitas_gb: state.variant.kapasitas_gb,
      kondisi_layar: state.layar,
      kondisi_bodi: state.bodi,
      kondisi_kamera: state.kategori === 'iPhone' ? state.kamera : 0,
      battery_health: state.battery,
      kelengkapan: state.lengkap
    };
  }

  function setEstimateLoading(loading) {
    var btn = $('[data-action="estimate"]', root);
    if (!btn) return;
    btn.disabled = loading;
    if (loading) {
      btn.innerHTML = '<span class="btn__spinner" aria-hidden="true"></span><span>Menghitung estimasi…</span>';
    } else {
      btn.innerHTML = '<span class="btn__label">Hitung estimasi</span>';
    }
  }

  function showResultError(msg) {
    $('#result-body').hidden = true;
    els.resultError.hidden = false;
    els.resultErrorText.textContent = msg;
    goToStep(3);
  }

  function doEstimate() {
    clearErrors();
    if (!validateStep1()) { goToStep(1); return; }
    if (!validateStep2()) { goToStep(2); return; }

    var payload = collectPayload();
    var started = performance.now();
    setEstimateLoading(true);
    announce('Menghitung estimasi, mohon tunggu.');
    els.resultError.hidden = true;

    fetch(root.dataset.estimateUrl, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'Accept': 'application/json' },
      body: JSON.stringify(payload)
    }).then(function (res) {
      return res.json().catch(function () { return {}; }).then(function (body) {
        return { ok: res.ok, status: res.status, body: body };
      });
    }).then(function (r) {
      setEstimateLoading(false);
      if (r.ok) {
        state.result = r.body;
        state.payload = payload;
        state.idemKey = newKey();
        state.estimateMs = Math.max(1, Math.round(performance.now() - started));
        renderResult(r.body);
        els.resultBody.hidden = false;
        els.resultError.hidden = true;
        els.submitPanel.hidden = true;
        els.submitError.hidden = true;
        goToStep(3);
        announce('Estimasi tampil: ' + formatRupiah(r.body.estimasi) + '. Harga akhir ditentukan setelah perangkat diperiksa.');
        return;
      }
      var err = (r.body && r.body.error) || {};
      if (r.status === 409 && err.code === 'MODEL_TIDAK_AKTIF') {
        loadModels();
        showSummary($('[data-step="1"]', root), err.message || 'Model yang dipilih sudah tidak tersedia. Silakan pilih model lain yang aktif.');
        goToStep(1);
      } else if (r.status === 400 && err.fields) {
        var conditionField = ['usia_bulan', 'battery_health', 'kondisi_layar', 'kondisi_bodi', 'kelengkapan', 'kapasitas_gb', 'model_id'];
        var goStep1 = !!(err.fields.model_id || err.fields.kapasitas_gb || err.fields.usia_bulan);
        Object.keys(err.fields).forEach(function (k) { setError(k, err.fields[k]); });
        var firstKey = Object.keys(err.fields)[0];
        if (goStep1) {
          showSummary($('[data-step="1"]', root), err.message || 'Periksa kembali isian Anda.');
          goToStep(1);
        } else {
          showSummary($('[data-step="2"]', root), err.fields[firstKey] || 'Periksa kembali isian Anda.');
          goToStep(2);
        }
        focusField(firstKey);
      } else if (r.status === 503 || err.code === 'MODEL_TIDAK_TERSEDIA') {
        showResultError(err.message || 'Estimator sedang mengalami gangguan. Silakan coba lagi beberapa saat lagi.');
        announce('Estimator sedang mengalami gangguan.');
      } else {
        showSummary($('[data-step="2"]', root), err.message || 'Terjadi kesalahan. Silakan coba lagi.');
        goToStep(2);
      }
    }).catch(function () {
      setEstimateLoading(false);
      showSummary($('[data-step="2"]', root), 'Tidak dapat terhubung ke server. Periksa koneksi Anda lalu coba lagi.');
      goToStep(2);
    });
  }

  function renderResult(data) {
    els.resultEstimate.textContent = formatRupiah(data.estimasi);
    els.resultRange.textContent = 'Rentang ' + formatRupiah(data.rentang.bawah) + ' – ' + formatRupiah(data.rentang.atas) +
      ' (± ' + formatRupiah(data.rentang.mae) + ')';
    els.resultBadge.textContent = data.model.nama + ' · ' + (data.model.varian || formatKapasitas(state.variant.kapasitas_gb));
    if (els.resultRefs) {
      els.resultRefs.textContent = 'Harga pasar Apple Store — Harga pasar bekas: ' + formatRupiah(data.model.harga_dasar) +
        '. Estimasi tukar tambah dihitung di bawah harga pasar bekas.';
    }

    els.resultFactors.textContent = '';
    var factors = data.faktor || [];
    var maxAbs = 1;
    factors.forEach(function (f) {
      if (f.kode !== 'harga_dasar') maxAbs = Math.max(maxAbs, Math.abs(f.nilai));
    });

    factors.forEach(function (f) {
      var li = document.createElement('li');
      li.className = 'factor';
      if (f.kode === 'harga_dasar') li.classList.add('factor--base');
      if (f.nilai > 0 && f.kode !== 'harga_dasar') li.classList.add('factor--pos');

      var head = document.createElement('div');
      head.className = 'factor__head';
      var label = document.createElement('span');
      label.className = 'factor__label';
      label.textContent = f.label;
      var value = document.createElement('span');
      value.className = 'factor__value ' + (f.kode === 'harga_dasar' ? 'factor__value--base' : (f.nilai < 0 ? 'factor__value--neg' : (f.nilai > 0 ? 'factor__value--pos' : '')));
      value.textContent = f.kode === 'harga_dasar' ? formatRupiah(f.nilai) : formatSigned(f.nilai);
      head.appendChild(label);
      head.appendChild(value);
      li.appendChild(head);

      if (f.kode !== 'harga_dasar') {
        var bar = document.createElement('div');
        bar.className = 'factor__bar';
        bar.setAttribute('aria-hidden', 'true');
        var fill = document.createElement('span');
        fill.style.width = Math.max(2, Math.round(Math.abs(f.nilai) / maxAbs * 100)) + '%';
        bar.appendChild(fill);
        li.appendChild(bar);
      }

      var desc = document.createElement('p');
      desc.className = 'factor__desc';
      desc.textContent = f.keterangan;
      li.appendChild(desc);
      els.resultFactors.appendChild(li);
    });

    els.resultClamped.hidden = !data.terbatas;
    els.resultMeta.textContent = 'Dihitung oleh ' + data.model.nama + ' v' + data.model.versi + ' dalam ' + state.estimateMs + ' ms.';
    updateSummary();
  }

  // ------------------------------------------------------------------
  // Ajukan trade-in
  // ------------------------------------------------------------------
  function showSubmit() {
    els.submitPanel.hidden = false;
    els.submitError.hidden = true;
    var jadwal = $('#jadwal');
    var min = nowWitaLocalInput();
    if (jadwal && min) jadwal.min = min;
    var title = $('#submit-title');
    if (title) {
      try { title.focus({ preventScroll: true }); } catch (e) { title.focus(); }
    }
    els.submitPanel.scrollIntoView({ behavior: reduceMotion ? 'auto' : 'smooth', block: 'start' });
  }

  function hideSubmit() {
    els.submitPanel.hidden = true;
    var btn = $('[data-action="show-submit"]', root);
    if (btn) btn.focus();
  }

  function validateSubmit() {
    clearErrors(els.submitPanel);
    els.submitError.hidden = true;
    var nama = $('#nama_pelanggan').value.trim();
    var kontak = $('#kontak').value.trim();
    var jadwalVal = $('#jadwal').value.trim();
    var ok = true;
    var first = null;

    if (nama.length < 2 || nama.length > 80) {
      setError('nama_pelanggan', 'Nama wajib diisi (2–80 karakter).'); ok = false; first = first || 'nama_pelanggan';
    }
    var emailOk = /^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$/.test(kontak);
    var digits = kontak.replace(/\D/g, '');
    var phoneOk = /^[0-9+\-\s().]+$/.test(kontak) && digits.length >= 8 && digits.length <= 15;
    if (!(kontak.indexOf('@') >= 0 ? emailOk : phoneOk)) {
      setError('kontak', 'Masukkan email atau nomor telepon yang valid.'); ok = false; first = first || 'kontak';
    }
    if (!jadwalVal) {
      setError('jadwal', 'Jadwal kunjungan wajib diisi.'); ok = false; first = first || 'jadwal';
    } else {
      var t = new Date(jadwalVal + ':00+08:00').getTime();
      if (isNaN(t) || t <= Date.now()) {
        setError('jadwal', 'Jadwal kunjungan harus di masa depan.'); ok = false; first = first || 'jadwal';
      }
    }
    if (!ok) {
      els.submitError.textContent = 'Periksa kembali isian Anda.';
      els.submitError.hidden = false;
      var f = first ? $('#' + first) : null;
      if (f) f.focus();
      announce('Periksa kembali isian Anda.');
      return null;
    }
    return { nama: nama, kontak: kontak, jadwal: jadwalVal };
  }

  function setSubmitLoading(loading, label) {
    els.submitButton.disabled = loading;
    if (loading) {
      els.submitButton.innerHTML = '<span class="btn__spinner" aria-hidden="true"></span><span>' + label + '</span>';
    } else {
      els.submitButton.textContent = 'Kirim pengajuan';
    }
  }

  function submitInvalid(fields) {
    var first = null;
    Object.keys(fields || {}).forEach(function (k) {
      setError(k, fields[k]);
      if (!first) first = k;
    });
    var submitFields = ['nama_pelanggan', 'kontak', 'jadwal', 'idempotency_key'];
    var onlySubmit = Object.keys(fields || {}).every(function (k) { return submitFields.indexOf(k) >= 0; });
    if (onlySubmit) {
      els.submitError.textContent = 'Periksa kembali isian Anda.';
      els.submitError.hidden = false;
      var el = first ? $('#' + first) : null;
      if (el) el.focus();
    } else {
      var firstCond = Object.keys(fields)[0];
      showSummary($('[data-step="2"]', root), fields[firstCond] || 'Periksa kembali isian Anda.');
      goToStep(2);
      focusField(firstCond);
    }
  }

  function showSubmitError(msg, extraButton) {
    els.submitError.textContent = msg + ' ';
    if (extraButton) {
      var b = document.createElement('button');
      b.type = 'button';
      b.className = 'btn btn--secondary btn--sm';
      b.textContent = extraButton.label;
      b.addEventListener('click', extraButton.onClick);
      els.submitError.appendChild(b);
    }
    els.submitError.hidden = false;
    try { els.submitError.focus(); } catch (e) { /* noop */ }
  }

  function doSubmit(e) {
    if (e) e.preventDefault();
    if (!state.payload || !state.idemKey) return;
    var vals = validateSubmit();
    if (!vals) return;

    var body = Object.assign({}, state.payload, {
      nama_pelanggan: vals.nama,
      kontak: vals.kontak,
      jadwal: vals.jadwal,
      idempotency_key: state.idemKey
    });

    setSubmitLoading(true, 'Mengirim pengajuan…');
    announce('Mengirim pengajuan, mohon tunggu.');
    els.submitError.hidden = true;

    fetch(root.dataset.submitUrl, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'Accept': 'application/json' },
      body: JSON.stringify(body)
    }).then(function (res) {
      return res.json().catch(function () { return {}; }).then(function (data) {
        return { ok: res.ok, status: res.status, body: data };
      });
    }).then(function (r) {
      setSubmitLoading(false);
      if (r.ok) {
        showSuccess(r.body);
        return;
      }
      var err = (r.body && r.body.error) || {};
      if (r.status === 409 && err.code === 'MODEL_TIDAK_AKTIF') {
        showSubmitError(err.message || 'Model yang dipilih sudah tidak tersedia. Silakan pilih model lain yang aktif.', {
          label: 'Pilih model lain',
          onClick: function () {
            loadModels().then(function () { goToStep(1); });
          }
        });
      } else if (r.status === 400 && err.fields) {
        submitInvalid(err.fields);
      } else if (r.status === 503 || err.code === 'MODEL_TIDAK_TERSEDIA') {
        showSubmitError(err.message || 'Estimasi tidak dapat dihitung saat ini. Silakan coba lagi beberapa saat lagi.');
      } else {
        showSubmitError('Terjadi kesalahan pada server. Silakan coba lagi.');
      }
    }).catch(function () {
      setSubmitLoading(false);
      showSubmitError('Koneksi terputus. Pengajuan Anda mungkin sudah tersimpan. Periksa melalui halaman Lacak Status sebelum mengirim ulang.', {
        label: 'Buka Lacak Status',
        onClick: function () { window.location.href = root.dataset.lacakUrl; }
      });
    });
  }

  function appendSummary(dl, label, value, badgeClass) {
    var row = document.createElement('div');
    var dt = document.createElement('dt');
    dt.textContent = label;
    var dd = document.createElement('dd');
    if (badgeClass) {
      var span = document.createElement('span');
      span.className = 'badge ' + badgeClass;
      span.textContent = value;
      dd.appendChild(span);
    } else {
      dd.textContent = value;
    }
    row.appendChild(dt);
    row.appendChild(dd);
    dl.appendChild(row);
  }

  function showSuccess(data) {
    els.successCode.textContent = data.kode;
    els.successTrackLink.href = root.dataset.lacakUrl + '?kode=' + encodeURIComponent(data.kode);
    els.successSummary.textContent = '';
    appendSummary(els.successSummary, 'Status', data.status_label || 'Diajukan', 'badge--info');
    appendSummary(els.successSummary, 'Perangkat', data.nama_model + ' · ' + (data.varian || formatKapasitas(data.kapasitas_gb)));
    appendSummary(els.successSummary, 'Estimasi', formatRupiah(data.estimasi));
    appendSummary(els.successSummary, 'Jadwal kunjungan', data.jadwal.teks);
    appendSummary(els.successSummary, 'Nama', data.nama_pelanggan);
    appendSummary(els.successSummary, 'Kontak', data.kontak || $('#kontak').value.trim());
    goToStep(4);
    announce('Pengajuan diterima dengan kode ' + data.kode + '.');
  }

  // ------------------------------------------------------------------
  // Muat model
  // ------------------------------------------------------------------
  function loadModels() {
    els.kategori.textContent = '';
    els.model.textContent = '';
    els.kapasitas.textContent = '';
    var loading = document.createElement('p');
    loading.className = 'muted';
    loading.textContent = 'Memuat model perangkat…';
    els.kategori.appendChild(loading);

    return fetch(root.dataset.modelsUrl, { headers: { 'Accept': 'application/json' } })
      .then(function (res) {
        if (!res.ok) throw new Error('bad status');
        return res.json();
      })
      .then(function (data) {
        state.kategoriList = data.kategori || [];
        state.kategori = null;
        state.model = null;
        state.variant = null;
        state.kamera = null;

        var params = new URLSearchParams(window.location.search);
        var wanted = params.get('kategori');
        if (wanted && state.kategoriList.some(function (k) { return k.nama === wanted; })) {
          state.kategori = wanted;
          var kat = state.kategoriList.find(function (k) { return k.nama === wanted; });
          state.model = kat.models[0] || null;
          state.variant = state.model && state.model.variants.length ? state.model.variants[0] : null;
        }
        updateKameraField();
        renderKategori();
        renderModelOptions();
        renderKapasitas();
        updateSummary();
      })
      .catch(function () {
        els.kategori.textContent = '';
        var box = $('[data-error-summary]', $('[data-step="1"]', root));
        if (box) {
          box.hidden = false;
          box.textContent = 'Gagal memuat daftar model perangkat. Periksa koneksi Anda lalu muat ulang halaman.';
        }
      });
  }

  // ------------------------------------------------------------------
  // Event listener
  // ------------------------------------------------------------------
  $$('[data-next]', root).forEach(function (btn) {
    btn.addEventListener('click', function () {
      var next = btn.dataset.next;
      if (next === '2') {
        if (!validateStep1()) return;
        goToStep(2);
        announce('Langkah 2 dari 3: isi kondisi perangkat.');
      }
    });
  });

  $$('[data-back]', root).forEach(function (btn) {
    btn.addEventListener('click', function () {
      clearErrors();
      goToStep(Number(btn.dataset.back));
    });
  });

  $$('[data-action="estimate"]', root).forEach(function (btn) {
    btn.addEventListener('click', doEstimate);
  });

  $$('[data-action="retry-estimate"]', root).forEach(function (btn) {
    btn.addEventListener('click', function () {
      els.resultError.hidden = true;
      doEstimate();
    });
  });

  $$('[data-action="show-submit"]', root).forEach(function (btn) {
    btn.addEventListener('click', showSubmit);
  });

  $$('[data-action="hide-submit"]', root).forEach(function (btn) {
    btn.addEventListener('click', hideSubmit);
  });

  $$('[data-action="reset"]', root).forEach(function (btn) {
    btn.addEventListener('click', function () { window.location.href = window.location.pathname; });
  });

  $$('[data-action="copy-code"]', root).forEach(function (btn) {
    btn.addEventListener('click', function () {
      var kode = (els.successCode.textContent || '').trim();
      window.copyText(kode).then(function (ok) {
        if (ok) {
          window.showToast('Kode pengajuan ' + kode + ' berhasil disalin.', 'success');
          var label = btn.textContent;
          btn.textContent = 'Tersalin';
          window.setTimeout(function () { btn.textContent = label; }, 1800);
        } else {
          window.showToast('Gagal menyalin otomatis. Salin kode secara manual.', 'error');
        }
      });
    });
  });

  els.submitForm.addEventListener('submit', doSubmit);

  // Enter pada input angka tidak mengirim apa pun; biarkan default.
  loadModels();
})();
