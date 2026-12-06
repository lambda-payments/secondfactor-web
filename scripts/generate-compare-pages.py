#!/usr/bin/env python3
"""Generate the price comparison pages under /compare/ and the /compare/ directory.

Each page compares SecondFactor's price per OTP sent with one competitor's published price,
country by country. The pages are indexable, listed in sitemap.xml and linked from /compare/.
The table is written into the HTML (sorted by biggest saving, at 100,000 OTPs a month) so it
reads without JavaScript; js/compare.js then takes over for search, sorting and volume, from
data/pricing.json and data/competitors/<slug>.json (scripts/competitors/fetch_<slug>.py).

    python3 scripts/generate-compare-pages.py            # write pages
    python3 scripts/generate-compare-pages.py --check    # fail if a page is out of date

Run it again whenever the price data changes (the two price workflows do). The page shell comes
from pricelib.shell. Add a provider by adding an entry to PROVIDERS and a fetch script that
writes data/competitors/<slug>.json.
"""
import argparse
import html
import math
import re
from decimal import Decimal

import pricelib as pl

ROOT = pl.ROOT
VOLUME = 100000   # the monthly volume the static table and js/compare.js both start at

# path: URL under /compare/; slug: data/competitors/<slug>.json; name: as shown in copy;
# topic: what the page is about, used for its title, H1, breadcrumb and directory card. Each page
# targets "<provider> SMS pricing by country", leaving "SecondFactor vs <provider>" to the
# hand-written product comparisons so the two kinds of page do not compete for one search.
# label: the product the default table compares against, where its verification fee is added
# (otherwise `name`); guide: a related article, linked under the findings.
PROVIDERS = [
    {'path': 'twilio-sms', 'slug': 'twilio', 'name': 'Twilio',
     'topic': 'Twilio SMS Pricing',
     'what': 'Twilio&rsquo;s published outbound SMS rate, and with Twilio Verify, which adds a $0.05 fee per successful verification on top of the SMS',
     'more': 'twilio-verify', 'label': 'Twilio Verify',
     'guide': ('/blog/twilio-verify-alternatives/', 'Twilio Verify alternatives')},
    {'path': 'plivo', 'slug': 'plivo', 'name': 'Plivo',
     'topic': 'Plivo SMS Pricing',
     'what': 'Plivo&rsquo;s published outbound SMS rate'},
    {'path': 'firebase', 'slug': 'firebase', 'name': 'Firebase Authentication',
     'topic': 'Firebase Phone Auth SMS Pricing',
     'what': 'the per-SMS rate Google publishes for Firebase phone sign-in'},
    {'path': 'aws-sns', 'slug': 'aws-sns', 'name': 'AWS SNS',
     'topic': 'AWS SNS SMS Pricing',
     'what': 'Amazon&rsquo;s published outbound SMS rate for SNS and End User Messaging'},
    {'path': 'vonage', 'slug': 'vonage', 'name': 'Vonage',
     'topic': 'Vonage SMS Pricing',
     'what': 'Vonage&rsquo;s published outbound SMS rate, and with Vonage Verify, which adds a fee of about $0.06 per successful verification on top of the SMS',
     'more': 'vonage-verify', 'label': 'Vonage Verify',
     'guide': ('/blog/vonage-verify-alternatives/', 'Vonage Verify alternatives')},
    {'path': 'bird', 'slug': 'bird', 'name': 'Bird',
     'topic': 'Bird (MessageBird) SMS Pricing',
     'what': 'Bird&rsquo;s published outbound SMS rate'},
    {'path': 'messagecentral', 'slug': 'messagecentral', 'name': 'Message Central',
     'topic': 'Message Central OTP Pricing',
     'what': 'Message Central&rsquo;s published VerifyNow price'},
]


# Hand-written comparison pages that live beside the generated ones; listed on /compare/.
HAND_WRITTEN = [
    {'path': 'twilio-verify', 'h': 'SecondFactor vs Twilio Verify', 'p': 'Billing, channels, routing and migration compared.'},
    {'path': 'vonage-verify', 'h': 'SecondFactor vs Vonage Verify', 'p': 'Billing, channels, routing and migration compared.'},
    {'path': 'sent', 'h': 'SecondFactor vs Sent', 'p': 'Pricing model, channels and routing compared.'},
]


