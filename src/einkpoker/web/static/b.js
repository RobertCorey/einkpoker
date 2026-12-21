/* Device analytics beacon (ES5, no dependencies). Sends what the screen looked like and where taps landed,
   never any text from the page. Also: an empty body click handler so the e-ink browser registers taps,
   and forms marked data-autosubmit submit as soon as a radio chip changes. */
(function () {
  var d = document, w = window;
  function send(q) {
    var i = new Image();
    i.src = '/r?' + q + '&p=' + encodeURIComponent(location.pathname) + '&_=' + new Date().getTime();
  }
  function load(tries) {
    /* After waking, the Kindle reports 800x600 for a moment: wait until the window fits the screen. */
    if (w.screen && w.innerWidth > w.screen.width && tries < 5) {
      setTimeout(function () { load(tries + 1); }, 1000);
      return;
    }
    send('e=load&w=' + w.innerWidth + '&h=' + w.innerHeight + '&dh=' + d.documentElement.scrollHeight +
      '&dpr=' + (w.devicePixelRatio || 1));
  }
  function cls(t) {
    var c = t.getAttribute && t.getAttribute('class');
    return encodeURIComponent((c || '').slice(0, 40));
  }
  function start() {
    d.body.onclick = function () {};
    d.addEventListener('click', function (ev) {
      var t = ev.target || {};
      send('e=tap&x=' + Math.round(ev.clientX) + '&y=' + Math.round(ev.clientY) +
        '&t=' + encodeURIComponent((t.tagName || '').toLowerCase()) + '&c=' + cls(t));
    }, true);
    var fs = d.querySelectorAll('form[data-autosubmit]');
    for (var i = 0; i < fs.length; i++) {
      (function (f) { f.onchange = function () { f.submit(); }; })(fs[i]);
    }
    load(0);
  }
  if (d.readyState === 'loading') d.addEventListener('DOMContentLoaded', start); else start();
})();
