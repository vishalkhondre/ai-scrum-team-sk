// Chapter progress, kept in this browser only. Storage can be unavailable, so every use is guarded.
(function () {
  var KEY = document.documentElement.dataset.course + '.done';
  function load() { try { var list = JSON.parse(localStorage.getItem(KEY) || '[]'); return Array.isArray(list) ? list : []; } catch (e) { return []; } }
  function save(list) { try { localStorage.setItem(KEY, JSON.stringify(list)); } catch (e) { /* progress is a convenience */ } }
  function paint() {
    var done = load();
    document.querySelectorAll('[data-chapter]').forEach(function (el) {
      if (el.id === 'mark-complete') return;
      var completed = done.indexOf(el.getAttribute('data-chapter')) !== -1;
      el.classList.toggle('done', completed);
      if (el.matches('a')) {
        if (!el.dataset.baseLabel) el.dataset.baseLabel = el.getAttribute('aria-label') || el.textContent.trim();
        el.setAttribute('aria-label', el.dataset.baseLabel + (completed ? ', completed' : ''));
      }
    });
    var count = document.getElementById('done-count');
    if (count) {
      var available = document.querySelectorAll('.route a[data-chapter].done');
      count.textContent = String(available.length);
    }
    var button = document.getElementById('mark-complete');
    if (button) {
      var isDone = done.indexOf(button.getAttribute('data-chapter')) !== -1;
      button.classList.toggle('done', isDone);
      button.setAttribute('aria-pressed', isDone ? 'true' : 'false');
      button.querySelector('span').textContent = isDone ? 'Completed. Select to undo' : 'Mark chapter as complete';
    }
  }
  var button = document.getElementById('mark-complete');
  if (button) button.addEventListener('click', function () {
    var id = button.getAttribute('data-chapter'), done = load(), at = done.indexOf(id);
    if (at === -1) done.push(id); else done.splice(at, 1);
    save(done); paint();
  });
  paint();
})();

(function () {
  var picker = document.getElementById('appearance');
  var preference = window.matchMedia('(prefers-color-scheme: dark)');
  try { picker.value = localStorage.getItem(document.documentElement.dataset.course + '.appearance') || 'system'; } catch (e) {}
  function apply() {
    document.documentElement.dataset.theme = picker.value === 'system'
      ? (preference.matches ? 'dark' : 'light') : picker.value;
  }
  picker.addEventListener('change', function () {
    try { localStorage.setItem(document.documentElement.dataset.course + '.appearance', picker.value); } catch (e) {}
    apply();
  });
  preference.addEventListener('change', apply);
  apply();
})();

(function () {
  document.querySelectorAll('figure').forEach(function (figure, index) {
    var svg = figure.querySelector('svg'), caption = figure.querySelector('figcaption');
    if (!svg || !caption) return;
    var copy = svg.cloneNode(true);
    copy.querySelectorAll('a[href]').forEach(function (link) {
      link.setAttribute('href', new URL(link.getAttribute('href'), document.baseURI).href);
    });
    copy.querySelectorAll('.chapnode.done .tick').forEach(function (tick) {
      tick.setAttribute('visibility', 'visible');
    });
    var link = document.createElement('a');
    link.href = URL.createObjectURL(new Blob([new XMLSerializer().serializeToString(copy)], {type: 'image/svg+xml'}));
    link.download = location.pathname.split('/').pop().replace(/\.html$/, '') + '-figure-' + (index + 1) + '.svg';
    link.textContent = 'Download figure ' + (index + 1) + ' (SVG)';
    caption.append(' ', link);
  });
})();

(function () {
  function update(element) {
    if (element.clientWidth > 0 && element.scrollWidth > element.clientWidth) {
      element.tabIndex = 0;
    } else {
      element.removeAttribute('tabindex');
    }
  }
  var regions = document.querySelectorAll('pre, .diagram-frame');
  var observer = new ResizeObserver(function (entries) {
    entries.forEach(function (entry) { update(entry.target); });
  });
  regions.forEach(function (region) { update(region); observer.observe(region); });
  document.fonts.ready.then(function () { regions.forEach(update); });
})();
