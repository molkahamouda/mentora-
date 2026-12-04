'use strict';
/* Compte, cours actif, appels au backend et écrans dépendant de données. */

const API_BASE = '/api';
let cours = null; // identifiant du cours actif
const memoire = {
  lire(k, d) {
    try {
      return JSON.parse(localStorage.getItem(`mentora_${k}`)) ?? d;
    } catch (e) {
      return d;
    }
  },
  ecrire(k, v) {
    try {
      localStorage.setItem(`mentora_${k}`, JSON.stringify(v));
    } catch (e) {
      /* navigation privée */
    }
  },
};
let moi = null,
  pret = false; // compte connecté ; pret = première vérification faite

/* ------------------------------- appels ------------------------------- */
async function api(methode, chemin, corps) {
  const opt = { method: methode };
  if (corps instanceof FormData) opt.body = corps;
  else if (corps !== undefined) {
    opt.body = JSON.stringify(corps);
    opt.headers = { 'Content-Type': 'application/json' };
  }
  let r;
  try {
    r = await fetch(API_BASE + chemin, opt);
  } catch (e) {
    throw Object.assign(new Error('Le serveur ne répond pas. Est-il lancé ?'), { status: 0 });
  }
  const j = await r.json().catch(() => ({}));
  if (r.status === 401 && moi) {
    moi = null;
    oublier();
    closeOverlay();
    paint();
  }
  if (!r.ok) throw Object.assign(new Error(typeof j.detail === 'string' ? j.detail : 'Saisie invalide'), { status: r.status });
  return j;
}
let urlCours = '/courses/aucun';
const coursActif = () => (D.mesCours || []).find(c => c.id === cours);
const urlEtu = () => `${urlCours}/etudiants/moi`;
const SOURCES = {
  etat: () => api('GET', urlCours),
  graphe: () => api('GET', `${urlCours}/graph`),
  questions: () => api('GET', `${urlCours}/questions`),
  maitrise: () => api('GET', `${urlEtu()}/maitrise`),
  planning: () => api('GET', `${urlEtu()}/planning`),
  classe: () => api('GET', `${urlCours}/class-stats`),
  lives: () => api('GET', `/cours/${cours}/lives`),
  mesCours: () => api('GET', '/cours'),
  catalogue: () => api('GET', '/cours/catalogue'),
  courbe: () => api('GET', `${urlEtu()}/courbe`),
  signalements: () => api('GET', '/signalements'),
  stats: () => api('GET', `/admin/statistiques?jours=${R.jours}`),
  comptes: () => api('GET', '/admin/utilisateurs'),
  coursAdmin: () => api('GET', '/admin/cours'),
  datasets: () => api('GET', '/admin/datasets'),
  feynman: () => api('GET', `${urlCours}/feynman`),
  risques: () => api('GET', `/cours/${cours}/risques`),
  heatmap: () => api('GET', `/cours/${cours}/heatmap`),
  monRisque: () => api('GET', `/cours/${cours}/mon-risque`),
  // Cours d'un autre langage : pas d'appel (l'écran explique pourquoi).
  exercice: () => (estPython() ? api('GET', `${urlEtu()}/exercice`) : Promise.resolve({ exercice: null, reussis: 0 })),
};
let D = {},
  erreurs = {},
  enCours = {};
