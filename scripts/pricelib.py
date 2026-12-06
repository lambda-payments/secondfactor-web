"""Price data shared by the page generators (compare, country and price-index pages).

Reads data/pricing.json (SecondFactor, written by scripts/fetch-pricing.py) and
data/competitors/<slug>.json (written by scripts/competitors/fetch_<slug>.py). All arithmetic
is done on Decimal so the pages show exactly what the price lists say.
"""
import json
from datetime import datetime
from decimal import Decimal, ROUND_CEILING, ROUND_HALF_UP
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# The providers shown next to SecondFactor, in column order. `fee` says whether the provider's
# verify_fee is added to its SMS price: only where the verification product charges a fee for
# each successful verification. Sent's fee is per active contact per month, so it is left out
# and described in a note instead. `compare` is the provider's own comparison page.
PROVIDERS = [
    {'slug': 'twilio', 'label': 'Twilio Verify', 'fee': True, 'compare': '/compare/twilio-sms/'},
    {'slug': 'vonage', 'label': 'Vonage Verify', 'fee': True, 'compare': '/compare/vonage/'},
    {'slug': 'plivo', 'label': 'Plivo', 'fee': False, 'short': 'SMS', 'compare': '/compare/plivo/'},
    {'slug': 'aws-sns', 'label': 'AWS SNS', 'fee': False, 'short': 'SMS', 'compare': '/compare/aws-sns/'},
    {'slug': 'firebase', 'label': 'Firebase Auth', 'fee': False, 'short': 'SMS', 'compare': '/compare/firebase/'},
    {'slug': 'bird', 'label': 'Bird', 'fee': False, 'short': 'SMS', 'compare': '/compare/bird/'},
    {'slug': 'messagecentral', 'label': 'Message Central', 'fee': False, 'short': 'SMS OTP', 'compare': '/compare/messagecentral/'},
    {'slug': 'sent', 'label': 'Sent', 'fee': False, 'short': 'message rate', 'compare': '/compare/sent/'},
]

_TEN_THOUSANDTH = Decimal('0.0001')


def up4(value):
    """Round UP to four decimals, as js/pricing-client.js roundUp4 does: never show less than the charge."""
    return format(Decimal(value).quantize(_TEN_THOUSANDTH, rounding=ROUND_CEILING), 'f')


def usd4(value):
    return '$' + up4(value)


def usd_int(value):
    return '${:,}'.format(int(Decimal(value).quantize(Decimal('1'), rounding=ROUND_HALF_UP)))


def long_date(iso):
    """'2026-11-05T09:54:36Z' -> '5 November 2026'."""
    d = datetime.strptime(iso[:10], '%Y-%m-%d')
    return f'{d.day} {d.strftime("%B %Y")}'


def secondfactor():
    """-> (rows sorted by country name, fetched_at). Each row: country, name, price (Decimal)."""
    doc = json.loads((ROOT / 'data' / 'pricing.json').read_text())
    rows = [{'country': r['country'], 'name': r['name'], 'price': Decimal(r['price'])} for r in doc['prices']]
    return sorted(rows, key=lambda r: r['name']), doc['fetched_at']


def competitor(slug):
    """-> the competitor file, with `by` mapping ISO code to its SMS price (Decimal)."""
    doc = json.loads((ROOT / 'data' / 'competitors' / f'{slug}.json').read_text())
    doc['by'] = {r['country']: Decimal(r['price']) for r in doc['prices']}
    doc['fee'] = Decimal(str(doc.get('verify_fee') or 0))
    return doc


def providers():
    """-> PROVIDERS, each with its data file under 'data' and a cost(iso) function under 'cost'."""
    out = []
    for p in PROVIDERS:
        data = competitor(p['slug'])
        fee = data['fee'] if p['fee'] else Decimal(0)
        if p['fee']:
            p = dict(p, short=f'SMS + ${fee.normalize():f} fee')
        out.append(dict(p, data=data, cost=lambda iso, by=data['by'], fee=fee: by[iso] + fee if iso in by else None))
    return out


