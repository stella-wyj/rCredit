"""Supplement US listings with the latest semiannual CFPB survey, not live offers."""
import re
from datetime import date
from io import BytesIO
from xml.etree import ElementTree as ET
from zipfile import ZipFile

PAGE = 'https://www.consumerfinance.gov/data-research/credit-card-data/terms-credit-card-plans-survey/'


def _rows(blob):
    # The CFPB workbook has one worksheet, sparse cells and a preamble above the header.
    with ZipFile(BytesIO(blob)) as book:
        strings = [''.join(s.itertext()) for s in ET.fromstring(book.read('xl/sharedStrings.xml'))]
        header = {}
        with book.open('xl/worksheets/sheet1.xml') as sheet:
            for _, row in ET.iterparse(sheet):
                if not row.tag.endswith('}row'):
                    continue
                fields = {}
                for cell in row:
                    value = cell.findtext('{*}v')
                    if not value:
                        continue
                    column = cell.get('r').rstrip('0123456789')
                    if cell.get('t') == 's':
                        value = strings[int(value)]
                        # Issuer free text is capped at 255 characters in the published file.
                        value = ' '.join(value.split()) + ('…' if len(value) == 255 else '')
                    fields[header.get(column, column)] = value
                row.clear()
                if not header:
                    if 'Institution Name' in fields.values():
                        header = fields
                elif fields:
                    yield fields


# Reconcile legal names with common issuer names before matching products.
_ISSUERS = {
    'American Express National Bank': 'American Express', 'Bank Of America': 'Bank of America',
    'Barclays Bank Delaware': 'Barclays', "Boeing Employees' Credit Union": 'BECU',
    'Citibank, N.A.': 'Citi', 'Citizens Bank': 'Citizens', 'First National Bank Of Omaha': 'FNBO',
    'First National Bank of Omaha': 'FNBO',
    'Goldman Sachs Bank Usa': 'Goldman Sachs', 'Jpmorgan Chase Bank': 'Chase',
    'Pentagon Federal Credit Union': 'PenFed', 'PenFed Credit Union': 'PenFed',
    'Pnc Bank': 'PNC Bank', 'Synchrony Financial': 'Synchrony', 'Td Bank': 'TD Bank',
    'Td Bank Usa': 'TD Bank', 'Truist Bank': 'Truist', 'U.S. Bancorp': 'U.S. Bank',
    'Usaa Federal Savings Bank': 'USAA Federal Savings Bank', 'Webbank': 'WebBank',
    'Wells Fargo Bank': 'Wells Fargo',
}
_ALIASES = {
    'allwaysrewards': 'allegiantallwaysrewards', 'hawaiian': 'hawaiianairlinesbankofhawaii',
    'milesandmore': 'lufthansamilesandmore', 'discoveritsecured': 'discoveritsecuredcashback',
    'savorrewards': 'savorcashrewards', 'quicksilverrewards': 'quicksilver',
    'amazonrewards': 'amazon', 'amazonprimerewards': 'prime',
    'ihgpremier': 'ihgonerewardspremier', 'ihgtraveler': 'ihgonerewardstraveler',
    'marriottbonvoybountiful': 'marriottbonvoybountifultravel',
    'aadvantagemileup': 'americanairlinesaadvantagemileup',
    'pathfinderrewards': 'pathfinder', 'onepaycashrewards': 'walmartonepaycashrewards',
    'scorerewards': 'dicks', 'sams': 'samsclub', 'targetcircle': 'target', 'onekey': 'expediaonekey',
    'usaarateadvantage': 'usaarateadvantageplatinum',
}


def _issuer(label):
    label = label.removesuffix(', National Association').removesuffix(' (Bread Financial)')
    return _ISSUERS.get(label, label)


def _slug(text):
    return re.sub('[^a-z0-9]+', '-', text.lower().replace('+', ' plus ')).strip('-')


