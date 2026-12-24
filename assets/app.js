/* Course reading progress and motion. */
(function () {
  'use strict';
  var d = document, root = d.documentElement;
  root.classList.add('js');
  var reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  /* Scroll motion: fade up once on entering view; none with reduced motion. */
  var fades = d.querySelectorAll('.fade');
  if (reduce || !('IntersectionObserver' in window)) {
    fades.forEach(function (el) { el.classList.add('in'); });
  } else {
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (en) { if (en.isIntersecting) { en.target.classList.add('in'); io.unobserve(en.target); } });
    }, { rootMargin: '0px 0px -8% 0px' });
    fades.forEach(function (el) { io.observe(el); });
  }

  /* Reading progress + current section in "On this page". */
  var bar = d.querySelector('.progress span');
  var links = Array.prototype.slice.call(d.querySelectorAll('.onpage a'));
  var heads = links.map(function (a) { return d.getElementById(a.getAttribute('href').slice(1)); });
  function onScroll() {
    if (bar) {
      var h = root.scrollHeight - root.clientHeight;
      bar.style.width = (h > 0 ? (root.scrollTop / h) * 100 : 0) + '%';
    }
    var cur = -1;
    heads.forEach(function (h, i) { if (h && h.getBoundingClientRect().top < 120) cur = i; });
    links.forEach(function (a, i) { a.classList.toggle('on', i === cur); });
  }
  if (bar || links.length) { window.addEventListener('scroll', onScroll, { passive: true }); onScroll(); }
})();
