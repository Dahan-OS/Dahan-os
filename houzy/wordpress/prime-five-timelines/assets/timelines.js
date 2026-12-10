/* Prime Five Real Home Timelines. Edit PROJECTS to change text, photos or labels. */
(function () {
  'use strict';

  // kind "wipe": the two photos are the same view, so visitors drag to compare.
  // kind "pair": different stages or angles, shown side by side.
  var PROJECTS = [
    { n: '824', street: 'N Sycamore Ave', slug: '824-sycamore', kind: 'New construction, hybrid Spanish Modern with a rooftop deck',
      stages: ['Old home', 'Finished'], wipe: true, labels: ['Old home', 'New build'],
      views: [['Street', 'old-street', 'new-street'], ['Kitchen', 'old-kitchen', 'new-kitchen'], ['Rear', 'old-rear', 'new-rear']],
      note: 'The old duplex was photographed for the 2016 company archive. Construction-stage photos for this project are still being gathered.' },
    { n: '139', street: 'S Laurel Ave', slug: '139-s-laurel', kind: 'Full-scale remodel, not a teardown',
      stages: ['Before remodel', 'Finished'], wipe: true, labels: ['Before remodel', 'After remodel'],
      views: [['Street', 'before-street', 'after-street'], ['Rear', 'before-rear', 'after-rear'], ['Main room', 'before-main', 'after-main']] },
    { n: '333', street: 'Croft Ave', slug: '333-croft', kind: 'New construction',
      stages: ['Demolition', 'Framing and construction', 'Finished'],
      views: [['Demolition, then the finished street front', 'demo-structure', 'finished-street', ['Demolition', 'Finished']],
              ['Floor framing, then the finished back patio', 'framing-floor', 'finished-patio', ['Framing', 'Finished']]],
      note: "Same project, different camera positions. We're still looking for a photo of the house before demolition." },
    { n: '849', street: 'N Curson Ave', slug: '849-n-curson', kind: 'New construction',
      stages: ['Demolition', 'Finished'],
      views: [['Demolition from the side, then the finished pool side', 'demo-side', 'finished-pool', ['Demolition', 'Finished']],
              ['Demolition from a second angle, then the main interior', 'demo-angle2', 'finished-interior', ['Demolition', 'Finished']]],
      note: 'The old structure was already coming down in our earliest photos. Finished views are different angles, not exact matches.' },
    { n: '432', street: 'Citrus Ave', slug: '432-citrus', kind: 'New construction',
      stages: ['Framing and construction', 'Finished'],
      views: [['The street front during construction, then finished', 'construction-street', 'finished-street', ['Construction', 'Finished']],
              ['The finished courtyard and living room', 'finished-courtyard', 'finished-living', ['Courtyard', 'Living room']]],
      note: 'Camera position and light differ between the two street photos.' }
  ];

  var esc = function (s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  };

  function rail(p) {
    var all = ['Old home', 'Before remodel', 'Demolition', 'Framing and construction', 'Finished'];
    var remodel = p.stages.indexOf('Before remodel') > -1;
    return all.filter(function (s) {
      return remodel ? s !== 'Old home' : s !== 'Before remodel';
    }).map(function (s) {
      return '<li class="' + (p.stages.indexOf(s) > -1 ? 'pft-on' : '') + '">' + esc(s) + '</li>';
    }).join('');
  }

  function view(p, v, base) {
    var title = v[0], a = base + p.slug + '--' + v[1] + '.jpg', b = base + p.slug + '--' + v[2] + '.jpg';
    var lab = v[3] || p.labels, la = esc(lab[0]), lb = esc(lab[1]), where = esc(p.n + ' ' + p.street), t = esc(title);
    var body = p.wipe
      ? '<div class="pft-wipe" style="--x:50%">' +
          '<img class="pft-new" src="' + esc(b) + '" alt="' + lb + ', ' + t.toLowerCase() + ', ' + where + '" loading="lazy">' +
          '<img class="pft-old" src="' + esc(a) + '" alt="' + la + ', ' + t.toLowerCase() + ', ' + where + '" loading="lazy">' +
          '<span class="pft-tag pft-l">' + la + '</span><span class="pft-tag pft-r">' + lb + '</span><div class="pft-bar"></div>' +
          '<input type="range" min="0" max="100" value="50" aria-label="Compare ' + la.toLowerCase() + ' and ' + lb.toLowerCase() + ', ' + t.toLowerCase() + '">' +
          '<div class="pft-knob" aria-hidden="true"></div></div>'
      : '<div class="pft-pair"><div><img src="' + esc(a) + '" alt="' + la + ', ' + where + '" loading="lazy"><span class="pft-tag pft-l">' + la + '</span></div>' +
          '<div><img src="' + esc(b) + '" alt="' + lb + ', ' + where + '" loading="lazy"><span class="pft-tag pft-r">' + lb + '</span></div></div>';
    return '<figure>' + body + '<figcaption>' + t + (p.wipe ? '. Drag to compare.' : '') + '</figcaption></figure>';
  }

  function render(root) {
    var base = root.getAttribute('data-img') || '';
    var box = root.querySelector('.pft-projects');
    if (!box) return;
    box.innerHTML = PROJECTS.map(function (p) {
      var many = p.views.length > 1;
      return '<section class="pft-band pft-proj" aria-label="' + esc(p.n + ' ' + p.street) + '"><div class="pft-wrap">' +
        '<div><p class="pft-num" aria-hidden="true">' + esc(p.n) + '</p>' +
        '<h3 class="pft-street">' + esc(p.n + ' ' + p.street) + '</h3><p class="pft-kind">' + esc(p.kind) + '</p></div>' +
        '<div><ol class="pft-rail" aria-label="Stages photographed">' + rail(p) + '</ol>' +
        '<div class="pft-views" tabindex="0" aria-label="Photos of ' + esc(p.n + ' ' + p.street) + '">' +
        p.views.map(function (v) { return view(p, v, base); }).join('') + '</div>' +
        (many ? '<div class="pft-controls"><button type="button" data-d="-1" aria-label="Previous view">&#8249;</button>' +
          '<button type="button" data-d="1" aria-label="Next view">&#8250;</button><span data-c>1 of ' + p.views.length + '</span></div>' : '') +
        (p.note ? '<p class="pft-note">' + esc(p.note) + '</p>' : '') +
        '</div></div></section>';
    }).join('');
  }

  function wire(root) {
    root.querySelectorAll('.pft-wipe').forEach(function (w) {
      var r = w.querySelector('input');
      r.addEventListener('input', function () { w.style.setProperty('--x', r.value + '%'); });
    });
    var reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    root.querySelectorAll('.pft-proj').forEach(function (s) {
      var box = s.querySelector('.pft-views'), c = s.querySelector('[data-c]'), n = box.children.length;
      var at = function () { return Math.round(box.scrollLeft / (box.clientWidth + 16)); };
      var go = function (d) {
        var i = Math.max(0, Math.min(n - 1, at() + d));
        box.scrollTo({ left: box.children[i].offsetLeft, behavior: reduce ? 'auto' : 'smooth' });
      };
      s.querySelectorAll('.pft-controls button').forEach(function (b) {
        b.addEventListener('click', function () { go(+b.getAttribute('data-d')); });
      });
      box.addEventListener('keydown', function (e) {
        if (e.target.type === 'range') return;
        if (e.key === 'ArrowRight') { e.preventDefault(); go(1); }
        if (e.key === 'ArrowLeft') { e.preventDefault(); go(-1); }
      });
      if (c) box.addEventListener('scroll', function () { c.textContent = (at() + 1) + ' of ' + n; }, { passive: true });
    });
  }

  function init() {
    document.querySelectorAll('.pft').forEach(function (root) {
      if (root.getAttribute('data-ready')) return;
      render(root);
      wire(root);
      root.setAttribute('data-ready', '1');
    });
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();
