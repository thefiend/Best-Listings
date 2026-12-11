#!/usr/bin/env python3
import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REDIRECTS = ROOT / 'lib' / 'consolidation-redirects.json'
LINK_GLOBS = ['content/**/*.mdx', 'app/**/*.tsx', 'components/**/*.tsx', 'lib/**/*.ts']


def frontmatter(text: str, key: str) -> str | None:
    m = re.search(rf'^{key}:\s*"?([^"\n]+?)"?\s*$', text, re.M)
    return m.group(1) if m else None


def index_articles() -> dict[str, Path]:
    found = {}
    for f in (ROOT / 'content' / 'reviews').glob('*/*.mdx'):
        t = f.read_text()
        found[f"/{frontmatter(t, 'category')}/{frontmatter(t, 'slug')}"] = f
    return found


def load_redirects() -> list[dict]:
    return json.loads(REDIRECTS.read_text()) if REDIRECTS.exists() else []


def add_redirect(redirects: list[dict], source: str, destination: str) -> None:
    for r in redirects:
        if r['destination'] == source:
            r['destination'] = destination
    for src in (source, f'{source}-2026'):
        redirects[:] = [r for r in redirects if r['source'] != src]
        redirects.append({'source': src, 'destination': destination, 'permanent': True})


def rewrite_links(source: str, destination: str, keep_fragment: bool) -> list[str]:
    pattern = re.compile(r'(?<=["(])((?:https://www\.bestthingreview\.com)?)' + re.escape(source) + r'(?:-2026)?(#[^")\s]*)?(?=[")\s])')

    def repl(m):
        fragment = (m.group(2) or '') if keep_fragment else ''
        return m.group(1) + destination + fragment

    changed = []
    for g in LINK_GLOBS:
        for f in ROOT.glob(g):
            t = f.read_text()
            new = pattern.sub(repl, t)
            if new != t:
                f.write_text(new)
                changed.append(str(f.relative_to(ROOT)))
    return changed


def merge(source: str, destination: str, articles: dict[str, Path], redirects: list[dict], dry: bool) -> None:
    if destination not in articles:
        print(f'skip {source}: destination {destination} has no article')
        return
    print(f'merge {source} -> {destination}' + ('' if source in articles else ' (already removed)'))
    if dry:
        return
    if source in articles:
        articles[source].unlink()
    add_redirect(redirects, source, destination)
    for f in rewrite_links(source, destination, keep_fragment=False):
        print(f'  links: {f}')


def move(source: str, category: str, articles: dict[str, Path], redirects: list[dict], dry: bool) -> None:
    slug = source.rsplit('/', 1)[1]
    destination = f'/{category}/{slug}'
    if source not in articles and destination not in articles:
        print(f'skip {source}: no article')
        return
    print(f'move {source} -> {destination}' + ('' if source in articles else ' (already moved)'))
    if dry:
        return
    if source in articles:
        path = articles[source]
        target = ROOT / 'content' / 'reviews' / category / path.name
        target.parent.mkdir(parents=True, exist_ok=True)
        path.rename(target)
        t = target.read_text()
        target.write_text(re.sub(r'^category:.*$', f'category: {category}', t, count=1, flags=re.M))
    add_redirect(redirects, source, destination)
    for f in rewrite_links(source, destination, keep_fragment=True):
        print(f'  links: {f}')


def main() -> int:
    ap = argparse.ArgumentParser(description='Merge duplicate articles into a target (delete + 301) or move articles to another category (301), rewriting internal links. Redirects are written to lib/consolidation-redirects.json.')
    ap.add_argument('plan', help='JSON file: {"merge": {"/cat/slug": "/cat/target"}, "move": {"/cat/slug": "newcategory"}}')
    ap.add_argument('--dry-run', action='store_true')
    args = ap.parse_args()
    plan = json.loads(Path(args.plan).read_text())
    articles = index_articles()
    redirects = load_redirects()
    for src, dst in plan.get('merge', {}).items():
        merge(src, dst, articles, redirects, args.dry_run)
    for src, cat in plan.get('move', {}).items():
        move(src, cat, articles, redirects, args.dry_run)
    if not args.dry_run:
        REDIRECTS.write_text(json.dumps(redirects, indent=2) + '\n')
    return 0


if __name__ == '__main__':
    sys.exit(main())