function oublier(...cles) {
  (cles.length ? cles : Object.keys(SOURCES).filter(k => k !== 'mesCours')).forEach(k => {
    delete D[k];
    delete erreurs[k];
    delete enCours[k];
  });
}
function charger(cles) {
  cles
    .filter(k => !(k in D) && !(k in erreurs) && !enCours[k])
    .forEach(k => {
      const jeton = (enCours[k] = {});
      SOURCES[k]()
        .then(
          v => {
            if (enCours[k] === jeton) D[k] = v;
          },
          e => {
            if (enCours[k] === jeton) erreurs[k] = e;
          },
        )
        .finally(() => {
          if (enCours[k] === jeton) {
            delete enCours[k];
            paint();
          }
        });
    });
}
function pageErreur(e) {
  const prof = state.role === 'teacher';
  const bouton =
    e.status === 404 && prof
      ? '<button class="btn btn-primary" data-go="teacher/import">Importer un cours</button>'
      : e.status === 409 && prof
        ? '<button class="btn btn-primary" data-go="teacher/questions">Valider et publier</button>'
        : '<button class="btn btn-primary" data-recharger>Réessayer</button>';
  const titre = e.status === 404 ? 'Aucun cours importé' : e.status === 409 ? 'Cours pas encore publié' : 'Chargement impossible';
  return `${pageHead(titre, '')}<div class="card card-pad"><div class="empty"><div class="empty-ic">${ic('alert', 20)}</div><h4>${esc(e.message)}</h4>${
    e.status === 409 && !prof ? '<p>Le professeur doit valider les questions puis publier le cours.</p>' : '<p></p>'
  }${bouton}</div></div>`;
}
/* Écran dépendant de données : squelette, erreur, puis rendu. */
const SANS_COURS = ['mesCours', 'catalogue', 'signalements', 'stats', 'comptes', 'coursAdmin', 'datasets'];
function pageSansCours() {
  return `${pageHead('Aucun cours choisi', '')}<div class="card card-pad"><div class="empty"><div class="empty-ic">${ic('book', 20)}</div><h4>${moi.role === 'professeur' ? 'Crée ton premier cours' : 'Inscris-toi à un cours'}</h4><p></p><button class="btn btn-primary" data-go="${moi.role === 'professeur' ? 'teacher' : 'student'}/courses">Voir les cours</button></div></div>`;
}
function ecran(chemin, def, cles, rendu, lier) {
  route(
    chemin,
    Object.assign({}, def, {
      render() {
        if (!cles.every(k => SANS_COURS.includes(k)) && !coursActif()) return pageSansCours();
        const e = cles.map(k => erreurs[k]).find(Boolean);
        if (e) return pageErreur(e);
        if (cles.some(k => !(k in D))) {
          charger(cles);
          return skeletonHTML(def);
        }
        return rendu();
      },
      init() {
        const r = $('[data-recharger]');
        if (r)
          r.addEventListener('click', () => {
            oublier();
            paint();
          });
        if (lier && cles.every(k => k in D)) lier();
      },
    }),
  );
}
/* Action serveur : message d'erreur commun, rafraîchit les données touchées. */
async function agir(promesse, message, ...cles) {
  try {
    const r = await promesse;
    oublier(...cles);
    if (message) toast(message, 'ok');
    paint();
    return r;
  } catch (e) {
    toast(esc(e.message), 'err');
    return null;
  }
}
function surClic(sel, f) {
  $$(sel).forEach(b => b.addEventListener('click', ev => f(b, ev)));
}

const R = {
  sel: null,
  chap: null,
  jours: 30,
  filtreQ: 'brouillon',
  nbQ: 15,
  quiz: null,
  cible: null,
  tuteur: [],
  tEtat: null,
  envoi: false,
  semaine: 0,
  dernierImport: null,
  triHeat: 'cours', // carte de chaleur : 'cours' ou 'difficile'
  anonyme: false,
  triGroupe: false, // carte de chaleur : lignes rangées par groupe K-means
};

function confirmer(titre, texte, libelle, f) {
  openOverlay(
    `${modalHead(esc(titre), '', 'alert')}<div class="modal-b"><p>${esc(texte)}</p></div><div class="modal-f"><button class="btn" data-close>Annuler</button><button class="btn btn-danger" id="ouiModal">${esc(libelle)}</button></div>`,
  );
  $('#ouiModal').addEventListener('click', () => {
    closeOverlay();
    f();
  });
}
function choisirDans(titre, texte, options, libelle, f) {
  openOverlay(
    `${modalHead(esc(titre), esc(texte), 'link')}<div class="modal-b"><select class="select" id="choixModal" aria-label="Notion">${options.map(n => `<option value="${n.id}">${esc(n.label)}</option>`).join('')}</select></div><div class="modal-f"><button class="btn" data-close>Annuler</button><button class="btn btn-primary" id="ouiModal">${esc(libelle)}</button></div>`,
  );
  $('#ouiModal').addEventListener('click', () => {
    const v = $('#choixModal').value;
    closeOverlay();
    f(v);
  });
}
