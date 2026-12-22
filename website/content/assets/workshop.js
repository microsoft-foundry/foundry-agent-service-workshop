const root = document.documentElement;
const themeButton = document.querySelector("#theme-toggle");

function updateTheme() {
  const dark = root.dataset.theme === "dark";
  themeButton.querySelector("[data-theme-label]").textContent = dark ? "Light" : "Dark";
  themeButton.setAttribute("aria-label", `Switch to ${dark ? "light" : "dark"} theme`);
  document.querySelector("#pygments-light")?.setAttribute("media", dark ? "none" : "all");
  document.querySelector("#pygments-dark")?.setAttribute("media", dark ? "all" : "none");
}
themeButton.addEventListener("click", () => window.workshopTheme.toggle());
window.addEventListener("workshop-theme", updateTheme);
updateTheme();

const SHELL_TAB_KEY = "workshop-shell-tab";
function tabLabelFor(input) {
  const next = input.nextElementSibling;
  if (next?.matches("label")) return next.textContent.trim();
  const label = input.id ? input.closest(".tabbed-set")?.querySelector(`label[for="${CSS.escape(input.id)}"]`) : null;
  return label ? label.textContent.trim() : "";
}
function selectMatchingTabs(choice, sourceSet = null) {
  if (!choice) return;
  const topBefore = sourceSet ? sourceSet.getBoundingClientRect().top : 0;
  for (const set of document.querySelectorAll(".tabbed-set")) {
    if (set === sourceSet) continue;
    for (const input of set.querySelectorAll(':scope > input[type="radio"]')) {
      if (tabLabelFor(input) === choice) {
        if (!input.checked) input.checked = true;
        break;
      }
    }
  }
  if (sourceSet) {
    const delta = sourceSet.getBoundingClientRect().top - topBefore;
    if (delta) window.scrollBy({ top: delta, behavior: "instant" });
  }
}
{
  let savedTab;
  try { savedTab = localStorage.getItem(SHELL_TAB_KEY); } catch { /* Storage is optional. */ }
  if (savedTab) selectMatchingTabs(savedTab);
}
document.addEventListener("change", (event) => {
  const input = event.target;
  if (!(input instanceof HTMLInputElement) || input.type !== "radio" || !input.checked) return;
  const set = input.closest(".tabbed-set");
  if (!set || input.parentElement !== set) return;
  const choice = tabLabelFor(input);
  if (!choice) return;
  try { localStorage.setItem(SHELL_TAB_KEY, choice); } catch { /* Keep this tab usable. */ }
  selectMatchingTabs(choice, set);
});

// Remember which track the learner chose so shared setup pages lead back to it.
const TRACK_KEY = "workshop-track";
{
  const path = window.location.pathname;
  let track = /\/prompt-agents\//.test(path) ? "prompt"
    : /\/(hosted-agents|labs\/0[1-9][^/]*)\//.test(path) ? "hosted" : null;
  try {
    if (track) localStorage.setItem(TRACK_KEY, track);
    else track = localStorage.getItem(TRACK_KEY);
  } catch { /* Storage is optional; default to the hosted track. */ }
  if (track === "prompt") {
    document.querySelectorAll("a[data-track-next]").forEach((link) => {
      link.href = link.dataset.promptHref;
      const title = link.querySelector("[data-track-title]");
      if (title) title.textContent = link.dataset.promptTitle;
    });
    if (!/\/(prompt-agents|hosted-agents|labs\/0[1-9][^/]*)\//.test(path)) {
      document.querySelectorAll('details[data-nav-section="Custom-code agent labs"]').forEach((hosted) => {
        const prompt = hosted.parentElement.querySelector('details[data-nav-section="Configured agent labs"]');
        if (prompt && !hosted.querySelector('[aria-current="page"]')) {
          hosted.open = false;
          prompt.open = true;
        }
      });
    }
  }
}

function revealFragment(hash = window.location.hash) {
  if (!hash) return;
  let id;
  try { id = decodeURIComponent(hash.slice(1)); } catch { return; }
  const target = document.getElementById(id);
  if (!target) return;
  for (let section = target.closest("details"); section; section = section.parentElement.closest("details")) {
    section.open = true;
  }
  target.scrollIntoView({ block: "start" });
}
window.addEventListener("hashchange", () => revealFragment());
document.addEventListener("click", (event) => {
  const anchor = event.target.closest("a[href]");
  if (!anchor) return;
  const destination = new URL(anchor.href);
  if (destination.origin === location.origin && destination.pathname === location.pathname) {
    revealFragment(destination.hash);
  }
});
revealFragment();

