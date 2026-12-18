export const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({
  '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
})[c]);
export const icon = name => `<svg class="icon" aria-hidden="true"><use href="assets/icons.svg#${name}"/></svg>`;
export const networks = {amex: 'American Express', visa: 'Visa', mastercard: 'Mastercard', discover: 'Discover', unionpay: 'UnionPay', other: 'Other'};
export const date = iso => new Date(iso).toLocaleDateString('en-US', {month:'short', day:'numeric', year:'numeric', timeZone:'UTC'});
const unknown = 'Not reported';
const num = new Intl.NumberFormat('en-US', {maximumFractionDigits: 2});
const dollars = new Intl.NumberFormat('en-US', {minimumFractionDigits: 2, maximumFractionDigits: 2});
const percent = n => n == null ? unknown : `${num.format(n)}%`;
const range = (lo, hi) => hi != null && hi !== lo ? `${percent(lo)}–${percent(hi)}` : percent(lo);
const unit = c => c.currency === 'USD' && c.country === 'ca' ? 'US$' : '$';
const money = (c, n) => n == null ? unknown : unit(c) + (Number.isInteger(n) ? num : dollars).format(n);
const highest = c => Math.max(c.base ?? -1, ...(c.categories || []).map(cat => cat.rate ?? -1));
const rate = (c, n) => {
  if (n == null || n < 0) return unknown;
  if (c.rewardType === 'cash') return percent(n);
  return `${num.format(n)} ${c.rewardType === 'miles' ? 'mile' : 'pt'}${n === 1 ? '' : 's'}/$`;
};
const rewards = {cash:'Cash back', points:'Points', miles:'Miles', none:'No rewards'};
const program = c => esc(c.program || rewards[c.rewardType] || unknown);
const description = c => {
  const peak = highest(c);
  const best = c.categories?.find(cat => cat.rate === peak);
  if (best && peak > (c.base ?? 0)) return `<b>${rate(c, peak)}</b> · ${esc(best.label)}`;
  if (c.highlight) return esc(c.highlight);
  if (c.earnNote) return esc(c.earnNote);
  if (c.benefits?.length) return esc(c.benefits[0]);
  return program(c);
};

export function art(c) {
  // A typographic illustration, not an issuer image, when no product art is available.
  const hue = [...c.issuer].reduce((h, ch) => (h * 31 + ch.charCodeAt(0)) % 360, 0);
  return `<div class="art" aria-hidden="true">
    ${c.image ? `<img src="${esc(c.image)}" alt="" referrerpolicy="no-referrer" loading="lazy">` : ''}
    <div class="illustration" style="--h:${hue}"><b>${esc(c.issuer)}</b><small>${esc(networks[c.network])}</small></div>
  </div>`;
}

export function saveButton(c, saved) {
  return `<button data-action="save" data-id="${c.id}" class="save" aria-pressed="${saved}" aria-label="Save ${esc(c.name)}">${icon('heart')}</button>`;
}

export function compareButton(c, selected, full) {
  return `<button class="compare" data-action="select" data-id="${c.id}" aria-pressed="${selected}" ${full && !selected ? 'disabled title="Remove a card to compare another"' : ''}><span>${selected ? icon('check') : ''}</span>${selected ? 'Selected' : 'Compare'}</button>`;
}

export function tile(c, saved, selected, full) {
  const survey = c.source === 'CFPB' ? ` · ${esc(c.date.slice(0, 4))} survey` : '';
  const change = c.change ? `<span class="change">${esc(c.change.kind)}</span>` : '';
  const metric = (label, value) => `<div><dt>${label}</dt><dd>${value === unknown ? '—' : value}</dd></div>`;
  return `<article class="card ${selected ? 'selected' : ''}">
    <div class="identity">${art(c)}<div><p class="issuer">${esc(c.issuer)}${survey}${change}</p><h3><button data-action="detail" data-id="${c.id}">${esc(c.name)}</button></h3></div></div>
    ${saveButton(c, saved)}
    <dl class="metrics">${metric('Annual fee', money(c, c.fee))}${metric('Purchase APR', range(c.apr, c.aprMax))}${metric('Earn up to', c.rewardType === 'none' ? 'None' : rate(c, highest(c)))}</dl>
    <div class="highlight">${icon('sparkles')}<p>${description(c)}</p></div>
    <div class="card-foot">${compareButton(c, selected, full)}<button class="details" data-action="detail" data-id="${c.id}">View details${icon('arrow-right')}</button></div>
  </article>`;
}

const grocery = /grocer|supermarket|sobeys|whole foods|superstore|épicerie/i;
function earn(c, groceries) {
  return (c.categories || []).filter(cat => grocery.test(cat.label) === groceries)
    .map(cat => `<p class="earn"><b>${rate(c, cat.rate)}</b> ${esc(cat.label)}${cat.cap ? `<small>Cap: ${esc(cat.cap)}</small>` : ''}</p>`).join('');
}

