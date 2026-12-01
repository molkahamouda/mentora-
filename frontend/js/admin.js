'use strict';
/* Écrans de l'administrateur : comptes, cours, statistiques. */

function montrerMdp(email, mdp) {
  openOverlay(
    `${modalHead('Mot de passe provisoire', 'Affiché une seule fois', 'lock')}<div class="modal-b"><p>Transmets-le à ${esc(email)}, à changer dès la première connexion :</p><p class="mono mt8" id="mdpProvisoire" style="font-size:15px;user-select:all">${esc(mdp)}</p></div><div class="modal-f"><button class="btn btn-primary" data-close>Fermer</button></div>`,
  );
}
const ROLES_FR = { etudiant: 'Étudiant', professeur: 'Professeur', admin: 'Administrateur' };
const choixRole = r =>
  Object.entries(ROLES_FR)
    .map(([k, v]) => `<option value="${k}"${k === r ? ' selected' : ''}>${v}</option>`)
    .join('');
ecran(
  'admin/users',
  { title: 'Utilisateurs & rôles', crumb: 'Comptes réels, actions journalisées' },
  ['comptes'],
  () =>
    `${pageHead(
      'Utilisateurs & rôles',
      `${D.comptes.length} compte(s)`,
      `<button class="btn btn-sm btn-primary" data-creer>${ic('plus', 12)}Créer un compte</button>`,
    )}<div class="card card-pad" style="overflow-x:auto"><table class="table"><thead><tr><th>Compte</th><th>Rôle</th><th>Statut</th><th></th></tr></thead><tbody>${D.comptes.map(u => `<tr><td><b>${esc(u.nom)}</b><div class="tiny faint">${esc(u.email)}</div></td><td>${u.id === moi.id ? `${ROLES_FR[u.role]} (toi)` : `<select class="select" data-role-compte="${u.id}" aria-label="Rôle de ${esc(u.nom)}" style="width:auto">${choixRole(u.role)}</select>`}</td><td><span class="chip ${u.actif ? 'chip-green' : ''}">${u.actif ? 'Actif' : 'Désactivé'}</span></td><td>${u.id === moi.id ? '' : `<div class="row"><button class="btn btn-sm" data-actif="${u.id}">${u.actif ? 'Désactiver' : 'Réactiver'}</button><button class="btn btn-sm" data-reinit="${u.id}">Nouveau mot de passe</button></div>`}</td></tr>`).join('')}</tbody></table></div>`,
  () => {
    const u = id => `/admin/utilisateurs/${id}`,
      qui = id => D.comptes.find(x => x.id === Number(id));
    $$('[data-role-compte]').forEach(s =>
      s.addEventListener('change', () =>
        agir(api('PATCH', u(s.dataset.roleCompte), { role: s.value }), 'Rôle modifié', 'comptes', 'coursAdmin').then(r => {
          if (!r) paint();
        }),
      ),
    );
    surClic('[data-actif]', b => {
      const c = qui(b.dataset.actif),
        f = () => agir(api('PATCH', u(c.id), { actif: !c.actif }), c.actif ? 'Compte désactivé' : 'Compte réactivé', 'comptes');
      if (c.actif) confirmer('Désactiver ce compte ?', `${c.nom} sera déconnecté et ne pourra plus entrer.`, 'Désactiver', f);
      else f();
    });
    surClic('[data-reinit]', b => {
      const c = qui(b.dataset.reinit);
      confirmer(
        'Nouveau mot de passe ?',
        `L’ancien mot de passe de ${c.nom} cessera de fonctionner.`,
        'Réinitialiser',
        async () => {
          const r = await agir(api('POST', `${u(c.id)}/mot-de-passe`));
          if (r) montrerMdp(c.email, r.mot_de_passe_provisoire);
        },
      );
    });
    surClic('[data-creer]', () => {
      openOverlay(
        `${modalHead('Créer un compte', '', 'user')}<form id="formCompte"><div class="modal-b">${champ('cNom', 'Nom', 'text', 'off', 'required minlength="2" maxlength="120"')}${champ('cMail', 'E-mail', 'email', 'off', 'required')}<div class="field"><label for="cRole">Rôle</label><select class="select" id="cRole">${choixRole('professeur')}</select></div></div><div class="modal-f"><button type="button" class="btn" data-close>Annuler</button><button class="btn btn-primary">Créer</button></div></form>`,
      );
      $('#formCompte').addEventListener('submit', async e => {
        e.preventDefault();
        const c = { nom: $('#cNom').value, email: $('#cMail').value, role: $('#cRole').value };
        closeOverlay();
        const r = await agir(api('POST', '/admin/utilisateurs', c), 'Compte créé', 'comptes', 'coursAdmin');
        if (r) montrerMdp(r.email, r.mot_de_passe_provisoire);
      });
    });
  },
);

