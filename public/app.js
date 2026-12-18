import { art, cardDetails, compareButton, comparison, date, esc, icon, networks, saveButton, tile } from './cards.js';

const $ = id => document.getElementById(id);
const modal = $('modal');
const filters = ['issuer', 'reward', 'fee', 'type', 'network', 'apr'];
const maxCards = 5;
const featured = [
  'ca-bmo-cashback-world-elite-mastercard', 'ca-td-aeroplan-visa-infinite', 'ca-scotiabank-passport-visa-infinite',
  'ca-amex-cobalt', 'ca-cibc-dividend-visa-infinite', 'ca-rbc-cash-back-mastercard', 'ca-rbc-ion-plus-visa', 'ca-rbc-avion-visa-infinite',
  'us-bmo-cash-back', 'us-chase-sapphire-preferred', 'us-amex-blue-cash-everyday',
  'us-capital-one-savor', 'us-capital-one-venture', 'us-amex-blue-cash-preferred', 'us-chase-freedom-unlimited'
];
const saved = new Set(JSON.parse(localStorage.getItem('saved') || '[]'));
const selected = new Set();
const byId = new Map();
let marketCards = [], results = [], visible = 0, showSaved = false, updated;
let version, stale = [], loading = false, detailId;
const local = ['localhost', '127.0.0.1'].includes(location.hostname) && location.port === '4173';
const market = () => $('country').value;
const currency = () => market() === 'ca' ? 'CAD' : 'USD';
const unique = values => [...new Set(values.filter(Boolean))].sort((a,b) => a.localeCompare(b));
const options = (values, labels = {}) => values.map(v => `<option value="${esc(v)}">${esc(labels[v] || v)}</option>`).join('');
const normalize = str => str.toLowerCase().normalize('NFD').replace(/\p{M}/gu, '').replace(/[^a-z0-9+]+/g, ' ').trim();
const matches = input => {
  const words = normalize(input).split(' ').filter(Boolean);
  return c => words.every(word => c.search.includes(word));
};
const numeric = key => (a, b) => (a[key] ?? Infinity) - (b[key] ?? Infinity);
const sorters = {fee: numeric('fee'), apr: numeric('apr'), name: (a,b) => a.name.localeCompare(b.name), issuer: (a,b) => a.issuer.localeCompare(b.issuer)};
sorters.recent = (a,b) => (b.change?.at || '').localeCompare(a.change?.at || '');
const perPage = 18;

for (const i of document.querySelectorAll('i[data-icon]')) i.outerHTML = icon(i.dataset.icon);
document.addEventListener('error', event => {
  if (event.target.matches?.('.art img')) event.target.remove();
}, true);

function reset(issuer = '') {
  for (const id of [...filters, 'search', 'sort']) $(id).value = '';
  $('noFx').checked = false;
  if (issuer && marketCards.some(c => c.issuer === issuer)) $('issuer').value = issuer;
  render();
}

function freshness() {
  const age = Math.floor((Date.now() - Date.parse(updated)) / 60000);
  const elapsed = age < 1 ? 'just now' : age < 60 ? `${age}m ago` : age < 1440 ? `${Math.floor(age/60)}h ago` : `${Math.floor(age/1440)}d ago`;
  $('freshness').textContent = `Checked ${elapsed}${stale.length ? ' · Some feeds delayed' : ''}`;
  $('freshness').classList.toggle('delayed', stale.length > 0 || age > 180);
  $('coverage').textContent = `${marketCards.length} cards · ${$('issuer').options.length - 1} issuer names · ${currency()} unless noted · Last check: ${new Date(updated).toLocaleString()}. Coverage is not exhaustive. — means not reported.`;
}

function changeMarket() {
  localStorage.setItem('market', market());
  $('flag').src = `assets/${market()}.svg`;
  $('marketName').textContent = $('country').selectedOptions[0].text;
  rebuildMarket();
  selected.clear();
  $('savedCount').textContent = marketCards.filter(c => saved.has(c.id)).length || '';
}

function rebuildMarket() {
  const issuer = $('issuer').value, network = $('network').value;
  marketCards = [...byId.values()].filter(c => c.country === market());
  const issuers = unique(marketCards.map(c => c.issuer));
  $('issuer').innerHTML = '<option value="">All issuers</option>' + options(issuers);
  $('network').innerHTML = '<option value="">Any network</option>' + options(unique(marketCards.map(c => c.network)), networks);
  if (issuers.includes(issuer)) $('issuer').value = issuer;
  if (marketCards.some(c => c.network === network)) $('network').value = network;
  freshness();
}

