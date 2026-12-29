const cards = all(".cards .card");
const sortButtons = all(".sort button");
const categories = all("#categories button");
const groups = all("#groups button[data-parent]");
const search = find("#search");
const sourceFilter = find("#source");
const typeFilter = find("#type");
const tierFilter = find("#tier");
const filters = [sourceFilter, typeFilter, tierFilter];
const directory = find("#finder-window");
const language = new URL(find("#language").href);
const pageSize = 24;
const url = new URL(location.href);
const params = url.searchParams;
let category = params.get("category") || "";
let group = params.get("group") || "";
let page = Number(params.get("page")) || 1;
let view = params.get("view") === "list" ? "list" : "grid";
let sort = "";
let previewRequest;
function syncUrl(hash = "") {
  const state = {
    q: search.value.trim(), category, group, source: sourceFilter.value,
    type: typeFilter.value, tier: tierFilter.value, sort,
    smart: smart.getAttribute("aria-pressed") === "true" ? "1" : "",
    page: page > 1 ? page : "", view: view === "list" ? view : "",
  };
  for (const [key, value] of Object.entries(state)) {
    if (value) params.set(key, value);
    else params.delete(key);
  }
  url.hash = hash;
  language.search = url.search;
  language.hash = hash;
  find("#language").href = language.href;
  if (url.href !== location.href) history.replaceState(null, "", url);
}

function paginate(total) {
  const pages = find(".pages");
  pages.replaceChildren();
  if (total < 2) return;
  for (let number = 0; number <= total + 1; number++) {
    if (number > 1 && number < total && Math.abs(number - page) > 1) {
      if (number === 2 || number === total - 1) pages.append("…");
      continue;
    }
    const button = document.createElement("button");
    const previous = number === 0;
    const next = number === total + 1;
    button.textContent = previous ? "←" : next ? "→" : number;
    if (previous) button.ariaLabel = zh ? "上一页" : "Previous page";
    if (next) button.ariaLabel = zh ? "下一页" : "Next page";
    button.disabled = (previous && page === 1) || (next && page === total);
    if (number === page) button.setAttribute("aria-current", "page");
    button.onclick = () => {
      page = previous ? page - 1 : next ? page + 1 : number;
      render();
      directory.scrollIntoView();
      find("[aria-current=page]").focus({preventScroll: true});
    };
    pages.append(button);
  }
}

function renderGroups(total, counts) {
  const menu = find("#groups");
  menu.hidden = !groups.some(button => button.dataset.parent === category);
  if (menu.hidden) return;
  const allGroups = menu.querySelector('[data-group=""]');
  allGroups.setAttribute("aria-pressed", !group);
  allGroups.querySelector("small").textContent = total || 0;
  for (const button of groups) {
    button.hidden = button.dataset.parent !== category;
    if (button.hidden) continue;
    const key = button.dataset.group;
    button.setAttribute("aria-pressed", key === group);
    button.querySelector("small").textContent = counts[key] || 0;
  }
}

let rankQuery;
let relevance;
let lastQuery;
const smart = find("#smart");
const defaultHint = !zh && window.innerWidth <= 430 ? "Search plugins…" : search.placeholder;

function setSmart(enabled) {
  smart.setAttribute("aria-pressed", String(enabled));
  sortButtons[0].textContent = enabled ? (zh ? "相关度" : "Relevance") : (zh ? "默认排序" : "Default");
  search.placeholder = enabled ? (zh ? "例如，想在 Mac 菜单栏查看剩余额度" : "Try: Show quota in my Mac menu bar") : defaultHint;
}

smart.onclick = () => {
  setSmart(smart.getAttribute("aria-pressed") !== "true");
  if (smart.getAttribute("aria-pressed") === "true") applySort("");
  page = 1;
  render();
  search.focus();
};

function applySort(key) {
  if (!sortButtons.some(button => button.dataset.sort === key)) return;
  sort = key;
  for (const button of sortButtons) button.setAttribute("aria-pressed", button.dataset.sort === sort);
  find("#sort-info").hidden = !sort || sort === "new";
  find("#sort-info span").hidden = sort !== "hot";
}

function score(card) {
  const data = card.dataset;
  if (!sort) return relevance?.get(card) || 0;
  if (sort === "new") return Date.parse(data.added || "") || -Infinity;
  return Number(data[sort] ?? -Infinity);
}

