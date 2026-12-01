'use strict';
/* Écrans du professeur : import, notions, questions, classe. */

const chipPublie = () =>
  D.etat.publie
    ? `<span class="chip chip-green">${ic('check', 10)}Publié</span>`
    : '<span class="chip chip-amber">Brouillon</span>';
const boutonPublier = () =>
  `<button class="btn btn-sm ${D.etat.publie ? '' : 'btn-primary'}" data-publier>${ic('send', 12)}${D.etat.publie ? 'Dépublier' : 'Publier aux étudiants'}</button>`;
function lierPublier() {
  surClic('[data-publier]', () => {
    const p = !D.etat.publie,
      q = D.etat.questions;
    if (p && q['validée'] + q['modifiée'] === 0) {
      // Publier sans question validée donnerait un quiz vide : on explique quoi faire.
      openOverlay(
        `${modalHead('Pas encore de question validée', '', 'quiz')}<div class="modal-b"><p>Les étudiants n’auraient aucune question au quiz. Relis et accepte d’abord des questions : <b>${q.brouillon}</b> attendent ta validation.</p></div><div class="modal-f"><button class="btn" data-close>Plus tard</button><button class="btn btn-primary" id="ouiModal">Valider les questions</button></div>`,
      );
      $('#ouiModal').addEventListener('click', () => {
        closeOverlay();
        go('teacher/questions');
      });
      return;
    }
    agir(api('PUT', `${urlCours}/publication`, { publie: p }), p ? 'Cours publié aux étudiants' : 'Cours dépublié');
  });
}

route('teacher/import', {
  title: 'Import des PDF',
  crumb: 'Extraction · BM25 · TextRank · générateur',
  algo: 'Pipeline',
  render: () => {
    if (!coursActif()) return pageSansCours();
    if (!('etat' in D) && !erreurs.etat) charger(['etat']);
    const r = R.dernierImport,
      f = D.etat ? D.etat.fichiers : [];
    return (
      `${pageHead(
        'Import des PDF',
        'Dépose un ou plusieurs chapitres. Notions, prérequis et questions sont recalculés sur ce serveur.',
      )}<div class="grid gmain"><div class="card card-pad">${cardHead(
        'Fichiers du cours',
        'PDF contenant du texte · 50 Mo au total',
      )}<div class="drop" id="zone"><div class="di">${ic('upload', 20)}</div><h4>Dépose tes PDF ici</h4><p>les nouveaux fichiers s’ajoutent aux précédents</p>` +
      `<input type="file" id="fichiers" accept="application/pdf,.pdf" multiple class="sr" tabindex="-1" aria-label="Fichiers PDF"><button class="btn btn-sm btn-primary" id="parcourir"${R.envoi ? ' disabled' : ''}>${R.envoi ? 'Traitement en cours…' : 'Parcourir les fichiers'}</button></div>` +
      `<div class="mt12">${f.length ? f.map(n => `<div class="file-row"><div class="file-ic">PDF</div><div class="file-meta"><div class="fm-n">${esc(n)}</div></div><span class="chip chip-green">Traité</span></div>`).join('') : '<div class="small faint">Aucun fichier importé.</div>'}</div></div>` +
      `<div class="card card-pad">${cardHead('Résultat du traitement', r ? 'Dernier import' : 'Affiché après un import')}${
        r
          ? `<div class="steps">${[
              ['Texte extrait et découpé', `${r.passages} passages`, 'Segmentation'],
              ['Index de recherche', `${r.passages} passages indexés`, 'BM25'],
              ['Notions et prérequis', `${r.notions} notions · ${r.prerequis} prérequis`, 'TextRank'],
              ['Questions', `${r.questions} brouillons`, 'Générateur'],
            ]
              .map(
                x =>
                  `<div class="step done"><div class="step-ic">${ic('check', 11)}</div><div class="step-body"><div class="st">${x[0]} ${algo(x[2])}</div><div class="ss">${x[1]}</div></div></div>`,
              )
              .join('')}</div><button class="btn btn-primary btn-sm mt12" data-go="teacher/notions">Valider les notions</button>`
          : '<div class="log-empty">Rien pour l’instant.</div>'
      }</div></div>`
    );
  },
  init: () => {
    const champ = $('#fichiers'),
      zone = $('#zone');
    if (!champ) return;
    async function envoyer(liste, remplacer) {
      const pdfs = [...liste];
      if (!pdfs.length || R.envoi) return;
      const fd = new FormData();
      pdfs.forEach(p => fd.append('fichiers', p));
      R.envoi = true;
      paint();
      try {
        R.dernierImport = await api('POST', `${urlCours}/import${remplacer ? '?remplacer=true' : ''}`, fd);
        oublier();
        toast('Cours traité', 'ok');
      } catch (e) {
        if (e.status === 409)
          confirmer(
            'Remplacer le cours ?',
            'Ce cours a été modifié ou publié. Réimporter efface les corrections de notions et de questions, et le dépublie.',
            'Remplacer',
            () => envoyer(pdfs, true),
          );
        else toast(esc(e.message), 'err');
      }
      R.envoi = false;
      paint();
    }
    $('#parcourir').addEventListener('click', () => champ.click());
    champ.addEventListener('change', () => envoyer(champ.files));
    zone.addEventListener('dragover', e => {
      e.preventDefault();
      zone.classList.add('hot');
    });
    zone.addEventListener('dragleave', () => zone.classList.remove('hot'));
    zone.addEventListener('drop', e => {
      e.preventDefault();
      zone.classList.remove('hot');
      envoyer(e.dataTransfer.files);
    });
  },
});

