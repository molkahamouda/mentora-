'use strict';
/* Cours : liste, inscription, création. Signalements. */

const nomCours = () => (coursActif() ? coursActif().nom : 'Aucun cours');
async function chargerCours(prefere) {
  try {
    D.mesCours = await api('GET', '/cours');
  } catch (e) {
    D.mesCours = [];
    toast(esc(e.message), 'err');
  }
  if (!moi) return;
  const veut = prefere || memoire.lire(`cours_${moi.id}`, null);
  activer((D.mesCours.find(c => c.id === veut) || D.mesCours.find(c => !c.archive) || {}).id || null);
}
function activer(id) {
  if (L.ws && L.cours !== id) lvFermer(); // quitter le live de l'autre cours
  cours = id;
  urlCours = `/courses/${id || 'aucun'}`;
  memoire.ecrire(`cours_${moi.id}`, id);
  oublier();
  Object.assign(R, {
    sel: null,
    chap: null,
    quiz: null,
    cible: null,
    fNotion: null,
    fBilan: null,
    fTexte: '',
    bilanPlan: null,
    dernierImport: null,
    semaine: 0,
  });
  reprendreTuteur();
  const c = coursActif();
  state.examDate = (c && c.examen) || '';
  paint();
}
const carteCours = (c, boutons) =>
  `<div class="card card-pad"${c.id === cours ? ' style="border-color:var(--accent-2)"' : ''}>${cardHead(esc(c.nom), esc([c.professeur, c.etablissement].filter(Boolean).join(' · ')), c.archive ? '<span class="chip">Archivé</span>' : c.id === cours ? '<span class="chip chip-accent">Actif</span>' : '')}<div class="small muted">${c.inscrits} inscrit(s)${c.examen ? ` · examen le ${quand(c.examen)}` : ''}</div><div class="row mt12" style="flex-wrap:wrap">${boutons}</div></div>`;
const lierActiver = () =>
  surClic('[data-activer]', b => {
    activer(b.dataset.activer);
    go(portalHome(PORTAIL[moi.role]) === 'teacher/courses' ? 'teacher/import' : 'student/overview');
  });
