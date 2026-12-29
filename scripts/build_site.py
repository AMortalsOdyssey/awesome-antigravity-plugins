#!/usr/bin/env python3
"""Build the bilingual, pre-rendered plugin directory for GitHub Pages."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from functools import lru_cache
from datetime import date, datetime, timezone
import html
from itertools import zip_longest
import json
import math
import os
from pathlib import Path
import re
import shutil
from string import Template
from urllib.parse import quote
from zlib import crc32

if __package__:
    from . import discovery
    from .catalog import TIERS, TYPES, Plugin, github_slug, parse_catalog
else:
    import discovery
    from catalog import TIERS, TYPES, Plugin, github_slug, parse_catalog

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
SEED = json.loads(Path(__file__).with_name("repo_stats.json").read_text(encoding="utf-8"))
DEFAULT_SITE_URL = "https://bitq-m.github.io/awesome-antigravity-plugins"
DEFAULT_GSC_TOKEN = "plIzP1qcdC9gByMA6XJn_3CTPv7tRUS89Ame7vbInFQ"
REPO_URL = "https://github.com/biTQ-m/awesome-antigravity-plugins"
OG_IMAGE_URL = "https://opengraph.githubassets.com/1/biTQ-m/awesome-antigravity-plugins"

CATEGORIES = {
    "Desktop tools": ("desktop", "monitor"),
    "Themes & languages": ("themes", "palette"),
    "Usage & quotas": ("telemetry", "pulse"),
    "Chats & memory": ("memory", "list"),
    "Agent workflows": ("workflows", "users"),
    "Bridges & remote": ("bridges", "link"),
    "Developer tools": ("development", "code"),
    "Testing & security": ("quality", "shield"),
    "Cloud & data": ("cloud", "cloud"),
    "Automation": ("automation", "flow"),
    "Design & media": ("creative", "spark"),
    "Docs & research": ("research", "magnifier"),
    "Work & business": ("business", "store"),
    "Skills & plugins": ("skills", "layers"),
    "Accounts & setup": ("environment", "settings"),
}
# Numeric links used to refer to README positions. Freeze those IDs across moves.
LEGACY_LINKS = json.loads(Path(__file__).with_name("legacy_links.json").read_text(encoding="utf-8"))
ITEM_IDS = {key: f"item-{n}" for n, key in enumerate(LEGACY_LINKS["items"], 1)}
FEATURED = {
    "https://github.com/bitq-m/agy-floating-hud",
    "https://github.com/bitq-m/agy-pin-projects",
    "https://github.com/bitq-m/agy-postman",
}
ART = {
    "screen": "hud|monitor|telemetry|status|vitals",
    "folder": r"pinboard|bookmark|finder|workspace|project|\bfile",
    "speaker": "reader|audio|speech|podcast",
    "microphone": r"\bvoice|\bmic\b|dictat",
    "cat": "agy pet|mascot",
    "game": r"\bpet\b|game|simulator|android",
    "bell": "chime|notif|alert",
    "data": r"\bdb\b|database|memory|mongodb|sql|supabase|databricks",
    "key": "auth|account|login|credential|ssh",
    "shield": r"guard|shield|security|\breview|audit|sentry",
    "chart": "chart|dashboard|analytics|token|radar|metrics|graph|usage|quota|tracker",
    "mail": "mail|inbox",
    "chat": "telegram|chat|remote|messag|conversation|prompt",
    "cloud": "cloud|deploy|hosting|firebase|vercel",
    "palette": "theme|design|font|image|figma|canva|styling",
    "globe": r"locali[sz]|language|translat|\brtl\b|\bcn\b|chinese|zh-|\bmaps",
    "bolt": "fast|speed|power|automat|workflow|latency",
    "window": "studio|preview|web|sidecar|browser|panel|editor|terminal|dock",
    "book": r"docs?\b|knowledge|note|research|handbook|session|literature",
    "tool": "tool|forge|workbench|harness|sdk|kit|debug",
    "gear": "config|switch|setup|environment|manager",
    "alien": "atom|swarm|agent|bot|assistant",
    "spark": "skill|gemini|extension",
}


def plugin_art(entry: Plugin) -> str:
    for text in (entry.name, entry.tag, entry.plain):
        for symbol, pattern in ART.items():
            if re.search(pattern, text, re.I):
                return symbol
    return "box"


def icon(symbol: str) -> str:
    return f'<svg class="icon" aria-hidden="true"><use href="#{symbol}"/></svg>'


def inline_markdown(text: str) -> str:
    escaped = html.escape(text)
    escaped = re.sub(r"`([^`]+)`", r"<code>\1</code>", escaped)
    escaped = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", escaped)
    return re.sub(r"\[([^]]+)\]\((https?://[^)<]+)\)", r'<a href="\2" target="_blank" rel="noopener">\1</a>', escaped)


def item_id(entry: Plugin) -> str:
    return ITEM_IDS.get(entry.key) or "plugin-" + quote(entry.key.removeprefix("https://github.com/"))


def group_key(heading: str) -> str:
    return re.sub("-+", "-", github_slug(heading))


def browse_order(items: list[Plugin]) -> list[Plugin]:
    """Show each category in turn, keeping README order within each one."""
    by_category = defaultdict(list)
    for item in items:
        by_category[item.category].append(item)
    rows = zip_longest(*by_category.values())
    return [item for row in rows for item in row if item is not None]


class Directory:
    def __init__(self, languages, out_dir, stats, site_url, token):
        self.languages = languages
        self.out = out_dir
        self.stats = stats
        self.day = date.fromisoformat(stats["date"])
        self.base = site_url
        self.token = token
        self.cached = {f"{p.parent.name}/{p.stem}" for p in (out_dir / "readmes").glob("*/*.json")}
        self.previews = {f"{p.parent.name}/{p.stem}": p.read_text(encoding="utf-8")
                         for p in (out_dir / "assets/previews").glob("*/*.json")}
        english = list(languages[False].values())
        self.added = discovery.added_dates(ROOT, english)
        self.related = discovery.related_items(english)
        self.collections = discovery.collections(english, self.added, datetime.now(timezone.utc).date())
        self.history = discovery.record_history(out_dir / "assets/star-history.json", stats, SEED)
        self.paths = {entry.key: "plugins/" + discovery.plugin_slug(entry) + "/" for entry in english}
        if len(set(self.paths.values())) != len(self.paths):
            raise ValueError("Duplicate plugin page slug")


def repo_metrics(repo: str, zh: bool, directory: Directory) -> tuple[str, str]:
    if repo not in directory.stats["repos"]:
        return "", ""
    stars, forks, pushed_at = directory.stats["repos"][repo]
    attributes = f'data-stars="{stars}"'
    label = f'{icon("star")}{stars:,}'
    metrics = f'<span class="stars" title="GitHub Stars">{label}</span>'
    if pushed_at:
        pushed = date.fromisoformat(pushed_at[:10])
        days = max(0, (directory.day - pushed).days)
        heat = round(10 * math.log2(1 + stars + 2 * forks) / (1 + days / 30))
        attributes += f' data-hot="{heat}" data-forks="{forks:,}" data-pushed="{pushed}"'
        attributes += f' data-updated="{int(datetime.fromisoformat(pushed_at).timestamp())}"'
        title = f"热度 · {forks:,} 次 Fork · 最近推送 {pushed}" if zh else f"Heat · {forks:,} forks · Last push {pushed}"
        metrics += f'<span class="hot" title="{title}">{icon("flame")}{heat}</span>'
    growth = discovery.weekly(repo, directory.day, directory.history)
    if growth:
        delta, rate = growth
        attributes += f' data-trending="{delta}" data-rising="{rate:.4f}"'
    return attributes, metrics


def render_card(entry: Plugin, other: Plugin, zh: bool, directory: Directory, standalone=False) -> str:
    english = other if zh else entry
    category, _ = CATEGORIES[english.category]
    group = group_key(english.group)
    source = "marketplace" if entry.catalog_id else "community"
    anchor = html.escape(item_id(entry))
    tier, tier_en, tier_zh = TIERS[entry.icon]
    title = html.escape(entry.name.split(" (`")[0])
    author = html.escape(entry.author)
    repo = english.github_repo
    attributes, metrics = repo_metrics(repo, zh, directory)
    added = directory.added.get(entry.key, "")
    status = discovery.health(english, directory.stats, zh)
    slug = discovery.plugin_slug(english)
    heading = f'<h3><a class="details" href="./{directory.paths[entry.key]}">{title}</a></h3>'
    if standalone:
        heading = f"<h1>{title}</h1>"
    if repo in directory.cached:
        attributes += " data-cached"
    if repo in directory.previews and tier != "alert":
        attributes += f' data-previews="{html.escape(directory.previews[repo])}"'
    art = plugin_art(english)
    tags = [tag for tag in re.split(r"\s*[·+]\s*", entry.tag) if tag]
    if entry.catalog_id:
        tags = ["应用市场" if zh else "Marketplace"]
    chips = "".join(f"<span>{html.escape(tag)}</span>" for tag in tags)
    if len(tags) > 1:
        remaining = html.escape(", ".join(tags[1:]))
        chips += f'<span class="more-tags" title="{remaining}">+{len(tags) - 1}</span>'
    terms = " ".join([entry.key, entry.url, entry.extra_ids, other.extra_ids, entry.name, other.name,
                      entry.category, other.category, entry.group, other.group, entry.tag, other.tag,
                      entry.plain, other.plain, entry.author, tier_en, tier_zh,
                      "Marketplace 应用市场" if entry.catalog_id else "Community 社区插件"])
    copy_value = entry.catalog_id or entry.url
    copy_label = "复制链接" if zh else "Copy link"
    if entry.catalog_id:
        copy_label = "复制市场 ID" if zh else "Copy catalog ID"
    elif re.fullmatch(r"https://github\.com/[\w.-]+/[\w.-]+/?", entry.repo):
        copy_value = f"git clone {entry.repo.rstrip('/').removesuffix('.git')}.git"
        copy_label = "复制克隆命令" if zh else "Copy clone command"
    actions = ""
    if tier != "alert":
        actions = (
            f'<button class="copy enhanced" data-copy="{html.escape(copy_value)}" '
            f'title="{copy_label}" aria-label="{copy_label}">{icon("copy")}</button>'
        )
    if entry.url:
        link_label = ("仓库" if zh else "Repo") if entry.url == entry.repo else ("官网" if zh else "Website")
        actions += f'<a href="{html.escape(entry.url)}" target="_blank" rel="noopener">{link_label}{icon("arrow")}</a>'
    else:
        actions += f'<a href="#quickstart-window">{"安装指南" if zh else "Install"}{icon("arrow")}</a>'
    extra_link = ""
    if entry.repo and entry.repo != entry.url:
        extra_link = f'<a href="{html.escape(entry.repo)}" target="_blank" rel="noopener">GitHub ↗</a>'
    context = " / ".join(stripped.replace("`", "") for stripped in (entry.category, entry.group) if stripped)
    bookmark = "收藏" if zh else "Save"
    guide = "../../" if standalone else ""
    if standalone:
        actions = actions.replace('href="#quickstart-window"', 'href="../../#quickstart-window"')
    trend = discovery.sparkline(repo, directory.day, directory.history)
    compare = "加入对比" if zh else "Compare"
    compare_button = (f'<button class="compare-toggle enhanced" aria-pressed="false" '
                      f'aria-label="{compare} {title}" title="{compare}">{icon("compare")}</button>')
    if standalone:
        compare_button = ""
    topic = f'<button class="topic enhanced" title="{html.escape(context)}">{html.escape(entry.group)}</button>'
    if standalone:
        topic = f'<a class="topic" href="../../?category={category}&amp;group={group}#finder-window">{html.escape(entry.group)}</a>'
    return f"""
    <article class="card" data-slug="{slug}" data-added="{added}" data-health="{status}" id="{anchor}" data-key="{html.escape(entry.key)}" data-category="{category}"
      data-group="{group}" data-source="{source}" data-repo="{html.escape(repo)}" {attributes}
      data-tier="{tier}" data-types="{' '.join(english.types)}" data-search="{html.escape(terms.lower())}"
      {'data-featured' if entry.key in FEATURED else ''}>
      <div class="card-head">
        <span class="pixel pixel-{art}" aria-hidden="true"></span>
        <div>{heading}
          <div class="metadata"><span class="author" title="{author}">{author}</span>{metrics}</div>
        </div>
        <button class="save enhanced" aria-pressed="false" aria-label="{bookmark} {title}" title="{bookmark}">{icon("bookmark")}</button>
      </div>
      <div class="context">{html.escape(context)}</div>
      <p class="description">{inline_markdown(entry.description)}</p>
      <div class="tags">{topic}{chips}</div>
      <div class="trend">{trend}<span></span></div>
      <div class="reference"><code>{html.escape(copy_value) if tier != "alert" else ""}</code> {html.escape(entry.extra_ids)} {extra_link}</div>
      <div class="card-bottom">
        <a class="tier" href="{guide}#security-banner">{icon('alert' if tier == 'alert' else 'shield')}{tier_zh if zh else tier_en}</a>
        {compare_button}{actions}
      </div>
    </article>"""


def analytics_tag() -> str:
    measurement_id = os.environ.get("GA_MEASUREMENT_ID", "").strip()
    if not re.fullmatch(r"G-[A-Z0-9]+", measurement_id):
        return ""
    return f"""<script>
    if (location.origin === new URL(document.querySelector('link[rel="canonical"]').href).origin) {{
      window.dataLayer = window.dataLayer || [];
      function gtag() {{ window.dataLayer.push(arguments); }}
      gtag("js", new Date());
      gtag("config", "{measurement_id}", {{page_location: location.origin + location.pathname}});
      const tag = document.createElement("script");
      tag.src = "https://www.googletagmanager.com/gtag/js?id={measurement_id}";
      document.head.append(tag);
    }}
  </script>"""


@lru_cache
def template(name, zh):
    source = (SITE / name).read_text(encoding="utf-8")
    localized = re.sub(r"\{\{([^|{}]+)\|([^{}]+)}}", lambda match: match[2 if zh else 1], source)
    return Template(localized)


@lru_cache
def version(name):
    return crc32((SITE / name).read_bytes())


def layout(directory, zh, path, title, description, schema, content, image=OG_IMAGE_URL):
    home = "../" * path.count("/") or "./"
    prefix = home + ("../" if zh else "")
    language = prefix + ("" if zh else "zh/") + path
    canonical = directory.base + ("/zh/" if zh else "/") + path
    scripts = ["shared.js", "readme.js"]
    scripts.extend(["search.js", "directory.js"] if not path else ["page.js"])
    return template("layout.html", zh).substitute(
        lang="zh-CN" if zh else "en", title=html.escape(title), description=html.escape(description),
        canonical=html.escape(canonical), verification=html.escape(directory.token), schema=schema,
        home=home, language=language, analytics=analytics_tag(), repo=REPO_URL,
        locale="zh_CN" if zh else "en_US", image=html.escape(image), prefix=prefix,
        base=html.escape(directory.base), path=path, content=content,
        directory_class="" if path.startswith("collections/") else "current",
        collections_class="current" if path.startswith("collections/") else "",
        css_version=version("directory.css"), discover_version=version("discover.css"),
        scripts="\n  ".join(f'<script defer src="{prefix}assets/{name}?v={version(name)}"></script>' for name in scripts),
        icons=(SITE / "icons.svg").read_text(encoding="utf-8"),
    )


def render_page(directory: Directory, lang: str, iso_date: str) -> str:
    zh = lang == "zh-CN"
    site_url = directory.base
    items = list(directory.languages[zh].values())
    translations = list(directory.languages[not zh].values())
    page_url = site_url + ("/zh/" if zh else "/")
    total = len(items)
    market_count = sum(bool(item.catalog_id) for item in items)
    title = "Awesome Antigravity Plugins — " + ("Google Antigravity 插件目录" if zh else "Google Antigravity Plugin Directory")
    description = (
        f"搜索 {total} 款 Google Antigravity 插件，按分类、功能和权限等级浏览社区插件与应用市场扩展。"
        if zh else f"Search {total} Google Antigravity plugins by category, capability and trust level, including UI Sidecars, MCP apps, HUDs, skills and Marketplace extensions."
    )
    schema = build_json_ld(lang=lang, page_url=page_url, site_url=site_url, title=title,
                           description=description, items=items, iso_date=iso_date)
    english = translations if zh else items
    counts = Counter(entry.category for entry in english)
    navigation = []
    group_buttons = []
    links = {slug: [key] for slug, key in LEGACY_LINKS["categories"].items()}
    labels = {}
    groups = {}
    chinese = items if zh else translations
    for en, cn in zip(english, chinese, strict=True):
        labels[en.category] = cn.category
        groups[en.category, en.group] = cn.group
    for heading, translation in labels.items():
        key, symbol = CATEGORIES[heading]
        label = translation if zh else heading
        links[github_slug(heading)] = links[github_slug(translation)] = [key]
        navigation.append(
            f'<button data-category="{key}">{icon(symbol)}<span>{html.escape(label)}</span><small>{counts[heading]}</small></button>'
        )
    for (heading, subgroup), translation in groups.items():
        parent, _ = CATEGORIES[heading]
        group = group_key(subgroup)
        label = translation if zh else subgroup
        links[github_slug(subgroup)] = links[github_slug(translation)] = [parent, group]
        group_buttons.append(
            f'<button data-parent="{parent}" data-group="{group}" hidden>{html.escape(label)} <small></small></button>'
        )
    types = "".join(f'<option value="{key}">{html.escape(chinese if zh else label)}</option>'
                    for key, (label, chinese, _) in TYPES.items())
    tiers = "".join(f'<option value="{key}">{chinese if zh else label}</option>' for key, label, chinese in TIERS.values())
    cards = "".join(
        render_card(entry, other, zh, directory)
        for entry, other in zip(items, translations, strict=True)
    )
    content = template("index.html", zh).substitute(
        repo=REPO_URL, total=total, marketplace=market_count, community=total - market_count, stats_date=directory.day,
        featured=sum(entry.key in FEATURED for entry in items), categories="\n".join(navigation),
        groups="\n".join(group_buttons), category_links=json.dumps(links, ensure_ascii=False),
        types=types, tiers=tiers, cards=cards,
    )
    return layout(directory, zh, "", title, description, schema, content)


def build_json_ld(
    *,
    lang: str,
    page_url: str,
    site_url: str,
    title: str,
    description: str,
    items: list[Plugin],
    iso_date: str,
) -> str:
    is_zh = lang == "zh-CN"
    faq_entities = (
        [
            {
                "@type": "Question",
                "name": "什么是 Google Antigravity 插件（plugin.json）？",
                "acceptedAnswer": {
                    "@type": "Answer",
                    "text": "Google Antigravity 插件是基于 plugin.json 的模块化扩展包，可组合右侧辅助栏 UI Sidecar、交互式 MCP App（ui://）、Skills 技能（SKILL.md）、MCP 服务、Hooks 钩子、Rules 规则与 Subagents 子代理，支持在 Antigravity 2.0 桌面端与 agy CLI 一键启停。",
                },
            },
            {
                "@type": "Question",
                "name": "如何安装社区开源的 Antigravity 插件与 UI Sidecar？",
                "acceptedAnswer": {
                    "@type": "Answer",
                    "text": "官方与伙伴插件可在 Antigravity 2.0 的 Customizations -> Plugins 搜索 Catalog ID 一键安装；社区开源插件可克隆至 ~/.gemini/config/plugins/<插件目录>/ 或项目级 .agents/plugins/<插件目录>/，或执行仓库自带的 ./install.sh 并通过 agy plugin enable 启用。",
                },
            },
            {
                "@type": "Question",
                "name": "Awesome Antigravity Plugins 如何保障收录插件的安全性？",
                "acceptedAnswer": {
                    "@type": "Answer",
                    "text": "本目录实施五级权限边界标注（官方认证、标准沙箱、扩展桥接、客户端补丁、巡检告警），每小时对新提交 PR 执行 S000–S005 自动预审，并每天对全部入库仓库执行 A001–A008 增量代码静态安全扫描（覆盖 hooks.json、mcp_config.json、install.sh、rules 与 SKILL.md）。",
                },
            },
        ]
        if is_zh
        else [
            {
                "@type": "Question",
                "name": "What is a Google Antigravity Plugin (plugin.json)?",
                "acceptedAnswer": {
                    "@type": "Answer",
                    "text": "In Google Antigravity (agy CLI and Antigravity 2.0 Desktop/IDE), a plugin is a namespaced bundle defined by plugin.json that combines Auxiliary Pane UI Sidecars, interactive MCP Apps (ui://), Skills (SKILL.md), MCP Servers, Lifecycle Hooks, Rules (AGENTS.md), and Subagents.",
                },
            },
            {
                "@type": "Question",
                "name": "How do I install Google Antigravity community plugins and Marketplace extensions?",
                "acceptedAnswer": {
                    "@type": "Answer",
                    "text": "Marketplace plugins install in one click via Customizations -> Plugins using their Catalog ID. Community open-source plugins can be cloned or symlinked into ~/.gemini/config/plugins/<plugin-dir>/ or .agents/plugins/<plugin-dir>/ (or installed via ./install.sh) and toggled live with agy plugin enable.",
                },
            },
            {
                "@type": "Question",
                "name": "How are plugins in Awesome Antigravity Plugins security-audited?",
                "acceptedAnswer": {
                    "@type": "Answer",
                    "text": "Every entry is labeled with a 5-tier permission scope (Official Verified, Standard Sandboxed, Extended Bridge, Client Patcher, or Audit Alert), triaged hourly on Pull Requests (S000-S005), and scanned daily (A001-A008) across hooks.json, mcp_config.json, install scripts, rules, and SKILL.md for RCE, obfuscation, credential reads, and prompt injection.",
                },
            },
        ]
    )

    list_elements = []
    for pos, it in enumerate(items, start=1):
        entry_url = f"{page_url}plugins/{discovery.plugin_slug(it)}/"
        list_elements.append(
            {
                "@type": "ListItem",
                "position": pos,
                "item": {
                    "@type": "SoftwareApplication",
                    "name": it.name.replace("`", ""),
                    "applicationCategory": "DeveloperApplication",
                    "url": entry_url,
                    "description": it.plain,
                },
            }
        )

    graph = {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "WebSite",
                "@id": f"{site_url}/#website",
                "name": "Awesome Antigravity Plugins",
                "alternateName": ["Google Antigravity Plugins Directory", "Antigravity 插件精选目录"],
                "url": f"{site_url}/",
                "inLanguage": ["en", "zh-CN"],
                "potentialAction": {
                    "@type": "SearchAction",
                    "target": f"{page_url}?q={{search_term_string}}",
                    "query-input": "required name=search_term_string",
                },
            },
            {
                "@type": "CollectionPage",
                "@id": f"{page_url}#collection",
                "name": title,
                "description": description,
                "url": page_url,
                "inLanguage": lang,
                "dateModified": iso_date,
                "isPartOf": {"@id": f"{site_url}/#website"},
                "sameAs": [REPO_URL],
                "about": {
                    "@type": "SoftwareApplication",
                    "name": "Google Antigravity",
                    "applicationCategory": "DeveloperApplication",
                },
                "mainEntity": {
                    "@type": "ItemList",
                    "name": title,
                    "numberOfItems": len(items),
                    "itemListOrder": "https://schema.org/ItemListUnordered",
                    "itemListElement": list_elements,
                },
            },
            {
                "@type": "FAQPage",
                "@id": f"{page_url}#faq",
                "mainEntity": faq_entities,
            },
        ],
    }
    return json.dumps(graph, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")


def plugin_name(entry):
    return entry.name.split(" (`")[0]


def listing(directory, zh, keys, gallery=False):
    links = []
    for key in keys:
        item = directory.languages[zh][key]
        en = directory.languages[False][key]
        tier, label, translation = TIERS[item.icon]
        preview = ""
        if gallery:
            images = json.loads(directory.previews.get(en.github_repo, "{}"))
            asset = ""
            if images:
                asset = "previews/" + next(iter(images.values()))
            elif directory.covers:
                asset = "covers/" + discovery.plugin_slug(en) + ".jpg"
            if asset:
                prefix = "../../../" if zh else "../../"
                preview = f'<img class="sample" loading="lazy" alt="" src="{prefix}assets/{html.escape(asset)}">'
        links.append(f"""
        <a class="listing" href="../../{directory.paths[key]}" data-tier="{tier}">
          {preview}
          <span class="pixel pixel-{plugin_art(en)}"></span>
          <div><h3>{html.escape(plugin_name(item))}</h3><small>{html.escape(item.author)}</small></div>
          <p>{html.escape(item.plain)}</p>
          <span class="tier">{icon("shield")}{translation if zh else label}</span>{icon("arrow")}
        </a>""")
    if not links:
        return "<p>" + ("本周暂无新收录。" if zh else "No new listings this week.") + "</p>"
    return '<div class="listings">' + "".join(links) + "</div>"


def plugin_content(directory, zh, item):
    en = directory.languages[False][item.key]
    other = directory.languages[not zh][item.key]
    card = render_card(item, other, zh, directory, standalone=True)
    metrics = directory.stats["repos"].get(en.github_repo)
    facts = [("首次收录" if zh else "Listed", directory.added.get(item.key, "—"))]
    if en.github_repo:
        facts.append(("维护状态" if zh else "Maintenance", discovery.health(en, directory.stats, zh)))
    if metrics:
        facts.extend([("Forks", f"{metrics[1]:,}"), ("最近推送" if zh else "Last push", (metrics[2] or "—")[:10])])
        growth = discovery.weekly(en.github_repo, directory.day, directory.history)
        if growth:
            facts.append(("近 7 天 Star" if zh else "7-day stars", f"{growth[0]:+d}"))
    facts_html = "".join(f"<div><dt>{key}</dt><dd>{value}</dd></div>" for key, value in facts)
    related = listing(directory, zh, directory.related[item.key])
    category = CATEGORIES[en.category][0]
    return template("plugin.html", zh).substitute(
        card=card, category=category, label=html.escape(item.category), facts=facts_html,
        related=related, help=icon("book"), site=REPO_URL,
    )


def write_pages(directory, zh, root):
    base = directory.base + ("/zh/" if zh else "/")
    languages = directory.languages
    covers = directory.out / "assets" / "covers"
    if directory.covers:
        covers.mkdir(parents=True, exist_ok=True)

    def save(path, title, description, data, content, cover_name, cover_title, subtitle, fallback=OG_IMAGE_URL):
        url = base + path
        data.update({"@context": "https://schema.org", "name": title, "description": description, "url": url})
        image = fallback
        if directory.covers:
            name = cover_name + ".jpg"
            if not zh:
                directory.covers.render(covers / name, cover_title, subtitle)
            image = directory.base + "/assets/covers/" + name
        data["image"] = image
        schema = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
        page = layout(directory, zh, path, title + " · Awesome Antigravity", description, schema, content, image)
        (root / path).mkdir(parents=True, exist_ok=True)
        (root / path / "index.html").write_text(page, encoding="utf-8")

    for key, item in languages[zh].items():
        en = languages[False][key]
        data = {"@type": "SoftwareApplication", "applicationCategory": "DeveloperApplication",
                "author": {"@type": "Organization", "name": item.author}}
        if item.url:
            data["sameAs"] = item.url
        if en.github_repo in directory.previews:
            files = json.loads(directory.previews[en.github_repo]).values()
            data["screenshot"] = [directory.base + "/assets/previews/" + file for file in files]
        cover = f"https://opengraph.githubassets.com/1/{en.github_repo}" if en.github_repo else OG_IMAGE_URL
        save(directory.paths[key], plugin_name(item), item.plain, data, plugin_content(directory, zh, item),
             discovery.plugin_slug(en), plugin_name(en), en.category, cover)

    sections = []
    for slug, (symbol, title, cn, summary, cn_summary, picks) in directory.collections.items():
        name, description = (cn, cn_summary) if zh else (title, summary)
        sections.append(f'<a class="collection" href="./{slug}/">{icon(symbol)}<h2>{name}</h2>'
                        f'<p>{description}</p><small>{len(picks)} {"款插件" if zh else "plugins"} →</small></a>')
        path = "collections/" + slug + "/"
        data = {"@type": "ItemList", "itemListElement": [
            {"@type": "ListItem", "position": n, "url": base + directory.paths[item.key]}
            for n, item in enumerate(picks, 1)
        ]}
        content = template("collection.html", zh).substitute(
            back="../", back_label="专题合集" if zh else "Collections", name=name,
            description=description, items=listing(directory, zh, [item.key for item in picks], gallery=slug == "themes"),
        )
        save(path, name, description, data, content, "collection-" + slug, title, "Plugin collections")
    name = "专题合集" if zh else "Plugin collections"
    description = "按使用场景挑选插件，每周查看新收录。" if zh else "Browse by task or catch up on the latest additions."
    content = template("collection.html", zh).substitute(
        back="../", back_label="插件目录" if zh else "Directory", name=name,
        description=description, items='<div class="collection-grid">' + "".join(sections) + "</div>",
    )
    save("collections/", name, description, {"@type": "CollectionPage"}, content,
         "collections", "Plugin collections", "Awesome Antigravity")


def build_sitemap(site_url: str, iso_date: str, paths) -> str:
    lines = ['<?xml version="1.0" encoding="UTF-8"?>',
             '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">']
    for path in paths:
        en = html.escape(f"{site_url}/{path}")
        zh = html.escape(f"{site_url}/zh/{path}")
        for url in (en, zh):
            lines.append(f'<url><loc>{url}</loc><lastmod>{iso_date}</lastmod>'
                         f'<xhtml:link rel="alternate" hreflang="en" href="{en}"/>'
                         f'<xhtml:link rel="alternate" hreflang="zh-CN" href="{zh}"/>'
                         f'<xhtml:link rel="alternate" hreflang="x-default" href="{en}"/></url>')
    return "\n".join(lines + ["</urlset>"])


def build_llms_txt(site_url: str, items: list[Plugin]) -> str:
    lines = [
        "# Awesome Antigravity Plugins",
        "",
        f"> Curated, security-audited bilingual directory of {len(items)}+ open-source plugins, UI Sidecars, interactive MCP Apps, macOS/Desktop HUDs, CLI statuslines, SKILL.md suites, and official Marketplace extensions for Google Antigravity (`agy` CLI & Antigravity 2.0 Desktop/IDE).",
        "",
        f"- Canonical Repository: {REPO_URL}",
        f"- Security Policy & 5-Tier Trust Spec (S000-S005 / A001-A008): {REPO_URL}/blob/main/SECURITY.md",
        f"- Web Directory (English): {site_url}/",
        f"- Web Directory (简体中文): {site_url}/zh/",
        f"- English Markdown Source: {REPO_URL}/blob/main/README.md",
        f"- Chinese Markdown Source: {REPO_URL}/blob/main/README_CN.md",
        "",
        "## Plugin directory",
    ]
    for item in items:
        target = f"{site_url}/plugins/{discovery.plugin_slug(item)}/"
        lines.append(f"- [{item.name}]({target}) ({TIERS[item.icon][1]}) {item.catalog_id} {item.plain}")
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description="Build the bilingual plugin directory for GitHub Pages")
    parser.add_argument("--out", default=str(ROOT / "dist"), help="Output directory (default: dist)")
    parser.add_argument(
        "--site-url",
        default=os.environ.get("SITE_URL", DEFAULT_SITE_URL),
        help="Public base URL without trailing slash",
    )
    parser.add_argument(
        "--google-site-verification",
        default=os.environ.get("GOOGLE_SITE_VERIFICATION", DEFAULT_GSC_TOKEN).strip() or DEFAULT_GSC_TOKEN,
        help="Google Search Console verification token",
    )
    parser.add_argument("--stats", type=Path, help="Current GitHub snapshot (defaults to bundled data)")
    parser.add_argument("--covers", action="store_true", help="Generate social preview JPEGs with Pillow")
    args = parser.parse_args()

    site_url = args.site_url.rstrip("/")
    out_dir = Path(args.out).resolve()
    iso_date = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    en_items = browse_order(parse_catalog(ROOT / "README.md"))
    zh_items = browse_order(parse_catalog(ROOT / "README_CN.md"))
    if not en_items or [(entry.key, entry.icon) for entry in en_items] != [(entry.key, entry.icon) for entry in zh_items]:
        parser.error("Catalogs are empty or out of sync. Run python3 scripts/validate.py for details.")

    stats = json.loads(args.stats.read_text(encoding="utf-8")) if args.stats and args.stats.exists() else SEED
    languages = {False: {item.key: item for item in en_items}, True: {item.key: item for item in zh_items}}
    directory = Directory(languages, out_dir, stats, site_url, args.google_site_verification)
    directory.covers = None
    if args.covers:
        if __package__:
            from . import covers
        else:
            import covers
        directory.covers = covers
    for zh in (False, True):
        root = out_dir / "zh" if zh else out_dir
        root.mkdir(parents=True, exist_ok=True)
        home = render_page(directory, "zh-CN" if zh else "en", iso_date)
        (root / "index.html").write_text(home, encoding="utf-8")
        write_pages(directory, zh, root)
    paths = ["", *directory.paths.values(), "collections/", *(f"collections/{s}/" for s in directory.collections)]
    (out_dir / "sitemap.xml").write_text(build_sitemap(site_url, iso_date, paths), encoding="utf-8")
    (out_dir / "robots.txt").write_text(
        f"User-agent: *\nAllow: /\n\nSitemap: {site_url}/sitemap.xml\n",
        encoding="utf-8",
    )
    (out_dir / "llms.txt").write_text(build_llms_txt(site_url, en_items), encoding="utf-8")
    shutil.copy2(SITE / "favicon.svg", out_dir / "favicon.svg")
    (out_dir / ".nojekyll").write_text("", encoding="utf-8")

    shutil.copy2(ROOT / "assets" / "banner.svg", out_dir / "assets" / "banner.svg")
    for asset in ("directory.css", "discover.css", "directory.js", "shared.js", "readme.js", "search.js",
                  "page.js", "sky.webp", "plugins.png", "geist-latin.woff2", "geist-LICENSE.txt"):
        shutil.copy2(SITE / asset, out_dir / "assets" / asset)
    for gfile in (ROOT / "assets").glob("google*.html"):
        shutil.copy2(gfile, out_dir / gfile.name)

    print(
        f"Built plugin directory in {out_dir}: EN={len(en_items)} entries, "
        f"ZH={len(zh_items)} entries, sitemap.xml + robots.txt + llms.txt ready ({site_url}/)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
