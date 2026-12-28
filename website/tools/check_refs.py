"""Every `--8<-- "path:A:B"` of a page must lie inside its file, and a title "lines A-B" must match it."""
import re
import sys
from pathlib import Path

SITE = Path(__file__).resolve().parents[1]
REPO = SITE.parent
EMBED = re.compile(r'--8<-- "([^":]+):(\d+):(\d+)"')
TITLE = re.compile(r'title="[^"]*lines (\d+)-(\d+)')

count, problems = 0, []
for page in sorted((SITE / 'docs').rglob('*.md')):
    title = None
    for line in page.read_text(encoding='utf-8').split('\n'):
        title = TITLE.search(line) or (title if '--8<--' in line else None)
        embed = EMBED.search(line)
        if not embed:
            continue
        count += 1
        name, first, last = embed[1], int(embed[2]), int(embed[3])
        source = REPO / name
        where = '%s: %s:%d:%d' % (page.relative_to(SITE), name, first, last)
        if not source.is_file():
            problems.append(where + ' no such file')
        elif not 1 <= first <= last <= len(source.read_text(errors='replace').splitlines()):
            problems.append(where + ' is outside the file')
        elif title and (int(title[1]), int(title[2])) != (first, last):
            problems.append(where + ' does not match its title')
for problem in problems:
    print('BROKEN ' + problem)
print('check_refs: %d embedded ranges, %d problems' % (count, len(problems)))
sys.exit(1 if problems else 0)