function render() {
  const search = matches($('search').value);
  const [issuer, reward, fee, type, network, apr] = filters.map(id => $(id).value);
  const noFx = $('noFx').checked;
  const advanced = [type, network, apr, noFx].filter(Boolean).length;
  const filtered = Boolean($('search').value.trim() || issuer || reward || fee || advanced);
  for (const id of ['issuer', 'reward', 'fee', 'sort']) {
    $(id).parentElement.querySelector('span').textContent = $(id).selectedOptions[0].text;
    $(id).parentElement.classList.toggle('active', !!$(id).value);
  }
  $('more').classList.toggle('active', advanced > 0);
  $('more').innerHTML = `${icon('sliders-horizontal')}More filters${advanced ? ` (${advanced})` : ''}`;
  $('reset').hidden = !filtered;
  $('savedCount').textContent = marketCards.filter(c => saved.has(c.id)).length || '';
  results = marketCards.filter(c => {
    if (showSaved && !saved.has(c.id)) return false;
    if (issuer && c.issuer !== issuer || reward && c.rewardType !== reward) return false;
    if (fee && (c.fee == null || (fee === 'high' ? c.fee <= 200 : c.fee > Number(fee)))) return false;
    if (type && (type === 'charge' ? c.type !== 'charge' : !c[type])) return false;
    if (network && c.network !== network || noFx && c.fx !== 0) return false;
    if (apr && (c.apr == null || (c.aprMax ?? c.apr) > Number(apr))) return false;
    return search(c);
  });
  if ($('sort').value) results.sort(sorters[$('sort').value]);
  $('count').textContent = `${results.length} ${results.length === 1 ? 'card' : 'cards'}`;
  $('results').replaceChildren();
  if (!results.length) {
    $('results').innerHTML = `<div class="empty">${icon(filtered ? 'search' : 'heart')}<h3>${filtered ? 'No matching cards' : 'No saved cards in this market'}</h3><p>${filtered ? 'Try a different search or remove a filter.' : 'Use the heart on any card to save it on this device.'}</p><button class="primary" data-action="empty">${filtered ? 'Clear filters' : 'Explore cards'}</button></div>`;
  }
  visible = 0;
  loadMore();
  tray();
}

function loadMore() {
  const next = results.slice(visible, visible + perPage);
  $('results').insertAdjacentHTML('beforeend', next.map(c => tile(c, saved.has(c.id), selected.has(c.id), selected.size === maxCards)).join(''));
  visible += next.length;
  $('load').hidden = visible >= results.length;
}

function route() {
  if (!version) return;
  modal.close();
  const [path, query] = location.hash.slice(1).split('?');
  const params = new URLSearchParams(query);
  const country = params.get('market');
  if (country === 'ca' || country === 'us') $('country').value = country;
  if (!marketCards.length || marketCards[0].country !== market()) changeMarket();
  const comparing = path === 'compare';
  showSaved = path === 'saved';
  const active = comparing ? 'compareNav' : showSaved ? 'saved' : 'browse';
  for (const button of document.querySelectorAll('nav button')) {
    if (button.id === active) button.setAttribute('aria-current', 'page');
    else button.removeAttribute('aria-current');
  }
  document.querySelector('.hero').hidden = document.querySelector('.catalogue').hidden = comparing;
  $('comparison').hidden = !comparing;
  if (comparing) {
    if (params.has('cards')) {
      selected.clear();
      for (const id of params.get('cards').split(',')) {
        if (byId.get(id)?.country === market()) selected.add(id);
        if (selected.size === maxCards) break;
      }
    }
    showComparison();
  } else {
    $('title').innerHTML = showSaved ? 'Your saved <em>cards.</em>' : 'Find your next <em>card.</em>';
    $('subtitle').textContent = showSaved ? 'Your shortlist for this market, saved on this device.' : 'Compare rewards, fees and interest rates side by side.';
    reset(params.get('issuer'));
  }
  window.scrollTo(0, 0);
}

