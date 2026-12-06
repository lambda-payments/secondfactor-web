/* SecondFactor.ai — /otp-price-index/: the country filter above the price table.
   The table itself is written into the page by scripts/generate-price-index.py, so it reads
   without JavaScript; this only hides the rows that do not match what is typed. */
(function () {
  'use strict';
  var search = document.getElementById('piSearch'), table = document.getElementById('piTable'), count = document.getElementById('piCount');
  if (!search || !table) return;
  var rows = Array.prototype.slice.call(table.rows), all = count ? count.textContent : '';
  search.addEventListener('input', function () {
    var q = search.value.trim().toLowerCase(), shown = 0;
    rows.forEach(function (tr) {
      var cell = tr.cells[0], code = cell.querySelector('.cmp-code');
      var hit = !q || cell.textContent.toLowerCase().indexOf(q) >= 0 || (code && code.textContent.toLowerCase() === q);
      tr.hidden = !hit;
      if (hit) shown++;
    });
    if (count) count.textContent = q ? shown + ' of ' + rows.length + ' countries' : all;
  });
})();
