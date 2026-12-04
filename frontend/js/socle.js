'use strict';
/* Socle : composants HTML, menu, navigation. Aucune donnée ici. */

const $ = (s, el) => (el || document).querySelector(s);
const $$ = (s, el) => Array.from((el || document).querySelectorAll(s));
function esc(s) {
  return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}
const TYPES = { definition: 'définition', procedure: 'procédure' };
const libelleType = t => esc(TYPES[t] || t);
function lvlOf(m) {
  return m < 40 ? 'red' : m < 75 ? 'amber' : 'green';
}
function lvlLabel(m) {
  return m < 40 ? 'Fragile' : m < 75 ? 'À consolider' : 'Maîtrisée';
}
function lvlIcon(l) {
  if (l === 'red')
    return '<svg viewBox="0 0 12 12" width="12" height="12" fill="none" stroke="currentColor" stroke-width="1.4" aria-hidden="true"><circle cx="6" cy="6" r="4.6" stroke-dasharray="2 2"/><circle cx="6" cy="6" r="1.7" fill="currentColor" stroke="none"/></svg>';
  if (l === 'amber')
    return '<svg viewBox="0 0 12 12" width="12" height="12" fill="none" stroke="currentColor" stroke-width="1.2" aria-hidden="true"><circle cx="6" cy="6" r="4.6"/><path d="M6 1.4a4.6 4.6 0 0 1 0 9.2z" fill="currentColor" stroke="none"/></svg>';
  return '<svg viewBox="0 0 12 12" width="12" height="12" fill="none" stroke="currentColor" stroke-width="1.4" aria-hidden="true"><circle cx="6" cy="6" r="4.6"/><path d="M3.6 6.1 5.2 7.7 8.5 4.4"/></svg>';
}
function lvlChip(m, withLabel) {
  const l = lvlOf(m);
  return `<span class="lvl lvl-${l}">${lvlIcon(l)}${m} %${withLabel ? ` · ${lvlLabel(m)}` : ''}</span>`;
}
function why(id, label) {
  return `<button class="why-btn" data-why="${id}">${ic('info', 9)}<span>${label || 'Pourquoi ?'}</span></button>`;
}
function algo(name) {
  return `<span class="algo">${ic('spark', 10)}<b>${name}</b></span>`;
}
const ROUTES = {};
function route(path, def) {
  ROUTES[path] = def;
}
function skeletonHTML(def) {
  return (
    '<div class="page-h"><div><div class="skel" style="width:190px;height:18px"></div><div class="skel" style="width:320px;margin-top:8px"></div></div></div>' +
    '<div class="grid gmain"><div class="card card-pad"><div class="skel" style="width:140px"></div><div class="skel" style="height:100px;margin-top:12px"></div><div class="skel" style="width:80%;margin-top:8px"></div><div class="skel" style="width:60%"></div></div>' +
    '<div class="card card-pad"><div class="skel" style="width:110px"></div><div class="skel" style="height:56px;margin-top:10px"></div><div class="skel" style="width:70%;margin-top:8px"></div></div></div>' +
    '<div class="small faint" style="margin-top:8px;text-align:center">' +
    'Chargement…' +
    '</div>'
  );
}
function toast(msg, kind) {
  let wrap = $('.toast-wrap');
  if (!wrap) {
    wrap = document.createElement('div');
    wrap.className = 'toast-wrap';
    document.body.appendChild(wrap);
  }
  const el = document.createElement('div');
  el.className = `toast ${kind || ''}`;
  el.setAttribute('role', 'status');
  el.innerHTML = `${ic(kind === 'ok' ? 'checkCircle' : kind === 'err' ? 'xCircle' : 'info', 12)}<div>${msg}</div>`;
  wrap.appendChild(el);
  setTimeout(() => {
    el.style.opacity = '0';
    el.style.transform = 'translateX(8px)';
    setTimeout(() => el.remove(), 260);
  }, 3800);
}
function openOverlay(html, wide) {
  let root = $('#overlayRoot');
  if (!root) {
    root = document.createElement('div');
    root.id = 'overlayRoot';
    document.body.appendChild(root);
  }
  root.innerHTML = `<div class="overlay" data-overlay><div class="modal" role="dialog" aria-modal="true" style="${wide ? 'max-width:620px' : ''}">${html}</div></div>`;
  const f = root.querySelector('button, input, select, textarea');
  if (f) setTimeout(() => f.focus(), 40);
}
function modalHead(title, sub, icon) {
  return `<div class="modal-h"><div class="mi">${ic(icon || 'info', 15)}</div><div><h3>${title}</h3>${sub ? `<p>${sub}</p>` : ''}</div><button class="icon-btn" data-close aria-label="Fermer">${ic('close', 14)}</button></div>`;
}
function pageHead(title, sub, right) {
  return `<div class="page-h"><div><h1>${title}</h1><p>${sub}</p></div><div class="ph-right">${right || ''}</div></div>`;
}
function cardHead(title, sub, right) {
  return `<div class="card-h"><div><h3>${title}</h3>${sub ? `<p>${sub}</p>` : ''}</div>${right ? `<div class="ch-right">${right}</div>` : ''}</div>`;
}
const NW = 132,
  NH = 44,
  PADX = 26;
