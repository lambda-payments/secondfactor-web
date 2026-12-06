#!/usr/bin/env python3
"""Rebuild sitemap.xml from the pages that are actually indexable.

A page is included when it is a directory index (or the site root index.html), its robots
meta does not contain noindex, and it is not under a Jekyll-skipped folder (a path segment
starting with _). lastmod is the commit date of the last change to that file (git log),
or today's date when the file is modified and not yet committed.

    python3 scripts/generate-sitemap.py            # write sitemap.xml
    python3 scripts/generate-sitemap.py --check    # fail if sitemap.xml is out of date

Needs a full git history (the Update sitemap workflow checks out with fetch-depth: 0).
A shallow clone dates every file to the one commit it contains.
"""
import argparse
import re
import subprocess
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = 'https://secondfactor.ai'
SITEMAP = ROOT / 'sitemap.xml'
ROBOTS = re.compile(r'<meta\s+name="robots"\s+content="([^"]*)"', re.I)
CANONICAL = re.compile(r'<link\s+rel="canonical"\s+href="([^"]*)"', re.I)


def git(*args):
    result = subprocess.run(['git', *args], cwd=ROOT, check=True, capture_output=True, text=True)
    return result.stdout


def lastmod(path):
    rel = path.relative_to(ROOT).as_posix()
    status = subprocess.run(['git', 'status', '--porcelain', '--', rel], cwd=ROOT, capture_output=True, text=True)
    if status.stdout.strip():
        return date.today().isoformat()
    stamp = git('log', '-1', '--format=%cs', '--', rel).strip()
    return stamp or date.today().isoformat()


def public_url(path):
    rel = path.relative_to(ROOT).as_posix()
    if rel == 'index.html':
        return SITE + '/'
    if rel.endswith('/index.html'):
        return SITE + '/' + rel[: -len('index.html')]
    return None


def indexable(path):
    if any(part.startswith('_') for part in path.relative_to(ROOT).parts):
        return False
    url = public_url(path)
    if url is None:
        return False
    text = path.read_text(errors='replace')
    robots = ROBOTS.search(text)
    if robots and 'noindex' in robots.group(1).lower():
        return False
    canonical = CANONICAL.search(text)
    if canonical and canonical.group(1).rstrip('/') != url.rstrip('/'):
        return False
    return True


def pages():
    found = []
    for path in sorted(ROOT.rglob('index.html')):
        if '.git' in path.parts:
            continue
        if indexable(path):
            found.append((public_url(path), lastmod(path)))
    return found


def render(entries):
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
    ]
    for loc, stamp in entries:
        lines.append(f'  <url><loc>{loc}</loc><lastmod>{stamp}</lastmod></url>')
    lines.append('</urlset>')
    lines.append('')
    return '\n'.join(lines)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--check', action='store_true')
    args = ap.parse_args()
    content = render(pages())
    if args.check:
        if not SITEMAP.exists() or SITEMAP.read_text() != content:
            raise SystemExit('sitemap.xml is out of date. Run python3 scripts/generate-sitemap.py')
        print(f'Checked sitemap.xml ({content.count("<url>")} URLs).')
        return
    SITEMAP.write_text(content)
    print(f'Wrote sitemap.xml ({content.count("<url>")} URLs).')


if __name__ == '__main__':
    main()
