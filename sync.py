"""Build the static catalogue from public product data. Run with python3 sync.py."""
import hashlib
import os
import json
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import bmo
import canada
import chase
import partners
import us_survey

PUBLIC = Path(__file__).parent / 'public'
OPEN_CARD = 'https://raw.githubusercontent.com/thedavidweng/opencard-db/main/exports/cards-all.json'
REWARD_TYPES = {'cashback_percent': 'cash', 'points_multiplier': 'points', 'miles_multiplier': 'miles'}
ISSUERS = {'FNBO': 'First National Bank of Omaha', 'PenFed': 'PenFed Credit Union',
           'Comenity Capital Bank (Bread Financial)': 'Comenity Capital Bank'}


def fetch(url):
    return subprocess.check_output(['curl', '-fsSL', '--max-time', '45', '--proto', '=https', url])


def benefits(card):
    for item in card['benefits']:
        description = item.get('description')
        yield item['title'] + (f': {description}' if description else '')
    perks = card.get('travel_perks') or {}
    lounge = perks.get('lounge_access')
    if lounge:
        visits = lounge.get('visits_per_year')
        yield ' · '.join(filter(None, ['Lounge access', lounge.get('program'),
                                      f'{visits} visits/year' if visits else None, lounge.get('notes')]))
    for key in ['free_checked_bags', 'hotel_status']:
        if perks.get(key):
            yield perks[key]
    for key, name in [('tsa_precheck_credit', 'TSA PreCheck'), ('global_entry_credit', 'Global Entry')]:
        credit = perks.get(key)
        if credit:
            amount = f"${credit['amount']}" if credit.get('amount') is not None else 'see issuer terms'
            period = (credit.get('period') or '').replace('_', ' ')
            yield f'{name} credit: {amount}' + (f' ({period})' if period and period != amount else '')
    yield from perks.get('other', [])


def category(item):
    result = {'label': item['label'], 'rate': item['points_per_dollar']}
    cap = item.get('cap')
    if cap:
        result['cap'] = f"{cap['currency']} {cap['amount']:,} / {cap['period'].replace('_', ' ')}"
    return result


def normalize(card):
    fee = card['annual_fee']
    apr = card.get('apr') or {}
    purchase = apr.get('purchase') or {}
    advance = apr.get('cash_advance') or {}
    rewards = card['rewards']
    base = rewards.get('base_rate') or {}
    bonus = card['signup_bonus'] or {}
    name = re.sub(r'[®™*]| \(Canada\)$', '', card['name']).strip()
    reward_type = 'none' if rewards['currency'] == 'none' else REWARD_TYPES[rewards['rate_type']]
    # Keep issuer restrictions (e.g. shared spend caps) that exist only in the source notes.
    notes = [s for s in re.split(r'(?<=[.!?])\s+', card.get('notes') or '')
             if re.search(r'\b(?:caps?|limits?|accelerated|maximum|monthly|billed|charged|per month)\b', s, re.I)
             and not re.search(r'\b(?:validator|schema|is null|card art)\b', s, re.I)]
    return {
        'id': card['id'], 'name': name,
        'issuer': canada.ISSUERS.get(card['issuer'], card['issuer']) if card['country'] == 'ca' else card['issuer'],
        'country': card['country'], 'network': card['network'], 'type': card['type'],
        'source': 'OpenCard DB', 'url': card['official_url'], 'date': card['last_verified'],
        'fee': fee['amount'], 'firstYear': fee.get('first_year'), 'feeNote': fee.get('waiver_conditions'),
        # Source schema requires CAD even for this Canadian USD-denominated account.
        'currency': 'USD' if card['id'] == 'ca-td-us-dollar-visa' else fee['currency'],
        'apr': purchase.get('min'), 'aprMax': purchase.get('max'), 'rateNote': apr.get('notes'),
        'advance': advance.get('min'), 'advanceMax': advance.get('max'), 'fx': (card.get('fx_fee') or {}).get('percent'),
        'eligibility': (card.get('credit_required') or {}).get('notes'), 'benefits': list(dict.fromkeys(benefits(card))),
        'student': 'student' in name.lower(), 'secured': bool(re.search(r'\bsecured\b', name, re.I)),
        'program': rewards.get('currency_label'), 'rewardType': reward_type,
        'base': base.get('points_per_dollar'), 'earnNote': base.get('description'),
        'categories': [category(i) for i in rewards.get('categories') or []],
        'redemption': rewards.get('redemption_notes'), 'conditions': ' '.join(notes),
        'offer': bonus.get('description'), 'offerDate': bonus.get('as_of'),
        'image': (card['image'] or {}).get('url'),
    }


def open_cards():
    products = json.loads(fetch(OPEN_CARD))
    for product in products:
        if product['country'] not in ('ca', 'us') or product['segment'] != 'personal' or product['status'] != 'active':
            continue
        # Two records for the same excellent-credit Quicksilver offer, same issuer page.
        if product['id'] == 'us-capital-one-quicksilver':
            continue
        yield normalize(product)


