#!/usr/bin/env python3
import argparse
import datetime
import re
import sys
from pathlib import Path


def find_rank(text: str, name: str) -> int | None:
    m = re.search(r'rank:\s*(\d+),\s*name:\s*"' + re.escape(name) + r'"', text)
    return int(m.group(1)) if m else None


def remove_section(text: str, rank: int) -> str:
    start = text.find(f'<a id="business-{rank}"></a>')
    if start == -1:
        raise ValueError(f"anchor business-{rank} not found")
    nxt = text.find(f'<a id="business-{rank + 1}"></a>', start)
    if nxt == -1:
        heading = re.compile(r'^## ', re.M)
        m = heading.search(text, start)
        if not m:
            raise ValueError("no end of section found")
        nxt = m.start()
    return text[:start] + text[nxt:]


def renumber(text: str, removed: int) -> str:
    def shift(n: int) -> int:
        return n - 1 if n > removed else n

    def anchor(m):
        heading = f'### {shift(int(m.group(3)))}. ' if m.group(3) else ''
        return f'<a id="business-{shift(int(m.group(1)))}"></a>{m.group(2)}{heading}'

    text = re.sub(r'<a id="business-(\d+)"></a>(\s*)(?:### (\d+)\. )?', anchor, text)

    def pick(m):
        return f'{m.group(1)}{shift(int(m.group(2)))},{m.group(3)}'

    text = re.sub(r'(rank:\s*)(\d+),(\s*name:)', pick, text)
    return text


def remove_pick_row(text: str, name: str) -> str:
    return re.sub(r'^\s*\{\s*rank:\s*\d+,\s*name:\s*"' + re.escape(name) + r'".*\n', '', text, count=1, flags=re.M)


def remove_table_row(text: str, name: str) -> str:
    return re.sub(r'^\s*\["' + re.escape(name) + r'",.*\n', '', text, flags=re.M)


def remove_exception_sentence(text: str, name: str) -> str:
    return re.sub(r' ?Exception: ' + re.escape(name) + r'[^\n]*?\.(?= |$)', '', text, flags=re.M)


def decrement_title_count(text: str, old_count: int) -> str:
    def repl(m):
        line = m.group(0)
        line = re.sub(rf'\b{old_count} Best\b', f'{old_count - 1} Best', line)
        line = re.sub(rf'\bTop {old_count}\b', f'Top {old_count - 1}', line)
        return line

    return re.sub(r'^title:.*$', repl, text, count=1, flags=re.M)


def strip_links(text: str, domain: str) -> str:
    pattern = re.compile(r'<a href="https?://(?:www\.)?' + re.escape(domain) + r'[^"]*"[^>]*>(.*?)</a>', re.S)
    return pattern.sub(r'\1', text)


def bump_updated(text: str) -> str:
    today = datetime.date.today().isoformat()
    return re.sub(r'^updatedAt:.*$', f'updatedAt: "{today}"', text, count=1, flags=re.M)


def process(path: Path, name: str, domain: str | None, dry: bool) -> list[str]:
    text = path.read_text()
    rank = find_rank(text, name)
    if rank is None:
        return [f"{path.name}: not in PicksList, skipped"]
    count = len(re.findall(r'rank:\s*\d+,\s*name:', text))

    text = remove_section(text, rank)
    text = remove_pick_row(text, name)
    text = remove_table_row(text, name)
    text = renumber(text, rank)
    text = remove_exception_sentence(text, name)
    text = decrement_title_count(text, count)
    if domain:
        text = strip_links(text, domain)
    text = bump_updated(text)

    notes = [f"{path.name}: removed rank {rank} of {count}"]
    for i, line in enumerate(text.splitlines(), 1):
        if name.lower() in line.lower() or (domain and domain in line):
            notes.append(f"  L{i}: {line.strip()[:140]}")
    if not dry:
        path.write_text(text)
    return notes


def main() -> int:
    ap = argparse.ArgumentParser(description='Remove one business from ranked-list articles, renumber the rest, and report leftover prose mentions.')
    ap.add_argument('--name', required=True)
    ap.add_argument('--domain')
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('files', nargs='+')
    args = ap.parse_args()
    for f in args.files:
        for note in process(Path(f), args.name, args.domain, args.dry_run):
            print(note)
    return 0


if __name__ == '__main__':
    sys.exit(main())