function edgePath(a, b, lane) {
  const x1 = a.x + NW,
    y1 = a.y + NH / 2,
    x2 = b.x - 7,
    y2 = b.y + NH / 2;
  if (Math.abs(y2 - y1) < 1) return `M${x1} ${y1} H${x2}`;
  const lx = x1 + 12 + (lane % 4) * 9;
  const r = 5,
    dir = y2 > y1 ? 1 : -1;
  return `M${x1} ${y1} H${lx - r} Q${lx} ${y1} ${lx} ${y1 + r * dir} V${y2 - r * dir} Q${lx} ${y2} ${lx + r} ${y2} H${x2}`;
}
function wrapLabel(label) {
  if (label.length <= 18) return [label];
  const words = label.split(' ');
  let l1 = '',
    l2 = '';
  words.forEach(w => {
    if (`${l1} ${w}`.trim().length <= 17 && !l2) l1 = `${l1} ${w}`.trim();
    else l2 = `${l2} ${w}`.trim();
  });
  return l2 ? [l1, l2] : [l1];
}
function kpi(label, value, delta, icon) {
  return `<div class="kpi"><span class="kpi-ic">${ic(icon || 'chart', 13)}</span><div class="kt">${label}</div><div class="kv">${value}</div><div class="kd">${delta}</div></div>`;
}
function mondayOf(d) {
  const x = new Date(d);
  const day = (x.getDay() + 6) % 7;
  x.setDate(x.getDate() - day);
  x.setHours(0, 0, 0, 0);
  return x;
}

/* ------------------------------- état et menu ------------------------------- */
const state = { role: 'student', route: 'auth', seen: new Set(), examDate: '', authMode: 'login' };
const COMPTE = { group: 'Compte', items: [{ id: 'profile', label: 'Profil', icon: 'user' }] };
const NAV = {
  student: [
    {
      group: 'Apprendre',
      items: [
        { id: 'courses', label: 'Mes cours', icon: 'courses' },
        { id: 'overview', label: 'Vue d’ensemble', icon: 'grid' },
        { id: 'graph', label: 'Carte des notions', icon: 'graph' },
        { id: 'quiz', label: 'Quiz & diagnostic', icon: 'quiz' },
        { id: 'code', label: 'Exercices de code', icon: 'edit', si: () => estPython() },
        { id: 'feynman', label: 'Mode Feynman', icon: 'feynman' },
        { id: 'tutor', label: 'Tuteur socratique', icon: 'tutor' },
        { id: 'planning', label: 'Planning', icon: 'calendar' },
        { id: 'live', label: 'Cours en direct', icon: 'video' },
      ],
    },
    COMPTE,
  ],
  teacher: [
    {
      group: 'Enseigner',
      items: [
        { id: 'courses', label: 'Mes cours', icon: 'courses' },
        { id: 'import', label: 'Import des PDF', icon: 'upload' },
        { id: 'notions', label: 'Validation des notions', icon: 'graph' },
        { id: 'questions', label: 'Validation des questions', icon: 'quiz' },
        { id: 'class', label: 'Tableau de classe', icon: 'chart' },
        { id: 'heatmap', label: 'Carte de chaleur', icon: 'grid' },
        { id: 'suivi', label: 'Suivi des étudiants', icon: 'bell' },
        { id: 'notion', label: 'Détail d’une notion', icon: 'target' },
        { id: 'teach-live', label: 'Live', icon: 'video' },
        { id: 'moderation', label: 'Signalements', icon: 'flag' },
      ],
    },
    COMPTE,
  ],
  admin: [
    {
      group: 'Pilotage',
      items: [
        { id: 'dashboard', label: 'Tableau de bord', icon: 'grid' },
        { id: 'users', label: 'Utilisateurs & rôles', icon: 'users' },
        { id: 'courses', label: 'Cours & établissements', icon: 'building' },
        { id: 'usage', label: 'Usage', icon: 'gauge' },
        { id: 'datasets', label: 'Datasets', icon: 'layers' },
        { id: 'moderation', label: 'Modération', icon: 'flag' },
      ],
    },
    COMPTE,
  ],
};
const MOBILE = {
  student: [
    ['overview', 'grid', 'Accueil'],
    ['graph', 'graph', 'Carte'],
    ['quiz', 'quiz', 'Quiz'],
    ['tutor', 'tutor', 'Tuteur'],
    ['planning', 'calendar', 'Planning'],
  ],
  teacher: [
    ['courses', 'courses', 'Cours'],
    ['import', 'upload', 'Import'],
    ['notions', 'graph', 'Notions'],
    ['class', 'chart', 'Classe'],
    ['teach-live', 'video', 'Live'],
  ],
  admin: [
    ['dashboard', 'grid', 'Pilotage'],
    ['users', 'users', 'Comptes'],
    ['courses', 'building', 'Cours'],
    ['usage', 'gauge', 'Usage'],
    ['moderation', 'flag', 'Modération'],
  ],
};
const ROLE = {
  student: { label: 'Étudiant', name: '' },
  teacher: { label: 'Professeur', name: '' },
  admin: { label: 'Administrateur', name: '' },
};
const portalHome = role => `${role}/${{ student: 'overview', teacher: 'courses', admin: 'dashboard' }[role] || 'overview'}`;

