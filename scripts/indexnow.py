#!/usr/bin/env python3
"""Tell IndexNow (Bing, Yandex, Seznam, Naver) which pages changed, so they are recrawled soon.

IndexNow takes a list of URLs and a key. The key proves the sender controls the host: it is
served at https://secondfactor.ai/<key>.txt, so it is public by design and not a secret. Google
does not use IndexNow; it reads sitemap.xml.

Only pages listed in sitemap.xml are submitted, so noindex pages (the country pages, the old
redirect stubs) are never sent.

    python3 scripts/indexnow.py --since <commit>            # pages changed since that commit
    python3 scripts/indexnow.py --all                       # every page in sitemap.xml
    python3 scripts/indexnow.py --since <commit> --dry-run  # print the list, send nothing

.github/workflows/indexnow.yml runs this after each GitHub Pages deployment.
"""
import argparse
import json
import re
import subprocess
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HOST = 'secondfactor.ai'
SITE = 'https://' + HOST
KEY = '3895c6d2b52ae69727668cc419dee156'
ENDPOINT = 'https://api.indexnow.org/indexnow'   # shared endpoint: passes the list to every engine


def git(*args):
    return subprocess.run(['git', *args], cwd=ROOT, check=True, capture_output=True, text=True).stdout


def locs(xml):
    return re.findall(r'<loc>\s*(.*?)\s*</loc>', xml)


def url_for(path):
    """'blog/x/index.html' -> 'https://secondfactor.ai/blog/x/'; None for anything that is not a page."""
    if path == 'index.html':
        return SITE + '/'
    if path.endswith('/index.html'):
        return f'{SITE}/{path[:-len("index.html")]}'
    return None


def changed(since, until):
    """-> sitemap URLs whose page changed, was added to the sitemap or was removed from it."""
    now = locs((ROOT / 'sitemap.xml').read_text())
    try:
        before = locs(git('show', f'{since}:sitemap.xml'))
    except subprocess.CalledProcessError:
        before = []
    known = set(now) | set(before)
    files = git('diff', '--name-only', since, until).splitlines()
    touched = {url_for(f) for f in files} & known
    touched |= set(now) ^ set(before)            # newly listed, or dropped (so engines see it is gone)
    return [u for u in now + before if u in touched]   # sitemap order; main() drops repeats


def unique(urls):
    seen, out = set(), []
    for u in urls:
        if u not in seen:
            seen.add(u)
            out.append(u)
    return out


def submit(urls):
    body = json.dumps({'host': HOST, 'key': KEY, 'keyLocation': f'{SITE}/{KEY}.txt', 'urlList': urls}).encode()
    req = urllib.request.Request(ENDPOINT, data=body, method='POST',
                                 headers={'Content-Type': 'application/json; charset=utf-8'})
    try:
        with urllib.request.urlopen(req, timeout=30) as res:
            return res.status, res.read().decode(errors='replace')
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode(errors='replace')


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    group = ap.add_mutually_exclusive_group(required=True)
    group.add_argument('--since', help='submit the pages changed since this commit')
    group.add_argument('--all', action='store_true', help='submit every page in sitemap.xml')
    ap.add_argument('--until', default='HEAD', help='end of the range for --since (default HEAD)')
    ap.add_argument('--dry-run', action='store_true', help='print the URLs without sending them')
    args = ap.parse_args()

    key_file = ROOT / f'{KEY}.txt'
    if not key_file.exists() or key_file.read_text().strip() != KEY:
        raise SystemExit(f'{key_file.name} is missing or does not contain the key; IndexNow would reject the request.')

    urls = unique(locs((ROOT / 'sitemap.xml').read_text()) if args.all else changed(args.since, args.until))
    if not urls:
        print('No sitemap pages changed; nothing to submit.')
        return
    print(f'{len(urls)} page(s):')
    for u in urls:
        print('  ' + u)
    if args.dry_run:
        print('Dry run: nothing sent.')
        return
    status, text = submit(urls)
    # 200: received. 202: received, key check still pending (normal on the first submission).
    if status not in (200, 202):
        raise SystemExit(f'IndexNow answered {status}: {text[:300]}')
    print(f'IndexNow answered {status}.')


if __name__ == '__main__':
    main()