/* Graphique d'une série quotidienne : barres et une étiquette par extrémité. */
function barres(serie, cle, libelle) {
  const max = Math.max(1, ...serie.map(x => x[cle]));
  return `<div class="spark" style="height:90px" role="img" aria-label="${esc(libelle)}">${serie.map(x => `<i class="${x[cle] ? 'hot' : ''}" style="height:${Math.max(3, Math.round((86 * x[cle]) / max))}px" title="${new Date(`${x.jour}T12:00`).toLocaleDateString('fr-FR')} : ${x[cle]}"></i>`).join('')}</div><div class="spark-x"><span>${new Date(`${serie[0].jour}T12:00`).toLocaleDateString('fr-FR', { day: 'numeric', month: 'short' })}</span><span>max ${max}</span><span>aujourd’hui</span></div>`;
}
function carteCourbe() {
  const c = D.courbe,
    d = c[c.length - 1],
    W = 560,
    H = 130,
    max = Math.max(1, ...c.map(x => x.evaluees)),
    X = i => 26 + (i * (W - 36)) / (c.length - 1),
    Y = v => 108 - (v / max) * 96;
  const trait = (k, coul, pointille) =>
    `<polyline fill="none" stroke="${coul}" stroke-width="2"${pointille ? ' stroke-dasharray="4 3"' : ''} points="${c.map((x, i) => `${X(i).toFixed(1)},${Y(x[k]).toFixed(1)}`).join(' ')}"/>`;
  return `<div class="card card-pad">${cardHead('Courbe de préparation', 'Observée sur 30 jours, sans projection')}<svg viewBox="0 0 ${W} ${H}" style="width:100%;height:auto" role="img" aria-label="${d.maitrisees} notions maîtrisées sur ${d.evaluees} évaluées">${[0, max].map(v => `<line x1="26" x2="${W - 10}" y1="${Y(v)}" y2="${Y(v)}" stroke="#EDE8F6"/><text x="2" y="${Y(v) + 3}" font-size="9" fill="#6F6889">${v}</text>`).join('')}${trait('evaluees', '#A79FC4', true)}${trait('maitrisees', '#6E61DC')}</svg><div class="curve-legend"><span><i style="background:#6E61DC"></i>maîtrisées (${d.maitrisees})</span><span><i style="background:#A79FC4"></i>évaluées (${d.evaluees})</span></div><div class="eyebrow mt12">Réponses par jour</div>${barres(c, 'reponses', 'Réponses par jour')}</div>`;
}

const periode = () =>
  `<div class="seg">${[
    [7, '7 j'],
    [30, '30 j'],
    [365, '1 an'],
  ]
    .map(x => `<button data-jours="${x[0]}" class="${R.jours === x[0] ? 'is-on' : ''}">${x[1]}</button>`)
    .join('')}</div>`;
const lierPeriode = () =>
  surClic('[data-jours]', b => {
    R.jours = Number(b.dataset.jours);
    oublier('stats');
    paint();
  });
