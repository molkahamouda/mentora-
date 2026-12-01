'use strict';
/* Connexion, inscription, profil, notifications. */

route('auth', { title: 'Connexion', crumb: '', render: () => authHTML() });

const PORTAIL = { etudiant: 'student', professeur: 'teacher', admin: 'admin' };
function currentRoute() {
  if (!moi) return 'auth';
  const h = location.hash.replace(/^#\//, ''),
    p = PORTAIL[moi.role];
  return ROUTES[h] && h.split('/')[0] === p ? h : portalHome(p);
}
function connecte(u) {
  moi = u;
  const p = PORTAIL[u.role];
  ROLE[p].name = u.nom;
  state.role = p;
  oublier();
  delete D.mesCours;
  chargerCours();
  relever();
}
function champ(id, label, type, auto, plus) {
  return `<div class="field"><label for="${id}">${label}</label><input class="input" id="${id}" type="${type}" autocomplete="${auto}" ${plus || ''}></div>`;
}
/* ------------------------------ connexion ------------------------------ */
const MARQUE = `<div class="brand-mark" aria-hidden="true">${ic('book', 18)}</div><div><div class="brand-name">Mentora</div><div class="brand-sub">comprendre, pas seulement corriger</div></div>`;

// Petite carte des notions décorative (exemple, pas les données de l'étudiant).
const DESSIN_AUTH = `<svg viewBox="0 0 420 300" aria-hidden="true"><rect x="18" y="30" width="384" height="240" rx="26" fill="#F3EFFE"/><circle cx="326" cy="70" r="42" fill="#F7E3EC" opacity=".9"/><circle cx="88" cy="238" r="34" fill="#E7F5EE" opacity=".85"/><rect x="48" y="66" width="196" height="132" rx="14" fill="#fff" stroke="#E7E1F5"/><text x="64" y="88" font-size="10" font-weight="700" fill="#2A2540">Carte des notions</text><text x="64" y="101" font-size="8" fill="#6F6889">exemple · cours Python</text><path d="M108 128 H128 M182 128 H198 M155 140 V160" stroke="#CFC5F0" stroke-width="1.4" fill="none"/><rect x="58" y="116" width="50" height="24" rx="7" fill="#E7F7F0" stroke="#A9DCC8"/><text x="64" y="131" font-size="7" fill="#1E6A4D">Variables 88%</text><rect x="128" y="116" width="54" height="24" rx="7" fill="#FEF5E8" stroke="#EBCF9E"/><text x="135" y="131" font-size="7" fill="#87530E">Listes 48%</text><rect x="198" y="116" width="40" height="24" rx="7" fill="#FDEEF1" stroke="#E9B3C0"/><text x="203" y="131" font-size="7" fill="#9B2C46">Tuples</text><rect x="122" y="160" width="66" height="24" rx="7" fill="#EAF4FD" stroke="#C4DEF4"/><text x="128" y="175" font-size="7" fill="#255A8A">Boucle while 52%</text><rect x="258" y="52" width="128" height="76" rx="14" fill="#fff" stroke="#E7E1F5" transform="rotate(3 322 90)"/><text x="272" y="72" font-size="8" fill="#6F6889">Maîtrise « Tuples »</text><text x="272" y="96" font-size="20" font-weight="800" fill="#4C40B8">30 → 65 %</text><path d="M272 108 H360" stroke="#EFEBF8" stroke-width="5" stroke-linecap="round"/><path d="M272 108 H329" stroke="#8C80EE" stroke-width="5" stroke-linecap="round"/><rect x="252" y="152" width="136" height="86" rx="14" fill="#fff" stroke="#E7E1F5" transform="rotate(-2 320 195)"/><circle cx="272" cy="174" r="9" fill="#8C80EE"/><text x="269" y="177" font-size="7" fill="#fff">M</text><rect x="288" y="168" width="82" height="7" rx="3.5" fill="#EFEAFE"/><rect x="288" y="180" width="60" height="7" rx="3.5" fill="#F4F1FA"/><rect x="264" y="198" width="100" height="26" rx="8" fill="#EFECFE"/><text x="274" y="214" font-size="7" fill="#4C40B8">Indice 1 / 3 · page 14</text></svg>`;

const AUTH_FEATURES = [
  ['target', 'Diagnostic par cause', 'pas seulement « faux ».'],
  ['graph', 'Carte des prérequis', 'la notion qui bloque vraiment.'],
  ['calendar', 'Planning adaptatif', 'recalculé selon ta maîtrise.'],
];

function champAuth(id, label, type, auto, plus, extra) {
  const oeil =
    type === 'password'
      ? `<button type="button" class="auth-eye" data-oeil="${id}" aria-label="Afficher le mot de passe" aria-pressed="false">${ic('eye', 15)}</button>`
      : '';
  return `<div class="field" id="${id}F"><label for="${id}">${label}${extra || ''}</label><div class="auth-control"><input class="input${oeil ? ' has-eye' : ''}" id="${id}" type="${type}" autocomplete="${auto}" aria-describedby="${id}E" ${plus || ''}>${oeil}</div><div class="auth-err" id="${id}E">${ic('alert', 10)}<span></span></div></div>`;
}

function authHTML() {
  if (!pret) return '<div style="margin:auto;padding:40px" class="muted">Chargement…</div>';
  const mode = state.authMode,
    neuf = mode === 'signup',
    oubli = mode === 'forgot';
  const visuel =
    `<section class="auth-visual" aria-label="Présentation de Mentora"><div class="auth-brand">${MARQUE}</div>` +
    `<div class="auth-copy"><div class="eyebrow">Plateforme e-learning · IA maison</div><h1>Comprendre pourquoi tu te trompes, pas seulement que tu te trompes.</h1><p>Mentora lit le cours de l’enseignant, détecte la cause d’une erreur, guide sans donner la réponse, et dit quoi réviser, quand.</p>` +
    `<div class="auth-features">${AUTH_FEATURES.map(([i, t, s]) => `<div class="auth-feature"><i aria-hidden="true">${ic(i, 12)}</i><div><b>${t}</b> : ${s}</div></div>`).join('')}</div></div>` +
    `<div class="auth-art">${DESSIN_AUTH}</div>` +
    `<div class="auth-quote">${ic('spark', 12)}<span>Tous les calculs d’IA tournent sur le serveur Mentora, sans aucune API externe.</span></div></section>`;

  let corps;
  if (oubli) {
    corps =
      `<h2 id="aTitre" tabindex="-1">Mot de passe oublié</h2><p class="auth-sub">Mentora n’envoie pas d’e-mail. L’administrateur de ton établissement peut te donner un mot de passe provisoire.</p>` +
      `<ol class="auth-steps"><li>Contacte l’administrateur avec ton adresse e-mail.</li><li>Il génère un mot de passe provisoire depuis son espace.</li><li>Connecte-toi avec, puis change-le dans <b>Profil</b>.</li></ol>` +
      `<button type="button" class="btn btn-primary auth-submit" data-mode="login">${ic('arrowLeft', 14)}<span>Revenir à la connexion</span></button>`;
  } else {
    corps =
      `<form id="formAuth" novalidate><h2 id="aTitre" tabindex="-1">${neuf ? 'Créer un compte étudiant' : 'Se connecter'}</h2>` +
      `<p class="auth-sub">${neuf ? 'Les comptes professeur et administrateur sont créés par l’administrateur.' : 'Un seul formulaire pour tous : ton espace (étudiant, professeur ou administrateur) s’ouvre selon ton compte.'}</p>` +
      (neuf ? champAuth('aNom', 'Nom complet', 'text', 'name', 'required minlength="2" maxlength="120" placeholder="Prénom Nom"') : '') +
      champAuth('aMail', 'Adresse e-mail', 'email', 'username', 'required maxlength="254" placeholder="prenom.nom@univ.tn"') +
      champAuth(
        'aMdp',
        'Mot de passe',
        'password',
        neuf ? 'new-password' : 'current-password',
        `required maxlength="128"${neuf ? ' minlength="10" placeholder="10 caractères minimum"' : ''}`,
        neuf ? '' : '<button type="button" class="link-btn auth-small" data-mode="forgot">Mot de passe oublié ?</button>',
      ) +
      `<div id="aErreur" role="alert" class="auth-alert" hidden>${ic('alert', 12)}<span></span></div>` +
      `<button class="btn btn-primary auth-submit" type="submit"><span class="auth-spin" aria-hidden="true"></span><span class="btn-label">${neuf ? 'Créer mon compte' : 'Entrer dans mon espace'}</span>${ic('arrowRight', 14)}</button>` +
      `<div class="auth-alt">${neuf ? 'Déjà un compte ?' : 'Pas encore de compte ?'} <button type="button" data-mode="${neuf ? 'login' : 'signup'}">${neuf ? 'Se connecter' : 'Créer un compte étudiant'}</button></div>` +
      `<div class="auth-legal">${neuf ? 'Ta progression est enregistrée dans la base Mentora. Ton nom est remplacé par un pseudonyme avant chaque calcul d’IA.' : 'Accès réservé aux membres de l’établissement.<br><b>Mot de passe chiffré (scrypt), session protégée.</b>'}</div></form>`;
  }
  return `<main class="auth">${visuel}<section class="auth-panel" aria-label="Connexion à Mentora"><div class="auth-card"><div class="auth-mobile-brand">${MARQUE}</div><div class="auth-badge">${ic('spark', 9)}<span>IA 100 % maison</span></div>${corps}</div></section></main>`;
}

function erreurChamp(id, msg) {
  const f = $(`#${id}F`);
  if (!f) return;
  f.classList.toggle('invalid', !!msg);
  $(`#${id}`).setAttribute('aria-invalid', msg ? 'true' : 'false');
  $(`#${id}E span`).textContent = msg || '';
}

function bindAuth() {
  document.querySelectorAll('.auth [data-mode]').forEach(b =>
    b.addEventListener('click', () => {
      state.authMode = b.dataset.mode;
      paint();
      const t = $('#aTitre');
      if (t) t.focus({ preventScroll: true });
    }),
  );
  document.querySelectorAll('.auth [data-oeil]').forEach(b =>
    b.addEventListener('click', () => {
      const i = $(`#${b.dataset.oeil}`),
        voir = i.type === 'password';
      i.type = voir ? 'text' : 'password';
      b.setAttribute('aria-pressed', String(voir));
      b.setAttribute('aria-label', voir ? 'Masquer le mot de passe' : 'Afficher le mot de passe');
    }),
  );
  const f = $('#formAuth');
  if (!f) return;
  f.addEventListener('input', e => {
    if (e.target.id) erreurChamp(e.target.id, '');
  });
  f.addEventListener('submit', async e => {
    e.preventDefault();
    const neuf = state.authMode === 'signup',
      nom = neuf ? $('#aNom').value.trim() : '',
      mail = $('#aMail').value.trim(),
      mdp = $('#aMdp').value,
      z = $('#aErreur');
    z.hidden = true;
    const fautes = [];
    if (neuf && nom.length < 2) fautes.push(['aNom', 'Entre ton nom (2 caractères minimum).']);
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(mail)) fautes.push(['aMail', 'Entre une adresse e-mail valide.']);
    if (!mdp) fautes.push(['aMdp', 'Entre ton mot de passe.']);
    else if (neuf && mdp.length < 10) fautes.push(['aMdp', 'Le mot de passe doit contenir au moins 10 caractères.']);
    fautes.forEach(([id, m]) => erreurChamp(id, m));
    if (fautes.length) {
      $(`#${fautes[0][0]}`).focus();
      return;
    }
    const b = f.querySelector('[type=submit]');
    b.disabled = true;
    b.classList.add('loading');
    b.querySelector('.btn-label').textContent = neuf ? 'Création…' : 'Connexion…';
    try {
      connecte(await api('POST', neuf ? '/inscription' : '/connexion', Object.assign({ email: mail, mot_de_passe: mdp }, neuf ? { nom } : {})));
    } catch (x) {
      z.querySelector('span').textContent = x.message;
      z.hidden = false;
      b.disabled = false;
      b.classList.remove('loading');
      b.querySelector('.btn-label').textContent = neuf ? 'Créer mon compte' : 'Entrer dans mon espace';
    }
  });
}
const profil = {
  title: 'Profil',
  crumb: 'Compte et mot de passe',
  render: () =>
    `${pageHead(
      'Profil',
      '',
      `<button class="btn btn-sm" data-sortir>${ic('logout', 12)}Se déconnecter</button>`,
    )}<div class="grid g2"><div class="card card-pad">${cardHead('Mon compte', '')}${[
      ['Nom', moi.nom],
      ['E-mail', moi.email],
      ['Rôle', moi.role],
    ]
      .map(x => `<div class="pref-row"><span>${x[0]}</span><b>${esc(x[1])}</b></div>`)
      .join(
        '',
      )}<p class="small faint mt12">Le service IA ne reçoit ni ton nom ni ton e-mail, seulement un identifiant aléatoire.</p></div>` +
    `<form class="card card-pad" id="formMdp">${cardHead('Changer le mot de passe', 'Ferme les autres sessions')}${champ('mActuel', 'Mot de passe actuel', 'password', 'current-password', 'required')}<div class="mt8"></div>${champ('mNouveau', 'Nouveau (10 caractères minimum)', 'password', 'new-password', 'required minlength="10" maxlength="128"')}<button class="btn btn-primary mt12">Changer</button></form></div>`,
  init: () => {
    surClic('[data-sortir]', async () => {
      try {
        await api('POST', '/deconnexion');
      } catch (e) {
        toast(esc(e.message), 'err');
        return;
      }
      location.hash = '';
      location.reload();
    });
    $('#formMdp').addEventListener('submit', async e => {
      e.preventDefault();
      try {
        await api('PUT', '/moi/mot-de-passe', { actuel: $('#mActuel').value, nouveau: $('#mNouveau').value });
        paint();
        toast('Mot de passe changé', 'ok');
      } catch (x) {
        toast(esc(x.message), 'err');
      }
    });
  },
};
['student', 'teacher', 'admin'].forEach(p => route(`${p}/profile`, profil));