function showComparison() {
  if (!selected.size) {
    for (const c of marketCards.slice(0, 3)) selected.add(c.id);
  }
  const cards = [...selected].map(id => byId.get(id));
  history.replaceState(null, '', `#compare?market=${market()}&cards=${[...selected].join(',')}`);
  $('addCard').disabled = selected.size === maxCards;
  $('different').disabled = selected.size < 2;
  if ($('different').disabled) $('different').checked = false;
  $('compareCount').textContent = `${selected.size} of ${maxCards} cards · ${currency()} unless noted`;
  $('matrix').innerHTML = comparison(cards, saved, $('different').checked);
  tray();
}

function picker(replaceId) {
  open(replaceId ? 'Change card' : 'Add a card', `
    <div class="picker-filters">
      <label class="search">${icon('search')}<input id="pickSearch" autofocus type="search" aria-label="Search cards" placeholder="Card, bank or store"></label>
      <select id="pickIssuer" class="secondary" aria-label="Filter by issuer">${$('issuer').innerHTML}</select>
    </div><div id="choices"></div>`, 'picker');
  function choices() {
    const search = matches($('pickSearch').value);
    const issuer = $('pickIssuer').value;
    const matchesIssuer = c => (!issuer || c.issuer === issuer) && search(c);
    const results = marketCards.filter(matchesIssuer);
    $('choices').innerHTML = results.map(c => `<button data-id="${c.id}" ${selected.has(c.id) ? 'disabled' : ''}>
      ${art(c)}<span><small>${esc(c.issuer)}${saved.has(c.id) ? ' · Saved' : ''}</small>${esc(c.name)}</span>
      ${icon(selected.has(c.id) ? 'check' : 'plus')}</button>`).join('') || '<p>No matching cards. Try another name or issuer.</p>';
    $('choices').scrollTop = 0;
  }
  $('pickSearch').oninput = $('pickIssuer').onchange = choices;
  $('choices').onclick = event => {
    const choice = event.target.closest('button');
    if (!choice) return;
    const id = choice.dataset.id;
    if (replaceId) {
      const ids = [...selected];
      selected.clear();
      for (const key of ids) selected.add(key === replaceId ? id : key);
    } else selected.add(id);
    modal.close();
    showComparison();
    const swap = $('matrix').querySelector(`[data-id="${id}"]`);
    swap.focus({preventScroll:true});
    swap.scrollIntoView({block:'nearest', inline:'nearest'});
  };
  choices();
}

function tray() {
  $('tray').hidden = !selected.size || !$('comparison').hidden;
  document.body.classList.toggle('comparing', !$('tray').hidden);
  if ($('tray').hidden) return;
  $('tray').innerHTML = `<strong>${selected.size} of ${maxCards} selected</strong><div class="picks">${[...selected].map(id => {
    const c = byId.get(id);
    return `<button data-action="select" data-id="${id}" title="Remove ${esc(c.name)}" aria-label="Remove ${esc(c.name)}">${art(c)}${icon('x')}</button>`;
  }).join('')}</div><button data-action="clear">Clear</button><button class="primary" data-action="compare" ${selected.size < 2 ? 'disabled' : ''}>Compare${icon('arrow-right')}</button>`;
}

function open(title, body, kind, actions = '') {
  modal.className = kind;
  modal.innerHTML = `<div class="dialog-top"><h2 id="dialogTitle">${title}</h2><button data-action="close" aria-label="Close">${icon('x')}</button></div>${body}${actions ? `<div class="dialog-foot">${actions}</div>` : ''}`;
  if (!modal.open) modal.showModal();
}

function details(c) {
  detailId = c.id;
  const actions = `${saveButton(c, saved.has(c.id))}${compareButton(c, selected.has(c.id), selected.size === maxCards)}<a class="primary" href="${esc(c.url)}" target="_blank" rel="noopener noreferrer">${c.source === 'OpenCard DB' ? 'Issuer terms' : 'View source'}${icon('arrow-up-right')}</a>`;
  open('Card details', `<div class="notes"><p>${currency()} unless noted. Monthly equivalent = annual fee ÷ 12, not billing frequency. Points vary in value. Check current terms with the issuer.</p></div>${cardDetails(c)}`, 'single', actions);
}

