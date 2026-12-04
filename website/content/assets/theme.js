(() => {
  const root = document.documentElement;
  const system = window.matchMedia("(prefers-color-scheme: dark)");
  let choice;
  try { choice = localStorage.getItem("workshop-theme"); } catch { /* Storage is optional. */ }
  const apply = () => {
    const theme = choice === "light" || choice === "dark" ? choice : system.matches ? "dark" : "light";
    root.dataset.theme = theme;
    root.classList.toggle("dark", theme === "dark");
    window.dispatchEvent(new Event("workshop-theme"));
  };
  window.workshopTheme = {
    toggle() {
      choice = root.dataset.theme === "dark" ? "light" : "dark";
      try { localStorage.setItem("workshop-theme", choice); } catch { /* Keep this tab usable. */ }
      apply();
    },
  };
  system.addEventListener("change", apply);
  apply();
})();