const list = items => items?.length ? `<ul>${items.map(item => `<li>${esc(item)}</li>`).join('')}</ul>` : '';
const groups = [
  ['At a glance', [
    ['Annual fee', c => money(c, c.fee)],
    ['Purchase APR', c => range(c.apr, c.aprMax)],
    ['Rewards', c => rewards[c.rewardType] || unknown],
    ['Program', program],
    ['Base earn rate', c => c.rewardType === 'none' ? 'None' : rate(c, c.base)],
  ]],
  ['Rewards & partners', [
    ['Groceries', c => earn(c, true)],
    ['Partner stores', c => list(c.partners)],
    ['Other earn rates', c => earn(c, false)],
    ['How you earn', c => esc(c.earnNote)],
    ['Redemption', c => esc(c.redemption)],
  ]],
  ['Fees & interest', [
    ['Monthly equivalent', c => c.fee == null ? unknown : unit(c) + dollars.format(c.fee / 12)],
    ['First-year fee', c => c.firstYear == null ? '' : money(c, c.firstYear)],
    ['Fee terms', c => esc(c.feeNote)],
    ['Cash advance APR', c => range(c.advance, c.advanceMax)],
    ['Rate terms', c => esc(c.rateNote)],
    ['Foreign transaction fee', c => percent(c.fx)],
  ]],
  ['Benefits & eligibility', [
    ['Card type', c => [c.secured && 'Secured', c.student && 'Student', c.type === 'charge' ? 'Charge' : 'Credit', networks[c.network]].filter(Boolean).join(' · ')],
    ['Issuer highlight', c => esc(c.highlight)],
    ['Benefits', c => list(c.benefits) || unknown],
    ['Eligibility', c => esc(c.eligibility)],
    ['Additional terms', c => esc(c.conditions)],
    ['Reported welcome offer', c => c.offer ? `<small>As of ${date(c.offerDate || c.date)} · May have expired</small>${esc(c.offer)}` : ''],
  ]],
  ['Sources', [
    ['Catalogue change', c => c.change ? `${esc(c.change.kind)} · ${date(c.change.at)}` : ''],
    ['Issuer pricing', c => c.pricing ? `${esc(c.pricing.source)} · ${date(c.pricing.date)}<small>Annual fee, purchase APR and published offer</small>` : ''],
    ['Rewards terms', c => c.supplementUrl ? `<a href="${esc(c.supplementUrl)}" target="_blank" rel="noopener noreferrer">View terms ${icon('arrow-up-right')}</a><small>Checked ${date(c.supplementDate)}</small>` : ''],
    ['Source', c => `<a href="${esc(c.url)}" target="_blank" rel="noopener noreferrer">${c.source === 'OpenCard DB' ? 'Issuer terms' : 'View source'} ${icon('arrow-up-right')}</a><small>${esc(c.source)} · ${date(c.date)}</small>`],
  ]],
];

function fields(cards, different = false) {
  return groups.map(([title, rows]) => {
    const content = rows.map(([label, render]) => {
      const values = cards.map(render);
      if (!values.some(Boolean)) return '';
      if (different && values.every(v => v === values[0])) return '';
      return `<tr><th scope="row"><span>${label}</span></th>${values.map(v => `<td>${v || unknown}</td>`).join('')}</tr>`;
    }).join('');
    if (!content) return '';
    return `<tbody><tr class="group"><th scope="rowgroup" colspan="${cards.length + 1}"><span>${title}</span></th></tr>${content}</tbody>`;
  }).join('');
}

export function cardDetails(c) {
  return `<div class="table-wrap"><table style="--columns:1"><thead><tr><td></td><th scope="col">${art(c)}<p class="issuer">${esc(c.issuer)}</p>${esc(c.name)}</th></tr></thead>${fields([c])}</table></div>`;
}

export function comparison(cards, saved, different) {
  const headings = cards.map(c => `<th scope="col">
    <button class="swap" data-action="pick" data-id="${c.id}" aria-label="Change ${esc(c.name)}">${esc(c.name)}${icon('chevron-down')}</button>
  </th>`).join('');
  const products = cards.map(c => `<td>${art(c)}<div class="product-actions">
    ${saveButton(c, saved.has(c.id))}
    <button data-action="remove" data-id="${c.id}" aria-label="Remove ${esc(c.name)}" ${cards.length === 1 ? 'disabled' : ''}>${icon('x')}Remove</button>
  </div></td>`).join('');
  return `<table aria-label="Credit card comparison" style="--columns:${cards.length}">
    <thead><tr><td>Choose cards</td>${headings}</tr></thead>
    <tbody><tr class="products"><th scope="row">Card</th>${products}</tr></tbody>
    ${fields(cards, different)}
  </table>`;
}