const navigation = document.querySelector("#navigation-dialog");
const menuButton = document.querySelector("#navigation-open");
menuButton.addEventListener("click", () => {
  navigation.showModal();
  menuButton.setAttribute("aria-expanded", "true");
});
navigation.addEventListener("close", () => menuButton.setAttribute("aria-expanded", "false"));
navigation.addEventListener("click", (event) => {
  if (event.target.closest("a[href]")) navigation.close();
});
for (const button of document.querySelectorAll("[data-close-dialog]")) {
  button.addEventListener("click", () => button.closest("dialog").close());
}
for (const dialog of document.querySelectorAll("dialog")) {
  dialog.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      event.preventDefault();
      dialog.close();
    }
  });
  dialog.addEventListener("click", (event) => {
    if (event.target === dialog) {
      const bounds = dialog.getBoundingClientRect();
      if (event.clientX < bounds.left || event.clientX > bounds.right ||
          event.clientY < bounds.top || event.clientY > bounds.bottom) dialog.close();
    }
  });
}

// Keep copy labels and nested icons out of the copied snippet.
for (const block of document.querySelectorAll(".codehilite")) {
  const button = block.querySelector("button");
  if (!button) continue;
  button.setAttribute("aria-label", "Copy code");
  button.onclick = async () => {
    try {
      await navigator.clipboard.writeText(block.querySelector("code").textContent);
      button.setAttribute("aria-label", "Copied code");
      setTimeout(() => button.setAttribute("aria-label", "Copy code"), 1800);
    } catch {
      button.setAttribute("aria-label", "Copy failed; select the code manually");
    }
  };
}

const motion = document.querySelector("#motion-toggle");
if (motion) {
  const preference = window.matchMedia("(prefers-reduced-motion: reduce)");
  let paused = false;
  const updateMotion = () => {
    const stopped = paused || preference.matches;
    root.dataset.motion = stopped ? "paused" : "running";
    motion.textContent = preference.matches ? "Reduced motion enabled" : paused ? "Resume motion" : "Pause motion";
    motion.setAttribute("aria-pressed", String(stopped));
    motion.disabled = preference.matches;
  };
  motion.addEventListener("click", () => { paused = !paused; updateMotion(); });
  preference.addEventListener("change", updateMotion);
  updateMotion();
}

const searchDialog = document.querySelector("#search-dialog");
const searchInput = document.querySelector("#search-input");
const results = document.querySelector("#search-results");
let searchIndex;
let searchVersion = 0;
function openSearch() {
  searchDialog.showModal();
  searchInput.focus();
}
document.querySelector("#search-open").addEventListener("click", openSearch);
document.addEventListener("keydown", (event) => {
  if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
    event.preventDefault();
    openSearch();
  }
});
searchInput.addEventListener("input", async () => {
  const version = ++searchVersion;
  const query = searchInput.value.trim().toLocaleLowerCase();
  results.replaceChildren();
  if (!query) return;
  try {
    searchIndex ??= fetch(new URL("../search/search_index.json", import.meta.url))
      .then((response) => {
        if (!response.ok) throw new Error("Search index unavailable");
        return response.json();
      });
    const { docs } = await searchIndex;
    if (version !== searchVersion) return;
    const terms = query.split(/\s+/);
    const matches = docs.filter((doc) =>
      terms.every((term) => `${doc.title} ${doc.text}`.toLocaleLowerCase().includes(term))
    ).map((doc) => {
      const title = doc.title.toLocaleLowerCase().replace(/^\d+(?:\.\d+)?\s*-\s*/, "");
      const priority = title === query ? 2 : terms.every((term) => title.includes(term)) ? 1 : 0;
      return { doc, priority };
    }).sort((a, b) => b.priority - a.priority);
    for (const { doc } of matches) {
      const link = document.createElement("a");
      link.href = new URL(doc.location, new URL("../", import.meta.url));
      link.textContent = doc.title;
      link.addEventListener("click", () => searchDialog.close());
      results.append(link);
    }
    if (!matches.length) results.textContent = "No matching workshop content.";
  } catch {
    searchIndex = undefined;
    if (version === searchVersion) results.textContent = "Search is unavailable. Use the learning path to browse.";
  }
});

// Reading progress for lesson pages; the landing page hides the bar in CSS.
const progress = document.querySelector(".read-progress");
if (progress && !document.body.classList.contains("landing-page")) {
  let queued = false;
  const update = () => {
    queued = false;
    const scrollable = document.documentElement.scrollHeight - window.innerHeight;
    const read = scrollable > 0 ? Math.min(1, Math.max(0, window.scrollY / scrollable)) : 0;
    progress.style.setProperty("--read", read.toFixed(4));
  };
  const schedule = () => {
    if (queued) return;
    queued = true;
    requestAnimationFrame(update);
  };
  window.addEventListener("scroll", schedule, { passive: true });
  window.addEventListener("resize", schedule);
  update();
}
