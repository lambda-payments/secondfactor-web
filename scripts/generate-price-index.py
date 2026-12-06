#!/usr/bin/env python3
"""Generate /otp-price-index/: the published price of one OTP in every country SecondFactor
lists, next to eight other providers' published prices.

The whole table is written into the HTML, so it can be read without JavaScript; js/price-index.js
only adds the country filter. Data comes from data/pricing.json and data/competitors/*.json, so
run this again whenever either changes (the two price workflows do).

    python3 scripts/generate-price-index.py            # write the page
    python3 scripts/generate-price-index.py --check    # fail if the page is out of date
"""
import argparse
import html
import json
from statistics import median

import pricelib as pl

PATH = '/otp-price-index/'
OUT = pl.ROOT / 'otp-price-index' / 'index.html'


def country_links():
    """-> {ISO code: /country/<slug>/} for the countries that have a landing page."""
    pages = json.loads((pl.ROOT / 'country' / 'countries.json').read_text())
    links = {c['iso']: f'/country/{c["slug"]}/' for c in pages}
    links['IN'] = '/country/india/'
    return links


def render():
    rows, fetched = pl.secondfactor()
    provs = pl.providers()
    links = country_links()
    n = len(rows)

    lowest = top3 = 0
    body = []
    for r in rows:
        costs = [p['cost'](r['country']) for p in provs]
        ranked = pl.ranking(r['country'], r['price'], provs)
        place = [label for label, _ in ranked].index('SecondFactor') + 1
        lowest += place == 1
        top3 += place <= 3
        floor = ranked[0][1]
        name = html.escape(r['name'])
        if r['country'] in links:
            name = f'<a href="{links[r["country"]]}">{name}</a>'
        cells = [f'<td>{name} <span class="cmp-code">{r["country"]}</span></td>']
        for cost in [r['price']] + costs:
            if cost is None:
                cells.append('<td class="num"><span class="cmp-muted">&mdash;</span></td>')
            else:
                cells.append(f'<td class="num{" pi-low" if cost == floor else ""}">{pl.usd4(cost)}</td>')
        body.append('<tr>' + ''.join(cells) + '</tr>')

    twilio = provs[0]
    cheaper = [(twilio['cost'](r['country']) - r['price']) / twilio['cost'](r['country']) * 100
               for r in rows if twilio['cost'](r['country']) is not None and twilio['cost'](r['country']) > r['price']]
    compared = sum(1 for r in rows if twilio['cost'](r['country']) is not None)

    title = f'OTP Price Index: SMS OTP Cost in {n} Countries'
    desc = (f'What one OTP costs in {n} countries with SecondFactor, Twilio Verify, Vonage Verify, Plivo, AWS SNS, '
            'Firebase, Bird, Message Central and Sent.')
    url = pl.SITE + PATH
    graph = [
        pl.breadcrumb(url, [('Home', '/'), ('OTP price index', PATH)]),
        pl.webpage(url, title, desc),
        {'@type': 'Dataset', '@id': url + '#dataset', 'name': f'OTP price index: price per OTP in {n} countries across nine providers',
         'description': desc, 'url': url, 'dateModified': fetched[:10], 'isAccessibleForFree': True,
         'creator': {'@id': pl.SITE + '/#organization'},
         'variableMeasured': 'Published price in US dollars of sending one OTP to a mobile number in the country',
         'distribution': [{'@type': 'DataDownload', 'encodingFormat': 'application/json',
                           'contentUrl': pl.SITE + '/data/pricing.json'}]},
    ]
    top, foot = pl.shell(PATH, title, desc, graph, script='price-index.js', brand=False)

    head = ''.join(f'<th scope="col" class="num">{html.escape(p["label"])}<br><small>{html.escape(p["short"])}</small></th>' for p in provs)
    method = ''.join(
        f'<li><b>{html.escape(p["label"])}</b> ({pl.long_date(p["data"]["fetched_at"])}): {html.escape(p["data"]["basis"])}'
        + (f' {html.escape(p["data"]["verify_fee_note"])}' if p['data'].get('verify_fee_note') else '')
        + f' Source: <a href="{html.escape(p["data"]["source_page"], quote=True)}" target="_blank" rel="noopener nofollow">'
        + html.escape(p['data']['source_page'].split('//', 1)[1].rstrip('/')) + '</a>.'
        + f' <a href="{p["compare"]}">{html.escape(p["label"])} and SecondFactor compared</a>.</li>'
        for p in provs)

    main = f'''<main id="main" class="tools-page cmp-page pi-page">
<div class="tool-frame">
  <nav class="tool-breadcrumb" aria-label="Breadcrumb"><a href="/">Home</a><span aria-hidden="true">/</span><span aria-current="page">OTP price index</span></nav>
  <div class="tools-heading"><span class="tool-eyebrow">OTP PRICE INDEX</span><h1>OTP Price Index: What One OTP Costs in {n} Countries</h1><p class="tool-lead">The published price of sending one OTP to a mobile number in each country, for SecondFactor and eight other providers. Every figure comes from the provider&rsquo;s own public price list, in US dollars. The lowest price in each row is marked.</p></div>

  <ul class="pi-facts">
    <li><b>{lowest} of {n}</b><span>countries where SecondFactor has the lowest published price</span></li>
    <li><b>{top3} of {n}</b><span>countries where SecondFactor is among the three lowest</span></li>
    <li><b>{median(cheaper):.0f}%</b><span>median saving against Twilio Verify, across the {len(cheaper)} of {compared} countries where SecondFactor costs less</span></li>
  </ul>

  <div class="cmp-controls pi-controls">
    <div class="pr-field"><label for="piSearch">Find a country</label><input class="pr-select sv-num" id="piSearch" type="search" placeholder="Nepal, IN, United&hellip;" autocomplete="off"></div>
  </div>
  <p class="sv-help cmp-count" id="piCount" aria-live="polite">{n} countries. SecondFactor prices from {pl.long_date(fetched)}.</p>

  <div class="sv-table-wrap"><table class="sv-table cmp-table pi-table"><thead><tr><th scope="col">Country</th><th scope="col" class="num">SecondFactor<br><small>per OTP sent</small></th>{head}</tr></thead>
<tbody id="piTable">
{chr(10).join(body)}
</tbody></table></div>

  <h2 class="pi-h2">How the prices are measured</h2>
  <p class="sv-note cmp-note">SecondFactor&rsquo;s price is per OTP sent, whichever channel delivers it (WhatsApp, SMS, Viber or RCS), with delivery and verification included, rounded up to four decimals. The other columns are each provider&rsquo;s published list price for one OTP by SMS. Volume discounts, retries, failed attempts, sender registration and monthly fees are not included for any provider. A dash means the provider publishes no price for that country.</p>
  <ul class="pi-method">{method}</ul>
  <p class="sv-note cmp-note">Sending high volume to one of these countries? <a href="/support/">Tell us your current rate</a> and ask for a custom quote. The SecondFactor list is also available as <a href="/data/pricing.json">JSON</a>, and each provider has its own <a href="/compare/">country-by-country comparison</a>.</p>

  <div class="tool-cta"><div><h2>Send your first OTP</h2><p>Start with $5 of free credit, or talk to us about volume pricing for your markets.</p></div><a class="tool-button" href="https://app.secondfactor.ai/signup" target="_blank" rel="noopener">Get started <span aria-hidden="true">&rarr;</span></a></div>
</div>
</main>'''
    return top + main + foot


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--check', action='store_true')
    args = ap.parse_args()
    pl.write_or_check({OUT: render()}, args.check)
    print(('Checked' if args.check else 'Generated') + ' the OTP price index.')


if __name__ == '__main__':
    main()