def ranking(iso, price, provs):
    """-> [(label, cost)] for SecondFactor and every provider with a price for `iso`, cheapest first."""
    rows = [('SecondFactor', price)]
    for p in provs:
        cost = p['cost'](iso)
        if cost is not None:
            rows.append((p['label'], cost))
    # SecondFactor wins a tie: sort is stable and it is first in the list.
    return sorted(rows, key=lambda r: r[1])


def ordinal(n):
    return {1: 'lowest', 2: 'second lowest', 3: 'third lowest'}.get(n, f'{n}th lowest')


# ---- page shell -------------------------------------------------------------------------------
# Head, header and footer come from tools/savings-calculator/index.html, so generated pages stay
# identical to the rest of the site.
import html as _html
import re as _re

SHELL = ROOT / 'tools' / 'savings-calculator' / 'index.html'
SITE = 'https://secondfactor.ai'
INDEXABLE = 'index, follow, max-image-preview:large, max-snippet:-1'


def breadcrumb(url, trail):
    """trail: [(name, path)], Home first. -> a schema.org BreadcrumbList node."""
    return {'@type': 'BreadcrumbList', '@id': url + '#breadcrumb', 'itemListElement': [
        {'@type': 'ListItem', 'position': i + 1, 'name': name, 'item': SITE + path}
        for i, (name, path) in enumerate(trail)]}


def webpage(url, name, description, kind='WebPage'):
    return {'@type': kind, '@id': url + '#webpage', 'url': url, 'name': name, 'description': description,
            'inLanguage': 'en', 'isPartOf': {'@id': SITE + '/#website'}, 'breadcrumb': {'@id': url + '#breadcrumb'}}


def shell(path, title, description, graph, script=None, robots=INDEXABLE, brand=True):
    """-> (top, foot): everything before <main> and everything after </main> for the page at `path`.

    title and description are plain text; graph is a list of schema.org nodes; script is the
    page's own file under /js/ (loaded after pricing-client.js and app.js), or None. brand=False
    leaves " | SecondFactor.ai" off the <title>, for titles that already start with the name."""
    src = SHELL.read_text()
    top = src[:src.index('<main id="main"')]
    foot = src[src.index('</main>') + len('</main>'):]
    url = SITE + path
    ld = json.dumps({'@context': 'https://schema.org', '@graph': graph}, indent=2, ensure_ascii=False)
    top = _re.sub(r'<script type="application/ld\+json">.*?</script>',
                  lambda m: '<script type="application/ld+json">\n' + ld + '\n</script>', top, flags=_re.S)
    top = _re.sub(r'<meta name="robots" content="[^"]*">', f'<meta name="robots" content="{robots}">', top)
    top = _re.sub(r'<title>.*?</title>', lambda m: f'<title>{_html.escape(title)}{" | SecondFactor.ai" if brand else ""}</title>', top)
    for pat in (r'(<meta name="description" content=")[^"]*', r'(<meta property="og:description" content=")[^"]*',
                r'(<meta name="twitter:description" content=")[^"]*'):
        top = _re.sub(pat, lambda m: m.group(1) + _html.escape(description, quote=True), top)
    for pat in (r'(<meta property="og:title" content=")[^"]*', r'(<meta name="twitter:title" content=")[^"]*'):
        top = _re.sub(pat, lambda m: m.group(1) + _html.escape(title, quote=True), top)
    top = top.replace(SITE + '/tools/savings-calculator/', url)
    tag = f'<script src="/js/{script}"></script>' if script else ''
    foot = foot.replace('<script src="/js/savings.js"></script>', tag)
    return top, foot


def write_or_check(outputs, check):
    """outputs: {Path: content}. Write them, or with check=True exit 1 naming the stale ones."""
    stale = []
    for path, content in outputs.items():
        if check:
            if not path.exists() or path.read_text() != content:
                stale.append(str(path.relative_to(ROOT)))
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content)
    if stale:
        raise SystemExit('Out of date: ' + ', '.join(stale))
