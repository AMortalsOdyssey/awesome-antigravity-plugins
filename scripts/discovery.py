"""Catalog history, comparable weekly counts and bilingual reading lists."""

from collections import defaultdict
from datetime import date, timedelta
import json
import re
import subprocess

if __package__:
    from .catalog import BULLET_RE, TABLE_ROW_RE
else:
    from catalog import BULLET_RE, TABLE_ROW_RE


def added_dates(root, items):
    """Use the merge date on the default branch, ignoring subsequent moves."""
    result = subprocess.run(
        ["git", "log", "--first-parent", "--reverse", "--format=@%cs", "-p", "-U0", "--", "README.md"],
        cwd=root, capture_output=True, text=True, encoding="utf-8",
    )
    first = {}
    day = ""
    for line in result.stdout.splitlines():
        if line.startswith("@20"):
            day = line[1:]
        elif line.startswith("+"):
            if match := BULLET_RE.match(line[1:]):
                key = (match[4] or match[3]).rstrip("/").lower()
            elif match := TABLE_ROW_RE.match(line[1:]):
                key = match[2]
            else:
                continue
            first.setdefault(key, day)
    return {item.key: first[item.key] for item in items if item.key in first}


def record_history(path, stats, seed):
    """Keep one observation per UTC day. A retry replaces only that day's values."""
    history = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    history.setdefault(seed["date"], {repo: row[0] for repo, row in seed["repos"].items()})
    history[stats["date"]] = {repo: row[0] for repo, row in stats["repos"].items()}
    today = date.fromisoformat(stats["date"])
    dates = sorted(d for d in history if 0 <= (today - date.fromisoformat(d)).days < 31)
    if dates and max(history) <= dates[-1]:
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_suffix(".tmp")
        temp.write_text(json.dumps({d: history[d] for d in dates}, separators=(",", ":")), encoding="utf-8")
        temp.replace(path)
    return {date.fromisoformat(d): history[d] for d in dates}


def weekly(repo, today, history):
    start = history.get(today - timedelta(days=7), {}).get(repo)
    end = history.get(today, {}).get(repo)
    if start is None or end is None:
        return None
    delta = end - start
    return delta, 100 * delta / max(1, start)


def sparkline(repo, today, history):
    points = [(day, row[repo]) for day, row in history.items()
              if repo in row and 0 <= (today - day).days < 30]
    if len(points) < 2:
        return ""
    values = [count for _, count in points]
    low, high = min(values), max(values)
    first, last = points[0][0], points[-1][0]
    coords = []
    for day, count in points:
        y = 11 if high == low else 20 - (count - low) * 18 / (high - low)
        x = 87 * (day - first).days / (last - first).days
        coords.append(f"{x:.1f},{y:.1f}")
    label = f"{first} → {last}: {values[0]} → {values[-1]} Stars"
    return (f'<svg class="sparkline" viewBox="-1 0 89 22" role="img" aria-label="{label}">'
            f'<title>{label}</title><polyline points="{" ".join(coords)}"/></svg>')


def plugin_slug(entry):
    if entry.catalog_id:
        provider, _, name = entry.catalog_id.split("/")
        return f"{provider.split('-')[-1]}-{name}"
    return re.sub(r"[^a-z0-9]+", "-", entry.key.removeprefix("https://github.com/").removeprefix("https://")).strip("-")


def related_items(items):
    groups = defaultdict(list)
    types = {entry.key: set(entry.types) for entry in items}
    for entry in items:
        if entry.icon != "🔴":
            groups[entry.category].append(entry)
    result = {}
    for entry in items:
        candidates = [other for other in groups[entry.category] if other.key != entry.key
                      and (not entry.github_repo or other.github_repo != entry.github_repo)]
        candidates.sort(key=lambda other: (
            other.group == entry.group, len(types[entry.key] & types[other.key]),
            other.icon == entry.icon,
        ), reverse=True)
        result[entry.key] = [item.key for item in candidates[:3]]
    return result


def health(entry, stats, zh):
    repo = entry.github_repo
    if entry.icon == "🔴":
        return "等待复核" if zh else "Under review"
    if repo in stats.get("archived", []):
        return "已归档" if zh else "Archived"
    values = stats["repos"].get(repo)
    if not values or not values[2]:
        return "暂无数据" if zh else "Unknown"
    days = (date.fromisoformat(stats["date"]) - date.fromisoformat(values[2][:10])).days
    if days <= 30:
        return "30 天内有推送" if zh else "Pushed within 30 days"
    if days <= 180:
        return "半年内有推送" if zh else "Pushed within 6 months"
    return "超过半年无推送" if zh else "No push in 6+ months"


def collections(items, added, today):
    available = [item for item in items if item.icon != "🔴"]
    repos = {item.github_repo: item for item in available if item.github_repo}
    starter = ["bitq-m/agy-pin-projects", "bitq-m/agy-floating-hud", "unc1ear/agytaskchime",
               "lnpandy/agy-bookmarks", "dgj2019314686-cell/antigravity-prompt-search",
               "nkjdslcvanv/antigravity-codex-theme", "elviscjn-cjn/antigravity-context-viewer",
               "bitq-m/agy-postman", "zxj0302/scratchpad-plugin", "bitq-m/agy-voice-reader"]
    recent = sorted((item for item in available if item.key in added and
                     0 <= (today - date.fromisoformat(added[item.key])).days < 7),
                    key=lambda entry: added[entry.key], reverse=True)
    return {
        "essentials": ("spark", "Starter kit", "入门必备", "Pin projects, monitor quotas and pick up past conversations.",
                       "从固定项目、查看额度到找回历史对话。", [repos[name] for name in starter if name in repos]),
        "chinese": ("globe", "Chinese interfaces", "中文汉化", "Compare translations, injection methods and permission levels.",
                    "按汉化范围、注入方式和权限选择中文界面。",
                    [i for i in available if i.category == "Themes & languages" and
                     re.search(r"zh[-_](cn|tw)|chinese", i.tag + " " + i.name, re.I)]),
        "themes": ("palette", "Theme gallery", "主题画廊", "Explore palettes, fonts and light or dark modes.",
                   "从昼夜配色到字体搭配，看看哪款适合你的工作区。",
                   [i for i in available if i.group == "Themes & fonts"][:8]),
        "quotas": ("pulse", "Quota monitors", "额度监控工具", "Compare reset timers, desktop panels and CLI status lines.",
                   "对比重置倒计时、桌面悬浮窗和命令行状态栏。", [i for i in available if i.category == "Usage & quotas"]),
        "local": ("shield", "Local workflows", "本地优先", "Tools whose descriptions specify local processing or storage.",
                  "目录简介明确提到本地处理或存储的工具。",
                  [i for i in available if re.search(r"\blocal[- ](?:only|first|storage|database|offline)|\boffline\b|entirely local", i.plain, re.I)]),
        "macos": ("monitor", "Made for Mac", "Mac 工具箱", "Menu bar utilities, window controls and native panels.",
                  "菜单栏、窗口管理与原生面板。", [i for i in available if "macos" in i.tag.lower()]),
        "weekly": ("star", "This week", "每周新发现", "Projects added to the directory in the last seven days.",
                   "过去七天内首次收录的项目。", recent),
    }
