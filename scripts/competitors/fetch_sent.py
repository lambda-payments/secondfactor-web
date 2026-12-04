#!/usr/bin/env python3
"""Download Sent's published per-country message rates and write data/competitors/sent.json.

Sent (https://www.sent.dm) publishes its rate sheet on https://www.sent.dm/pricing. The page is
a statically generated Next.js page: its <script id="__NEXT_DATA__"> block carries the data the
"Sent Router pricing" table renders, as integer micro-dollars:

    props.pageProps.data = {
      "perContactMicro": 15000,                      # $0.0150 per active contact per month
      "countries": [{"iso": "AF", "name": "Afghanistan", "bestMicro": 166300, ...}, ...],
      "fetchedAt": "2026-11-22T06:48:18.878Z"        # when Sent's page read its pricing database
    }

For each country the script keeps "bestMicro": the "Best rate" column on the page, i.e. the
cheapest available network route into that country, passed through at cost. The page's other
per-country figure ("blendedMicro") is not shown to visitors, so it is not used.

Sent bills a platform fee per active contact per month (a unique person messaged at least once
in a calendar month) on top of the message rate. /compare/sent/ treats that fee as verify_fee,
which assumes one verification per user per month; js/compare-verify.js adds it to each rate.

Not included: carrier fees Sent bills separately (e.g. US 10DLC), number and sender lease fees,
enterprise pricing.

On any failure the script exits non-zero and leaves the existing file alone. It refuses
to write fewer than 50 countries and rewrites the file only when the prices changed.
No credentials are involved.

    python3 scripts/competitors/fetch_sent.py
"""
import json
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'data' / 'competitors' / 'sent.json'
PRICE_PAGE = 'https://www.sent.dm/pricing'
MIN_COUNTRIES = 50
UA = ('Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/129.0.0.0 Safari/537.36')
NEXT_DATA = re.compile(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', re.S)
MICRO = Decimal(1000000)


class FetchError(Exception):
    pass


def fail(msg):
    print(f'fetch_sent: {msg}', file=sys.stderr)
    sys.exit(1)


def get(url, tries=3):
    req = urllib.request.Request(url, headers={
        'User-Agent': UA, 'Accept': 'text/html,application/xhtml+xml', 'Accept-Language': 'en-US,en;q=0.9'})
    err = None
    for attempt in range(tries):
        try:
            with urllib.request.urlopen(req, timeout=30) as res:
                return res.read().decode('utf-8')
        except urllib.error.HTTPError as e:
            if e.code < 500 and e.code != 429:
                raise FetchError(f'{url}: HTTP {e.code}')
            err = e
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            err = e
        time.sleep(1.5 * (attempt + 1))
    raise FetchError(f'{url}: {err}')


def page_data():
    m = NEXT_DATA.search(get(PRICE_PAGE))
    if not m:
        raise FetchError('__NEXT_DATA__ block not found on the pricing page')
    try:
        data = json.loads(m.group(1))['props']['pageProps']['data']
    except (ValueError, KeyError, TypeError):
        raise FetchError('pricing data not found in __NEXT_DATA__')
    if not isinstance(data.get('countries'), list) or not isinstance(data.get('perContactMicro'), int):
        raise FetchError('pricing data has an unexpected shape')
    return data


def main():
    try:
        data = page_data()
    except (FetchError, OSError, ValueError) as e:
        fail(str(e))

    fee = Decimal(data['perContactMicro']) / MICRO
    if not Decimal('0') < fee < Decimal('1'):
        fail(f'implausible per-contact fee {fee}')
    prices, skipped = [], []
    for c in data['countries']:
        cc, name, best = c.get('iso'), c.get('name'), c.get('bestMicro')
        if not (isinstance(cc, str) and re.fullmatch(r'[A-Z]{2}', cc) and name):
            continue
        if not isinstance(best, int) or best <= 0:
            skipped.append(cc)
            continue
        prices.append({'country': cc, 'name': name, 'price': f'{Decimal(best) / MICRO:.5f}'})
    prices.sort(key=lambda p: p['country'])
    if len(prices) < MIN_COUNTRIES:
        fail(f'only {len(prices)} countries parsed; refusing to overwrite')

    previous = None
    if OUT.exists():
        try:
            prev = json.loads(OUT.read_text())
            previous = (prev.get('prices'), prev.get('verify_fee'))
        except ValueError:
            previous = None
    if previous == (prices, float(fee)):
        print(f'fetch_sent: {len(prices)} countries, unchanged')
        return
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({
        'provider': 'Sent',
        'slug': 'sent',
        'source': PRICE_PAGE + ' (__NEXT_DATA__: countries[].bestMicro, perContactMicro)',
        'source_page': PRICE_PAGE,
        'fetched_at': datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace('+00:00', 'Z'),
        'basis': ('Published Sent Router "Best rate" per country in USD: the cheapest available network route '
                  'into that destination, passed through at cost. Excludes carrier fees billed separately '
                  '(e.g. US 10DLC) and number or sender lease fees.'),
        'verify_fee': float(fee),
        'verify_fee_note': (f'Sent pay as you go: ${fee:.4f} per active contact per month, plus message rates. '
                            'Treated as a per-verification fee, assuming one verification per user per month.'),
        'verify_label': f'Sent (message rate + ${fee:.3f} contact fee)',
        'sms_label': 'Sent message rate',
        'prices': prices,
    }, indent=1, ensure_ascii=False) + '\n')
    print(f'fetch_sent: wrote {OUT.relative_to(ROOT)} with {len(prices)} countries '
          f'({len(skipped)} without a positive best rate skipped: {", ".join(skipped) or "none"})')


if __name__ == '__main__':
    main()
