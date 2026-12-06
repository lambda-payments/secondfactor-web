#!/usr/bin/env python3
"""Render the country landing pages from country/_source/index.html. No build needed to serve.

Every page, India included, also gets a "What one OTP costs in <country>, by provider" table
built from data/pricing.json and data/competitors/*.json. It sits between the
PRICE-COMPARISON markers and is rewritten whenever the price data changes (the two price
workflows do).

country/local/<slug>.html, when present, replaces the shared middle and the FAQ and removes
noindex. Only those pages are meant to be indexed. Tokens in a local file: {{PRICE}},
{{PRICE_DATE}}, {{PROSE}}. The other pages keep the shared middle and stay noindex.
"""
import argparse
import html
import json
from pathlib import Path
import re

import pricelib as pl

ROOT = Path(__file__).resolve().parents[1]
# Hand-edited layout. country/india/index.html is generated from this file, like the other
# country pages, so a price refresh cannot wipe the India article. Jekyll does not publish
# a directory whose name starts with _.
SOURCE = ROOT / 'country/_source/index.html'
OUT_INDIA = ROOT / 'country/india/index.html'
LOCAL_DIR = ROOT / 'country/local'
COUNTRIES = json.loads((ROOT / 'country/countries.json').read_text())
SLOT = '<!-- price-comparison-slot -->'
SHARED_RE = re.compile(r'<!-- SHARED:START -->.*?<!-- SHARED:END -->\n?', re.S)
FAQ_RE = re.compile(r'<!-- LOCAL-FAQ:START -->.*?<!-- LOCAL-FAQ:END -->', re.S)
META_RE = re.compile(r'<!-- (title|description|h1|lede): (.*?) -->')
ROBOTS_INDEX = 'index, follow, max-image-preview:large, max-snippet:-1'
ROBOTS_NOINDEX = 'noindex, follow'
_rows, _fetched = pl.secondfactor()
DATA = (_rows, _fetched, pl.providers())


def replace_once(source, old, new, missing_ok=False):
    count = source.count(old)
    if count == 0 and missing_ok:
        return source
    if count != 1:
        raise ValueError(f'Expected one template fragment: {old[:90]}')
    return source.replace(old, new, 1)


def set_robots(page, indexable):
    content = ROBOTS_INDEX if indexable else ROBOTS_NOINDEX
    updated, n = re.subn(r'<meta name="robots" content="[^"]*">',
                         f'<meta name="robots" content="{content}">', page, count=1)
    if n != 1:
        raise ValueError('robots meta missing')
    return updated


def parse_local(text):
    """A country/local/<slug>.html file: meta comments, an article, then <!-- FAQ --> and <details>."""
    meta = {key: value.strip() for key, value in META_RE.findall(text)}
    body = META_RE.sub('', text).strip()
    faq = None
    if '<!-- FAQ -->' in body:
        body, faq = body.split('<!-- FAQ -->', 1)
        body, faq = body.strip(), faq.strip()
    return meta, body, faq


def fill_tokens(text, prose, iso):
    rows, fetched, _provs = DATA
    price = next(row['price'] for row in rows if row['country'] == iso)
    return (text.replace('{{PRICE}}', pl.usd4(price))
                .replace('{{PRICE_DATE}}', pl.long_date(fetched))
                .replace('{{PROSE}}', prose))


def apply_meta(page, meta):
    """Override the title, description, h1 and hero lede when the local file sets them."""
    if 'title' in meta:
        old = re.search(r'<title>(.*?)</title>', page).group(1)
        new = html.escape(meta['title'])
        page = page.replace(f'<title>{old}</title>', f'<title>{new}</title>', 1)
        page = page.replace(f'content="{old}"', f'content="{new}"')
        page = page.replace(f'"name": "{html.unescape(old)}"', f'"name": "{meta["title"]}"')
    if 'description' in meta:
        old = re.search(r'<meta name="description" content="([^"]*)">', page).group(1)
        page = page.replace(old, html.escape(meta['description'], quote=True))
    if 'h1' in meta:
        page = re.sub(r'(<h1\b[^>]*>)(.*?)(</h1>)',
                      lambda m: m.group(1) + html.escape(meta['h1']) + m.group(3), page, count=1, flags=re.S)
    if 'lede' in meta:
        page = re.sub(r'(<p style="font:300 17\.5px/1\.7 Sora[^"]*">)(.*?)(</p>)',
                      lambda m: m.group(1) + meta['lede'] + m.group(3), page, count=1, flags=re.S)
    return page