def _match(issuer, name):
    # Only use this looser key against OpenCard. Keep separate issuer-reported variants.
    issuer = {'Discover': 'Capital One', 'Comenity Bank': 'Comenity Capital Bank',
              'Elan Financial Services': 'U.S. Bank'}.get(issuer, issuer)
    text = name.lower().replace('+', ' plus ').replace('&', 'and').replace(issuer.lower(), '')
    text = re.sub(r'\b(?:the|by|from|for|exclusively|credit|card|consumer|visa|mastercard|'
                  r'world(?: elite| legend)?|signature|sig|american express|infinite|navy federal|'
                  r'harvard fcu|fnbo|usb|penfed|npsl|gas and restaurant|ranged apr offering)\b', '', text)
    key = re.sub('[^a-z0-9]', '', text)
    if issuer == 'BECU' and key == 'traditional':
        key = 'lowrate'
    return issuer, _ALIASES.get(key, key) or _slug(name)


def _network(name):
    nets = set(re.findall(r'\b(?:visa|master ?card|american express|discover|mc)\b', name.lower()))
    if len(nets) == 1:
        net = nets.pop().replace(' ', '')
        return {'americanexpress': 'amex', 'mc': 'mastercard'}.get(net, net)


def _percent(row, field):
    value = row.get(field)
    if value:
        rate = float(value)
        if 0 <= rate < 1:  # Excel fractions; 999% is a survey sentinel, not a rate.
            return round(rate * 100, 4)


def _fees(row, card):
    # No periodic fee selections means no fee (TCCP survey instructions, section 4).
    kind = row['Periodic Fee Type']
    notes = []
    if not kind:
        card['fee'] = 0
    elif kind in ('Annual', 'Annual; Other'):
        card['fee'] = float(row['Annual Fee'])
    elif kind in ('Monthly', 'Weekly'):
        amount = float(row[kind + ' Fee'])
        card['fee'] = round(amount * (12 if kind == 'Monthly' else 52), 2)
        notes.append(f'${amount:g} {kind.lower()}, shown annualized.')
    explanation = row.get('Fee Explanation', '')
    if 'Other' in kind:
        label, amount = row['Other Periodic Fee Name'], row['Other Periodic Fee Amount']
        frequency = row['Other Periodic Fee Frequency']
        notes.append(f'{label}: ${amount}' + (f' ({frequency}).' if frequency != label else '.'))
        if kind == 'Other' and 'annual' in label.lower():
            card['fee'] = float(amount)
        explanation = ' '.join((explanation, frequency)).strip() if kind == 'Other' else explanation
    if row['Fee Varies?'] == 'Yes':
        notes.append(f"Reported fee range: ${row['Periodic min']}–${row['Periodic max']}.")
        # Some annual and monthly amounts are alternatives, not additive fees.
        if kind == 'Annual; Monthly' and 'after that' in explanation.lower():
            card.update(firstYear=float(row['Annual Fee']), fee=round(float(row['Monthly Fee']) * 12, 2))
        elif 'first year' not in explanation.lower() and '1st year' not in explanation.lower():
            card['fee'] = None
    if re.search(r'waived (?:the )?(?:first|1st) year|\$0 intro fee', explanation, re.I):
        card['firstYear'] = 0
    if explanation and kind != 'Other':
        notes.append(explanation)
    if row['Foreign Transaction Fees?'] == 'No':
        card['fx'] = 0
    else:
        fx = _percent(row, 'Foreign Transaction Fee (%)')
        if detail := row.get('Foreign Transaction Fee Calculation'):
            notes.append('Foreign transactions: ' + detail)
            if fx is None and (match := re.match(r'(\d+(?:\.\d+)?)% of each (?:foreign )?(?:transaction|purchase)', detail)):
                fx = float(match[1])
        if fx is not None:
            card['fx'] = fx
        for field, label in [('Foreign Transaction Fee ($)', 'Foreign transaction fee'),
                             ('Minimum Foreign Transaction Fee Amount', 'Minimum foreign transaction fee')]:
            if row.get(field):
                notes.append(f'{label}: ${row[field]}.')
    if notes:
        card['feeNote'] = ' '.join(notes)