ecran(
  'teacher/notions',
  { title: 'Validation des notions', crumb: 'Graphe généré, modifiable', algo: 'TextRank' },
  ['etat', 'graphe'],
  () => {
    const n = selection();
    if (!n) return pageHead('Validation des notions', 'Aucune notion extraite.');
    return (
      `${pageHead(
        'Validation des notions',
        `${D.graphe.length} notions · ${D.graphe.reduce((s, x) => s + x.prerequis.length, 0)} prérequis. Corrige le résultat avant de publier.`,
        chipPublie() + boutonPublier(),
      )}<div class="grid gmain"><div class="stack"><div class="graph-shell"><div class="graph-toolbar">${choixChapitre(R.chap)}</div>${dessin(R.chap, R.sel, false)}</div>` +
      `<div class="card card-pad">${cardHead('Notions du chapitre', 'Clique pour modifier')}<div class="notion-edit-list">${D.graphe
        .filter(x => x.chapitre === R.chap)
        .map(
          x =>
            `<button class="ne-row ${x.id === R.sel ? 'on' : ''}" style="width:100%;text-align:left" data-choix="${x.id}"><span class="ne-t">${esc(x.label)}</span><span class="ne-p">p.${x.page}</span></button>`,
        )
        .join('')}</div></div></div>` +
      `<div class="card card-pad"><div class="detail-h"><div class="dh-ic">${ic('layers', 17)}</div><div><h3>${esc(n.label)}</h3><div class="dh-s">${esc(courtChapitre(n.chapitre))} · page ${n.page}</div></div></div>` +
      `<div class="src-card"><div class="sc-p">Phrase source</div><div class="sc-q">${n.source ? `« ${esc(n.source)} »` : 'Aucune'}</div></div>` +
      `<div class="field mt12"><label for="nomNotion">Nom</label><div class="row"><input class="input" id="nomNotion" maxlength="120" value="${esc(n.label)}"><button class="btn btn-sm" data-renommer>Renommer</button></div></div>` +
      `<div class="field mt12"><label>Prérequis</label><div style="display:flex;flex-wrap:wrap;gap:4px">${n.prerequis.length ? n.prerequis.map(p => `<span class="chip chip-accent">${esc(nom(p))}<button data-retirer="${p}" aria-label="Retirer ${esc(nom(p))}">${ic('close', 9)}</button></span>`).join('') : '<span class="small faint">Aucun</span>'}</div></div>` +
      `<div class="row mt12" style="flex-wrap:wrap"><button class="btn btn-sm" data-lier>${ic('plus', 11)}Prérequis</button><button class="btn btn-sm" data-fusionner>${ic('merge', 11)}Fusionner</button><button class="btn btn-sm btn-danger" data-supprimer>${ic('trash', 11)}Supprimer</button></div>` +
      `<button class="btn btn-sm mt12" data-points>${ic('feynman', 11)}Points clés Feynman</button><div class="small faint mt12">Débloque ${n.debloque} notion(s). Les cycles sont refusés.</div></div></div>`
    );
  },
  () => {
    const n = notion(R.sel),
      u = `${urlCours}/notions/${encodeURIComponent(R.sel || '')}`;
    if (!n) return;
    lierPublier();
    lierChapitre();
    lierCarte(choisirNotion);
    surClic('[data-choix]', b => choisirNotion(b.dataset.choix));
    surClic('[data-renommer]', () =>
      agir(api('PATCH', u, { label: $('#nomNotion').value }), 'Notion renommée', 'graphe', 'etat'),
    );
    surClic('[data-points]', async () => {
      let p;
      try {
        p = await api('GET', `${u}/points`);
      } catch (e) {
        toast(esc(e.message), 'err');
        return;
      }
      const v = p.valides.length ? p.valides : p.proposes;
      openOverlay(
        `${modalHead(`Points clés de « ${esc(n.label)} »`, p.valides.length ? 'Validés : le mode Feynman est ouvert' : 'Proposés par l’IA : corrige-les avant de valider', 'feynman')}<div class="modal-b"><textarea class="ta" id="pointsModal" rows="9" aria-label="Points clés">${esc(v.join('\n'))}</textarea><p class="small muted mt8">Un point par ligne, de 2 à 6. Des phrases courtes, avec une seule idée. Vide = Feynman fermé pour cette notion.</p></div><div class="modal-f"><button class="btn" data-close>Annuler</button><button class="btn btn-primary" id="ouiModal">Valider</button></div>`,
        true,
      );
      $('#ouiModal').addEventListener('click', () => {
        const l = $('#pointsModal')
          .value.split('\n')
          .map(x => x.trim())
          .filter(Boolean);
        closeOverlay();
        agir(
          api('PUT', `${u}/points`, { points: l }),
          l.length ? 'Points clés validés' : 'Feynman fermé pour cette notion',
          'feynman',
          'etat',
        );
      });
    });
    surClic('[data-retirer]', b =>
      agir(
        api('DELETE', `${urlCours}/liens/${encodeURIComponent(b.dataset.retirer)}/${encodeURIComponent(n.id)}`),
        'Lien retiré',
        'graphe',
        'etat',
      ),
    );
    surClic('[data-supprimer]', () =>
      confirmer(
        `Supprimer « ${n.label} » ?`,
        'La notion et ses questions sont supprimées tout de suite. Cette action est définitive.',
        'Supprimer',
        () => agir(api('DELETE', u), 'Notion supprimée'),
      ),
    );
    surClic('[data-fusionner]', () =>
      choisirDans(
        `Fusionner « ${n.label} »`,
        'Liens et questions rejoignent la notion choisie. Action définitive.',
        D.graphe.filter(x => x.id !== n.id),
        'Fusionner',
        v =>
          agir(api('POST', `${u}/fusion`, { cible: v }), 'Notions fusionnées').then(r => {
            if (r) R.sel = v;
          }),
      ),
    );
    surClic('[data-lier]', () =>
      choisirDans(
        'Ajouter un prérequis',
        `Notion à connaître avant « ${n.label} »`,
        D.graphe.filter(x => x.id !== n.id && !n.prerequis.includes(x.id)),
        'Ajouter',
        v => agir(api('POST', `${urlCours}/liens`, { avant: v, apres: n.id }), 'Prérequis ajouté', 'graphe', 'etat'),
      ),
    );
  },
);