def load_local(slug):
    path = LOCAL_DIR / f'{slug}.html'
    if not path.exists():
        return None
    return parse_local(path.read_text())


BLOCK = re.compile(r'<!-- PRICE-COMPARISON:START -->.*?<!-- PRICE-COMPARISON:END -->', re.S)
VOLUME = 100000


def price_block(prose, iso, data):
    """-> the provider price table for one country, wrapped in its markers."""
    rows, fetched, provs = data
    price = next(r['price'] for r in rows if r['country'] == iso)
    ranked = pl.ranking(iso, price, provs)
    place = [label for label, _ in ranked].index('SecondFactor') + 1
    # The ranking is stated only when SecondFactor is lowest; the table below shows every price.
    lead = f'SecondFactor charges {pl.usd4(price)} per OTP sent to {prose}'
    lead += f', the lowest of the {len(ranked)} published prices below.' if place == 1 else '.'
    twilio = provs[0]['cost'](iso)
    if twilio is not None and twilio != price:
        pct = abs(twilio - price) / twilio * 100
        lead += (f' At {VOLUME:,} OTPs a month that is {pl.usd_int(price * VOLUME)}, against '
                 f'{pl.usd_int(twilio * VOLUME)} with Twilio Verify ({pct:.0f}% {"less" if price < twilio else "more"}).')
    basis = {p['label']: p['short'] for p in provs}
    body = []
    for label, cost in ranked:
        ours = label == 'SecondFactor'
        note = 'per OTP sent, verification included' if ours else basis[label]
        if ours:
            diff = '&mdash;'
        elif cost == price:
            diff = 'Same price'
        else:
            diff = f'{pl.usd4(abs(cost - price))} {"more" if cost > price else "less"}'
        row = '<tr class="cp-us">' if ours else '<tr>'
        body.append(f'          {row}<td>{html.escape(label)}<small>{html.escape(note)}</small></td>'
                    f'<td class="num">{pl.usd4(cost)}</td><td class="num">{pl.usd_int(cost * VOLUME)}</td><td class="num">{diff}</td></tr>')
    dates = sorted(p['data']['fetched_at'] for p in provs)
    quote = '' if place == 1 else (f' Sending high volume to {prose}? <a href="/support/">Tell us your current rate</a> '
                                   'and ask for a custom quote.')
    return f'''<!-- PRICE-COMPARISON:START -->
  <section class="country-content country-prices" aria-labelledby="country-prices-title" style="padding:0 40px 76px">
    <div style="max-width:1120px;margin:0 auto">
      <h2 id="country-prices-title" style="font:300 clamp(26px,3vw,36px)/1.14 Sora,system-ui,sans-serif;letter-spacing:-.025em;margin:0 0 16px;max-width:26ch">What One OTP Costs in {prose}, by Provider</h2>
      <p class="cp-lead">{lead}</p>
      <div class="cp-wrap"><table class="cp-table">
        <thead><tr><th scope="col">Provider</th><th scope="col" class="num">Price per OTP</th><th scope="col" class="num">{VOLUME:,} OTPs a month</th><th scope="col" class="num">Against SecondFactor</th></tr></thead>
        <tbody>
{chr(10).join(body)}
        </tbody>
      </table></div>
      <p class="cp-note">Published US-dollar list prices, cheapest first. SecondFactor&rsquo;s is from {pl.long_date(fetched)}; the others were read from each provider&rsquo;s public price list between {pl.long_date(dates[0])} and {pl.long_date(dates[-1])}. Twilio Verify and Vonage Verify are the SMS price plus their fee for each successful verification. Volume discounts, retries, sender registration and monthly fees are not included for any provider.{quote} See every country in the <a href="/otp-price-index/">OTP price index</a>.</p>
    </div>
  </section>
<!-- PRICE-COMPARISON:END -->'''