def table(p):
    """-> (rows html, count line, stamp html, cheaper, compared) as js/compare.js first renders them."""
    sf, fetched = pl.secondfactor()
    comp = pl.competitor(p['slug'])
    fee = comp['fee']
    # js/compare.js re-renders this table on load, so order and the monthly figure follow its
    # arithmetic exactly (floats, rows starting in country-code order) and nothing shifts.
    rows = []
    for r in sorted(sf, key=lambda r: r['country']):
        their = comp['by'][r['country']] + fee if r['country'] in comp['by'] else None
        gap = None if their is None else float(comp['by'][r['country']]) + float(fee) - float(r['price'])
        rows.append((r, their, None if their is None else their - r['price'], gap))
    rows.sort(key=lambda t: float('inf') if t[3] is None else -t[3])
    out, cheaper, compared = [], 0, 0
    for r, their, diff, gap in rows:
        cells = [f'{html.escape(r["name"])} <span class="cmp-code">{r["country"]}</span>']
        if their is None:
            cells += ['<span class="cmp-muted">Not published</span>', pl.usd4(r['price']),
                      '<span class="cmp-muted">&mdash;</span>', '<span class="cmp-muted">&mdash;</span>']
        else:
            compared += 1
            cheaper += diff > 0
            cls, sign = ('cmp-pos', '') if diff >= 0 else ('cmp-neg', '&minus;')
            pct = abs(diff) / their * 100 if their else Decimal(0)
            cells += [pl.usd4(their), pl.usd4(r['price']),
                      f'<span class="{cls}">{sign}{pl.usd4(abs(diff))} <small>({pct:.0f}% {"less" if diff >= 0 else "more"})</small></span>',
                      f'<span class="{cls}">{sign}${math.floor(abs(gap) * VOLUME + 0.5):,}</span>']
        out.append('<tr><td>' + '</td><td class="num">'.join(cells) + '</td></tr>')
    count = (f'{len(sf)} of {len(sf)} countries · SecondFactor is cheaper in {cheaper} of the {compared} '
             f'where {comp["provider"]} publishes a price')
    source = comp['source_page']
    stamp = (f'SecondFactor prices from {pl.long_date(fetched)}. {html.escape(comp["provider"])} prices from its published '
             f'price list ({pl.long_date(comp["fetched_at"])}): {html.escape(comp["basis"])} Source: '
             f'<a href="{html.escape(source, quote=True)}" target="_blank" rel="noopener nofollow">'
             f'{html.escape(re.sub(r"^https?://", "", source))}</a>.')
    return '\n'.join(out), count, stamp, cheaper, compared


def _names(items, limit=3):
    """['A', 'B', 'C'] -> 'A, B and C'."""
    items = items[:limit]
    return items[0] if len(items) == 1 else ', '.join(items[:-1]) + ' and ' + items[-1]


