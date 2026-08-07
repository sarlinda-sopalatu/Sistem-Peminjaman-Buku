/* ============================================================
   SiPinjam — main.js
   ============================================================ */

document.addEventListener('DOMContentLoaded', function () {

  // ── 1. Auto-dismiss flash alerts after 5 seconds ──────────
  document.querySelectorAll('.alert.alert-dismissible').forEach(function (el) {
    setTimeout(function () {
      var bsAlert = bootstrap.Alert.getOrCreateInstance(el);
      if (bsAlert) bsAlert.close();
    }, 5000);
  });

  // ── 2. Confirm delete / destructive forms ─────────────────
  // (sudah ditangani via inline onsubmit — ini sebagai fallback)
  document.querySelectorAll('[data-confirm]').forEach(function (el) {
    el.addEventListener('click', function (e) {
      if (!confirm(el.getAttribute('data-confirm'))) {
        e.preventDefault();
      }
    });
  });

  // ── 3. Loading state pada tombol submit ───────────────────
  document.querySelectorAll('form').forEach(function (form) {
    form.addEventListener('submit', function () {
      var btn = form.querySelector('button[type="submit"]');
      if (btn && !btn.hasAttribute('data-no-loading')) {
        btn.disabled = true;
        btn.innerHTML = '<span class="spinner-border spinner-border-sm me-2" role="status"></span>Memproses…';
      }
    });
  });

  // ── 4. Tooltips Bootstrap ─────────────────────────────────
  document.querySelectorAll('[title]').forEach(function (el) {
    if (el.dataset.bsToggle !== 'modal') {
      new bootstrap.Tooltip(el, { trigger: 'hover', placement: 'top' });
    }
  });

  // ── 5. Highlight row tabel aktif ─────────────────────────
  document.querySelectorAll('.table tbody tr').forEach(function (row) {
    row.addEventListener('click', function (e) {
      if (e.target.tagName === 'BUTTON' || e.target.tagName === 'A' ||
          e.target.tagName === 'INPUT') return;
    });
  });

  // ── 6. Back-to-top (jika halaman panjang) ─────────────────
  var scrollBtn = document.createElement('button');
  scrollBtn.innerHTML = '<i class="fas fa-chevron-up"></i>';
  scrollBtn.className = 'btn btn-primary btn-sm rounded-circle position-fixed d-none shadow';
  scrollBtn.style.cssText = 'bottom:24px;right:24px;width:38px;height:38px;z-index:999;padding:0;';
  scrollBtn.setAttribute('aria-label', 'Kembali ke atas');
  document.body.appendChild(scrollBtn);

  window.addEventListener('scroll', function () {
    scrollBtn.classList.toggle('d-none', window.scrollY < 300);
  });
  scrollBtn.addEventListener('click', function () {
    window.scrollTo({ top: 0, behavior: 'smooth' });
  });

  // ── 7. Aktifkan nav-link berdasarkan URL saat ini ─────────
  var path = window.location.pathname;
  document.querySelectorAll('.navbar-nav .nav-link').forEach(function (link) {
    if (link.getAttribute('href') && link.getAttribute('href') !== '/' &&
        path.startsWith(link.getAttribute('href'))) {
      link.classList.add('active');
    }
  });

});