def render_country(template, country):
    name, prose = country['name'], country['prose_name']
    slug, dial = country['slug'], country['dial']
    page = template
    # Replace entire India-specific passages before localizing shared labels.
    description = (f'Send and verify OTPs in {prose} with SecondFactor. '
                   'One API for cost-based routing, automatic fallback and managed verification.')
    old_description = re.search(r'<meta name="description" content="([^"]+)">', page)[1]
    page = page.replace(old_description, description)
    page = replace_once(page,
        'Verify users in India through SMS, WhatsApp, Viber and RCS. One API handles code generation, cost-based routing and automatic fallback.',
        f'Verify users in {prose} through one API. SecondFactor handles code generation, cost-based routing and automatic fallback.')
    # These sentences live in the shared middle. Indexable countries replace that middle, so the
    # sentences are absent there and the shell is localized without them.
    page = replace_once(page,
        'Send codes to Indian mobile numbers using your registered sender and OTP template.',
        f'Reach mobile users in {prose} without requiring a messaging app.', missing_ok=True)
    page = replace_once(page,
        'Use free credits to send a real OTP to an Indian number. See the route, then verify the code.',
        f'Use free credits to send a real OTP to a number in {prose}. See the route, then verify the code.', missing_ok=True)
    page = replace_once(page, 'to Indian numbers across', f'to numbers in {prose} across', missing_ok=True)
    page = replace_once(page, '+91 98XXX XXX21', country['masked_example'], missing_ok=True)
    page = replace_once(page,
        'Availability depends on sender approvals and the recipient&rsquo;s device and network.',
        f'Channel availability in {prose} depends on your account, sender approvals and recipient support.', missing_ok=True)
    faq = '<details><summary><span>{}</span><i aria-hidden="true">+</i></summary><p>{}</p></details>'
    old = re.search(r'<details><summary><span>Do I Need DLT Registration\?.*?</details>', page)[0]
    page = replace_once(page, old, faq.format(
        f'How Do I Set Up OTP Delivery in {prose}?',
        f'Connect your chosen channels and complete their sender and template approvals. '
        f'Our team can confirm the setup needed for your traffic to {prose}.'))
    old = re.search(r'<details><summary><span>How Do I Format Indian Phone Numbers\?.*?</details>', page)[0]
    page = replace_once(page, old, faq.format(
        f'How Do I Format Phone Numbers in {prose}?',
        f'{country["number_format"]} Example format: <code>{country["example"]}</code>.'))
    page = replace_once(page,
        'SMS, WhatsApp, Viber and RCS through one API. Enable the channels you need; routing depends on sender approvals and recipient availability.',
        f'SecondFactor supports SMS, WhatsApp, Viber and RCS through one API. '
        f'Availability in {prose} depends on your account, sender approvals and recipient support.')
    # Natural articles belong in prose, never in rate keys, breadcrumbs or page titles.
    for prefix in ('in ', 'to ', 'for ', 'Outside '):
        page = page.replace(prefix + 'India', prefix + prose)
    page = page.replace('your India setup', f'your {country["short_name"]} setup')
    page = page.replace('data-price-country="IN"', f'data-price-country="{country["iso"]}"')
    page = page.replace('INDIA +91', country['short_name'].upper() + ' ' + dial)
    page = page.replace('india', slug).replace('India', name).replace('+91', dial)
    if re.search(r'\bIndia\b|\bIndian\b|\bDLT\b|\bTRAI\b|\+91', page):
        raise ValueError(f'India content remains in {slug}')
    return page.replace(SLOT, price_block(prose, country['iso'], DATA), 1)