function avatar(nom, role) {
  return `<div class="avatar ${role === 'student' ? '' : role}">${esc(
    String(nom)
      .split(' ')
      .map(x => x[0] || '')
      .slice(0, 2)
      .join(''),
  )}</div>`;
}
function shortDate(iso) {
  return new Date(iso).toLocaleDateString('fr-FR', { day: '2-digit', month: 'short' });
}
/* Jours avant l'examen, ou null si aucune date à venir. */
function daysLeft() {
  const d = Math.ceil((new Date(state.examDate) - new Date()) / 86400000);
  return d > 0 ? d : null;
}
function ringHTML(pct, libelle) {
  const c = 2 * Math.PI * 66;
  return `<div class="ring-wrap"><svg viewBox="0 0 150 150" role="img" aria-label="${pct} % ${esc(libelle)}"><circle cx="75" cy="75" r="66" fill="none" stroke="rgba(110,97,220,.13)" stroke-width="10"/><circle cx="75" cy="75" r="66" fill="none" stroke="#8C80EE" stroke-width="10" stroke-linecap="round" stroke-dasharray="${c.toFixed(0)}" stroke-dashoffset="${(c - (c * pct) / 100).toFixed(0)}" class="ring-progress"/></svg><div class="ring-center"><div class="rv">${pct} %</div><div class="rl">${esc(libelle)}</div></div></div>`;
}
function sidebarHTML() {
  const role = state.role,
    c = coursActif(),
    j = daysLeft();
  const sous =
    role === 'admin'
      ? 'Comptes et cours'
      : !c
        ? 'Choisir un cours'
        : role === 'teacher'
          ? `${c.inscrits} inscrit(s)`
          : [state.examDate ? `Examen ${shortDate(state.examDate)}` : 'Sans date d’examen', c.etablissement]
              .filter(Boolean)
              .join(' · ');
  return (
    `<aside class="sidebar" id="sidebar" aria-label="Navigation principale"><div class="brand"><div class="brand-mark">${ic('book', 18)}</div><div><div class="brand-name">Mentora</div><div class="brand-sub">comprendre, pas seulement corriger</div></div></div>` +
    `<button class="course-pick" data-go="${role}/courses"><span class="course-ic">${ic(role === 'admin' ? 'building' : 'book', 15)}</span><span class="course-meta"><span class="cm-n">${esc(role === 'admin' ? 'Plateforme' : c ? c.nom : 'Aucun cours')}</span><span class="cm-d">${esc(sous)}</span></span>${ic('chevronRight', 12)}</button>` +
    `<div class="nav-scroll">${NAV[role]
      .map(
        g =>
          `<div class="nav-group"><div class="nav-label">${g.group}</div>${g.items
            .filter(it => !it.si || it.si())
            .map(it => {
              const on = state.route === `${role}/${it.id}`;
              return `<button class="nav-item ${on ? 'is-active' : ''}" data-go="${role}/${it.id}"${on ? ' aria-current="page"' : ''}>${ic(it.icon, 15)}<span>${it.label}</span>${it.tag ? `<span class="nav-tag">${it.tag}</span>` : ''}</button>`;
            })
            .join('')}</div>`,
      )
      .join('')}</div>` +
    `<div class="side-foot">${role === 'admin' || j === null ? '' : `<div class="side-days"><span class="sd-v">J-${j}</span><span class="sd-l"><b>${esc(c ? c.nom : '')}</b>avant l’examen</span></div>`}<div class="side-info">${ic('spark', 11)}<span><b>IA 100 % maison</b> · BM25 · BKT · SM-2</span></div><div class="side-user">${avatar(ROLE[role].name, role)}<div style="min-width:0"><div class="su-n">${esc(ROLE[role].name)}</div><div class="su-r">${ROLE[role].label}</div></div></div></div></aside>`
  );
}
function topbarHTML(def) {
  const role = state.role,
    j = daysLeft(),
    crumb = typeof def.crumb === 'function' ? def.crumb() : def.crumb;
  return `<header class="topbar"><button class="hamburger" data-menu aria-label="Ouvrir le menu">${ic('menu', 15)}</button><div style="min-width:0"><div class="tb-title">${def.title}</div><div class="tb-crumb">${crumb}</div></div><div class="tb-right">${
    def.algo ? `<span class="pill pill-ai"><span class="dot"></span>${def.algo}</span>` : ''
  }${
    role === 'student' && j !== null ? `<span class="pill pill-exam">${ic('calendar', 12)}<span>J-<b>${j}</b></span></span>` : ''
  }<button class="pill" data-why="notif" style="cursor:pointer" aria-label="Notifications">${ic('bell', 12)}${R.nonLues ? `<b>${R.nonLues}</b>` : ''}</button>${avatar(ROLE[role].name, role)}</div></header>`;
}
function mobileNavHTML() {
  return `<nav class="mobile-nav" aria-label="Navigation mobile">${MOBILE[state.role].map(x => `<button data-go="${state.role}/${x[0]}" class="${state.route === `${state.role}/${x[0]}` ? 'is-on' : ''}">${ic(x[1], 17)}<span>${x[2]}</span></button>`).join('')}</nav>`;
}

