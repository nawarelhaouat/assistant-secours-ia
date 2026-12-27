// Set before the first paint so the page never flashes in the wrong theme or direction
// (see src/theme.ts and src/i18n/index.tsx).
(function () {
  var root = document.documentElement;
  var saved = null;
  var language = null;
  try {
    saved = localStorage.getItem("secours:theme");
    language = localStorage.getItem("secours:language");
  } catch (e) {}
  var dark = saved ? saved === "dark" : matchMedia("(prefers-color-scheme: dark)").matches;
  root.dataset.theme = dark ? "dark" : "light";
  if (language === "ar" || language === "darija") {
    root.lang = language === "ar" ? "ar" : "ary";
    root.dir = "rtl";
  } else if (language === "en") {
    root.lang = "en";
  }
})();
