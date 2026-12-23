// Runs before the page is drawn, so that a dark page does not flash white first.
(function () {
  try {
    var saved = localStorage.getItem('socracode-theme');
    var systemDark = window.matchMedia('(prefers-color-scheme: dark)').matches;
    var theme = saved === 'light' || saved === 'dark' ? saved : systemDark ? 'dark' : 'light';
    document.documentElement.setAttribute('data-theme', theme);
  } catch {
    // Private browsing: the page starts in its standard theme.
  }
})();
