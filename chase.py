"""Personal offers from Chase's public all-cards listing."""
import html
import re
from datetime import date

ORIGIN = 'https://creditcards.chase.com'


def text(fragment):
    visible = re.sub(r'<sup\b.*?</sup>|<span [^>]*(?:visually-hidden|d-none)[^>]*>.*?</span>', '', fragment, flags=re.S)
    return ' '.join(html.unescape(re.sub(r'<[^>]+>', ' ', visible)).split()).replace(' %', '%')


def load(fetch):
    page = fetch(ORIGIN + '/all-credit-cards').decode()
    for block in re.split(r'<h2\b[^>]*>', page)[1:]:
        heading, _, body = block.partition('</h2>')
        link = re.search(r'href="(/[^"?]+)', heading)
        name = text(heading)
        if not link or re.search(r'business|commercial|corporate', name + link[1], re.I):
            continue
        sections = {key.lower(): value for key, value in re.findall(r'<h3>([^<]+)</h3>\s*<p>(.*?)</p>', body, re.S)}
        annual = text(sections['annual fee'])
        fee = re.search(r'\$([\d,]+(?:\.\d+)?)', annual)
        recurring = re.search(r'then \$([\d,]+)', annual, re.I)
        rates = [float(n) for n in re.findall(r'class="apr-value">([\d.]+)', sections['apr'])]
        if not fee or not rates:
            raise ValueError(f'Unrecognized Chase pricing: {name}')
        today = date.today().isoformat()
        card = dict(id='us-chase-live-' + re.sub('[^a-z0-9]+', '-', link[1].lower()).strip('-'),
                    name=name, issuer='Chase', country='us', source='Chase', date=today,
                    url=ORIGIN + link[1], fee=float((recurring or fee)[1].replace(',', '')),
                    firstYear=float(fee[1].replace(',', '')), feeNote=annual,
                    apr=min(rates), aprMax=max(rates), rateNote=text(sections['apr']),
                    offer=text(sections.get('new cardmember offer', '')), offerDate=today,
                    highlight=text(sections.get('at a glance', '')))
        if image := re.search(r'<img src="(/content/[^"?]+)"', body):
            card['image'] = ORIGIN + image[1]
        yield card
