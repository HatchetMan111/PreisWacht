/* Setzt das Theme vor dem ersten Paint (verhindert Hell/Dunkel-Flackern). */
(function () {
  try {
    var t = localStorage.getItem("pw-theme");
    if (t !== "light" && t !== "dark") {
      t = window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
    }
    document.documentElement.dataset.theme = t;
  } catch (e) {
    /* ignorieren */
  }
})();