function renderRanking(matches) {
  const weekly = sort === "trending" || sort === "rising";
  const note = find("#ranking-note");
  note.hidden = !weekly || !matches.length;
  if (weekly) {
    if (!matches.some(card => "trending" in card.dataset)) {
      note.textContent = zh ? "暂无相隔 7 天的快照，暂按目录顺序展示。" :
        "Waiting for two snapshots seven days apart. Showing directory order.";
    } else if (sort === "trending") {
      note.textContent = zh ? "按近 7 天净增 Star 排序" : "Ranked by net stars gained over seven days";
    } else {
      note.textContent = zh ? "近 7 天净增 Star ÷ 期初 Star，期初为 0 时按 1 计算。" :
        "Seven-day net gain divided by starting stars, using 1 for a zero start.";
    }
  }
  const list = find(".cards");
  list.dataset.sort = sort;
  for (const card of matches) {
    if (card.hidden) continue;
    const data = card.dataset;
    let label = "";
    if (weekly && "trending" in data) {
      const sign = Number(data.trending) > 0 ? "+" : "";
      label = sort === "rising" ? sign + Number(data.rising).toFixed(1) + "%" : sign + data.trending + " ★";
    }
    if (sort === "updated" && data.pushed) label = (zh ? "推送 " : "Pushed ") + data.pushed;
    if (sort === "new" && data.added) label = (zh ? "收录 " : "Listed ") + data.added;
    card.querySelector(".trend span").textContent = label;
  }
}

let searchTimer;
function scheduleSearchEvent() {
  clearTimeout(searchTimer);
  searchTimer = setTimeout(() => {
    const query = search.value.trim();
    // Keep identifiers, links and long free-form prompts out of keyword reports.
    if (!query || query.length > 60 || /[@:/]|\d{7}|[a-z0-9_-]{32}/i.test(query)) return;
    const fields = {search_term: query.toLowerCase(), result_count: Number(find("#count").textContent)};
    track("view_search_results", fields);
    if (!fields.result_count) track("search_empty", fields);
  }, 900);
}

function render() {
  const terms = search.value.trim().toLowerCase().split(/\s+/);
  const query = smart.getAttribute("aria-pressed") === "true" ? search.value.trim() : "";
  if (query !== lastQuery) {
    if (query && !rankQuery) rankQuery = trainSearch(cards);
    relevance = query ? rankQuery(query) : null;
    lastQuery = query;
  }
  const matches = [];
  const counts = {"": 0, saved: 0, featured: 0};
  const groupCounts = {};
  for (const card of cards) {
    const data = card.dataset;
    const isSaved = saved.has(data.key);
    card.querySelector(".save").setAttribute("aria-pressed", isSaved);
    if (sourceFilter.value && data.source !== sourceFilter.value) continue;
    if (tierFilter.value && data.tier !== tierFilter.value) continue;
    if (typeFilter.value && !data.types.split(" ").includes(typeFilter.value)) continue;
    if (relevance ? !relevance.has(card) : !terms.every(term => data.search.includes(term))) continue;
    counts[""]++;
    counts[data.category] = (counts[data.category] || 0) + 1;
    if (isSaved) counts.saved++;
    if (card.hasAttribute("data-featured")) counts.featured++;
    if (category === data.category) {
      groupCounts[data.group] = (groupCounts[data.group] || 0) + 1;
      if (!group || group === data.group) matches.push(card);
    } else if (!category || (category === "saved" && isSaved)
        || (category === "featured" && card.hasAttribute("data-featured"))) {
      matches.push(card);
    }
  }
  if (sort || relevance) matches.sort((a, b) => score(b) - score(a));
  const total = Math.ceil(matches.length / pageSize);
  page = Math.max(1, Math.min(Math.trunc(page), total));
  const visible = new Set(matches.slice((page - 1) * pageSize, page * pageSize));
  for (const card of cards) card.hidden = !visible.has(card);
  const list = find(".cards");
  const order = [...visible];
  const current = list.querySelectorAll(".card:not([hidden])");
  if (order.some((card, i) => current[i] !== card)) list.prepend(...order);
  renderRanking(matches);
  for (const button of categories) {
    const key = button.dataset.category;
    button.setAttribute("aria-pressed", key === category);
    button.querySelector("small").textContent = counts[key] || 0;
    if (key === category) {
      const label = button.querySelector("span").textContent;
      const isSearch = !category && search.value.trim();
      find("#heading").textContent = isSearch ? (zh ? "搜索结果" : "Search results") : label;
      find(".mobile-categories span").textContent = label;
    }
  }
  renderGroups(counts[category], groupCounts);
  for (const select of filters) {
    select.parentElement.dataset.label = select.selectedOptions[0].text;
  }
  find("#count").textContent = matches.length;
  find(".mobile-categories small").textContent = matches.length;
  find(".heading-row .reset").hidden = !(search.value || sourceFilter.value || typeFilter.value || tierFilter.value);
  find("#empty").hidden = matches.length > 0;
  const emptySaved = category === "saved" && !saved.size;
  find("#empty h3").textContent = emptySaved ? (zh ? "收藏夹还是空的" : "No saved plugins yet")
    : (zh ? "没有匹配的插件" : "No matching plugins");
  find("#empty p").textContent = emptySaved ? (zh ? "点击卡片右上角的书签即可收藏。" : "Use the bookmark on a card to save it here.")
    : (zh ? "换个关键词或清空筛选后再试。" : "Try another keyword or clear the filters.");
  find(".cards").dataset.view = view;
  find(".cards").classList.toggle("in-group", Boolean(group));
  for (const button of all("button[data-view]")) button.setAttribute("aria-pressed", button.dataset.view === view);
  paginate(total);
  syncUrl(dialog.open ? location.hash : "");
}

