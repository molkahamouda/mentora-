'use strict';
/* Notions du cours : libellés, niveaux et carte (SVG). */

const notion = id => (D.graphe || []).find(n => n.id === id);
const nom = id => {
  const n = notion(id);
  return n ? n.label : id;
};
const chapitres = () => [...new Set(D.graphe.map(n => n.chapitre))];
const courtChapitre = c => c.replace(/^Chapitre\s*(\d+)\s*/, 'Ch.$1 · ');
function pct(id) {
  const d = D.maitrise && D.maitrise.notions[id];
  return d && d.evaluee ? Math.round(d.p * 100) : null;
}
function puce(id, libelle) {
  const v = pct(id);
  return v === null ? '<span class="chip chip-line">Non évaluée</span>' : lvlChip(v, libelle);
}
function ton(v) {
  return v === null ? 'none' : lvlOf(v);
}
const TEINTES = {
  none: ['#fff', '#CFC7E2'],
  red: ['#FDF3F5', '#E58A9C'],
  amber: ['#FEF9F0', '#EDB566'],
  green: ['#F2FBF7', '#6FC4A1'],
};

function dessin(chap, sel, avecMaitrise) {
  const ns = D.graphe.filter(n => n.chapitre === chap),
    ids = new Set(ns.map(n => n.id)),
    niv = {};
  const niveau = n => (niv[n.id] ??= 1 + Math.max(0, ...n.prerequis.filter(p => ids.has(p)).map(p => niveau(notion(p)))));
  ns.forEach(niveau);
  const cols = {};
  ns.forEach(n => (cols[niv[n.id]] ??= []).push(n));
  const nb = Math.max(1, ...Object.keys(cols).map(Number)),
    lignes = Math.max(1, ...Object.values(cols).map(c => c.length));
  const W = Math.max(980, PADX * 2 + nb * 176),
    H = Math.max(300, 30 + lignes * 58),
    pos = {};
  Object.entries(cols).forEach(([l, arr]) =>
    arr.forEach((n, i) => {
      pos[n.id] = { x: PADX + (l - 1) * 176, y: 24 + ((H - 30) / arr.length) * (i + 0.5) - NH / 2 };
    }),
  );
  let k = 0,
    aretes = '',
    noeuds = '';
  ns.forEach(n =>
    n.prerequis.forEach(p => {
      if (pos[p])
        aretes += `<path class="edge" data-from="${p}" data-to="${n.id}" d="${edgePath(pos[p], pos[n.id], k++)}" marker-end="url(#arwR)"/>`;
    }),
  );
  ns.forEach(n => {
    const p = pos[n.id],
      v = avecMaitrise ? pct(n.id) : null,
      [fond, trait] = TEINTES[ton(v)];
    let lab = wrapLabel(n.label);
    if (lab[1] && lab[1].length > 19) lab = [lab[0], `${lab[1].slice(0, 18)}…`];
    const sous = avecMaitrise ? (v === null ? 'non évaluée' : `${v} %`) : `p.${n.page} · ${n.prerequis.length} prérequis`;
    noeuds +=
      `<g class="gnode ${sel === n.id ? 'sel' : ''}" data-noeud="${n.id}" tabindex="0" role="button" aria-label="${esc(`${n.label}, ${sous}`)}" transform="translate(${p.x},${p.y})">` +
      `<title>${esc(n.label)}</title><rect class="gn-box" width="${NW}" height="${NH}" rx="9" style="fill:${fond}"/><rect width="4" height="${NH}" rx="2" fill="${trait}"/>${lab
        .map((t, i) => `<text class="gn-label" x="12" y="${(lab.length > 1 ? 14 : 19) + i * 11}">${esc(t)}</text>`)
        .join('')}<text class="gn-sub" x="12" y="38">${esc(sous)}</text>${
        v === null
          ? ''
          : `<g transform="translate(${NW - 15},28)">${lvlIcon(lvlOf(v)).replace('<svg ', `<svg style="color:${trait}" `)}</g>`
      }</g>`;
  });
  return (
    `<div class="graph-canvas"><svg id="carteSvg" viewBox="0 0 ${W} ${H}" style="min-width:${Math.round(W * 0.8)}px;width:100%;height:auto;display:block" role="group" aria-label="Carte du chapitre">` +
    `<defs><marker id="arwR" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="6" markerHeight="6" orient="auto"><path d="M0 0 L8 4 L0 8 z" class="marker"/></marker></defs>${aretes}${noeuds}</svg></div>`
  );
}
function ancetres(id, vus = new Set()) {
  const n = notion(id);
  (n ? n.prerequis : []).forEach(p => {
    if (!vus.has(p)) {
      vus.add(p);
      ancetres(p, vus);
    }
  });
  return vus;
}
function lierCarte(choisir) {
  $$('[data-noeud]').forEach(g => {
    const id = g.dataset.noeud;
    const montrer = () => {
      const a = ancetres(id);
      a.add(id);
      $$('[data-noeud]').forEach(x => x.classList.toggle('dim', !a.has(x.dataset.noeud)));
      $$('#carteSvg .edge').forEach(x => {
        const on = a.has(x.dataset.from) && a.has(x.dataset.to);
        x.classList.toggle('hl', on);
        x.classList.toggle('mute', !on);
      });
    };
    const cacher = () => {
      $$('[data-noeud]').forEach(x => x.classList.remove('dim'));
      $$('#carteSvg .edge').forEach(x => x.classList.remove('hl', 'mute'));
    };
    g.addEventListener('click', () => choisir(id));
    g.addEventListener('mouseenter', montrer);
    g.addEventListener('mouseleave', cacher);
    g.addEventListener('keydown', ev => {
      if (ev.key === 'Enter' || ev.key === ' ') {
        ev.preventDefault();
        choisir(id);
      }
    });
  });
}
function choixChapitre(actif) {
  return `<select class="select" id="choixChap" aria-label="Chapitre" style="width:auto;max-width:340px;min-height:30px;font-size:11px;padding:4px 28px 4px 9px">${chapitres()
    .map(c => `<option value="${esc(c)}"${c === actif ? ' selected' : ''}>${esc(courtChapitre(c))}</option>`)
    .join('')}</select>`;
}

function selection() {
  if (!notion(R.sel)) R.sel = D.maitrise && D.maitrise.priorites[0] ? D.maitrise.priorites[0].notion : (D.graphe[0] || {}).id;
  if (!chapitres().includes(R.chap)) R.chap = notion(R.sel) ? notion(R.sel).chapitre : chapitres()[0];
  if (notion(R.sel) && notion(R.sel).chapitre !== R.chap) R.sel = D.graphe.find(n => n.chapitre === R.chap).id;
  return notion(R.sel);
}
function choisirNotion(id) {
  R.sel = id;
  R.chap = notion(id).chapitre;
  paint();
}
function lierChapitre() {
  const c = $('#choixChap');
  if (c)
    c.addEventListener('change', () => {
      R.chap = c.value;
      paint();
    });
}

function blocCode(c) {
  return c
    ? `<pre class="mono" style="background:#FBFAFE;border:1px solid var(--line);border-radius:9px;padding:9px 11px;margin:0 0 9px;overflow-x:auto;font-size:12px;line-height:1.5">${esc(c)}</pre>`
    : '';
}
