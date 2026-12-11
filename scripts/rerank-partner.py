#!/usr/bin/env python3
import argparse
import datetime
import re
import sys
from pathlib import Path

ANCHOR = re.compile(r'<a id="business-(\d+)"></a>(\s*)### (\d+)\. ([^\n]*)')


def sections(text: str) -> list[tuple[int, int, str]]:
    found = []
    matches = list(ANCHOR.finditer(text))
    for i, m in enumerate(matches):
        start = m.start()
        if i + 1 < len(matches):
            end = matches[i + 1].start()
        else:
            h2 = re.compile(r'^## ', re.M).search(text, m.end())
            end = h2.start() if h2 else len(text)
        found.append((start, end, m.group(4)))
    return found


def review_count(text: str, name: str) -> int | None:
    for start, end, heading in sections(text):
        if heading.split(',')[0].strip() == name:
            m = re.search(r'<CompanyRating [^>]*reviewCount=\{(\d+)\}', text[start:end])
            return int(m.group(1)) if m else None
    return None


def target_position(text: str, name: str, names: list[str]) -> int:
    own = review_count(text, name)
    if own is None:
        return len(names)
    more = sum(1 for n in names if n != name and (review_count(text, n) or 0) > own)
    return more + 1


def renumber_sections(text: str) -> str:
    counter = iter(range(1, 1000))

    def repl(m):
        n = next(counter)
        return f'<a id="business-{n}"></a>{m.group(2)}### {n}. {m.group(4)}'

    return ANCHOR.sub(repl, text)


def move_section(text: str, name: str, position: int, label: str) -> str:
    secs = sections(text)
    idx = next(i for i, (_, _, h) in enumerate(secs) if h.split(',')[0].strip() == name)
    start, end, heading = secs[idx]
    block = text[start:end]
    block = re.sub(r'(### \d+\. )' + re.escape(heading), r'\g<1>' + f'{name}, {label}', block, count=1)
    rest = text[:start] + text[end:]
    remaining = sections(rest)
    if position <= len(remaining):
        insert_at = remaining[position - 1][0]
    else:
        insert_at = remaining[-1][1]
    if not block.endswith('\n\n'):
        block = block.rstrip('\n') + '\n\n'
    return renumber_sections(rest[:insert_at] + block + rest[insert_at:])


def move_pick(text: str, name: str, position: int, label: str) -> str:
    m = re.search(r'<PicksList picks=\{\[(.*?)\]\}', text, re.S)
    if not m:
        return text
    rows = [r for r in m.group(1).split('\n') if 'rank:' in r]
    row = next((r for r in rows if f'name: "{name}"' in r), None) or next(r for r in rows if f'name: "{name[:6]}' in r)
    rows.remove(row)
    row = re.sub(r'label:\s*"[^"]*"', f'label: "{label}"', row)
    rows.insert(position - 1, row)
    fixed = []
    for i, r in enumerate(rows, 1):
        r = re.sub(r'rank:\s*\d+,', f'rank: {i},', r).rstrip().rstrip(',')
        fixed.append(r + (',' if i < len(rows) else ''))
    body = '\n' + '\n'.join(fixed) + '\n'
    return text[:m.start(1)] + body + text[m.end(1):]


def move_table_row(text: str, name: str, position: int) -> str:
    m = re.search(r'rows=\{\[(.*?)\]\}', text, re.S)
    if not m:
        return text
    rows = [r for r in m.group(1).split('\n') if r.strip().startswith('[')]
    row = next((r for r in rows if r.strip().startswith(f'["{name}"')), None)
    if row is None:
        return text
    rows.remove(row)
    rows.insert(min(position - 1, len(rows)), row)
    fixed = [r.rstrip().rstrip(',') + (',' if i < len(rows) - 1 else '') for i, r in enumerate(rows)]
    body = '\n' + '\n'.join(fixed) + '\n'
    return text[:m.start(1)] + body + text[m.end(1):]


def process(path: Path, domain: str, label: str, dry: bool) -> str:
    text = path.read_text()
    secs = sections(text)
    owner = next((h.split(',')[0].strip() for s, e, h in secs if domain in text[s:e]), None)
    if owner is None:
        return f'{path.name}: no section links to {domain}, skipped'
    names = [h.split(',')[0].strip() for _, _, h in secs]
    old = names.index(owner) + 1
    position = target_position(text, owner, names)
    text = move_section(text, owner, position, label)
    text = move_pick(text, owner, position, label)
    text = move_table_row(text, owner, position)
    text = re.sub(r'^updatedAt:.*$', f'updatedAt: "{datetime.date.today().isoformat()}"', text, count=1, flags=re.M)
    if not dry:
        path.write_text(text)
    return f'{path.name}: {owner} #{old} -> #{position} of {len(names)} (reviews: {review_count(text, owner)})'


def main() -> int:
    ap = argparse.ArgumentParser(description='Move a partner business to the position its Google review count earns (last if it has no review data), label it, and renumber the list.')
    ap.add_argument('--domain', required=True, help='partner website domain used to find its section')
    ap.add_argument('--label', default='Sponsored Partner')
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('files', nargs='+')
    args = ap.parse_args()
    for f in args.files:
        print(process(Path(f), args.domain, args.label, args.dry_run))
    return 0


if __name__ == '__main__':
    sys.exit(main())
