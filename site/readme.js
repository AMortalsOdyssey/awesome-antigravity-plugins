// Parse GitHub's rendered README in an inert template. Rebuild only document
// elements so repository HTML cannot supply styles, handlers or nested frames.
function readmeDocument(html, repo, previews) {
  const template = document.createElement("template");
  template.innerHTML = html;
  const source = template.content.querySelector("article") || template.content;
  const headings = new Set();
  for (const anchor of source.querySelectorAll(".markdown-heading .anchor[href^='#']")) {
    const id = anchor.getAttribute("href").slice(1);
    anchor.parentElement.dataset.heading = id;
    headings.add(id);
  }
  source.querySelectorAll("details > video").forEach(video => video.parentElement.remove());
  source.querySelectorAll("script, style, iframe, form, svg, .anchor, .octicon, .zeroclipboard-container")
    .forEach(element => element.remove());
  const title = source.querySelector("h1");
  const normalize = text => text.toLowerCase().replace(/[\s_-]/g, "");
  if (title && normalize(title.textContent) === normalize(repo.split("/")[1])) title.remove();
  const allowed = new Set([
    "h1", "h2", "h3", "h4", "h5", "h6", "p", "br", "hr", "div", "blockquote",
    "pre", "code", "kbd", "a", "img", "strong", "em", "b", "i", "del", "sup", "sub",
    "ol", "ul", "li", "table", "thead", "tbody", "tr", "td", "th", "details", "summary",
  ]);
  const base = `https://github.com/${repo}`;
  const raw = `https://raw.githubusercontent.com/${repo}/HEAD/`;
  const inert = template.content.ownerDocument;
  const output = inert.createElement("div");

  function append(parent, node) {
    if (node.nodeType === Node.TEXT_NODE) {
      parent.append(node.data);
      return;
    }
    if (node.nodeType !== Node.ELEMENT_NODE) return;
    const tag = node.localName;
    const element = allowed.has(tag) ? inert.createElement(tag) : parent;
    if (tag === "div" && headings.has(node.dataset.heading)) element.id = node.dataset.heading;
    if (tag === "img" || tag === "a") {
      const value = node.getAttribute(tag === "img" ? "src" : "href");
      const url = value && URL.parse(value, tag === "img" ? raw : `${base}/blob/HEAD/`);
      if (tag === "img") {
        const original = node.getAttribute("data-canonical-src") || value;
        if (url?.protocol !== "https:" || /shields\.io|\/badge[s./]|badge\.svg|badgen\.net/i.test(original)) return;
        element.alt = node.getAttribute("alt") || url.pathname.split("/").pop() || "Image";
        element.loading = "lazy";
        element.referrerPolicy = "no-referrer";
        const path = url.href.startsWith(raw) ? url.pathname.split("/").slice(4).join("/") : "";
        const local = previews.get(path);
        element.src = local || url.href.replace(/^https:\/\/github\.com\/([^/]+\/[^/]+)\/blob\//i,
                                                "https://raw.githubusercontent.com/$1/");
      } else if (value?.startsWith("#") && headings.has(value.slice(1))) {
        element.href = "about:srcdoc" + value;
      } else if (url?.protocol === "https:" || url?.protocol === "http:") {
        element.href = value.startsWith("#") ? base + value : url.href;
        element.target = "_blank";
        element.rel = "noopener noreferrer";
      }
    }
    for (const child of node.childNodes) append(element, child);
    if (element === parent) return;
    if (["p", "div", "a"].includes(tag) && !element.textContent.trim() && !element.querySelector("img, hr")) return;
    if (tag === "p" && element.querySelectorAll('a[href^="about:srcdoc#"]').length >= 3) {
      element.className = "contents";
    }
    parent.append(element);
  }

  for (const child of source.childNodes) append(output, child);
  if (!output.textContent.trim() && !output.querySelector("img")) throw new Error("Empty README");
  const images = [];
  const seen = new Set();
  for (const image of output.querySelectorAll("img")) {
    if (seen.has(image.src) || /logo|icon|badge|avatar|shields|star[-_ ]?history|banner|sponsor|qrcode|buymeacoffee/i.test(image.alt + image.src)) continue;
    if (images.length === 10) break;
    seen.add(image.src);
    images.push({src: image.src, alt: image.alt});
  }
  const documentHtml = `<!doctype html><meta charset="utf-8">
    <meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src https: ${location.protocol === "http:" ? location.origin : ""}; style-src 'unsafe-inline'; base-uri 'none'">
    <style>
      html { scrollbar-width: thin; scroll-padding-top: 20px }
      body { margin: 0; padding: 26px 30px 40px; font: 15px/1.8 system-ui, sans-serif; color: #394963; overflow-wrap: anywhere }
      h1,h2,h3,h4,h5,h6,strong { color: #131f36 }
      h1,h2,h3,h4,h5,h6 { line-height: 1.35; margin: 1.3em 0 .6em }
      h1 { font-size: 23px } h2 { font-size: 20px } h3 { font-size: 17px }
      body > :first-child, body > div:first-child > :first-child { margin-top: 0 }
      a { color: #2856d9; text-decoration: none }
      a:hover { text-decoration: underline; text-underline-offset: 3px }
      .contents { font-size: 13px; font-weight: 500; color: #a4b4cc; word-spacing: 3px }
      .contents a { white-space: nowrap }
      p:has(> strong:only-child), .contents { text-wrap: balance }
      p:has(> a:only-child > img:only-child) { line-height: 0; margin-block: 0 }
      img { max-width: 100%; height: auto; border-radius: 8px; vertical-align: middle; font-size: 13px }
      code,kbd,pre { font: 13px/1.6 ui-monospace, monospace; background: #f1f4f8; border-radius: 5px }
      code,kbd { padding: 2px 4px } pre { padding: 14px; overflow: auto } pre code { padding: 0 }
      hr { border: 0; border-top: 1px solid #dfe5ee } ul,ol { padding-left: 1.5em }
      blockquote { margin-left: 0; padding-left: 14px; border-left: 3px solid #b6ccff }
      table { display: block; overflow: auto; border-spacing: 0; font-size: 14px; line-height: 1.6; margin-block: 18px }
      td,th { padding: 10px 12px; text-align: left; border-bottom: 1px solid #e6ebf2; vertical-align: top }
      th { background: #f2f5fa; color: #51617a; font-size: 13px; font-weight: 600; white-space: nowrap }
      th:first-child { border-radius: 7px 0 0 7px } th:last-child { border-radius: 0 7px 7px 0 }
      td:first-child { min-width: 5em }
      summary { cursor: pointer } p:empty, a:empty { display: none }
      @media (max-width: 600px) { body { padding: 12px 18px 24px; font-size: 14px } td,th { padding: 8px; font-size: 13px } }
    </style>${output.innerHTML}`;
  return {documentHtml, images};
}