/* ------------------------------- navigation ------------------------------- */
function go(path) {
  if (!ROUTES[path]) path = portalHome(state.role);
  if (location.hash === `#/${path}`) paint();
  else location.hash = `#/${path}`;
}
let lastRoute = null;
function paint() {
  const path = currentRoute(),
    def = ROUTES[path],
    app = $('#app');
  state.route = path;
  if (path === 'auth') {
    app.innerHTML = authHTML();
    bindAuth();
    return;
  }
  state.role = path.split('/')[0];
  const y = window.scrollY,
    menu = $('#sidebar'),
    defile = menu ? menu.querySelector('.nav-scroll').scrollTop : 0;
  app.innerHTML = `${sidebarHTML()}<div class="main">${topbarHTML(def)}<div class="content"><div id="viewRoot">${def.render()}</div></div>${mobileNavHTML()}</div>`;
  $('.nav-scroll').scrollTop = defile;
  if (def.init) def.init();
  window.scrollTo(0, lastRoute === path ? y : 0);
  lastRoute = path;
}
function closeOverlay() {
  const o = $('#overlayRoot');
  if (o) o.innerHTML = '';
}
window.addEventListener('hashchange', () => paint());
document.addEventListener('click', e => {
  const t = e.target.closest('[data-go],[data-close],[data-overlay],[data-why],[data-menu]');
  if (!t) return;
  if (t.hasAttribute('data-close')) {
    e.preventDefault();
    closeOverlay();
  } else if (t.hasAttribute('data-overlay')) {
    if (e.target === t) closeOverlay();
  } else if (t.hasAttribute('data-menu')) $('#sidebar').classList.toggle('open');
  else if (t.hasAttribute('data-go')) {
    e.preventDefault();
    closeOverlay();
    go(t.dataset.go);
  } else whyModal(t.dataset.why);
});
document.addEventListener('keydown', e => {
  if (e.key === 'Escape') closeOverlay();
});
