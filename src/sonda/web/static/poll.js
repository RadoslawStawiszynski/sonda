// Minimal htmx-style polling: <div data-poll="/url" data-interval="1000"> is refreshed
// with the HTML returned by /url until the response contains data-finished="true".
(function () {
  document.querySelectorAll("[data-poll]").forEach(function (el) {
    var url = el.getAttribute("data-poll");
    var every = parseInt(el.getAttribute("data-interval") || "1000", 10);
    function tick() {
      fetch(url, { headers: { "X-Requested-With": "poll" } })
        .then(function (r) { return r.text(); })
        .then(function (html) {
          el.innerHTML = html;
          if (el.querySelector('[data-finished="true"]')) { el.removeAttribute("data-poll"); return; }
          setTimeout(tick, every);
        })
        .catch(function () { setTimeout(tick, every * 3); });
    }
    setTimeout(tick, every);
  });
})();