def findings(p):
    """-> (tiles html, findings html): what the two price lists show for this provider, in words.

    Worked out from the same data as the table, in its default mode (the provider's verification
    fee included where it has one), so every page says something the others do not."""
    sf, _ = pl.secondfactor()
    comp = pl.competitor(p['slug'])
    fee = comp['fee']
    label = html.escape(p.get('label', p['name']))
    name = html.escape(p['name'])
    both = [(r, comp['by'][r['country']] + fee) for r in sf if r['country'] in comp['by']]
    missing = [r['name'] for r in sf if r['country'] not in comp['by']]
    less = sorted([(their - r['price'], r, their) for r, their in both if their > r['price']], key=lambda t: -t[0])
    more = sorted([(r['price'] - their, r, their) for r, their in both if their < r['price']], key=lambda t: -t[0])
    pcts = sorted((gap / their * 100 for gap, _, their in less))
    median = pcts[len(pcts) // 2] if len(pcts) % 2 else (pcts[len(pcts) // 2 - 1] + pcts[len(pcts) // 2]) / 2

    def pair(t):
        _, r, their = t
        return f'{html.escape(r["name"])} ({pl.usd4(their)} against {pl.usd4(r["price"])})'

    tiles = (f'<ul class="pi-facts">'
             f'<li><b>{len(less)} of {len(both)}</b><span>countries where SecondFactor costs less than {label}</span></li>'
             f'<li><b>{median:.0f}%</b><span>median difference in those countries</span></li>'
             f'<li><b>{len(more)}</b><span>{"country" if len(more) == 1 else "countries"} where {label} costs less</span></li></ul>')

    items = [f'SecondFactor costs less than {label} in {len(less)} of the {len(both)} countries where both publish a price. '
             f'The median difference in those countries is {median:.0f}%.',
             f'The largest differences per OTP are in {_names([pair(t) for t in less])}. '
             f'In each pair the first price is {label}&rsquo;s and the second is SecondFactor&rsquo;s.']
    if more:
        items.append(f'{label} costs less in {len(more)} {"country" if len(more) == 1 else "countries"}'
                     + (f', including {_names([pair(t) for t in more])}' if len(more) > 3 else f': {_names([pair(t) for t in more])}')
                     + f'. If you send high volume {"there" if len(more) == 1 else "to one of them"}, '
                       '<a href="/support/">tell us your current rate</a> and ask for a custom quote.')
    else:
        items.append(f'There is no country on the list where {label} costs less.')
    if fee:
        sms = sum(1 for r, their in both if their - fee > r['price'])
        items.append(f'On {name}&rsquo;s SMS price alone, without the ${fee.normalize():f} verification fee, '
                     f'SecondFactor costs less in {sms} of {len(both)} countries.')
    lo = min(both, key=lambda t: t[1])
    hi = max(both, key=lambda t: t[1])
    items.append(f'The lowest {label} price on the list is {pl.usd4(lo[1])} ({html.escape(lo[0]["name"])}) '
                 f'and the highest is {pl.usd4(hi[1])} ({html.escape(hi[0]["name"])}).')
    if missing:
        items.append(f'{name} publishes no price for {len(missing)} of the {len(sf)} countries SecondFactor lists'
                     + (f', including {html.escape(_names(missing))}.' if len(missing) > 3 else f': {html.escape(_names(missing))}.'))
    others = ', '.join(f'<a href="/compare/{o["path"]}/">{html.escape(o["name"])}</a>' for o in PROVIDERS if o is not p)
    related = ['<a href="/blog/reduce-otp-verification-costs/">8 ways to reduce OTP verification costs</a>']
    if p.get('guide'):
        related.insert(0, f'<a href="{p["guide"][0]}">{html.escape(p["guide"][1])}</a>')
    body = (f'<h2 class="pi-h2">What the Two Price Lists Show</h2>\n  <ul class="cmp-findings">'
            + ''.join(f'<li>{i}</li>' for i in items) + '</ul>\n'
            f'  <p class="sv-note cmp-note">Related reading: {" and ".join(related)}.</p>\n'
            f'  <p class="sv-note cmp-note">Other price lists compared with SecondFactor: {others}.</p>')
    return tiles, body


def page(p):
    path = f'/compare/{p["path"]}/'
    url = pl.SITE + path
    crumb = p['topic']
    title = f'{crumb} by Country vs SecondFactor'
    rows, count, stamp, cheaper, compared = table(p)
    desc = (f'{p["name"]}’s published price for one OTP in every country, next to SecondFactor’s price per OTP sent. '
            f'SecondFactor is cheaper in {cheaper} of {compared} countries.')
    graph = [pl.breadcrumb(url, [('Home', '/'), ('Compare', '/compare/'), (crumb, path)]), pl.webpage(url, title, desc)]
    top, foot = pl.shell(path, title, desc, graph, script='compare.js', brand=False)
    name = html.escape(p['name'])
    more = (f' For billing, channels and migration, see <a href="/compare/{p["more"]}/">the full comparison</a>.' if p.get('more') else '')
    tiles, found = findings(p)
    main = f"""<main id="main" class="tools-page cmp-page" data-competitor="{p['slug']}">
<div class="tool-frame">
  <nav class="tool-breadcrumb" aria-label="Breadcrumb"><a href="/">Home</a><span aria-hidden="true">/</span><a href="/compare/">Compare</a><span aria-hidden="true">/</span><span aria-current="page">{html.escape(crumb)}</span></nav>
  <div class="tools-heading"><span class="tool-eyebrow">PRICE COMPARISON</span><h1>{html.escape(crumb)} by Country, Compared with SecondFactor</h1><p class="tool-lead">What one OTP costs with SecondFactor compared with {p['what']}. SecondFactor&rsquo;s price is per OTP sent, whichever channel delivers it (WhatsApp, SMS, Viber or RCS), with delivery and verification included.{more}</p></div>

  {tiles}

  <div class="cmp-controls">
    <div class="pr-field"><label for="cmpSearch">Find a country</label><input class="pr-select sv-num" id="cmpSearch" type="search" placeholder="Nepal, IN, United&hellip;" autocomplete="off"></div>
    <div class="pr-field"><label for="cmpMode">Compare against</label><select class="pr-select" id="cmpMode"><option value="verify">{name} with verification fee</option><option value="sms">{name} SMS only</option></select></div>
    <div class="pr-field"><label for="cmpSort">Sort by</label><select class="pr-select" id="cmpSort"><option value="saving">Biggest saving first</option><option value="name">Country name</option><option value="worst">Smallest saving first</option></select></div>
    <div class="pr-field"><label for="cmpVolume">Monthly OTPs: <output id="cmpVolumeOut" for="cmpVolume">{VOLUME:,}</output></label><input type="range" id="cmpVolume" min="1000" max="1000000" step="1000" value="{VOLUME}" class="cmp-range"></div>
  </div>
  <p class="sv-help cmp-count" id="cmpCount" aria-live="polite">{html.escape(count)}</p>

  <div class="sv-table-wrap"><table class="sv-table cmp-table"><thead><tr><th scope="col">Country</th><th scope="col" class="num"><span data-mode-label>{name}</span><br><small>per OTP</small></th><th scope="col" class="num">SecondFactor<br><small>per OTP sent</small></th><th scope="col" class="num">You save<br><small>per OTP</small></th><th scope="col" class="num">You save<br><small>per month</small></th></tr></thead><tbody id="cmpTable">
{rows}
</tbody></table></div>
  <p class="sv-note cmp-note" id="cmpStamp">{stamp}</p>
  <p class="sv-note cmp-note">{name} figures are its published US-dollar list prices as described above; volume discounts, retries, failed attempts, sender registration and monthly fees are not included for either provider. SecondFactor prices are rounded up to four decimals. Countries not listed can still be sent to: <a href="/support/">contact us</a> for a rate. See every provider side by side in the <a href="/otp-price-index/">OTP price index</a>.</p>

  {found}

  <div class="tool-cta"><div><h2>Ready to switch?</h2><p>Start with $5 of free credit, or talk to us about volume pricing for your markets.</p></div><a class="tool-button" href="https://app.secondfactor.ai/signup" target="_blank" rel="noopener">Get started <span aria-hidden="true">&rarr;</span></a></div>
</div>
</main>"""
    return top + main + foot, cheaper, compared


def directory(stats):
    """-> the /compare/ page: every comparison, generated and hand-written."""
    path = '/compare/'
    url = pl.SITE + path
    title = 'Compare SecondFactor with Other OTP Providers'
    desc = ('SecondFactor compared with Twilio, Vonage, Plivo, AWS SNS, Firebase, Bird, Message Central and Sent: '
            'price per OTP by country, billing, channels and routing.')
    graph = [pl.breadcrumb(url, [('Home', '/'), ('Compare', path)]), pl.webpage(url, title, desc, 'CollectionPage')]
    top, foot = pl.shell(path, title, desc, graph, brand=False)
    cards = []
    for h in HAND_WRITTEN:
        cards.append(f'<a class="cmp-card" href="/compare/{h["path"]}/"><h3>{h["h"]}</h3><p>{h["p"]}</p><span>Read the comparison &rarr;</span></a>')
    prices = []
    for p in PROVIDERS:
        cheaper, compared = stats[p['path']]
        prices.append(f'<a class="cmp-card" href="/compare/{p["path"]}/"><h3>{html.escape(p["topic"].replace("Pricing", "pricing"))} by country</h3>'
                      f'<p>Price per OTP in every country. SecondFactor is cheaper in {cheaper} of {compared}.</p><span>See the prices &rarr;</span></a>')
    main = f"""<main id="main" class="tools-page cmp-page">
<div class="tool-frame">
  <nav class="tool-breadcrumb" aria-label="Breadcrumb"><a href="/">Home</a><span aria-hidden="true">/</span><span aria-current="page">Compare</span></nav>
  <div class="tools-heading"><span class="tool-eyebrow">COMPARE</span><h1>Compare SecondFactor with Other OTP Providers</h1><p class="tool-lead">How SecondFactor differs from the providers teams most often switch from, and what one OTP costs with each of them in every country. Prices come from each provider&rsquo;s own published list.</p></div>

  <h2 class="pi-h2">Product comparisons</h2>
  <div class="cmp-cards">{''.join(cards)}</div>

  <h2 class="pi-h2">Price by country</h2>
  <div class="cmp-cards">{''.join(prices)}</div>
  <p class="sv-note cmp-note">Want every provider in one table? See the <a href="/otp-price-index/">OTP price index</a>, or estimate your own bill with the <a href="/tools/savings-calculator/">savings calculator</a>.</p>

  <div class="tool-cta"><div><h2>Ready to switch?</h2><p>Start with $5 of free credit, or talk to us about volume pricing for your markets.</p></div><a class="tool-button" href="https://app.secondfactor.ai/signup" target="_blank" rel="noopener">Get started <span aria-hidden="true">&rarr;</span></a></div>
</div>
</main>"""
    return top + main + foot


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--check', action='store_true')
    args = ap.parse_args()
    outputs, stats = {}, {}
    for p in PROVIDERS:
        content, cheaper, compared = page(p)
        outputs[ROOT / 'compare' / p['path'] / 'index.html'] = content
        stats[p['path']] = (cheaper, compared)
    outputs[ROOT / 'compare' / 'index.html'] = directory(stats)
    pl.write_or_check(outputs, args.check)
    print(('Checked ' if args.check else 'Generated ') + f'{len(PROVIDERS)} comparison pages and the directory.')


if __name__ == '__main__':
    main()