function dataInfo() {
  const sources = unique(marketCards.map(c => c.source));
  const counts = sources.map(source => {
    const group = marketCards.filter(c => c.source === source);
    const dates = unique(group.map(c => c.date));
    return `<li><b>${esc(source)}</b> · ${group.length} cards<br>Reported ${date(dates[0])}${dates.length > 1 ? ` – ${date(dates.at(-1))}` : ''}</li>`;
  });
  open('Data sources', `<div class="info-body"><p>${esc($('coverage').textContent)}</p><ul>${counts.join('')}</ul>
    <p>${local ? 'This local copy refreshes on request.' : 'Scheduled hourly. An open tab checks for published updates every five minutes.'} New and Updated mark changes in this catalogue over the last seven days, not necessarily a bank launch date.</p>
    ${stale.length ? `<p><strong>Last available data retained for: ${esc(stale.join(', '))}.</strong></p>` : ''}
    <p>Direct listings include Chase, Scotiabank, TD student offers and RBC Visa Platinum. Where a card matches an issuer page, its current pricing is shown separately from the date of the rewards data.</p>
    <p>Personal cards only. Issuers and product variants may overlap. Listings are snapshots, not live offers. Some products may no longer be available. Confirm rates, spend caps, fees and eligibility with the issuer.</p>
    <p>Canadian prices include regional variants. FCAC searches cover British Columbia and Quebec, US-dollar cards in BC, and Servus in Alberta. Home Trust secured rates, supplementary BMO terms and partner store lists are dated issuer snapshots, not automatically refreshed.</p>
    <p>Product data adapted, filtered and combined from <a href="https://github.com/thedavidweng/opencard-db">OpenCard DB contributors</a> (<a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>), Canada’s <a href="https://itools-ioutils.fcac-acfc.gc.ca/CCCT-OCCC/SearchFilter-eng.aspx">FCAC comparison tool</a> and the US <a href="https://www.consumerfinance.gov/data-research/credit-card-data/terms-credit-card-plans-survey/">CFPB credit card survey</a>. Survey rates are historical. Refreshing imports published data, not new quotes.</p>
    <p>Featured cards are examples, not rankings. Fee filters and sorting use the amounts shown without currency conversion. APR filters use the top of a reported range. Missing information is not treated as zero. Earn rates are per eligible dollar and may require enrollment.</p>
    <p>Card art belongs to the respective issuers. Illustrations stand in for unavailable images.</p><p role="status" id="status"></p></div>`, 'info', local ? '<button class="primary" id="refresh">Refresh catalogue</button>' : '');
  if (!local) return;
  $('refresh').onclick = async event => {
    const button = event.currentTarget;
    const status = $('status');
    button.disabled = true;
    status.textContent = 'Fetching published card data…';
    try {
      const response = await fetch('/refresh', {method:'POST', headers:{'X-rCredit':'refresh'}});
      if (response.status === 409) status.textContent = 'A refresh is already running.';
      else if (!response.ok) throw Error(response.status);
      else {
        await load();
        $('status').textContent = stale.length ? 'Refreshed available feeds. See delayed sources above.' : 'Catalogue refreshed.';
      }
    } catch {
      status.textContent = 'Could not refresh all sources. The existing catalogue is still available.';
    } finally { button.disabled = false; }
  };
}

document.addEventListener('click', event => {
  const button = event.target.closest('[data-action]');
  if (!button) return;
  const {action, id} = button.dataset;
  switch (action) {
    case 'data': return dataInfo();
    case 'close': return modal.close();
    case 'empty': return $('reset').hidden ? $('browse').click() : reset();
    case 'detail': return details(byId.get(id));
    case 'compare': return $('compareNav').click();
    case 'pick': return picker(id);
    case 'remove':
      selected.delete(id);
      return showComparison();
    case 'save': {
      if (saved.has(id)) saved.delete(id); else saved.add(id);
      localStorage.setItem('saved', JSON.stringify([...saved]));
      document.querySelectorAll(`[data-action="save"][data-id="${id}"]`).forEach(el => el.setAttribute('aria-pressed', saved.has(id)));
      if (showSaved) render();
      else $('savedCount').textContent = marketCards.filter(c => saved.has(c.id)).length || '';
      return;
    }
    case 'clear': selected.clear(); break;
    case 'select':
      if (selected.has(id)) selected.delete(id);
      else if (selected.size < maxCards) selected.add(id);
      if (modal.open) modal.close();
      break;
    default: return;
  }
  for (const el of document.querySelectorAll('.card .compare')) {
    const key = el.dataset.id;
    const active = selected.has(key);
    el.closest('article').classList.toggle('selected', active);
    el.disabled = !active && selected.size === maxCards;
    if (active !== (el.getAttribute('aria-pressed') === 'true')) {
      el.outerHTML = compareButton(byId.get(key), active, selected.size === maxCards);
    }
  }
  tray();
});

