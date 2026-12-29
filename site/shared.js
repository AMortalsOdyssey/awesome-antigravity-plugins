const find = selector => document.querySelector(selector);
const all = selector => [...document.querySelectorAll(selector)];
const zh = document.documentElement.lang === "zh-CN";
const dialog = find("dialog[aria-labelledby]");
const savedKey = "antigravity.saved";
let saved;
let timer;

try {
  saved = new Set(JSON.parse(localStorage.getItem(savedKey) || "[]"));
} catch {
  saved = new Set();
}

function notify(message) {
  const toast = find("#toast");
  (dialog.open ? dialog : document.body).append(toast);
  toast.textContent = message;
  toast.hidden = false;
  clearTimeout(timer);
  timer = setTimeout(() => { toast.hidden = true; }, 2200);
}

function track(name, fields = {}) {
  if (typeof window.gtag === "function") window.gtag("event", name, fields);
}

function trackPlugin(name, card) {
  track(name, {plugin_slug: card.dataset.slug});
}

function toggleBookmark(card) {
  const key = card.dataset.key;
  if (saved.has(key)) saved.delete(key);
  else saved.add(key);
  try {
    localStorage.setItem(savedKey, JSON.stringify([...saved]));
    notify(saved.has(key) ? (zh ? "已收藏到本浏览器" : "Saved in this browser") : (zh ? "已取消收藏" : "Bookmark removed"));
  } catch {
    notify(zh ? "浏览器未允许存储，仅本次有效" : "Storage unavailable. Saved for this session only.");
  }
  card.querySelector(".save").setAttribute("aria-pressed", saved.has(key));
  if (saved.has(key)) trackPlugin("bookmark_plugin", card);
}

async function copyReference(button) {
  const text = button.dataset.copy;
  try {
    await navigator.clipboard.writeText(text);
    const card = button.closest(".card");
    const install = card.dataset.source === "marketplace" || text.startsWith("git clone ");
    trackPlugin(install ? "copy_install" : "copy_link", card);
    notify(zh ? "已复制" : "Copied to clipboard");
  } catch {
    window.prompt(zh ? "请手动复制" : "Copy this text", text);
  }
}

for (const button of all("button[aria-controls]")) {
  button.onclick = () => {
    const expand = button.getAttribute("aria-expanded") !== "true";
    collapseMenus();
    button.setAttribute("aria-expanded", expand);
    if (expand && button.matches(".menu")) find("#links a").focus({preventScroll: true});
  };
}

function collapseMenus() {
  for (const button of all("[aria-expanded=true]:not(.show-command)")) button.setAttribute("aria-expanded", "false");
}

document.addEventListener("click", event => {
  if (!event.target.closest("[aria-controls]")) collapseMenus();
  const save = event.target.closest(".save");
  const copy = event.target.closest(".copy");
  if (save) toggleBookmark(save.closest(".card"));
  if (copy) copyReference(copy);
  const link = event.target.closest(".card a[href^='https://github.com/']");
  if (link) trackPlugin("visit_repository", link.closest(".card"));
});

function showPreview(card, parent, signal) {
  const data = card.dataset;
  if (!data.repo || data.tier === "alert") return;
  const preview = find("#readme").content.firstElementChild.cloneNode(true);
  if (data.pushed) {
    preview.querySelector("time").textContent = data.pushed;
    preview.querySelector("small").hidden = false;
  }
  preview.querySelector(".release-link").href = "https://github.com/" + data.repo + "/releases";
  parent.append(preview);
  loadReadme(preview, data, signal);
}