async function relever() {
  if (!moi) return;
  try {
    const l = await api('GET', '/notifications'),
      n = l.filter(x => !x.lue).length;
    R.notifs = l;
    if (n !== R.nonLues) {
      R.nonLues = n;
      const b = $('[data-why=notif]');
      if (b) {
        const x = b.querySelector('b');
        if (x) x.remove();
        if (n) b.insertAdjacentHTML('beforeend', `<b>${n}</b>`);
      }
    }
  } catch (e) {
    /* au prochain passage */
  }
}
setInterval(relever, 60000);
async function ouvrirNotifications() {
  await relever();
  const l = R.notifs || [],
    rate = moi.role === 'etudiant' && D.planning ? D.planning.sessions.filter(s => s.manquee).length : 0;
  openOverlay(
    `${modalHead('Notifications', '', 'bell')}<div class="modal-b">${rate ? `<div class="flag-row"><div class="flag-ic">${ic('alert', 11)}</div><div><b>${rate} session(s) manquée(s)</b><button class="link-btn" data-go="student/planning">Recalculer le planning</button></div></div>` : ''}${l.map(n => `<div class="flag-row"><div class="flag-ic">${ic('bell', 11)}</div><div><b>${esc(n.texte)}</b><span>${quand(n.date)}</span> ${ROUTES[n.lien] && n.lien.split('/')[0] === PORTAIL[moi.role] ? `<button class="link-btn" data-go="${n.lien}">Ouvrir</button>` : ''}</div></div>`).join('') || (rate ? '' : '<p class="muted">Aucune notification.</p>')}</div><div class="modal-f"><button class="btn btn-primary" data-close>Fermer</button></div>`,
  );
  if (l.some(n => !n.lue)) api('POST', '/notifications/lues').then(relever, () => {});
}

function quand(iso) {
  return new Date(iso).toLocaleString('fr-FR', {
    weekday: 'short',
    day: 'numeric',
    month: 'short',
    hour: '2-digit',
    minute: '2-digit',
  });
}