ecran(
  'admin/dashboard',
  { title: 'Tableau de bord', crumb: 'Chiffres réels de la plateforme' },
  ['stats'],
  () => {
    const s = D.stats,
      n = Object.values(s.comptes).reduce((a, b) => a + b, 0);
    return `${pageHead('Tableau de bord', '', periode())}<div class="grid g4" style="margin-bottom:14px">${kpi(
      'Comptes actifs',
      n,
      Object.entries(s.comptes)
        .map(x => `${x[1]} ${ROLES_FR[x[0]].toLowerCase()}(s)`)
        .join(' · '),
      'users',
    )}${kpi('Utilisateurs connectés', s.actifs, 'sur la période', 'gauge')}${kpi('Cours', s.cours, `${s.ia.publies} publié(s) · ${s.ia.pdf} PDF`, 'courses')}${kpi('Questions', s.ia.questions, `${s.ia.rejetees} rejetée(s) · ${s.ia.notions} notions`, 'quiz')}</div><div class="grid gmain"><div class="card card-pad">${cardHead('Utilisateurs par jour', 'Comptes distincts')}${barres(s.activite, 'utilisateurs', 'Utilisateurs par jour')}</div><div class="stack"><div class="card card-pad">${cardHead('Signalements ouverts', '')}<b style="font-size:22px">${s.signalements}</b> <button class="link-btn" data-go="admin/moderation">Ouvrir</button></div><div class="card card-pad">${cardHead('Journal', 'Dernières actions')}${s.journal.map(j => `<div class="pref-row"><span>${esc(j.action)}</span><span class="pr-s">${quand(j.date)}</span></div>`).join('') || '<div class="small faint">Vide</div>'}</div></div></div>`;
  },
  lierPeriode,
);
ecran(
  'admin/usage',
  { title: 'Usage de la plateforme', crumb: 'Appels mesurés au service IA' },
  ['stats'],
  () => {
    const s = D.stats,
      t = s.moteurs.reduce((a, m) => a + m.appels, 0);
    return `${pageHead('Usage de la plateforme', `${t} appel(s) au service IA. Aucun identifiant n’est enregistré avec un appel.`, periode())}<div class="card card-pad" style="overflow-x:auto"><table class="table"><thead><tr><th>Moteur</th><th class="num">Appels</th><th>Part</th><th class="num">Temps médian</th><th class="num">Erreurs</th></tr></thead><tbody>${s.moteurs.map(m => `<tr><td><b>${esc(m.moteur)}</b></td><td class="num">${m.appels}</td><td style="min-width:120px"><span class="bar"><i style="width:${(100 * m.appels) / t}%"></i></span></td><td class="num">${m.median_ms} ms</td><td class="num">${m.erreurs}</td></tr>`).join('')}</tbody></table>${t ? '' : '<div class="log-empty">Aucun appel sur la période.</div>'}</div>`;
  },
  lierPeriode,
);
ecran(
  'admin/courses',
  { title: 'Cours & établissements', crumb: 'Tous les cours' },
  ['coursAdmin', 'comptes'],
  () => {
    const et = {};
    D.coursAdmin.forEach(c => {
      const k = c.etablissement || 'Non précisé';
      et[k] = (et[k] || 0) + 1;
    });
    return `${pageHead(
      'Cours & établissements',
      Object.entries(et)
        .map(x => `${esc(x[0])} : ${x[1]}`)
        .join(' · '),
    )}<div class="card card-pad" style="overflow-x:auto"><table class="table"><thead><tr><th>Cours</th><th>Professeur</th><th class="num">Inscrits</th><th class="num">PDF</th><th class="num">Notions</th><th>Statut</th><th></th></tr></thead><tbody>${D.coursAdmin
      .map(
        c =>
          `<tr><td><b>${esc(c.nom)}</b><div class="tiny faint">${esc(c.etablissement)}</div></td><td><select class="select" data-prof="${c.id}" aria-label="Professeur de ${esc(c.nom)}" style="width:auto"><option value="">Aucun</option>${D.comptes
            .filter(u => u.role === 'professeur')
            .map(u => `<option value="${u.id}"${u.id === c.professeur_id ? ' selected' : ''}>${esc(u.nom)}</option>`)
            .join(
              '',
            )}</select></td><td class="num">${c.inscrits}</td><td class="num">${c.fichiers}</td><td class="num">${c.notions}</td><td><span class="chip ${c.archive ? '' : c.publie ? 'chip-green' : 'chip-amber'}">${c.archive ? 'Archivé' : c.publie ? 'Publié' : 'Brouillon'}</span></td><td><button class="btn btn-sm" data-archiver="${c.id}">${c.archive ? 'Restaurer' : 'Archiver'}</button></td></tr>`,
      )
      .join('')}</tbody></table></div>`;
  },
  () => {
    $$('[data-prof]').forEach(s =>
      s.addEventListener('change', () =>
        agir(
          api('PUT', `/admin/cours/${s.dataset.prof}/professeur`, { professeur_id: s.value ? Number(s.value) : null }),
          'Responsable modifié',
          'coursAdmin',
        ),
      ),
    );
    surClic('[data-archiver]', b => {
      const c = D.coursAdmin.find(x => x.id === b.dataset.archiver),
        f = () =>
          agir(
            api('PATCH', `/admin/cours/${c.id}`, { archive: !c.archive }),
            c.archive ? 'Cours restauré' : 'Cours archivé',
            'coursAdmin',
          );
      if (c.archive) f();
      else confirmer('Archiver ce cours ?', 'Les étudiants n’y auront plus accès. Rien n’est supprimé.', 'Archiver', f);
    });
  },
);
/* ------------------------------- datasets ------------------------------- */
// OULAD (modèle « étudiant à risque ») et MBPP (exercices de code) : chiffres calculés par le service IA.
const nombre = n => Number(n).toLocaleString('fr-FR');
const pctFr = (v, d = 0) => `${(100 * v).toFixed(d).replace('.', ',')} %`;
function tableNettoyage(lignes) {
  return `<div style="overflow-x:auto"><table class="table"><thead><tr><th>Table</th><th>Étape</th><th class="num">Avant</th><th class="num">Après</th><th>Raison</th></tr></thead><tbody>${lignes
    .map(l => `<tr><td class="mono small">${esc(l.table)}</td><td>${esc(l.etape)}</td><td class="num">${nombre(l.avant)}</td><td class="num">${l.apres === l.avant ? '<span class="faint">=</span>' : `<b>${nombre(l.apres)}</b>`}</td><td class="small muted">${esc(l.raison)}</td></tr>`)
    .join('')}</tbody></table></div>`;
}
ecran(
  'admin/datasets',
  { title: 'Datasets', crumb: 'Données publiques utilisées par l’IA' },
  ['datasets'],
  () => {
    const o = D.datasets.oulad,
      m = D.datasets.mbpp;
    const absent = nom => `<div class="card card-pad mt16 small muted">${nom} : fichier absent. Lancer l’import décrit dans datasets/LISEZMOI.md.</div>`;
    const clics = o && o.nettoyage.find(l => l.etape.startsWith('regrouper'));
    const kpis = `<div class="grid g4" style="margin-bottom:14px">${o ? kpi('Inscriptions OULAD', nombre(o.mesures.exemples), `${pctFr(o.mesures.part_a_risque)} à risque`, 'users') : ''}${clics ? kpi('Clics regroupés', `${(clics.avant / 1e6).toFixed(1).replace('.', ',')} M`, `en ${nombre(clics.apres)} lignes`, 'layers') : ''}${o ? kpi('AUC du modèle', o.mesures.mentora.a_0_5.auc.toFixed(3).replace('.', ','), `règle simple : ${o.mesures.regle_4_jours.auc.toFixed(3).replace('.', ',')}`, 'gauge') : ''}${m ? kpi('Exercices MBPP', `${m.retenus} / ${m.retenus + Object.values(m.exclus).reduce((a, b) => a + b, 0)}`, 'gardés après tri', 'edit') : ''}</div>`;
    const ligneScore = (nom, s) => `<tr><td>${nom}</td><td class="num">${s.auc.toFixed(3).replace('.', ',')}</td><td class="num">${pctFr(s.precision)}</td><td class="num">${pctFr(s.rappel)}</td><td class="num">${pctFr(s.alertes)}</td></tr>`;
    const carteOulad = o
      ? `<div class="card card-pad">${cardHead('OULAD · étudiants à risque', esc(o.source))}<p class="small muted">Utilisé pour apprendre à repérer, dès le premier mois, les étudiants qui finiront par échouer ou abandonner. Résultat : la page « Suivi des étudiants » du professeur.</p><div class="eyebrow mt12">Résultats sur ${nombre(o.mesures.test)} étudiants jamais vus</div><div style="overflow-x:auto"><table class="table"><thead><tr><th>Méthode</th><th class="num">AUC</th><th class="num">Précision</th><th class="num">Rappel</th><th class="num">Alertes</th></tr></thead><tbody>${ligneScore('Règle « moins de 4 jours »', o.mesures.regle_4_jours)}${ligneScore('Modèle complet (9 variables)', o.mesures.complet.a_0_5)}${ligneScore('<b>Modèle Mentora (5 variables)</b>', o.mesures.mentora.a_0_5)}${ligneScore(`Mentora, seuil « à risque » ${String(o.seuil).replace(".", ",")}`, o.mesures.mentora.au_seuil)}${ligneScore('Appris 2013, testé 2014', o.mesures.mentora_2013_vers_2014)}</tbody></table></div><div class="eyebrow mt12">Poids appris (régression logistique écrite avec NumPy)</div>${Object.entries(o.mesures.mentora.poids)
          .map(([v, w]) => `<div class="pref-row"><span class="mono small">${esc(v)}</span><span class="chip ${w < 0 ? 'chip-green' : 'chip-red'}">${w > 0 ? '+' : ''}${w.toFixed(3).replace('.', ',')}</span></div>`)
          .join('')}<p class="small faint mt8">Le genre, l’âge, la région et le handicap ne sont pas utilisés.</p><div class="eyebrow mt12">Nettoyage</div>${tableNettoyage(o.nettoyage)}</div>`
      : absent('OULAD');
    const exclus = m ? Object.entries(m.exclus).sort((a, b) => b[1] - a[1]) : [];
    const totalExclus = exclus.reduce((a, x) => a + x[1], 0);
    const carteMbpp = m
      ? `<div class="card card-pad mt16">${cardHead('MBPP · exercices de code Python', esc(m.source))}<p class="small muted">Utilisé pour proposer de vrais exercices de programmation, corrigés en exécutant le code dans un bac à sable, et rattachés aux notions du cours par analyse de l’arbre syntaxique.</p><div class="eyebrow mt12">Pourquoi ${totalExclus} exercices ont été écartés</div>${exclus
          .map(([r, n]) => `<div class="cause-row" style="grid-template-columns:minmax(140px,260px) 1fr 42px"><span class="cr-l" title="${esc(r)}">${esc(r)}</span><span class="bar"><i class="m-red" style="width:${(100 * n) / exclus[0][1]}%"></i></span><span class="cr-v">${n}</span></div>`)
          .join('')}<div class="eyebrow mt12">Niveaux des ${m.retenus} exercices gardés</div><div class="row" style="flex-wrap:wrap">${[
          ['1', 'court'],
          ['2', 'moyen'],
          ['3', 'long'],
        ]
          .map(([k, l]) => `<span class="chip chip-line">${l} : ${m.niveaux[k]}</span>`)
          .join('')}</div><div class="eyebrow mt12">Nettoyage</div>${tableNettoyage(m.nettoyage)}</div>`
      : absent('MBPP');
    return `${pageHead('Datasets', 'Deux jeux de données publics, nettoyés puis exploités par l’IA. Le détail est dans datasets/notebooks.')}${kpis}${carteOulad}${carteMbpp}`;
  },
);
