"""Canadian personal cards from FCAC's public comparison form and issuer listings."""

import html
import re
from datetime import date
from urllib.parse import urlencode, urljoin
from urllib.request import HTTPCookieProcessor, build_opener


FCAC = 'https://itools-ioutils.fcac-acfc.gc.ca/CCCT-OCCC/SearchFilter-eng.aspx'
PREFIX = 'ctl00$ctl00$MainContent$MainContent$'
ISSUERS = {
    'Royal Bank of Canada': 'RBC Royal Bank',
    'The Toronto-Dominion Bank': 'TD',
    'MBNA is a division of The Toronto-Dominion Bank': 'MBNA',
    'National Bank of Canada': 'National Bank',
    'Capital One Bank': 'Capital One',
    'BMO Bank of Montreal': 'BMO',
    'Tangerine Bank': 'Tangerine',
    'American Express': 'Amex Bank of Canada',
}


def text(fragment):
    return ' '.join(html.unescape(re.sub(r'<[^>]*>', ' ', fragment)).split())


def clean(fragment):
    return text(re.sub(r'<sup\b[^>]*>.*?</sup>', '', fragment, flags=re.S)).translate(
        str.maketrans('', '', '®™‡*'))


def key(card):
    issuer = ISSUERS.get(card['issuer'], card['issuer'])
    name = card['name'].lower()
    # Keep ION+ distinct from ION, and charge products distinct from credit cards.
    name = re.sub(r'\b(?:credit|card|desjardins|national bank|from american express)\b|\(canada\)', '', name)
    return issuer, re.sub('[^a-z0-9+]', '', name)


def _submit(session, page, **controls):
    # Carry the ASP.NET form fields and the session cookie through ordinary postbacks.
    form = page.split('<form method="post"', 1)[1].split('</form>', 1)[0]
    action = re.search(r'action="([^"]+)"', form)[1]
    values = dict(re.findall(r'<input type="hidden" name="([^"]+)" id="\w+" value="([^"]*)"', form))
    values.update({k if k.startswith('__') else PREFIX + k: v for k, v in controls.items()})
    with session.open(urljoin(FCAC, action), urlencode(values).encode(), timeout=25) as response:
        return response.read().decode()


def _results(session, page):
    count = int(re.search(r'lblSearchResultNumber">(\d+)', page)[1])
    seen = set()
    while True:
        for i, row in enumerate(page.split('$hfProductID"')[1:]):
            uid = re.search(r'value="([\da-f-]+)"', row)[1]
            if uid in seen:
                raise ValueError('FCAC repeated a result while paging')
            seen.add(uid)
            name = clean(re.search(r'<strong[^>]*>\s*<span>(.*?)</span>', row)[1])
            if re.search(r'\b(business|corporate|prepaid|commercial)\b', name, re.I):
                continue
            fields = {k: text(v) for k, v in re.findall(r'lbl(\w+)_\d+">([^<]+)', row)}
            issuer = fields['OrgName']
            fee = fields['AnnualFee']
            rates = [float(r) for r in re.findall(r'([\d.]+)%', fields['PurchaseInterestRate'])]
            card = dict(id='ca-fcac-' + uid, name=name, issuer=ISSUERS.get(issuer, issuer),
                        url=FCAC, source='FCAC', currency=fields['Currency'],
                        fee=0 if fee == 'No annual fee' else float(fee.split()[0].lstrip('$').replace(',', '')),
                        apr=rates[0] if rates else None)
            if len(rates) > 1:
                card['aprMax'] = rates[-1]
            if '(Charge Card)' in name:
                card['type'] = 'charge'
            if 'RewardsDisplay' in fields:
                rewards = re.findall(r'<span>([^<]+)</span>', row.split('lblRewardsDisplay', 1)[1])
                if rewards:
                    card['earnNote'] = 'FCAC reward categories: ' + ', '.join(map(text, rewards))
            yield card, page, i
        if len(seen) == count and count:
            return
        # The first link after the highlighted page is either the next number or “…”.
        link = re.search(r"""dpSearchResult"><.*?btn-primary">\d+</span>.*?__doPostBack\('([^']+)'""",
                         html.unescape(page))
        if not link or len(seen) >= count:
            raise ValueError(f'FCAC returned {len(seen)} of {count} results')
        page = _submit(session, page, ddlResultSorting='AnnualFee', __EVENTTARGET=link[1], __EVENTARGUMENT='')