function filter() {
  page = 1;
  render();
  if (directory.getBoundingClientRect().top < 0) directory.scrollIntoView();
}

function prepareActions(card) {
  const actions = card.querySelector(".card-bottom");
  const reference = card.querySelector(".reference");
  const website = actions.querySelector("a");
  const extraRepo = reference.querySelector("a");
  if (extraRepo) actions.append(extraRepo);
  else if (card.dataset.repo) website.firstChild.textContent = "GitHub";

  const copyButton = actions.querySelector(".copy");
  if (!copyButton) {
    reference.remove();
    return;
  }
  const clone = copyButton.dataset.copy.startsWith("git clone ");
  copyButton.append(clone && !zh ? "Copy command" : copyButton.title);
  if (clone) {
    const group = find("#copy-actions").content.firstElementChild.cloneNode(true);
    reference.id = "command";
    reference.hidden = true;
    group.querySelector("button").onclick = event => {
      reference.hidden = !reference.hidden;
      event.currentTarget.setAttribute("aria-expanded", String(!reference.hidden));
      if (!reference.hidden) reference.scrollIntoView({block: "nearest"});
    };
    group.prepend(copyButton);
    actions.prepend(group);
  } else if (card.dataset.source !== "marketplace") {
    reference.remove();
  }
}

function preparePlugin(card) {
  const data = card.dataset;
  const title = card.querySelector(".details");
  const fullPage = document.createElement("a");
  fullPage.href = title.href;
  fullPage.className = "full-page";
  fullPage.textContent = zh ? "完整详情与相似插件 →" : "Details & similar plugins →";
  card.querySelector(".tags").after(fullPage);
  const health = document.createElement("span");
  health.className = "maintenance";
  health.textContent = data.health;
  if (data.repo) card.querySelector(".tags").append(health);
  card.querySelector(".compare-toggle").remove();
  title.replaceWith(title.textContent);
  trackPlugin("view_plugin", card);
  card.querySelector(".metadata").append(card.querySelector(".tier"));
  if (data.hot !== undefined) {
    const numbers = find("#repo-numbers").content.firstElementChild.cloneNode(true);
    numbers.querySelector(".stars").replaceWith(card.querySelector(".stars"));
    numbers.querySelector(".forks").append(data.forks);
    numbers.querySelector(".hot").replaceWith(card.querySelector(".hot"));
    card.querySelector(".description").before(numbers);
  }
  prepareActions(card);
  previewRequest = new AbortController();
  showPreview(card, card.parentElement, previewRequest.signal);
}

function openDialog(source) {
  previewRequest?.abort();
  const content = source.cloneNode(true);
  content.hidden = false;
  content.removeAttribute("id");
  content.querySelector("h2, h3").id = "dialog-title";
  dialog.querySelector(".body").replaceChildren(content);
  if (content.matches(".card")) preparePlugin(content);
  if (!dialog.open) dialog.showModal();
  dialog.scrollTop = 0;
  syncUrl(source.id);
}

const selected = new Set();
const bar = find("#compare-bar");

function compare(card) {
  if (selected.has(card)) selected.delete(card);
  else if (selected.size < 3) selected.add(card);
  else return notify(zh ? "一次最多可对比 3 款插件" : "Compare up to three plugins");
  renderComparisonBar();
}

function renderComparisonBar() {
  for (const card of cards) card.querySelector(".compare-toggle").setAttribute("aria-pressed", selected.has(card));
  bar.hidden = !selected.size;
  const chosen = bar.querySelector(".chosen");
  chosen.replaceChildren();
  for (const card of selected) {
    const button = document.createElement("button");
    const name = card.querySelector(".details").textContent;
    button.textContent = name + " ×";
    button.title = (zh ? "移除 " : "Remove ") + name;
    button.onclick = () => compare(card);
    chosen.append(button);
  }
  const open = find("#compare-open");
  open.disabled = selected.size < 2;
  open.textContent = (zh ? "对比 " : "Compare ") + selected.size + "/3";
}

find("#compare-clear").onclick = () => {
  selected.clear();
  renderComparisonBar();
};