async function fetchReadme({repo, cached}, signal, local) {
  try {
    const response = await fetch(`https://api.github.com/repos/${repo}/readme`, {
      headers: {Accept: "application/vnd.github.html+json"},
      signal: AbortSignal.any([signal, AbortSignal.timeout(cached !== undefined ? 3000 : 12000)]),
    });
    if (!response.ok) throw new Error(response.statusText);
    return readmeDocument(await response.text(), repo, local);
  } catch (error) {
    if (signal.aborted || cached === undefined) throw error;
    const backup = await fetch(`${document.body.dataset.root}readmes/${repo}.json`, {
      signal: AbortSignal.any([signal, AbortSignal.timeout(8000)]),
    });
    if (!backup.ok) throw new Error(backup.statusText);
    return readmeDocument(await backup.json(), repo, local);
  }
}

async function loadReadme(section, data, signal) {
  const status = section.querySelector("p");
  const frame = section.querySelector("iframe");
  try {
    const local = new Map();
    const screenshots = [];
    for (const [path, file] of Object.entries(JSON.parse(data.previews || "{}"))) {
      const src = new URL(document.body.dataset.assets + "previews/" + file, location.href).href;
      local.set(path.split("/").map(encodeURIComponent).join("/"), src);
      screenshots.push({src, alt: path.split("/").pop()});
    }
    if (screenshots.length) setupGallery(section, screenshots, signal);
    const {documentHtml, images} = await fetchReadme(data, signal, local);
    if (signal.aborted) return;
    function mountReader() {
      frame.srcdoc = documentHtml;
      frame.hidden = false;
      status.hidden = true;
    }
    if (section.querySelector(".gallery").hidden) mountReader();
    else section.querySelector(".show-readme").addEventListener("click", mountReader, {once: true, signal});
    if (!screenshots.length && images.length) setupGallery(section, images, signal);
  } catch {
    if (signal.aborted) return;
    const link = document.createElement("a");
    link.href = `https://github.com/${data.repo}#readme`;
    link.target = "_blank";
    link.rel = "noopener";
    link.textContent = zh ? "去 GitHub 查看 ↗" : "View on GitHub ↗";
    status.replaceChildren(zh ? "暂时无法预览。 " : "Preview unavailable. ", link);
  }
}