def _detail(session, card, page, i):
    detail = _submit(session, page, ddlResultSorting='AnnualFee',
                     **{f'lvSearchResult$ctrl{i}$btnViewItemDetail': 'View details'})
    if 'lblProductUrlTitle' not in detail:
        raise ValueError('FCAC did not return a product detail page')
    link = re.search(r'href="(https://[^"\s]+)"', detail.split('lblProductUrlTitle')[1].split('lblNameOfBankTitle')[0])
    if link:
        card['url'] = html.unescape(link[1])
    info = text(detail.split('lblInteresrRateTitle')[1].split('lblRewardsTitle')[0])
    advance = re.search(r'Cash advance: ([\d.]+)%(?: - ([\d.]+)%)?', info)
    if advance:
        card['advance'] = float(advance[1])
        if advance[2]:
            card['advanceMax'] = float(advance[2])
    fx = re.search(r'Foreign conversion fee (?:([\d.]+)% of value|No fee)', info)
    if fx:
        card['fx'] = float(fx[1] or 0)
    benefits = re.search(r'lblOtherBenefitTitle.*?<span>(.*?)</span>', detail, re.S)
    if benefits:
        items = [b for b in map(text, benefits[1].splitlines())
                 if b not in ('', 'N/A', 'None') and not b.startswith('FCAC retrieved information')]
        if items:
            card['benefits'] = items


def fcac(seen):
    session = build_opener(HTTPCookieProcessor())
    with session.open(FCAC, timeout=25) as response:
        start = response.read().decode()
    options = _submit(session, start, ddlProvince=2, rblCurrency=14, rblCarryBalance='No',
                      btnShowMoreFilters='Show more optional filters')
    # BC includes the national catalogue and BC credit unions; add Quebec pricing,
    # US-dollar accounts, and the Alberta-only institution without re-paging Canada.
    prices = set()
    for province, currency in ((2, 14), (9, 14), (2, 15), (1, 14)):
        form = options
        filters = dict(ddlProvince=province, rblCurrency=currency, rblCarryBalance='No',
                       rblAreYouaStudent='Yes', rblLookingForSecuredCard='No')
        # Student=Yes includes the ordinary, student and secured products. The
        # secured-only filter also returns standard cards offered against collateral.
        if province == 1:
            org = re.search(r'<option value="([^"]+)">Servus Credit Union</option>', options)[1]
            form = _submit(session, options, **filters, ddlOrganiznation=org,
                           btnSelectOrganization='Add this institution')
        page = _submit(session, form, **filters, btnSearch='Search')
        for card, page, i in _results(session, page):
            name = re.sub(r' (?:\((?:Non-)?Quebec\)|- QC)$', '', card['name'])
            price = (key(dict(issuer=card['issuer'], name=name)), card['fee'], card['apr'], card.get('aprMax'))
            if price in prices:
                continue
            prices.add(price)
            if key(card) not in seen:
                _detail(session, card, page, i)
                yield card