def _details(row, card):
    notes = ['Historical survey, not a current offer. APRs reflect reported rates on new accounts. Verify terms with the issuer.']
    for key, field in [('apr', 'Purchase APR'), ('advance', 'Advance APR')]:
        low, high = _percent(row, field + ' min'), _percent(row, field + ' max')
        if low is not None:
            card[key] = low
            if high is not None and high != low:
                card[key + 'Max'] = high
    if row['Purchase APR Offered?'] == 'No':
        notes.append('No purchase APR reported; this does not imply 0%.')
    if index := row.get('Variable Rate Index'):
        notes.append(f'Variable purchase rate ({index}).')
    if card['apr'] is not None and card['apr'] < 1:
        notes.append('Unusually low purchase APR as filed; may reflect a reporting error.')
    if row.get('Purchase APR Vary by Balance') == 'Yes':
        notes.append('Purchase APR varies by balance.')
    card['rateNote'] = ' '.join(notes)
    restrictions = []
    if states := row.get('State') or row.get('State (Multiple)'):
        restrictions.append('Offered in ' + states.replace('; ', ', ') + '.')
    if row.get('Pertains to Specific Counties?') == 'Yes':
        restrictions.append('Limited to specific counties.')
    restrictions.extend(row[k] for k in ('Geographic Restrictions', 'Professional Affiliation', 'Other') if row.get(k))
    if re.search(r'[,/&].*\bsecured\b', card['name'], re.I):
        restrictions.append('Combined survey entry including a secured option; terms may differ by card.')
    elif row.get('Secured Card') in ('Yes', 'No'):
        card['secured'] = row['Secured Card'] == 'Yes'
    if restrictions:
        card['eligibility'] = ' '.join(restrictions)
    if re.search(r'\bi?students?\b', card['name'], re.I):
        card['student'] = True
    if net := _network(card['name']):
        card['network'] = net
    services = (row.get('Services', '') + '; ' + row.get('Card Features', '')).split('; ')
    services = [s for s in services if s not in ('', 'Other', 'Fee-free foreign transactions')]
    services.extend(row[k] for k in ('Other Services', 'Other Card Features') if row.get(k))
    if services:
        card['benefits'] = services
    rewards, details = row.get('Rewards'), row.get('Other Rewards', '')
    if rewards:
        card['earnNote'] = ': '.join(filter(None, (rewards, details)))
        base = re.search(r'(\d+(?:\.\d+)?) (points?|miles?) (?:per|for every) \$1 (?:spent )?'
                         r'(?:on all other|everywhere else)', details, re.I)
        if base:
            card.update(rewardType=base[2].lower().rstrip('s') + 's', base=float(base[1]))
        elif re.search(r'\bpoints?\b', details, re.I):
            card['rewardType'] = 'points'
        elif 'Cashback rewards' in rewards and 'Travel-related' not in rewards:
            card['rewardType'] = 'cash'
    elif rewards == '':
        card['rewardType'] = 'none'


def load(fetch, existing):
    links = re.findall(r'href=["\'](https://files\.consumerfinance\.gov/f/documents/'
                       r'cfpb_tccp-data_(\d{4}-\d\d-\d\d)[^"\']*\.xlsx)', fetch(PAGE).decode())
    if not links:
        raise ValueError('No dated CFPB TCCP workbook linked')
    url, period = max(links, key=lambda link: link[1])
    known = {}
    for c in existing:
        key = _match(_issuer(c['issuer']), c['name'])
        known.setdefault(key, set()).add(c.get('network') or _network(c['name']))
    cards = {}
    count = 0
    for row in _rows(fetch(url)):
        count += 1
        issuer = _issuer(row['Institution Name'])
        name = ' '.join(re.sub('[®™℠]', '', row['Product Name']).split())
        if not issuer or not name or date.fromisoformat(row['Report Date']).isoformat() != period:
            raise ValueError('Invalid CFPB TCCP product or reporting period')
        if re.search(r'\b(business|commercial|corporate)\b', name, re.I):
            continue
        # Don't collapse a store card into a network-branded version or vice versa.
        networks = known.get(_match(issuer, name))
        if networks and (None in networks or not (net := _network(name)) or net in networks):
            continue
        uid = 'us-cfpb-' + _slug(issuer + ' ' + name)
        if uid in cards:
            continue
        site = row.get('Website for Consumer', '').split(' ')[0]
        card = dict(id=uid, country='us', source='CFPB', date=period, issuer=issuer, name=name,
                    url=site if re.fullmatch(r'https://[\w.-]+\.[a-zA-Z]{2,}(?:/\S*)?', site) else PAGE,
                    fee=None, apr=None)
        _fees(row, card)
        _details(row, card)
        cards[uid] = card
    if not count:
        raise ValueError('No CFPB TCCP survey rows')
    return list(cards.values())