def render_index(template):
    head = template[:template.index('<body>')]
    title = 'OTP Delivery by Country | SecondFactor.ai'
    description = 'Explore OTP delivery and verification with SecondFactor by country, including dialing codes, setup guidance and indicative pricing.'
    head = re.sub(r'<title>.*?</title>', '<title>' + title + '</title>', head)
    head = re.sub(r'(name="description" content=")[^"]*', r'\g<1>' + description, head)
    head = re.sub(r'(property="og:title" content=")[^"]*', r'\g<1>' + title, head)
    head = re.sub(r'(name="twitter:title" content=")[^"]*', r'\g<1>' + title, head)
    head = re.sub(r'((?:property="og:description"|name="twitter:description") content=")[^"]*', r'\g<1>' + description, head)
    head = head.replace('/country/india/', '/country/')
    structured = {'@context':'https://schema.org','@graph':[
        {'@type':'BreadcrumbList','@id':'https://secondfactor.ai/country/#breadcrumb','itemListElement':[
            {'@type':'ListItem','position':1,'name':'Home','item':'https://secondfactor.ai/'},
            {'@type':'ListItem','position':2,'name':'Countries','item':'https://secondfactor.ai/country/'}]},
        {'@type':'CollectionPage','@id':'https://secondfactor.ai/country/#webpage','url':'https://secondfactor.ai/country/',
         'name':title,'description':description,'inLanguage':'en','isPartOf':{'@id':'https://secondfactor.ai/#website'},
         'breadcrumb':{'@id':'https://secondfactor.ai/country/#breadcrumb'}}]}
    head = re.sub(r'<script type="application/ld\+json">.*?</script>', '<script type="application/ld+json">\n'+json.dumps(structured,indent=2)+'\n</script>',head,flags=re.S)
    chrome = template[template.index('<body>'):template.index('<main')]
    footer = template[template.index('<footer'):]
    all_countries = sorted(COUNTRIES + [{'name':'India','slug':'india','dial':'+91','iso':'IN'}],key=lambda c:c['name'])
    cards = []
    for c in all_countries:
        cards.append(f'''      <a class="cell" href="/country/{c['slug']}/" style="color:var(--fg)">
        <h2 class="h3">{html.escape(c['name'])}</h2>
        <p class="s">{c['dial']} &middot; <span data-price-country="{c['iso']}">&mdash;</span> / OTP sent</p>
        <span class="lbl" style="color:var(--ac)">View Country &rarr;</span>
      </a>''')
    main = '''<main style="flex:1">
  <section class="sec country-content">
    <h1 class="h2" style="margin:18px 0 16px">OTP Delivery by Country</h1>
    <p class="p" style="max-width:64ch">Explore delivery, verification and setup for each destination. Prices are per OTP sent and quoted in USD.</p>
    <div class="grid g4" style="grid-template-columns:repeat(4,minmax(0,1fr));margin-top:36px">
''' + '\n'.join(cards) + '''
    </div>
  </section>
</main>
'''
    return head + chrome + main + footer


def publish_local(page, slug, prose, iso, meta, body, faq):
    filled_body = fill_tokens(body, prose, iso)
    filled_faq = fill_tokens(faq, prose, iso) if faq else None
    if '<!-- SHARED:SLOT -->' in page:
        page = page.replace('<!-- SHARED:SLOT -->', filled_body, 1)
    else:
        page = SHARED_RE.sub(filled_body + '\n\n', page, count=1)
    if filled_faq:
        if not FAQ_RE.search(page):
            raise ValueError(f'FAQ markers missing while applying {slug}')
        page = FAQ_RE.sub('<!-- LOCAL-FAQ:START -->\n' + filled_faq + '\n<!-- LOCAL-FAQ:END -->', page, count=1)
    page = apply_meta(page, meta)
    return set_robots(page, True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='Check generated HTML without writing files')
    args = parser.parse_args()
    raw = SOURCE.read_text()
    if '<!-- SHARED:START -->' not in raw or '<!-- LOCAL-FAQ:START -->' not in raw:
        raise SystemExit('country/_source/index.html is missing SHARED or LOCAL-FAQ markers')
    # The shared middle stays in the source file. Pages with country/local/<slug>.html replace it.
    shell = SHARED_RE.sub('<!-- SHARED:SLOT -->\n\n', raw, count=1)
    shell = BLOCK.sub(SLOT, shell, count=1)
    full = BLOCK.sub(SLOT, raw, count=1)
    outputs = {}
    india_local = load_local('india')
    if india_local is None:
        raise SystemExit('country/local/india.html is required so the India page is not the shared template')
    india_page = publish_local(BLOCK.sub(lambda m: price_block('India', 'IN', DATA), raw, count=1),
                               'india', 'India', 'IN', *india_local)
    outputs[OUT_INDIA] = india_page
    for c in COUNTRIES:
        local = load_local(c['slug'])
        if local is None:
            page = set_robots(render_country(full, c), False)
        else:
            page = render_country(shell, c)
            page = publish_local(page, c['slug'], c['prose_name'], c['iso'], *local)
        outputs[ROOT/'country'/c['slug']/'index.html'] = page
    directory = set_robots(render_index(full), False)
    outputs[ROOT/'country/index.html'] = directory
    stale = []
    for path, content in outputs.items():
        if args.check:
            if not path.exists() or path.read_text() != content: stale.append(str(path.relative_to(ROOT)))
        else:
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_text(content)
    if stale: raise SystemExit('Regenerate pages: '+', '.join(stale))
    indexed = ['india'] + [c['slug'] for c in COUNTRIES if (LOCAL_DIR / f"{c['slug']}.html").exists()]
    print(('Checked' if args.check else 'Generated') + ' 20 country pages and the country index.')
    print('Indexable: ' + ', '.join(indexed))


if __name__ == '__main__':
    main()
