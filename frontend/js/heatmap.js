'use strict';
/* Carte de chaleur de la classe : maîtrise BKT de chaque étudiant pour chaque notion.
   Données : GET /api/cours/{id}/heatmap (backend) -> POST /courses/{id}/heatmap (service IA). */

const NIVEAUX_HEAT = {
  fragile: ['Fragile', 'red'],
  a_consolider: ['À consolider', 'amber'],
  maitrisee: ['Maîtrisée', 'green'],
  non_evaluee: ['Pas encore évaluée', 'none'],
};
const TONS_GROUPE = {
  Décrocheurs: 'chip-red',
  'Bloqués par les prérequis': 'chip-amber',
  'En difficulté': 'chip-amber',
  'En progression': 'chip-line',
  'À l’aise': 'chip-green',
};
const puceGroupe = nom =>
  nom ? `<span class="chip ${TONS_GROUPE[nom.split(' · ')[0]] || 'chip-line'} hm-groupe">${esc(nom)}</span>` : '<span class="tiny faint">–</span>';
const LIBELLES_PROFIL = {
  maitrise: 'Maîtrise moyenne',
  fragiles: 'Notions fragiles',
  prerequis: 'Blocage par prérequis',
  couverture: 'Notions évaluées',
  activite: 'Activité (28 j)',
  inactivite: 'Inactivité récente',
};
function lignesHeat() {
  const h = D.heatmap;
  const l = h.etudiants.map((e, i) => ({ e, i }));
  if (R.triGroupe) {
    const ordre = h.groupes.groupes.map(g => g.nom);
    const rang = x => (x.e.groupe ? ordre.indexOf(x.e.groupe) : ordre.length);
    l.sort((a, b) => rang(a) - rang(b) || a.i - b.i);
  }
  return l;
}
function groupesHTML() {
  const G = D.heatmap.groupes,
    h = D.heatmap;
  const nomMembre = nom => {
    const i = h.etudiants.findIndex(e => e.nom === nom);
    return R.anonyme ? `Étudiant ${i + 1}` : nom;
  };
  if (!G.assez)
    return `<div class="card card-pad mt16">${cardHead('Groupes d’étudiants', 'K-means')}<p class="small muted">Il faut au moins ${G.min || 4} étudiants ayant répondu à des questions pour former des groupes.</p></div>`;
  const carte = g =>
    `<div class="hm-gcard"><div class="row" style="justify-content:space-between;align-items:center">${puceGroupe(g.nom)}<b class="small">${g.membres.length} étudiant${g.membres.length > 1 ? 's' : ''}</b></div>` +
    `<p class="small muted" style="margin:8px 0">${esc(g.conseil)}</p>` +
    Object.entries(LIBELLES_PROFIL)
      .map(
        ([k, lib]) =>
          `<div class="hm-barre"><span>${lib}</span><span class="bar"><i class="m-${k === 'maitrise' || k === 'activite' || k === 'couverture' ? 'green' : 'red'}" style="width:${Math.round(100 * g.centre[k])}%"></i></span><span class="num">${Math.round(100 * g.centre[k])} %</span></div>`,
      )
      .join('') +
    `<div class="tiny faint" style="margin-top:8px">${g.membres.map(m => esc(nomMembre(m))).join(' · ')}</div></div>`;
  return (
    `<div class="card card-pad mt16">${cardHead(
      'Groupes d’étudiants',
      `K-means sur 6 variables · k = ${G.k} choisi par silhouette (${String(G.silhouette).replace('.', ',')})`,
    )}` +
    `<div class="hm-groupes">${G.groupes.map(carte).join('')}</div>` +
    (G.sans_reponse.length
      ? `<p class="tiny faint" style="margin-top:10px">Pas encore de réponse, donc pas de groupe : ${G.sans_reponse.map(m => esc(nomMembre(m))).join(' · ')}</p>`
      : '') +
    `<p class="small muted" style="margin-top:10px">Chaque étudiant est un point à 6 coordonnées (maîtrise, notions fragiles, blocage par prérequis, couverture, activité, inactivité). K-means rassemble les points proches ; le nom du groupe est déduit de son centre. Les barres montrent la moyenne du groupe.</p></div>`
  );
}
const pctHeat = p => (p === null ? '–' : `${Math.round(100 * p)}`);
const nomHeat = (e, i) => (R.anonyme ? `Étudiant ${i + 1}` : e.nom);