find("#compare-open").onclick = () => {
  const table = find("#comparison table");
  table.replaceChildren();
  const fields = [
    ["Plugin", "插件", card => card.querySelector(".details").cloneNode(true)],
    ["Author", "作者", card => card.querySelector(".author").textContent],
    ["Description", "简介", card => card.querySelector(".description").textContent],
    ["Tags", "标签", card => [...card.querySelectorAll(".tags span:not(.more-tags)")].map(s => s.textContent).join(" · ")],
    ["Trust", "权限", card => card.querySelector(".tier").textContent],
    ["Stars", "Star", card => card.dataset.stars],
    ["7-day gain", "7 天净增", card => card.dataset.trending],
    ["Forks", "Fork", card => card.dataset.forks],
    ["Last push", "最近推送", card => card.dataset.pushed],
    ["Maintenance", "维护状态", card => card.dataset.health],
  ];
  for (const [en, cn, value] of fields) {
    const row = table.insertRow();
    const header = document.createElement("th");
    header.scope = "row";
    header.textContent = zh ? cn : en;
    row.append(header);
    for (const card of selected) row.insertCell().append(value(card) || "—");
  }
  track("compare_plugins", {plugin_count: selected.size});
  openDialog(find("#comparison"));
};

document.addEventListener("click", event => {
  if (event.target.closest("#compare-bar, #lightbox")) return;
  if (event.target === dialog || event.target.closest(".close")) dialog.close();
  const button = event.target.closest("button");
  if (button?.matches(".compare-toggle")) return compare(button.closest(".card"));
  if (button?.matches("[data-sort]")) {
    applySort(button.dataset.sort);
    return filter();
  }
  if (button?.matches(".copy, #smart, .show-command, .picture, .back, .forward")) return;
  if (button?.matches(".save")) return render();
  if (button?.matches(".reset")) {
    search.value = sourceFilter.value = typeFilter.value = tierFilter.value = "";
    category = group = "";
    return filter();
  }
  if (button?.matches("[data-category]")) {
    category = button.dataset.category;
    group = "";
    return filter();
  }
  if (button?.matches("[data-group]")) {
    group = button.dataset.group;
    return filter();
  }
  if (button?.matches(".topic")) {
    const data = button.closest(".card").dataset;
    category = data.category;
    group = data.group;
    return filter();
  }
  if (button?.matches("[data-view]")) {
    view = button.dataset.view;
    return render();
  }
  if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
  const link = event.target.closest("a");
  const guide = link && document.getElementById(link.hash.slice(1));
  if (guide?.matches(".guide")) {
    event.preventDefault();
    return openDialog(guide);
  }
  const card = event.target.closest(".cards .card");
  if (card && (!link || link.matches(".details")) && !window.getSelection().toString()) {
    event.preventDefault();
    openDialog(card);
  }
});

dialog.onclose = () => {
  previewRequest?.abort();
  dialog.querySelector(".body").replaceChildren();
  syncUrl();
};
sourceFilter.onchange = typeFilter.onchange = tierFilter.onchange = filter;
search.oninput = () => {
  filter();
  scheduleSearchEvent();
};
document.addEventListener("keydown", event => {
  if (dialog.open) return;
  if (((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k")
      || (event.key === "/" && event.target !== search)) {
    event.preventDefault();
    search.focus();
    search.select();
  }
  if (event.key === "Escape") {
    find("button[aria-expanded=true]")?.focus();
    collapseMenus();
  }
});

search.value = params.get("q") || "";
if (!navigator.platform.startsWith("Mac")) find(".search kbd").textContent = "Ctrl K";
for (const select of filters) {
  select.value = params.get(select.id) || "";
  if (select.selectedIndex < 0) select.selectedIndex = 0;
}
let hash = location.hash.slice(1);
try {
  hash = decodeURIComponent(hash);
} catch {
  hash = "";
}
const anchor = document.getElementById(location.hash.slice(1)) || document.getElementById(hash);
const categoryLinks = JSON.parse(find("#category-links").textContent);
const section = Object.hasOwn(categoryLinks, hash);
if (section) [category, group = ""] = categoryLinks[hash];
if (hash === "spotlight-window") category = "featured";
// Old links used Marketplace as both a category and a plugin type.
if (params.get("type") === "marketplace" || category === "marketplace") sourceFilter.value = "marketplace";
if (category === "community") {
  category = "research";
  group = "community-guides";
}
if (!categories.some(button => button.dataset.category === category)) category = "";
if (!groups.some(button => button.dataset.parent === category && button.dataset.group === group)) group = "";
document.documentElement.classList.add("ready");
setSmart(params.get("smart") === "1");
if (params.has("sort")) applySort(params.get("sort"));
render();
if (anchor?.matches(".guide:not(#comparison), .card")) openDialog(anchor);
else if (section || hash === "finder-window" || hash === "spotlight-window") directory.scrollIntoView();
