"""Manually verified Canadian personal cards and earn rules, not a live feed."""

VERIFIED = '2026-12-18'
CARDS = 'https://www.bmo.com/en-ca/main/personal/credit-cards/'
TERMS = 'https://www.bmo.com/popups/main/personal/credit-cards/terms-and-conditions-en/'
# Participating earn partners, not the much larger list of redemption brands.
# https://www.bmo.com/en-ca/main/personal/blue-rewards/10x-points/
BLUE_PARTNERS = (
    'Dollarama', 'Instacart', 'Pharmasave', 'Global Pet Foods', 'TIMBER MART',
    'Thai Express', 'Jugo Juice', 'Mucho Burrito', 'Manchu Wok', 'Mr. Sub', 'Pizza Delight',
    'Blue Rewards Travel (powered by Expedia)', 'Fairmont', 'Budget', 'Alamo Car Rental',
    'National Car Rental', 'KENT (Atlantic Canada)', 'Irving Oil (Atlantic Canada)',
    'Pitou Minou & Compagnons (Quebec)', 'Nova Scotia Liquor Corporation (NSLC)',
)


def _rates(*rows, period='calendar year'):
    return [{'label': label, 'rate': rate, 'cap': f'CAD {limit:,} / {period}'}
            for label, rate, limit in rows]


def _blue(elite):
    # Terms 7 and 72: 10x and 2x are multipliers of different base rates.
    base = 1 if elite else 0.5
    categories = _rates(('Participating Blue Rewards partners', base * 10, 25000 if elite else 15000))
    categories.extend(_rates(*[(label, base * 2, 500) for label in
                               ('Groceries', 'Gas and EV charging', 'Wholesale clubs', 'Alcohol and liquor stores')],
                             period='statement cycle'))
    return dict(program='BMO Blue Rewards points', rewardType='points', base=base,
                categories=categories, partners=['Examples at participating locations: ' + ', '.join(BLUE_PARTNERS) + '.'],
                earnNote=f'{base} Blue Point per $1 on other eligible purchases.',
                conditions='Participating Canadian locations vary. Partner purchases share one annual cap and '
                           'do not also earn category bonuses. Each other category has a separate Canadian '
                           'spending cap. Only the base rate applies above each limit.',
                redemption='1,500 Blue Points = $10 in store at participating partners or toward eGift cards. '
                           'Other redemptions, including travel, may differ.')


def _porter(elite):
    # Terms 106a and 113a: combined caps for gas/transportation and groceries/dining.
    base = 1 if elite else 0.5
    return dict(program='VIPorter points', rewardType='points', base=base, partners=['Porter Airlines'],
                categories=_rates(('Porter purchases', 3 if elite else 2, 20000 if elite else 10000),
                                  ('Gas and transportation', base * 2, 5000 if elite else 3000),
                                  ('Groceries and dining', base * 2, 10000 if elite else 5000),
                                  ('Hotel accommodations', base * 2, 5000 if elite else 3000)),
                earnNote=f'{base} VIPorter point per $1 on other purchases and above each limit.',
                redemption='Redeem for Porter flights and getaways.')


def _cash(elite):
    rows = [('Groceries', 5 if elite else 3, 500)]
    if elite:
        rows.extend([('Transit including rideshare, taxis and public transportation', 4, 300),
                     ('Gas and EV charging', 3, 300)])
    rows.append(('Recurring bill payments', 2 if elite else 1, 500))
    return dict(program='Cash back', rewardType='cash', base=1 if elite else 0.5,
                categories=_rates(*rows, period='statement cycle'),
                conditions='Separate caps at eligible Canadian merchants. Grocery stores and supermarkets '
                           'qualify, not convenience or specialty stores. The base rate applies above each cap.')


# BMO Rewards is distinct from Blue Rewards. Terms 9, 53, 67 and 92.
REWARDS = {
    'ca-bmo-ascend-world-elite-mastercard': (
        ('Eligible travel', 5, 15000), ('Entertainment', 3, 10000), ('Dining', 3, 10000),
        ('Recurring bill payments', 3, 10000)),
    'ca-bmo-eclipse-rise-visa': (
        ('Groceries', 2.5, 5000), ('Dining, takeout and food delivery', 2.5, 5000),
        ('Recurring bill payments', 2.5, 5000)),
    'ca-bmo-eclipse-visa-infinite': (
        ('Groceries', 5, 6000), ('Dining, takeout and food delivery', 5, 6000),
        ('Gas', 5, 20000), ('Transit and rideshare', 5, 20000)),
    'ca-bmo-eclipse-visa-infinite-privilege': (
        ('Groceries', 5, 20000), ('Dining', 5, 25000), ('Gas', 5, 15000),
        ('Travel (airfare, hotels and car rentals)', 5, 25000), ('Health and wellness', 5, 15000)),
}