ecran(
  'teacher/questions',
  { title: 'Validation des questions', crumb: 'Distracteurs typés · rien n’est publié sans validation', algo: 'Générateur' },
  ['etat', 'graphe', 'questions'],
  () => {
    const c = D.etat.questions,
      liste = D.questions.filter(q => q.etat === R.filtreQ || (R.filtreQ === 'validée' && q.etat === 'modifiée'));
    const couvertes = new Set(D.questions.filter(q => q.etat === 'validée' || q.etat === 'modifiée').map(q => q.notion));
    const sans = D.graphe.filter(n => !couvertes.has(n.id));
    return (
      `${pageHead(
        'Validation des questions',
        `${D.questions.length} questions générées. Chaque mauvaise réponse porte sa cause.`,
        chipPublie() +
          (c.brouillon
            ? `<button class="btn btn-sm" data-tout>${ic('check', 12)}Accepter les ${c.brouillon} restantes</button>`
            : '') +
          boutonPublier(),
      )}<div class="grid gmain"><div class="card card-pad"><div class="seg" style="margin-bottom:12px">${[
        ['brouillon', `À valider (${c.brouillon})`],
        ['validée', `Validées (${c['validée'] + c['modifiée']})`],
        ['rejetée', `Rejetées (${c['rejetée']})`],
      ]
        .map(x => `<button data-filtreq="${x[0]}" class="${R.filtreQ === x[0] ? 'is-on' : ''}">${x[1]}</button>`)
        .join('')}</div>${
        liste
          .slice(0, R.nbQ)
          .map(
            q =>
              `<div class="qgen"><div class="qgen-h"><div style="flex:1"><b style="font-size:11px">${esc(nom(q.notion))}</b> <span class="chip chip-line">${libelleType(q.type)}</span><div class="tiny faint">page ${q.page} · difficulté ${q.difficulte}</div></div><span class="chip">${esc(q.etat)}</span></div><div class="qgen-b"><div class="qqt" style="white-space:pre-line">${esc(q.enonce)}</div>${blocCode(
                q.code,
              )}${q.options
                .map(
                  (o, i) =>
                    `<div class="distr ${o.correct ? 'good' : ''}"><span class="dmark">${'ABCD'[i]}</span><span>${esc(o.texte)}</span>${o.correct ? '<span class="chip chip-green" style="margin-left:auto">correcte</span>' : `<span class="etype" style="white-space:normal">${esc(o.erreur)}</span>`}</div>`,
                )
                .join(
                  '',
                )}<div class="row mt8">${q.etat === 'brouillon' || q.etat === 'rejetée' ? `<button class="btn btn-sm btn-soft" data-etatq="validée" data-q="${esc(q.id)}">Accepter</button>` : ''}<button class="btn btn-sm" data-modifq="${esc(q.id)}">Modifier</button>${q.etat !== 'rejetée' ? `<button class="btn btn-sm btn-ghost" data-etatq="rejetée" data-q="${esc(q.id)}">Rejeter</button>` : ''}</div></div></div>`,
          )
          .join('') || '<div class="log-empty">Aucune question ici.</div>'
      }${liste.length > R.nbQ ? `<button class="btn btn-sm" data-plus>Afficher plus (${liste.length - R.nbQ})</button>` : ''}</div>` +
      `<div class="card card-pad">${cardHead('Couverture', `${D.graphe.length - sans.length} notions sur ${D.graphe.length} ont une question validée`)}<div class="small muted">Sans question validée, une notion ne peut pas être diagnostiquée :</div><div class="mt8" style="display:flex;flex-wrap:wrap;gap:4px;max-height:420px;overflow:auto">${sans.map(n => `<span class="chip chip-line">${esc(n.label)}</span>`).join('')}</div></div></div>`
    );
  },
  () => {
    const u = id => `${urlCours}/questions/${encodeURIComponent(id)}`;
    lierPublier();
    surClic('[data-filtreq]', b => {
      R.filtreQ = b.dataset.filtreq;
      R.nbQ = 15;
      paint();
    });
    surClic('[data-plus]', () => {
      R.nbQ += 15;
      paint();
    });
    surClic('[data-etatq]', b =>
      agir(
        api('PATCH', u(b.dataset.q), { etat: b.dataset.etatq }),
        `Question ${b.dataset.etatq}`,
        'questions',
        'etat',
        'maitrise',
      ),
    );
    surClic('[data-tout]', () =>
      confirmer(
        'Accepter toutes les questions ?',
        'Les questions non relues seront proposées aux étudiants.',
        'Tout accepter',
        () => agir(api('POST', `${urlCours}/questions/valider-brouillons`), 'Questions validées'),
      ),
    );
    surClic('[data-modifq]', b => {
      const q = D.questions.find(x => x.id === b.dataset.modifq);
      openOverlay(
        `${modalHead('Modifier l’énoncé', 'Les options et leurs causes ne changent pas', 'edit')}<div class="modal-b"><textarea class="ta" id="enonceModal" maxlength="2000" aria-label="Énoncé">${esc(q.enonce)}</textarea></div><div class="modal-f"><button class="btn" data-close>Annuler</button><button class="btn btn-primary" id="ouiModal">Enregistrer</button></div>`,
      );
      $('#ouiModal').addEventListener('click', () => {
        const v = $('#enonceModal').value;
        closeOverlay();
        agir(api('PATCH', u(q.id), { enonce: v }), 'Question modifiée', 'questions', 'etat');
      });
    });
  },
);
/* --------------------------- suivi des étudiants --------------------------- */
// Modèle appris sur le dataset OULAD (régression logistique, ai-service/mentora/risque.py).
const NIVEAUX_RISQUE = {
  a_risque: ['À risque', 'chip-red'],
  a_surveiller: ['À surveiller', 'chip-amber'],
  ok: ['Régulier', 'chip-green'],
  trop_tot: ['Trop tôt', 'chip-line'],
};
const puceRisque = n => `<span class="chip ${NIVEAUX_RISQUE[n][1]}">${NIVEAUX_RISQUE[n][0]}</span>`;
ecran(
  'teacher/suivi',
  { title: 'Suivi des étudiants', crumb: 'Qui risque de décrocher', algo: 'Régression logistique' },
  ['risques'],
  () => {
    const l = D.risques.etudiants,
      n = k => l.filter(x => x.niveau === k).length;
    const ligne = x =>
      `<tr><td><b>${esc(x.nom)}</b></td><td>${puceRisque(x.niveau)}${x.provisoire ? `<div class="tiny faint" title="Moins de 14 jours d’historique : le niveau peut encore beaucoup changer">provisoire · ${x.jours_observes} j</div>` : ''}</td><td class="num">${x.probabilite === null ? '–' : `${Math.round(100 * x.probabilite)} %`}</td><td>${x.raisons.length ? x.raisons.map(esc).join(' · ') : '<span class="faint">–</span>'}</td><td class="num">${x.jours_actifs ?? '–'}</td><td class="num">${x.reponses ?? '–'}</td><td>${x.derniere_activite ? new Date(x.derniere_activite).toLocaleDateString('fr-FR', { day: 'numeric', month: 'short' }) : '<span class="faint">aucune</span>'}</td></tr>`;
    return (
      `${pageHead(
        'Suivi des étudiants',
        'Recalculé chaque jour sur les 28 derniers jours (dès le 3e jour d’un compte, « provisoire » avant 14 jours). Une alerte est une invitation à prendre des nouvelles, pas une note.',
        `<button class="btn btn-sm" data-relire>${ic('refresh', 12)}Actualiser</button>`,
      )}<div class="grid g4" style="margin-bottom:14px">${kpi('À risque', n('a_risque'), '8 alertes sur 10 justes', 'alert')}${kpi('À surveiller', n('a_surveiller'), '2 alertes sur 3 justes', 'bell')}${kpi('Réguliers', n('ok'), 'pas d’alerte', 'checkCircle')}${kpi('Trop tôt', n('trop_tot'), 'moins de 3 jours', 'calendar')}</div>` +
      `<div class="card card-pad" style="overflow-x:auto">${
        l.length
          ? `<table class="table"><thead><tr><th>Étudiant</th><th>Niveau</th><th class="num">Probabilité</th><th>Raisons</th><th class="num">Jours actifs</th><th class="num">Réponses</th><th>Dernière activité</th></tr></thead><tbody>${l.map(ligne).join('')}</tbody></table>`
          : '<div class="empty"><div class="empty-ic">' + ic('users', 20) + '</div><h4>Aucun étudiant inscrit</h4><p></p></div>'
      }</div>` +
      `<div class="card card-pad mt16">${cardHead('Comment c’est calculé', esc(D.risques.modele))}<p class="small muted">Une régression logistique, écrite à la main, a appris sur 29 496 étudiants de l’Open University (dataset public OULAD) à reconnaître ceux qui finissent par échouer ou abandonner, à partir de 5 signaux : jours de connexion, semaines avec activité, inactivité récente, séries de quiz terminées, taux de bonnes réponses. Le genre, l’âge ou le handicap ne sont jamais utilisés. Le service d’IA ne voit que des pseudonymes ; les noms sont ajoutés ensuite, pour toi seul.</p></div>`
    );
  },
  () => {
    surClic('[data-relire]', () => {
      oublier('risques');
      paint();
    });
  },
);
/* ------------------------------- classe ------------------------------- */
function classeVide() {
  return `${pageHead('Tableau de classe', 'Données agrégées et anonymes.')}<div class="card card-pad"><div class="empty"><div class="empty-ic">${ic('users', 20)}</div><h4>Pas encore assez de réponses</h4><p>Le tableau s’affiche à partir de ${D.classe.seuil} étudiants actifs, pour protéger leur anonymat.</p></div></div>`;
}
const barreClasse = (libelle, v, ton) =>
  `<div class="cause-row" style="grid-template-columns:minmax(110px,190px) 1fr 42px"><span class="cr-l" title="${esc(libelle)}">${esc(libelle)}</span><span class="bar"><i class="m-${ton}" style="width:${v}%"></i></span><span class="cr-v">${v} %</span></div>`;
