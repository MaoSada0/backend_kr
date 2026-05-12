document.addEventListener('DOMContentLoaded', function () {

  /* ── Drag-and-drop upload ── */
  const zone = document.getElementById('upload-zone');
  const input = document.getElementById('file-input');
  const form = document.getElementById('upload-form');
  const label = document.getElementById('upload-label');
  const uploadBtn = document.getElementById('upload-btn');
  const progress = document.getElementById('upload-progress');
  const bar = document.getElementById('progress-bar');

  if (zone && input) {
    zone.addEventListener('click', function (e) {
      if (e.target.closest('button') || e.target.closest('input')) return;
      input.click();
    });

    zone.addEventListener('dragover', function (e) {
      e.preventDefault();
      zone.classList.add('dragover');
    });

    zone.addEventListener('dragleave', function () {
      zone.classList.remove('dragover');
    });

    zone.addEventListener('drop', function (e) {
      e.preventDefault();
      zone.classList.remove('dragover');
      const files = e.dataTransfer.files;
      if (files.length) {
        input.files = files;
        showFileSelected(files[0].name);
      }
    });

    input.addEventListener('change', function () {
      if (input.files.length) {
        showFileSelected(input.files[0].name);
      }
    });

    function showFileSelected(name) {
      label.textContent = name;
      uploadBtn.style.display = 'inline-flex';
    }

    form.addEventListener('submit', function () {
      if (!input.files.length) return;
      progress.classList.add('visible');
      uploadBtn.disabled = true;

      let pct = 0;
      const ticker = setInterval(function () {
        pct = Math.min(pct + Math.random() * 20, 90);
        bar.style.width = pct + '%';
      }, 250);

      window._uploadTicker = ticker;
    });
  }

  /* ── Delete confirmation ── */
  document.querySelectorAll('.delete-form').forEach(function (f) {
    f.addEventListener('submit', function (e) {
      const name = f.dataset.name || 'файл';
      if (!confirm('Удалить файл «' + name + '»?')) {
        e.preventDefault();
      }
    });
  });

  /* ── Copy share link ── */
  document.querySelectorAll('.btn-copy').forEach(function (btn) {
    btn.addEventListener('click', function () {
      const url = btn.dataset.url;
      navigator.clipboard.writeText(url).then(function () {
        const orig = btn.title;
        btn.title = 'Скопировано!';
        btn.style.color = 'var(--success)';
        setTimeout(function () {
          btn.title = orig;
          btn.style.color = '';
        }, 2000);
      });
    });
  });

  /* ── Auto-hide alerts after 5s ── */
  document.querySelectorAll('.alert').forEach(function (el) {
    setTimeout(function () {
      el.style.transition = 'opacity .4s';
      el.style.opacity = '0';
      setTimeout(function () { el.remove(); }, 400);
    }, 5000);
  });

});
