// Set light or dark before the first paint, so the page never flashes the wrong colours.
(function () {
  var m = new URLSearchParams(location.search).get('mode') || localStorage.getItem('mode') || 'auto';
  var dark = m === 'dark' || (m === 'auto' && matchMedia('(prefers-color-scheme: dark)').matches);
  document.documentElement.dataset.mode = dark ? 'dark' : 'light';
})();