$('more').onclick = () => {
  $('advanced').hidden = !$('advanced').hidden;
  $('more').setAttribute('aria-expanded', !$('advanced').hidden);
};
window.addEventListener('hashchange', route);
$('browse').onclick = () => { location.hash = 'explore'; };
$('saved').onclick = () => { location.hash = 'saved'; };
$('compareNav').onclick = () => { if ($('comparison').hidden) location.hash = 'compare'; };
$('different').onchange = showComparison;
$('country').onchange = () => {
  changeMarket();
  if (!$('comparison').hidden) return showComparison();
  history.replaceState(null, '', `#${showSaved ? 'saved' : 'explore'}?market=${market()}`);
  reset();
};
$('load').onclick = loadMore;
$('reset').onclick = () => reset();
$('search').oninput = render;
for (const id of [...filters, 'noFx', 'sort']) $(id).onchange = render;
for (const id of ['grid', 'list']) $(id).onclick = () => {
  $('results').classList.toggle('list', id === 'list');
  $('grid').setAttribute('aria-pressed', id === 'grid');
  $('list').setAttribute('aria-pressed', id === 'list');
};

function applySnapshot(snapshot) {
  const initial = !version;
  const previousLimit = visible;
  version = snapshot.version;
  stale = snapshot.stale;
  updated = snapshot.updated;
  byId.clear();
  for (const c of snapshot.cards) {
    c.change = snapshot.changes[c.id];
    if (c.pricing) {
      const p = c.pricing;
      if (c.fee !== p.fee || p.firstYear != null) {
        c.firstYear = p.firstYear;
        c.feeNote = p.feeNote;
      }
      c.fee = p.fee;
      c.apr = p.apr;
      c.aprMax = p.aprMax;
      c.rateNote = p.rateNote;
      if (p.advance != null) c.advance = p.advance;
      c.offer = p.offer;
      c.offerDate = p.date;
      c.highlight = p.highlight;
    }
    c.search = normalize([c.name, c.issuer, c.issuer === 'BMO' && 'Bank of Montreal', c.program,
      c.rewardType === 'cash' ? 'cash back cashback' : c.rewardType, c.network, networks[c.network],
      c.student && 'student', c.secured && 'secured', c.categories?.map(i => i.label).join(' '),
      c.partners?.join(' '), c.benefits?.join(' ')].filter(Boolean).join(' '));
    const rank = featured.indexOf(c.id);
    c.rank = rank >= 0 ? rank : c.image ? 100 : c.base != null ? 101 : 102;
  }
  snapshot.cards.sort(numeric('rank')).forEach(c => byId.set(c.id, c));
  if (initial) return route();
  for (const id of selected) if (!byId.has(id)) selected.delete(id);
  rebuildMarket();
  if ($('comparison').hidden) {
    render();
    while (visible < Math.min(previousLimit, results.length)) loadMore();
  } else showComparison();
  if (!modal.open) return;
  if (modal.classList.contains('info')) return dataInfo();
  if (modal.classList.contains('picker') || !byId.has(detailId)) return modal.close();
  const table = modal.querySelector('.table-wrap');
  const {scrollTop, scrollLeft} = table;
  details(byId.get(detailId));
  modal.querySelector('.table-wrap').scrollTo(scrollLeft, scrollTop);
}

async function load() {
  if (loading) return;
  loading = true;
  try {
    const response = await fetch('status.json', {cache:'no-cache'});
    if (!response.ok) throw Error(response.status);
    const status = await response.json();
    if (version && status.version === version) {
      updated = status.updated;
      return freshness();
    }
    const data = await fetch(`cards.json?v=${encodeURIComponent(status.version)}`, {cache:'no-cache'});
    if (!data.ok) throw Error(data.status);
    const snapshot = await data.json();
    if (snapshot.version !== status.version || !snapshot.cards.length) throw Error('Deployment in progress');
    applySnapshot(snapshot);
  } finally {
    loading = false;
  }
}

function checkUpdates() {
  if (document.hidden) return;
  load().catch(() => {
    if (!version) $('count').textContent = 'Catalogue unavailable. Reload to try again.';
    else {
      $('freshness').textContent = 'Update check failed · Showing saved data';
      $('freshness').classList.add('delayed');
    }
  });
}
$('country').value = localStorage.getItem('market') || 'ca';
checkUpdates();
setInterval(checkUpdates, 5 * 60 * 1000);
document.addEventListener('visibilitychange', checkUpdates);