ecran(
  'teacher/class',
  { title: 'Tableau de classe', crumb: 'Agrégats anonymes', algo: 'BKT' },
  ['graphe', 'classe'],
  () => {
    const c = D.classe;
    if (!c.assez) return classeVide();
    const vis = c.notions.filter(x => !x.masquee && notion(x.notion)),
      fr = vis.filter(x => x.maitrise < 40).length;
    return (
      `${pageHead(
        'Tableau de classe',
        `Aucun nom. Pourcentages arrondis à 5 %, masqués sous ${c.seuil} étudiants.`,
        `<button class="btn btn-sm" data-relire>${ic('refresh', 12)}Actualiser</button>`,
      )}<div class="grid g4" style="margin-bottom:14px">${kpi('Étudiants actifs', c.actifs, 'au moins une réponse', 'users')}${kpi('Maîtrise moyenne', vis.length ? `${Math.round(vis.reduce((s, x) => s + x.maitrise, 0) / vis.length)} %` : '–', 'notions affichées', 'gauge')}${kpi('Notions fragiles', fr, 'moyenne sous 40 %', 'alert')}${kpi('Notions affichées', `${vis.length} / ${D.graphe.length}`, 'assez de réponses', 'graph')}</div>` +
      `<div class="grid gmain"><div class="card card-pad">${cardHead('Maîtrise par notion', 'Clique pour le détail')}${chapitres()
        .map(ch => {
          const l = vis.filter(x => notion(x.notion).chapitre === ch);
          return l.length
            ? `<div class="eyebrow mt12" style="margin-bottom:4px">${esc(courtChapitre(ch))}</div>${l.map(x => `<button style="width:100%;text-align:left" data-detail="${x.notion}">${barreClasse(nom(x.notion), x.maitrise, lvlOf(x.maitrise))}</button>`).join('')}`
            : '';
        })
        .join('')}</div>` +
      `<div class="stack"><div class="card card-pad">${cardHead('À reprendre en cours', 'Peu maîtrisées et débloquant d’autres notions')}${c.a_reprendre.map((i, k) => `<div class="row" style="padding:5px 0"><span class="prio-num ${k < 2 ? 'hot' : ''}">${k + 1}</span><span class="small">${esc(nom(i))}</span></div>`).join('') || '<div class="small faint">Rien à signaler.</div>'}</div>` +
      `<div class="card card-pad">${cardHead('Familles d’erreur', 'Part de toutes les erreurs de la classe')}${c.familles.map(x => barreClasse(x.famille, x.part, 'accent')).join('') || '<div class="small faint">Aucune famille assez fréquente.</div>'}</div>` +
      `<div class="card card-pad">${cardHead('Demandes au tuteur', `Posées par au moins ${c.seuil} étudiants`)}${
        c.tuteur
          .slice(0, 8)
          .map(x => `<div class="pref-row"><span>${esc(nom(x.notion))}</span><span class="chip">${libelleType(x.type)}</span></div>`)
          .join('') || '<div class="small faint">Aucune demande assez fréquente.</div>'
      }</div></div></div>`
    );
  },
  () => {
    surClic('[data-relire]', () => {
      oublier('classe');
      paint();
    });
    surClic('[data-detail]', b => {
      R.sel = b.dataset.detail;
      R.chap = notion(R.sel).chapitre;
      go('teacher/notion');
    });
  },
);
ecran(
  'teacher/notion',
  { title: 'Détail d’une notion', crumb: 'Agrégats anonymes', algo: 'BKT' },
  ['graphe', 'classe'],
  () => {
    if (!D.classe.assez) return classeVide();
    const vis = D.classe.notions.filter(x => !x.masquee && notion(x.notion));
    if (!vis.length) return classeVide();
    const x = vis.find(v => v.notion === R.sel) || vis[0],
      n = notion(x.notion),
      m = i => {
        const v = vis.find(y => y.notion === i);
        return v ? lvlChip(v.maitrise) : '<span class="chip chip-line">masquée</span>';
      };
    R.sel = x.notion;
    R.chap = n.chapitre;
    return (
      `${pageHead(
        esc(n.label),
        `${esc(courtChapitre(n.chapitre))} · page ${n.page}`,
        `<button class="btn btn-sm" data-go="teacher/class">${ic('arrowLeft', 12)}Classe</button>`,
      )}<select class="select" id="choixDetail" aria-label="Notion" style="max-width:340px;margin-bottom:14px">${vis.map(v => `<option value="${v.notion}"${v === x ? ' selected' : ''}>${esc(nom(v.notion))}</option>`).join('')}</select>` +
      `<div class="grid g3" style="margin-bottom:14px">${kpi('Maîtrise moyenne', `${x.maitrise} %`, 'arrondie à 5 %', 'gauge')}${kpi('Étudiants fragiles', `${x.fragiles} %`, 'sous 40 % de maîtrise', 'users')}${kpi('Notions débloquées', n.debloque, 'dépendent de celle-ci', 'graph')}</div>` +
      `<div class="grid gmain"><div class="card card-pad">${cardHead('Erreurs fréquentes', `Commises par au moins ${D.classe.seuil} étudiants`)}${x.erreurs.map(e => barreClasse(e.erreur, e.part, 'red')).join('') || '<div class="small faint">Aucune erreur assez fréquente.</div>'}</div><div class="card card-pad">${cardHead('Prérequis', 'Maîtrise de la classe')}${n.prerequis.map(p => `<div class="dep-line"><span style="flex:1">${esc(nom(p))}</span>${m(p)}</div>`).join('') || '<div class="small faint">Aucun</div>'}</div></div>`
    );
  },
  () => {
    const s = $('#choixDetail');
    if (s)
      s.addEventListener('change', () => {
        R.sel = s.value;
        paint();
      });
  },
);