ecran(
  'student/courses',
  { title: 'Mes cours', crumb: 'Inscriptions' },
  ['mesCours', 'catalogue'],
  () =>
    `${pageHead('Mes cours', '')}<div class="grid g2">${D.mesCours.map(c => carteCours(c, `<button class="btn btn-sm btn-primary" data-activer="${c.id}">Ouvrir</button><button class="btn btn-sm btn-ghost" data-quitter="${c.id}">Se désinscrire</button>`)).join('') || '<div class="card card-pad small muted">Tu n’es inscrit à aucun cours.</div>'}</div><div class="eyebrow mt20" style="margin-bottom:8px">Cours ouverts</div><div class="grid g2">${D.catalogue.map(c => carteCours(c, `<button class="btn btn-sm btn-soft" data-inscrire="${c.id}">S’inscrire</button>`)).join('') || '<div class="card card-pad small muted">Aucun autre cours publié.</div>'}</div>`,
  () => {
    lierActiver();
    surClic('[data-inscrire]', async b => {
      const r = await agir(api('POST', `/cours/${b.dataset.inscrire}/inscription`), 'Inscription enregistrée', 'catalogue');
      if (r) chargerCours(r.id);
    });
    surClic('[data-quitter]', b =>
      confirmer('Se désinscrire ?', 'Tes réponses sont conservées si tu reviens.', 'Se désinscrire', async () => {
        if (await agir(api('DELETE', `/cours/${b.dataset.quitter}/inscription`), 'Désinscription enregistrée', 'catalogue'))
          chargerCours();
      }),
    );
  },
);
function formCours(c) {
  openOverlay(
    `${modalHead(c ? 'Modifier le cours' : 'Créer un cours', '', 'courses')}<form id="formCours"><div class="modal-b">${champ('kNom', 'Nom', 'text', 'off', `required minlength="2" maxlength="120" value="${esc(c ? c.nom : '')}"`)}${champ('kEtab', 'Établissement', 'text', 'off', `maxlength="120" value="${esc(c ? c.etablissement : '')}"`)}${champ('kExam', 'Date d’examen', 'datetime-local', 'off', `value="${esc((c && c.examen) || '')}"`)}<div class="field mt8"><label for="kLang">Langage enseigné</label><select class="select" id="kLang"><option value="python">Python : exercices de code proposés</option><option value="autre"${c && c.langage === 'autre' ? ' selected' : ''}>Autre langage : sans exercices de code</option></select></div><label class="row small mt12"><input type="checkbox" id="kOuvert"${!c || c.inscription_ouverte ? ' checked' : ''}> Inscriptions ouvertes</label></div><div class="modal-f"><button type="button" class="btn" data-close>Annuler</button><button class="btn btn-primary">Enregistrer</button></div></form>`,
  );
  $('#formCours').addEventListener('submit', async e => {
    e.preventDefault();
    const corps = {
      nom: $('#kNom').value,
      etablissement: $('#kEtab').value,
      examen: $('#kExam').value || null,
      inscription_ouverte: $('#kOuvert').checked,
      langage: $('#kLang').value,
    };
    try {
      const r = await api(c ? 'PUT' : 'POST', `/cours${c ? `/${c.id}` : ''}`, corps);
      closeOverlay();
      toast('Cours enregistré', 'ok');
      await chargerCours(r.id);
      if (!c) go('teacher/import');
    } catch (x) {
      toast(esc(x.message), 'err');
    }
  });
}
ecran(
  'teacher/courses',
  { title: 'Mes cours', crumb: 'Créer, ouvrir, publier' },
  ['mesCours'],
  () => {
    if (coursActif() && !('etat' in D) && !erreurs.etat) charger(['etat']);
    const e = coursActif() && D.etat;
    return `${pageHead('Mes cours', `${D.mesCours.length} cours`, `<button class="btn btn-sm btn-primary" data-nouveau>${ic('plus', 12)}Créer un cours</button>`)}<div class="grid g2">${D.mesCours.map(c => carteCours(c, `${c.id === cours ? '' : `<button class="btn btn-sm btn-primary" data-activer="${c.id}">Ouvrir</button>`}<button class="btn btn-sm" data-modifier="${c.id}">Modifier</button>`)).join('') || '<div class="card card-pad small muted">Crée ton premier cours, puis importe tes PDF.</div>'}</div>${
      e
        ? `<div class="card card-pad mt16">${cardHead(esc(nomCours()), `${e.fichiers.length} PDF`, chipPublie())}<div class="stat-strip"><div><div class="sv">${e.notions}</div><div class="sl">notions</div></div><div><div class="sv">${e.questions['validée'] + e.questions['modifiée']}</div><div class="sl">questions validées</div></div><div><div class="sv">${e.questions.brouillon}</div><div class="sl">à valider</div></div><div><div class="sv">${e.questions['rejetée']}</div><div class="sl">rejetées</div></div></div><div class="row mt12" style="flex-wrap:wrap">${boutonPublier()}<button class="btn btn-sm" data-go="teacher/notions">Notions</button><button class="btn btn-sm" data-go="teacher/questions">Questions</button></div></div>`
        : coursActif() && erreurs.etat
          ? '<div class="card card-pad mt16 small">Aucun PDF importé. <button class="link-btn" data-go="teacher/import">Importer</button></div>'
          : ''
    }`;
  },
  () => {
    lierActiver();
    if (D.etat) lierPublier();
    surClic('[data-nouveau]', () => formCours());
    surClic('[data-modifier]', b => formCours(D.mesCours.find(c => c.id === b.dataset.modifier)));
  },
);

const moderation = () => {
  const o = D.signalements.filter(s => s.etat === 'ouvert'),
    f = D.signalements.filter(s => s.etat !== 'ouvert');
  return `${pageHead('Signalements', `${o.length} à traiter. L’auteur reste anonyme.`)}<div class="stack">${o.map(s => `<div class="card card-pad">${cardHead(esc(s.cours), `${quand(s.date)} · ${esc(s.question)}`)}<pre class="mono" style="white-space:pre-wrap;margin:0">${esc(s.enonce)}</pre><div class="src-card"><div class="sc-p">Motif</div><div class="sc-q">${esc(s.motif)}</div></div><div class="row mt12"><button class="btn btn-sm btn-danger" data-decision="masquer" data-s="${s.id}">Rejeter la question</button><button class="btn btn-sm" data-decision="conserver" data-s="${s.id}">Conserver</button></div></div>`).join('') || '<div class="card card-pad small muted">Aucun signalement à traiter.</div>'}${f.length ? `<div class="card card-pad">${cardHead('Déjà traités', '')}${f.map(s => `<div class="pref-row"><span>${esc(`${s.cours} · ${s.question}`)}</span><span class="chip">${esc(s.etat)}</span></div>`).join('')}</div>` : ''}</div>`;
};
['teacher/moderation', 'admin/moderation'].forEach(p =>
  ecran(p, { title: 'Signalements', crumb: 'Questions signalées par les étudiants' }, ['signalements'], moderation, () =>
    surClic('[data-decision]', b =>
      agir(
        api('PATCH', `/signalements/${b.dataset.s}`, { decision: b.dataset.decision }),
        'Signalement traité',
        'signalements',
        'questions',
        'etat',
      ),
    ),
  ),
);