def scotia(fetch):
    url = 'https://www.scotiabank.com/ca/en/personal/credit-cards/compare-cards.html'
    for block in fetch(url).decode().split('<h3')[1:]:
        if 'Purchase interest rate' not in block:
            continue
        name = clean(block.split('>', 1)[1].split('</h3>')[0])
        terms = text(block)
        rates = re.search(r'Annual fee \$([\d.]+) Purchase interest rate ([\d.]+)% Cash advance rate ([\d.]+)%', terms)
        link = re.search(r'href="(https://www.scotiabank.com/ca/en/personal/credit-cards/[^"?]+\.html)', block)
        if not rates or not link:
            raise ValueError(f'Unrecognized Scotiabank terms: {name}')
        card = dict(id='ca-scotia-' + link[1].split('/')[-1][:-5], issuer='Scotiabank', name=name,
                    url=link[1], source='Scotiabank', fee=float(rates[1]), apr=float(rates[2]),
                    advance=float(rates[3]), currency='USD' if 'U.S. Dollar' in name else 'CAD')
        offer = clean(block.split('</h3>', 1)[1].split('Annual fee', 1)[0])
        if offer:
            card['offer'] = offer
        earn = re.search(r'You could earn (Up to [\d.]+(% cash back|X the points))', terms, re.I)
        if earn:
            card['earnNote'] = earn[1]
            card['rewardType'] = 'cash' if '%' in earn[2] else 'points'
        yield card


def td(fetch):
    url = 'https://www.td.com/ca/en/personal-banking/products/credit-cards/student'
    for block in fetch(url).decode().split('<h2>')[1:]:
        # Only separate offers explicitly identified as student promotions.
        if 'STU-OFFER' not in block.split('Annual Fee')[0]:
            continue
        name = clean(block.split('</h2>')[0])
        rates = re.search(r'\$([\d.]+) Annual Fee ([\d.]+)% Interest: Purchases ([\d.]+)% Interest: Cash Advances', clean(block))
        offer = re.search(r'<p>([^<]*Earn .*?)</p>', block, re.S)
        if rates and offer:
            yield dict(id='ca-td-student-' + re.sub(r'\W+', '-', name.lower()), issuer='TD',
                       name=name + ' (student offer)', url=url, source='TD', fee=float(rates[1]),
                       apr=float(rates[2]), advance=float(rates[3]), offer=clean(offer[1]).replace('. .', '.'))


def home():
    # Dated issuer disclosure, not a live refresh: Home Trust challenges automated requests.
    url = 'https://www.hometrust.ca/en/credit-cards/secured-visa-card'
    for label, fee, apr in [('No annual fee', 0, 19.99), ('Low rate', 59, 14.90)]:
        yield dict(id='ca-home-trust-' + label.lower().replace(' ', '-'), issuer='Home Trust',
                   name=f'Home Trust Secured Visa ({label})', source='Home Trust', url=url,
                   date='2026-12-18', fee=fee, apr=apr,
                   eligibility='$500 to $10,000 security deposit. Not available in Quebec.')


def rbc(fetch):
    url = 'https://www.rbcroyalbank.com/credit-cards/no-fee/rbc-visa-platinum.html'
    page = fetch(url).decode()

    def price(field):
        match = re.search(fr'"{field}":\s*"\$?([\d.]+)', page)
        if not match:
            raise ValueError(f'RBC Visa Platinum missing {field}')
        return float(match[1])

    yield dict(id='ca-rbc-visa-platinum', issuer='RBC Royal Bank', name='RBC Visa Platinum',
               source='RBC Royal Bank', url=url, fee=price('annual_fee'), apr=price('purchase_rate'),
               advance=price('cash_advance_rate'))


def normalize(offers):
    today = date.today().isoformat()
    for card in offers:
        card['country'] = 'ca'
        card.setdefault('date', today)
        name = card['name'].lower()
        if 'student' in name:
            card['student'] = True
        if 'secured' in name:
            card['secured'] = True
        rewards = card.get('earnNote', '').lower()
        if 'cash back' in name or 'cashback' in name or rewards == 'fcac reward categories: cash back':
            card['rewardType'] = 'cash'
        for network in ('visa', 'mastercard', 'american express'):
            if network in name or network in card['url'].lower():
                card['network'] = 'amex' if network == 'american express' else network
                break
        yield card