def validate(cards):
    seen = set()
    for card in cards:
        key = card['id']
        if (key in seen or not re.fullmatch('[a-zA-Z0-9_-]+', key) or not card['issuer'] or not card['name']
                or not card['url'].startswith('https://') or card['country'] not in ('ca', 'us')):
            raise ValueError(f'Invalid or duplicate product: {key}')
        seen.add(key)
        if card['fee'] is not None and card['fee'] < 0:
            raise ValueError(f'Negative fee for {key}')
        if card['apr'] is not None and not 0 <= card['apr'] <= (100 if card.get('aprMax') is None else card['aprMax']) <= 100:
            raise ValueError(f'Invalid purchase APR for {key}')


def collect(previous):
    # Keep each source isolated: a failed bank page must not block other updates.
    cached = {}
    for card in previous:
        if 'pricing' in card:
            direct = card.pop('pricing')
            cached.setdefault(direct['source'], []).append(direct)
        cached.setdefault(card['source'], []).append(card)
    stale = []

    def read_source(name, load):
        old = cached.get(name, [])
        try:
            fresh = list(load())
            validate(fresh)
            if not fresh or len(fresh) < len(old) * .75:
                raise ValueError(f'Unexpected product count: {len(fresh)} vs {len(old)}')
            if name == 'OpenCard DB' and {c['country'] for c in fresh} != {'ca', 'us'}:
                raise ValueError('Missing market')
            return fresh
        except Exception as error:
            if not old:
                raise
            print(f'::warning::{name}: keeping the last {len(old)} listings ({error})')
            stale.append(name)
            return old

    with ThreadPoolExecutor(max_workers=5) as pool:
        sources = {
            'OpenCard DB': open_cards, 'Chase': lambda: chase.load(fetch),
            'Scotiabank': lambda: canada.normalize(canada.scotia(fetch)),
            'TD': lambda: canada.normalize(canada.td(fetch)),
            'RBC Royal Bank': lambda: canada.normalize(canada.rbc(fetch)),
        }
        jobs = [pool.submit(read_source, name, loader) for name, loader in sources.items()]
        cards = jobs[0].result()
        # Preserve underlying reward data and provenance separately from issuer pricing.
        by_url = {(c['issuer'], c['url']): c for c in cards}
        for job in jobs[1:]:
            for card in job.result():
                match = by_url.get((card['issuer'], card['url']))
                if match and card['source'] in ('Chase', 'Scotiabank'):
                    match['pricing'] = card
                else:
                    cards.append(card)
        cards.extend(canada.normalize(canada.home()))
        ca = {canada.key(c) for c in cards if c['country'] == 'ca'}
        us = [c for c in cards if c['country'] == 'us']
        survey = pool.submit(read_source, 'CFPB', lambda: us_survey.load(fetch, us))
        for card in read_source('FCAC', lambda: canada.normalize(canada.fcac(ca))):
            identity = canada.key(card)
            if identity not in ca:
                cards.append(card)
                ca.add(identity)
        cards.extend(survey.result())
    bmo.enrich(cards)
    partners.enrich(cards)
    validate(cards)
    return cards, sorted(stale)


def material(card):
    return {k: material(v) if k == 'pricing' else v for k, v in card.items()
            if k not in ('date', 'offerDate', 'image')}


def changes(previous, cards, now):
    old = {card['id']: card for card in previous['cards']}
    recent = {}
    for card in cards:
        key = card['id']
        last = previous.get('changes', {}).get(key)
        if key not in old or material(card) != material(old[key]):
            recent[key] = {'kind': 'Updated' if key in old else 'New', 'at': now.isoformat()}
        elif last and (now - datetime.fromisoformat(last['at'])).days < 7:
            recent[key] = last
    return recent


def publish(filename, content):
    target = PUBLIC / filename
    temp = target.with_suffix('.tmp')
    temp.write_text(json.dumps(content, ensure_ascii=False, allow_nan=False, separators=(',', ':')), encoding='utf8')
    temp.replace(target)


def refresh():
    baseline = Path(os.environ.get('PREVIOUS_CATALOGUE', PUBLIC / 'cards.json'))
    previous = json.loads(baseline.read_bytes())
    cards, stale = collect([c.copy() for c in previous['cards']])
    now = datetime.now(timezone.utc)
    art = {p.stem: str(p.relative_to(PUBLIC)) for p in (PUBLIC / 'art').iterdir()}
    for card in cards:
        key = card['id']
        card['issuer'] = ISSUERS.get(card['issuer'], card['issuer'])
        if 'pricing' in card:
            card['pricing'].pop('image', None)
        if key in art:
            card['image'] = art[key]
        elif not (card.get('image') or '').startswith('https://'):
            card.pop('image', None)
    recent = changes(previous, cards, now)
    payload = {'cards': cards, 'changes': recent, 'stale': stale}
    version = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
    status = {'updated': now.isoformat(), 'version': version}
    publish('cards.json', {**status, **payload})
    publish('status.json', status)
    print(f'Refreshed {len(cards)} cards, {len(recent)} new or updated this week, stale sources: {stale}')


if __name__ == '__main__':
    refresh()