function setupGallery(section, images, signal) {
  const gallery = section.querySelector(".gallery");
  const showGallery = section.querySelector(".show-gallery");
  const showReadme = section.querySelector(".show-readme");
  const frame = section.querySelector("iframe");
  const thumbs = gallery.querySelector(".thumbnails");
  const lightbox = document.getElementById("lightbox");
  const available = [];
  let index = 0;
  let reading = false;
  let interacted = false;
  const opened = performance.now();

  function display(active) {
    gallery.hidden = !active;
    frame.hidden = active || !frame.hasAttribute("srcdoc");
    showGallery.setAttribute("aria-pressed", active);
    showReadme.setAttribute("aria-pressed", !active);
  }

  function select(next, manual = true) {
    if (manual) interacted = true;
    index = (next + available.length) % available.length;
    const image = available[index];
    const target = gallery.querySelector(".picture img");
    target.src = image.src;
    target.alt = image.alt;
    if (lightbox.open) {
      lightbox.querySelector("img").src = image.src;
      lightbox.querySelector("img").alt = image.alt;
    }
    for (const [n, thumb] of [...thumbs.children].entries()) thumb.setAttribute("aria-pressed", n === index);
    if (manual) thumbs.children[index].scrollIntoView({inline: "nearest", block: "nearest"});
  }

  function bind(container) {
    container.querySelector(".back").onclick = () => select(index - 1);
    container.querySelector(".forward").onclick = () => select(index + 1);
    container.onkeydown = event => {
      if (event.key === "ArrowLeft") select(index - 1);
      if (event.key === "ArrowRight") select(index + 1);
    };
    let start;
    container.ontouchstart = event => { start = event.touches[0].clientX; };
    container.ontouchend = event => {
      const dx = event.changedTouches[0].clientX - start;
      if (Math.abs(dx) > 60) select(index + (dx < 0 ? 1 : -1));
    };
  }

  showGallery.onclick = () => display(true);
  showReadme.onclick = () => { reading = true; display(false); };
  frame.onfocus = () => { reading = true; };
  bind(gallery);
  gallery.querySelector(".picture").onclick = () => {
    bind(lightbox);
    lightbox.querySelector(".exit").onclick = () => lightbox.close();
    lightbox.showModal();
    select(index);
  };
  // Load the gallery only for a preview opened by the reader.
  for (const [order, candidate] of images.entries()) {
    const image = new Image();
    image.dataset.order = order;
    image.referrerPolicy = "no-referrer";
    image.alt = candidate.alt;
    image.onload = () => {
      if (signal.aborted || image.naturalWidth < 300 || image.naturalHeight < 155) return;
      const selected = available[index];
      const position = available.filter(other => Number(other.dataset.order) < order).length;
      available.splice(position, 0, image);
      const button = document.createElement("button");
      button.setAttribute("aria-label", (zh ? "截图 " : "Screenshot ") + (order + 1));
      button.onclick = () => select(available.indexOf(image));
      button.append(image);
      thumbs.insertBefore(button, thumbs.children[position] || null);
      // Prefer a legible screenshot over an ultrawide banner on initial load.
      const keepSelection = selected && (interacted || performance.now() - opened > 1500);
      const preferred = available.findIndex(item => {
        const ratio = item.naturalWidth / item.naturalHeight;
        return ratio >= 0.65 && ratio <= 2.1;
      });
      select(keepSelection ? available.indexOf(selected) : Math.max(0, preferred), false);
      if (available.length === 1) {
        showGallery.hidden = false;
        if (!reading && performance.now() - opened < 2500) display(true);
      }
      gallery.classList.toggle("single", available.length === 1);
    };
    image.src = candidate.src;
  }
}