function colonnesHeat() {
  const h = D.heatmap;
  const cols = h.notions.slice();
  if (R.triHeat === 'difficile') {
    // Plus faible moyenne de classe d'abord ; notions non évaluées à la fin.
    const v = n => (h.classe[n.id].p === null ? 2 : h.classe[n.id].p);
    cols.sort((a, b) => v(a) - v(b));
  }
  return cols;
}

function caseHeat(c, attrs, titre) {
  const [, ton] = NIVEAUX_HEAT[c.niveau];
  return `<td class="hm-td"><button class="hm-c hm-${ton}" ${attrs} title="${esc(titre)}">${pctHeat(c.p)}</button></td>`;
}

ecran(
  'teacher/heatmap',
  { title: 'Carte de chaleur', crumb: 'Notions × étudiants', algo: 'BKT' },
  ['heatmap'],
  () => {
    const h = D.heatmap,
      cols = colonnesHeat();
    if (!h.notions.length)
      return `${pageHead('Carte de chaleur', '')}<div class="card card-pad"><div class="empty"><div class="empty-ic">${ic('graph', 20)}</div><h4>Aucune notion</h4><p>Importe et valide d’abord les notions du cours.</p></div></div>`;

    const bloquantes = cols.filter(n => h.classe[n.id].niveau === 'fragile').length;
    const enDifficulte = h.etudiants.filter(e => {
      const ev = Object.values(e.cases).filter(c => c.p !== null);
      return ev.length && ev.filter(c => c.niveau === 'fragile').length * 2 >= ev.length;
    }).length;
    const total = h.etudiants.length * cols.length,
      evaluees = h.etudiants.reduce((s, e) => s + Object.values(e.cases).filter(c => c.p !== null).length, 0);

    const tete = `<tr><th class="hm-nom">Étudiant</th><th class="hm-th-g">Groupe</th>${cols
      .map(
        n =>
          `<th class="hm-th" title="${esc(n.label)}"><span>${esc(n.label)}</span>${h.classe[n.id].prerequis_faibles.length ? `<i class="hm-cascade" title="Un prérequis est fragile pour la classe">${ic('alert', 10)}</i>` : ''}</th>`,
      )
      .join('')}</tr>`;
    const lignes = lignesHeat()
      .map(
        ({ e, i }) =>
          `<tr><td class="hm-nom">${esc(nomHeat(e, i))}</td><td class="hm-td-g">${puceGroupe(e.groupe)}</td>${cols
            .map(n => caseHeat(e.cases[n.id], `data-hm-e="${i}" data-hm-n="${esc(n.id)}"`, `${nomHeat(e, i)} · ${n.label}`))
            .join('')}</tr>`,
      )
      .join('');
    const classe = `<tr class="hm-classe"><td class="hm-nom">Classe (moyenne)</td><td></td>${cols
      .map(n => caseHeat(h.classe[n.id], `data-hm-c="${esc(n.id)}"`, `Classe · ${n.label}`))
      .join('')}</tr>`;

    const legende = Object.values(NIVEAUX_HEAT)
      .map(([l, t]) => `<span class="hm-leg"><i class="hm-c hm-${t}"></i>${l}</span>`)
      .join('');
    const boutons =
      `<button class="btn btn-sm ${R.triHeat === 'difficile' ? 'btn-primary' : ''}" data-hm-tri>${R.triHeat === 'difficile' ? 'Ordre du cours' : 'Plus difficiles d’abord'}</button>` +
      `<button class="btn btn-sm ${R.triGroupe ? 'btn-primary' : ''}" data-hm-groupe>${R.triGroupe ? 'Ordre alphabétique' : 'Trier par groupe'}</button>` +
      `<button class="btn btn-sm" data-hm-anon>${ic('eye', 12)}${R.anonyme ? 'Afficher les noms' : 'Masquer les noms'}</button>` +
      `<button class="btn btn-sm" data-hm-relire>${ic('refresh', 12)}Actualiser</button>`;

    return (
      `${pageHead('Carte de chaleur', 'Chaque case : probabilité (en %) que l’étudiant maîtrise la notion, estimée par BKT à partir de toutes ses réponses. Clique sur une case pour voir ce qui bloque.', boutons)}` +
      `<div class="grid g4" style="margin-bottom:14px">${kpi('Notions bloquantes', bloquantes, 'fragiles pour la classe', 'alert')}${kpi('Étudiants en difficulté', enDifficulte, 'fragiles sur la moitié des notions', 'users')}${kpi('Étudiants', h.etudiants.length, 'inscrits', 'user')}${kpi('Cases évaluées', total ? `${Math.round((100 * evaluees) / total)} %` : '–', `${evaluees} sur ${total}`, 'grid')}</div>` +
      `<div class="card card-pad">${
        h.etudiants.length
          ? `<div class="hm-wrap"><table class="hm"><thead>${tete}</thead><tbody>${lignes}${classe}</tbody></table></div><div class="hm-legende">${legende}<span class="hm-leg"><span class="hm-inline">${ic('alert', 10)}</span>prérequis fragile pour la classe</span></div>`
          : `<div class="empty"><div class="empty-ic">${ic('users', 20)}</div><h4>Aucun étudiant inscrit</h4><p></p></div>`
      }</div>` +
      (h.etudiants.length ? groupesHTML() : '') +
      `<div class="card card-pad mt16">${cardHead('Comment lire la carte', '')}<p class="small muted">Une <b>colonne rouge</b> : toute la classe bloque sur cette notion, elle mérite d’être réexpliquée en cours. Une <b>ligne rouge</b> : un étudiant bloque partout, il a besoin d’un suivi individuel. Le symbole <span class="hm-inline">${ic('alert', 10)}</span> signale un <b>effet en cascade</b> : un prérequis de la notion est lui-même fragile, à reprendre en premier. Seuils : fragile sous 40 %, maîtrisée à partir de 75 %. Les noms ne sont jamais envoyés au service d’IA.</p></div>`
    );
  },
  () => {
    const h = D.heatmap,
      label = id => (h.notions.find(n => n.id === id) || { label: id }).label;
    surClic('[data-hm-tri]', () => {
      R.triHeat = R.triHeat === 'difficile' ? 'cours' : 'difficile';
      paint();
    });
    surClic('[data-hm-groupe]', () => {
      R.triGroupe = !R.triGroupe;
      paint();
    });
    surClic('[data-hm-anon]', () => {
      R.anonyme = !R.anonyme;
      paint();
    });
    surClic('[data-hm-relire]', () => {
      oublier('heatmap');
      paint();
    });
    surClic('[data-hm-e]', b => {
      const i = +b.dataset.hmE,
        e = h.etudiants[i],
        n = b.dataset.hmN,
        c = e.cases[n],
        [lib] = NIVEAUX_HEAT[c.niveau];
      const corps =
        c.p === null
          ? '<p class="small muted">Aucune réponse à cette notion pour l’instant.</p>'
          : `<div class="pref-row"><span>Maîtrise (BKT)</span><b>${pctHeat(c.p)} % · ${lib}</b></div>` +
            `<div class="pref-row"><span>Réponses comptées</span><b>${c.reponses}</b></div>` +
            `<div class="pref-row"><span>Groupe (K-means)</span>${puceGroupe(e.groupe)}</div>` +
            `<div class="mt12 small"><b>Erreurs les plus fréquentes</b>${c.erreurs.length ? `<ul>${c.erreurs.map(x => `<li>${esc(x)}</li>`).join('')}</ul>` : '<p class="muted">aucune</p>'}</div>` +
            `<div class="mt12 small"><b>Prérequis fragiles</b>${c.prerequis_fragiles.length ? `<ul>${c.prerequis_fragiles.map(x => `<li>${esc(label(x))}</li>`).join('')}</ul><p class="muted">À reprendre avant cette notion.</p>` : '<p class="muted">aucun</p>'}</div>`;
      openOverlay(`${modalHead(esc(label(n)), esc(nomHeat(e, i)), 'target')}<div class="modal-b">${corps}</div><div class="modal-f"><button class="btn" data-close>Fermer</button></div>`);
    });
    surClic('[data-hm-c]', b => {
      const n = b.dataset.hmC,
        c = h.classe[n],
        [lib] = NIVEAUX_HEAT[c.niveau];
      openOverlay(
        `${modalHead(esc(label(n)), 'Toute la classe', 'users')}<div class="modal-b">` +
          `<div class="pref-row"><span>Maîtrise moyenne</span><b>${pctHeat(c.p)}${c.p === null ? '' : ' %'} · ${lib}</b></div>` +
          `<div class="pref-row"><span>Étudiants évalués</span><b>${c.evalues} / ${h.etudiants.length}</b></div>` +
          `<div class="pref-row"><span>Étudiants fragiles</span><b>${c.fragiles}</b></div>` +
          `<div class="mt12 small"><b>Prérequis fragiles pour la classe</b>${c.prerequis_faibles.length ? `<ul>${c.prerequis_faibles.map(x => `<li>${esc(label(x))}</li>`).join('')}</ul><p class="muted">Commence par réexpliquer ces prérequis.</p>` : '<p class="muted">aucun</p>'}</div>` +
          `</div><div class="modal-f"><button class="btn" data-close>Fermer</button></div>`,
      );
    });
  },
);