def _new_cards():
    # Products MCRPZ and MWROK in https://www.bmo.com/public-data/api/v2.0/bmo-ca-credit-cards-en.json
    # Standard rates and Quebec exception: https://www.bmo.com/pdf/cost-of-borrowing-en.pdf
    common = dict(issuer='BMO', source='BMO', date=VERIFIED, country='ca', currency='CAD',
                  network='mastercard', type='credit', secured=False, apr=21.99, aprMax=21.99,
                  advance=23.99, advanceMax=23.99, rateNote='Cash advances: 21.99% in Quebec.',
                  fx=2.5, firstYear=0, offerDate=VERIFIED)
    yield dict(common, id='ca-bmo-student-cashback-mastercard', name='Student BMO CashBack Mastercard',
               url=CARDS + 'student-bmo-cashback-mastercard/', student=True, fee=0, **_cash(False),
               eligibility='Students aged 18–24 at a recognized post-secondary school with income. '
                           'Canadian citizens or permanent residents; international students apply in branch.',
               benefits=['Purchase protection for 90 days on eligible items paid in full.',
                         'Extended warranty up to one extra year on eligible purchases.'],
               earnNote='0.5% cash back on other eligible purchases.',
               redemption='Redeem from $1 as a statement credit or BMO account deposit. Automatic payouts from $25.',
               offer='Up to 5% back in the first three billing cycles on $500 of groceries, $500 of recurring '
                     'bills and $1,500 of other purchases. Eligible new accounts through October 31, 2027.')
    yield dict(common, id='ca-bmo-viporter-world-mastercard', name='BMO VIPorter World Mastercard',
               url=CARDS + 'bmo-viporter-world-mastercard/', student=False, fee=89, **_porter(False),
               feeNote='First-year fee rebated for eligible new accounts through October 31, 2027.',
               eligibility='Minimum $50,000 individual or $80,000 household annual income.',
               benefits=['Dedicated Porter check-in, early boarding and priority re-accommodation for delays.',
                         '35% off one Porter base fare booking after $25,000 in eligible annual spend.'],
               offer='Eligible new accounts through October 31, 2027: earn 10,000 points for $3,000 spent in '
                     '110 days, another 15,000 for $6,000 in 180 days and 15,000 more for $10,000 in 365 days.')


def enrich(cards):
    """Keep feed pricing and provenance; never replace fresher earn rules."""
    names = set()
    for card in cards:
        if card['country'] != 'ca' or card['issuer'] != 'BMO':
            continue
        name = card['name'].split(' (')[0]
        names.add(name)
        if 'Student' in name and 'CashBack' in name:
            names.add('Student BMO CashBack Mastercard')
        if card.get('supplementDate', '') >= VERIFIED or card['source'] == 'BMO':
            continue
        key = card['id']
        url = TERMS
        if card['source'] == 'FCAC' and not card.get('categories') and card.get('base') is None:
            if name in ('BMO Blue Rewards Mastercard', 'BMO Blue Rewards World Elite Mastercard'):
                card.update(_blue('World Elite' in name))
                url = CARDS + name.lower().replace(' ', '-') + '/'
            elif name == 'BMO VIPorter World Elite Mastercard':
                card.update(_porter(True))
            elif name in ('BMO Preferred Rate Mastercard', 'BMO U.S. Dollar Mastercard'):
                card.update(program='No rewards program', rewardType='none', categories=[])
                url = CARDS + ('preferred-rate-mastercard/' if 'Preferred' in name else 'us-dollar-mastercard/')
            else:
                continue
        elif card['source'] == 'OpenCard DB' and card['date'] < VERIFIED:
            if key in REWARDS:
                card.update(program='BMO Rewards points', categories=_rates(*REWARDS[key]),
                            conditions=('Eligible Canadian merchants. ' if 'eclipse' in key else '') +
                                       'Separate category caps; the base rate applies above each limit.')
                if card.get('redemption'):
                    card['redemption'] = card['redemption'].replace('BMO Blue Rewards', 'BMO Rewards')
            elif key in ('ca-bmo-cashback-mastercard', 'ca-bmo-cashback-world-elite-mastercard'):
                card.update(_cash('world-elite' in key))
            elif key in ('ca-bmo-viporter-mastercard', 'ca-bmo-viporter-world-elite-mastercard'):
                card.update(_porter('world-elite' in key))
            else:
                continue
        else:
            continue
        card.update(supplementUrl=url, supplementDate=VERIFIED)
    cards.extend(card for card in _new_cards() if card['name'] not in names)
