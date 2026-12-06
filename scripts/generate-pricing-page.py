#!/usr/bin/env python3
"""Write published OTP prices into /pricing/ so they are in the HTML without JavaScript.

data/pricing.json is maintained by scripts/fetch-pricing.py (the Sync pricing workflow).
This script copies that list into the marked regions of pricing/index.html:

  PRICING-OPTIONS  every country as an <option>, with the price in the label
  PRICING-DEFAULT  the figure shown before JavaScript runs (United States when listed)
  PRICING-STAMP    "Price list updated <date>."
  PRICING-COUNT    country count and the same date, above the table
  PRICING-ROWS     one table row per country

js/app.js still rebuilds the selector and the figure from /data/pricing.json after load,
and filters the table. The table rows stay in the HTML either way.

    python3 scripts/generate-pricing-page.py            # write the page
    python3 scripts/generate-pricing-page.py --check    # fail if the page is out of date
"""
import argparse
import html
import json
import re
from pathlib import Path

import pricelib as pl

PAGE = pl.ROOT / 'pricing' / 'index.html'
REGION = re.compile(r'<!-- (PRICING-[A-Z]+):START -->.*?<!-- \1:END -->', re.S)


def country_links():
    """-> {ISO code: /country/<slug>/} for destinations that have a landing page."""
    pages = json.loads((pl.ROOT / 'country' / 'countries.json').read_text())
    links = {c['iso']: f'/country/{c["slug"]}/' for c in pages}
    links['IN'] = '/country/india/'
    return links


def regions(rows, fetched):
    links = country_links()
    default = next((r for r in rows if r['country'] == 'US'), rows[0])
    options = []
    body = []
    for r in rows:
        price = pl.usd4(r['price'])
        selected = ' selected' if r['country'] == default['country'] else ''
        label = html.escape(f'{r["name"]} ({price})')
        options.append(f'<option value="{r["country"]}"{selected}>{label}</option>')
        name = html.escape(r['name'])
        if r['country'] in links:
            name = f'<a href="{links[r["country"]]}">{name}</a>'
        body.append(f'<tr><td>{name}</td><td>{r["country"]}</td><td class="num">{price}</td></tr>')
    stamp = f'Price list updated {pl.long_date(fetched)}.'
    count = f'{len(rows)} countries. {stamp}'
    return {
        'PRICING-OPTIONS': '\n' + '\n'.join(options) + '\n',
        'PRICING-DEFAULT': pl.usd4(default['price']),
        'PRICING-STAMP': stamp,
        'PRICING-COUNT': count,
        'PRICING-ROWS': '\n' + '\n'.join(body) + '\n',
    }


def render():
    text = PAGE.read_text()
    names = set(re.findall(r'<!-- (PRICING-[A-Z]+):START -->', text))
    filled = regions(*pl.secondfactor())
    missing = [name for name in filled if name not in names]
    if missing:
        raise SystemExit('pricing/index.html is missing markers: ' + ', '.join(missing))

    def repl(match):
        name = match.group(1)
        if name not in filled:
            return match.group(0)
        return f'<!-- {name}:START -->{filled[name]}<!-- {name}:END -->'

    return REGION.sub(repl, text)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--check', action='store_true')
    args = ap.parse_args()
    pl.write_or_check({PAGE: render()}, args.check)
    print(('Checked' if args.check else 'Generated') + ' the pricing page.')


if __name__ == '__main__':
    main()
