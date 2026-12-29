"""Refresh the public repository snapshot used by offline and Pages builds."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess

if __package__:
    from .catalog import parse_catalog
else:
    from catalog import parse_catalog

ROOT = Path(__file__).resolve().parent.parent
SNAPSHOT = ROOT / "scripts" / "repo_stats.json"


def fetch_batch(repos):
    fields = []
    for index, repo in enumerate(repos):
        owner, name = repo.split("/")
        fields.append(
            f'r{index}:repository(owner:"{owner}",name:"{name}")'
            '{isPrivate isArchived stargazerCount forkCount pushedAt}'
        )
    query = "query {" + " ".join(fields) + "}"
    # Missing or renamed repositories may leave usable partial GraphQL data.
    result = subprocess.run(
        ["gh", "api", "graphql", "-f", f"query={query}"],
        capture_output=True, text=True, timeout=45,
    )
    data = json.loads(result.stdout).get("data")
    if not data:
        raise ValueError("GitHub returned no repository data")
    for index, repo in enumerate(repos):
        row = data.get(f"r{index}")
        if row and not row["isPrivate"]:
            yield repo, row


def cache_readme(repo: str, directory: Path) -> bool:
    try:
        result = subprocess.run(
            ["gh", "api", "-H", "Accept: application/vnd.github.html+json", f"repos/{repo}/readme"],
            capture_output=True, text=True, timeout=20,
        )
    except subprocess.TimeoutExpired:
        return False
    if result.returncode or not result.stdout.strip():
        return False
    # Serve third-party markup only as data, never as a same-origin HTML page.
    path = directory / f"{repo}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(result.stdout, ensure_ascii=False), encoding="utf-8")
    temporary.replace(path)
    return True


def cache_readmes(repos, directory):
    cached = 0
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = pool.map(cache_readme, sorted(repos), [directory] * len(repos))
        for count, success in enumerate(results, 1):
            cached += success
            if count % 50 == 0 or count == len(repos):
                print(f"Cached {cached} READMEs after {count}/{len(repos)} requests", flush=True)
    return cached


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--readmes", type=Path, help="Also cache rendered READMEs in this directory")
    parser.add_argument("--output", type=Path, default=SNAPSHOT)
    args = parser.parse_args()
    items = parse_catalog(ROOT / "README.md")
    repos = sorted({item.github_repo for item in items if item.github_repo})
    stats = {}
    for start in range(0, len(repos), 30):
        batch = repos[start:start + 30]
        stats.update(fetch_batch(batch))
        print(f"Read {start + len(batch)}/{len(repos)} repositories", flush=True)
    if not stats:
        raise ValueError("No public repository statistics found")
    today = datetime.now(timezone.utc).date().isoformat()
    data = {
        "date": today,
        "archived": [repo for repo, row in stats.items() if row["isArchived"]],
        "repos": {repo: [row["stargazerCount"], row["forkCount"], row["pushedAt"]] for repo, row in stats.items()},
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    temporary = args.output.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(args.output)
    print(f"Saved statistics for {len(stats)} public repositories")
    if args.readmes:
        eligible = {item.github_repo for item in items if item.icon != "🔴"} & stats.keys()
        cache_readmes(eligible, args.readmes)


if __name__ == "__main__":
    main()
