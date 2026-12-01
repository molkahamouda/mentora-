'use strict';
/* Écrans de l'étudiant : vue d'ensemble, carte, quiz, tuteur, Feynman, planning. */

ecran(
  'student/overview',
  { title: 'Vue d’ensemble', crumb: 'Diagnostic calculé sur tes réponses' },
  ['graphe', 'maitrise', 'planning'],
  () => {
    const m = D.maitrise,
      ev = Object.values(m.notions).filter(d => d.evaluee),
      ok = ev.filter(d => d.niveau === 'maitrisee').length;
    const total = m.priorites.length + ok,
      prep = total ? Math.round((100 * ok) / total) : 0,
      frag = ev.filter(d => d.niveau === 'fragile').length;
    const prochaine = D.planning.sessions.find(s => new Date(s.debut) > new Date()),
      top = m.priorites[0];
    return (
      `${pageHead(
        `Bonjour ${esc(moi.nom)}`,
        'Ton diagnostic, calculé sur tes réponses.',
      )}${carteDecrochage()}<div class="hero"><div><div class="eyebrow">${ev.length ? 'Ton diagnostic' : 'Premier jour'}</div><h2>${!ev.length ? 'Réponds à quelques questions pour obtenir ton premier diagnostic.' : top ? `Commence par « ${esc(nom(top.notion))} ».` : 'Toutes les notions évaluables sont maîtrisées.'}</h2><p>${top ? `Cette notion débloque ${notion(top.notion).debloque} autre(s) notion(s) du cours.` : ''}${ev.length ? '' : ' Aucune maîtrise n’est affichée avant tes réponses.'}</p>` +
      `<div class="hero-stats">${[
        [ev.length, 'notions évaluées'],
        [ok, 'maîtrisées'],
        [frag, 'fragiles'],
        [D.graphe.length, 'notions du cours'],
      ]
        .map(x => `<div><div class="hs-v">${x[0]}</div><div class="hs-l">${x[1]}</div></div>`)
        .join('')}</div></div>` +
      `<div class="hero-ring">${ringHTML(prep, 'notions maîtrisées')}</div></div>` +
      `<div class="grid gmain mt16"><div class="card card-pad">${cardHead(
        'Par où commencer',
        'Manque de maîtrise × importance × notions débloquées',
      )}${m.priorites
        .slice(0, 5)
        .map(
          (p, i) =>
            `<div class="prio"><div class="prio-num ${i < 2 ? 'hot' : ''}">${i + 1}</div><div class="prio-main"><div class="prio-t">${esc(nom(p.notion))} ${puce(p.notion)}${why(p.notion)}</div><div class="prio-d">Débloque ${notion(p.notion).debloque} notion(s) · page ${notion(p.notion).page}</div></div><div class="prio-act"><button class="btn btn-sm" data-cible="${p.notion}">Quiz</button></div></div>`,
        )
        .join('')}</div>` +
      `<div class="stack"><div class="card card-pad">${cardHead('Prochaine session', prochaine ? 'Placée par SM-2' : 'Aucune session prévue')}${prochaine ? `<b>${quand(prochaine.debut)}</b><div class="small muted">${esc(nom(prochaine.notion))} · ${prochaine.minutes} min</div>` : ''}<button class="btn btn-sm mt12" data-go="student/planning">Ouvrir le planning</button></div>` +
      `<div class="card card-pad">${cardHead('Maîtrise par chapitre', 'Moyenne des notions évaluées')}${chapitres()
        .map(c => {
          const v = D.graphe
              .filter(n => n.chapitre === c)
              .map(n => pct(n.id))
              .filter(x => x !== null),
            a = v.length ? Math.round(v.reduce((x, y) => x + y, 0) / v.length) : null;
          return `<div class="chap-row"><span class="cname" title="${esc(c)}">${esc(courtChapitre(c))}</span><span class="bar">${a === null ? '' : `<i class="m-${lvlOf(a)}" style="width:${a}%"></i>`}</span><span class="cval">${a === null ? '–' : `${a} %`}</span></div>`;
        })
        .join('')}</div></div></div>`
    );
  },
  () => {
    lierCibles();
    charger(['monRisque']); // facultatif : la page s'affiche même si le modèle ne répond pas
  },
);

// Message bienveillant si le modèle de risque (appris sur OULAD) voit un décrochage.
function carteDecrochage() {
  const r = D.monRisque;
  if (!r || !['a_risque', 'a_surveiller'].includes(r.niveau)) return '';
  return `<div class="card card-pad" role="status" style="margin-bottom:14px;border-color:var(--amber-line);background:var(--amber-bg)"><div class="row" style="gap:10px;align-items:flex-start">${ic('bell', 16)}<div style="flex:1"><b>Content de te revoir ! On t’a peu vu ces dernières semaines.</b><div class="small muted mt8">${r.raisons.length ? `Ce qu’on remarque : ${r.raisons.map(esc).join(', ')}.` : ''} Une série de 5 questions prend environ 5 minutes : c’est le meilleur moyen de reprendre.</div><div class="row mt12" style="flex-wrap:wrap"><button class="btn btn-primary btn-sm" data-go="student/quiz">Faire une série</button><button class="btn btn-sm" data-go="student/planning">Voir mon planning</button></div></div></div></div>`;
}

function lierCibles() {
  surClic('[data-cible]', b => {
    R.cible = b.dataset.cible;
    R.quiz = null;
    go('student/quiz');
  });
}

ecran(
  'student/graph',
  { title: 'Carte des notions', crumb: 'Générée depuis le cours', algo: 'TextRank' },
  ['graphe', 'maitrise'],
  () => {
    const n = selection();
    if (!n) return pageHead('Carte des notions', 'Aucune notion.');
    const suite = D.graphe.filter(x => x.prerequis.includes(n.id));
    const ligne = id => `<div class="dep-line"><span style="flex:1">${esc(nom(id))}</span>${puce(id)}</div>`;
    return (
      `${pageHead(
        'Carte des notions',
        `${D.graphe.length} notions extraites de ton cours. Les flèches vont des prérequis vers les notions qui en dépendent.`,
      )}<div class="grid gmain"><div class="graph-shell"><div class="graph-toolbar">${choixChapitre(R.chap)}<div class="search-mini">${ic('search', 12)}<input id="rechNotion" type="search" placeholder="Rechercher une notion…" list="listeNotions" aria-label="Rechercher une notion"><datalist id="listeNotions">${D.graphe.map(x => `<option value="${esc(x.label)}">`).join('')}</datalist></div></div>${dessin(
        R.chap,
        R.sel,
        true,
      )}<div class="glegend"><span class="sp">Trait gris : non évaluée</span><span class="sp">${lvlIcon('red')} Fragile &lt; 40 %</span><span class="sp">${lvlIcon('amber')} 40–74 %</span><span class="sp">${lvlIcon('green')} Maîtrisée ≥ 75 %</span></div></div>` +
      `<div class="card card-pad"><div class="detail-h"><div class="dh-ic">${ic('layers', 17)}</div><div><h3>${esc(n.label)}</h3><div class="dh-s">${esc(courtChapitre(n.chapitre))}</div></div></div><div class="row mt12">${puce(n.id, true)}${why(n.id)}</div>` +
      `<div class="src-card"><div class="sc-p">Source · page ${n.page}</div><div class="sc-q">« ${esc(n.source)} »</div></div>` +
      `<div class="eyebrow mt12">Prérequis</div>${n.prerequis.map(ligne).join('') || '<div class="small faint">Aucun</div>'}<div class="eyebrow mt12">Débloque directement</div>${
        suite.map(x => ligne(x.id)).join('') || '<div class="small faint">Aucune</div>'
      }<div class="row mt12"><button class="btn btn-primary btn-sm" data-cible="${n.id}">Quiz ciblé</button><button class="btn btn-sm" data-go="student/tutor">Tuteur</button></div></div></div>`
    );
  },
  () => {
    lierChapitre();
    lierCarte(choisirNotion);
    lierCibles();
    const r = $('#rechNotion');
    if (r)
      r.addEventListener('change', () => {
        const v = r.value.trim().toLowerCase(),
          n = D.graphe.find(x => x.label.toLowerCase() === v) || (v && D.graphe.find(x => x.label.toLowerCase().includes(v)));
        if (n) choisirNotion(n.id);
        else if (v) toast('Notion introuvable');
      });
  },
);

/* ------------------------------- quiz ------------------------------- */
const TAILLE_QUIZ = 5;
async function nouvelleQuestion() {
  const z = R.quiz;
  z.q = null;
  z.rep = null;
  z.choix = null;
  z.attente = true;
  z.erreur = null;
  try {
    const r = await api('GET', `${urlEtu()}/question-suivante${R.cible ? `?notion=${encodeURIComponent(R.cible)}` : ''}`);
    if (R.quiz !== z) return;
    z.q = r.question;
    z.fini = !r.question;
    z.t0 = Date.now();
  } catch (e) {
    z.erreur = e;
  }
  z.attente = false;
  if (state.route === 'student/quiz') paint();
}
ecran(
  'student/quiz',
  { title: 'Quiz & diagnostic', crumb: 'Questions choisies selon ta maîtrise', algo: 'BKT' },
  ['graphe', 'maitrise'],
  () => {
    if (!R.quiz) {
      R.quiz = { log: [] };
      nouvelleQuestion();
    }
    const z = R.quiz,
      q = z.q,
      r = z.rep;
    const tete = pageHead(
      'Quiz & diagnostic',
      R.cible ? `Quiz ciblé : ${esc(nom(R.cible))}` : 'La question suivante vise ta notion prioritaire.',
      `${R.cible ? '<button class="btn btn-sm" data-libre>Toutes les notions</button>' : ''}<button class="btn btn-sm" data-recommencer>Nouvelle série</button>`,
    );
    const journal = `<div class="card card-pad">${cardHead('Journal', `${z.log.length} / ${TAILLE_QUIZ} réponses`)}${z.log.map(x => `<div class="log-item"><div class="log-ic ${x.correct ? 'ok' : 'no'}">${ic(x.correct ? 'check' : 'close', 9)}</div><div><b>${esc(nom(x.notion))}</b><span>${x.correct ? 'Juste' : `Cause : ${esc(x.erreur)}`} · ${Math.round(x.avant * 100)} % → ${Math.round(x.apres * 100)} %</span></div></div>`).join('') || '<div class="log-empty">Aucune réponse pour l’instant.</div>'}</div>`;
    if (z.erreur) return pageErreur(z.erreur);
    if (z.attente) return tete + skeletonHTML({});
    if (z.bilan || z.fini) {
      const ok = z.log.filter(x => x.correct).length,
        causes = z.log.filter(x => !x.correct);
      return `${tete}<div class="grid gmain"><div class="card card-pad">${cardHead(z.log.length ? `Bilan : ${ok} / ${z.log.length}` : 'Aucune question disponible', z.fini ? 'Toutes les questions disponibles ont été vues, ou les notions sont maîtrisées.' : 'Série terminée')}<div class="end-list">${causes.map(x => `<div class="end-item">${ic('alert', 12)}<div><b>${esc(nom(x.notion))}</b> — ${esc(x.erreur)}<br><span class="muted">${esc(x.explication)}</span>${x.diagnostic.prerequis_fragiles.length ? `<br>Prérequis fragiles : ${x.diagnostic.prerequis_fragiles.map(p => esc(nom(p))).join(', ')}` : ''}</div></div>`).join('')}</div><div class="row mt12"><button class="btn btn-primary" data-recommencer>Nouvelle série</button><button class="btn" data-go="student/planning">Planning</button></div></div>${journal}</div>`;
    }
    return `${tete}<div class="quiz-wrap"><div class="card card-pad"><div class="q-top"><span class="q-step">Question ${z.log.length + (r ? 0 : 1)} sur ${TAILLE_QUIZ}</span><span class="q-notion">${esc(nom(q.notion))}</span><span class="q-notion">difficulté ${q.difficulte}</span></div><div class="q-text" style="white-space:pre-line">${esc(q.enonce)}</div>${blocCode(
      q.code,
    )}${q.options
      .map(
        (o, i) =>
          `<button class="opt ${!r ? '' : i === r.bonne_reponse ? 'is-good' : i === z.choix ? 'is-bad' : 'is-dim'}" data-option="${i}"${r || z.choix !== null ? ' disabled' : ''}><span class="ok">${'ABCD'[i]}</span><span class="ot" style="white-space:pre-wrap">${esc(o)}</span></button>`,
      )
      .join('')}${
      r
        ? `<div class="feedback ${r.correct ? 'fb-ok' : 'fb-no'}"><div class="fbt">${ic(r.correct ? 'checkCircle' : 'xCircle', 13)}${r.correct ? 'Bonne réponse' : 'Pas encore'}</div>${r.correct ? '' : `<p>${esc(r.explication)}</p><span class="fb-cause">Cause : ${esc(r.erreur)}</span>`}<p>Maîtrise estimée : ${Math.round(r.avant * 100)} % → ${Math.round(r.apres * 100)} %</p><div class="row mt8"><button class="btn btn-sm btn-ghost" data-signaler>${ic('flag', 11)}Signaler cette question</button></div><button class="btn btn-sm btn-primary mt8" data-suite>${z.log.length >= TAILLE_QUIZ ? 'Voir le bilan' : 'Question suivante'}</button></div>`
        : ''
    }</div>${journal}</div>`;
  },
  () => {
    const z = R.quiz;
    const relancer = () => {
      R.quiz = null;
      paint();
    };
    surClic('[data-recharger]', relancer);
    surClic('[data-recommencer]', relancer);
    surClic('[data-libre]', () => {
      R.cible = null;
      relancer();
    });
    surClic('[data-suite]', () => {
      if (z.log.length >= TAILLE_QUIZ) {
        z.bilan = true;
        paint();
      } else {
        nouvelleQuestion();
        paint();
      }
    });
    surClic('[data-signaler]', () => {
      openOverlay(
        `${modalHead('Signaler cette question', 'Anonyme pour le professeur', 'flag')}<div class="modal-b"><textarea class="ta" id="motifModal" maxlength="500" placeholder="Qu’est-ce qui ne va pas ?" aria-label="Motif"></textarea></div><div class="modal-f"><button class="btn" data-close>Annuler</button><button class="btn btn-primary" id="ouiModal">Envoyer</button></div>`,
      );
      $('#ouiModal').addEventListener('click', async () => {
        const motif = $('#motifModal').value;
        try {
          await api('POST', `/cours/${cours}/signalements`, { question: z.q.id, motif });
          closeOverlay();
          toast('Signalement envoyé', 'ok');
        } catch (e) {
          toast(esc(e.message), 'err');
        }
      });
    });
    surClic('[data-option]', async b => {
      if (z.choix !== null) return;
      z.choix = Number(b.dataset.option);
      $$('[data-option]').forEach(x => {
        x.disabled = true;
      });
      try {
        z.rep = await api('POST', `${urlEtu()}/reponses`, {
          question: z.q.id,
          choix: z.choix,
          duree: Math.min(3600, (Date.now() - z.t0) / 1000),
        });
        z.log.push(z.rep);
        D.maitrise.notions[z.q.notion] = z.rep.diagnostic;
        R.aJour = true;
      } catch (e) {
        z.choix = null;
        toast(esc(e.message), 'err');
      }
      if (state.route === 'student/quiz' && R.quiz === z) paint();
    });
  },
);
/* Les priorités changent après un quiz : on les relit en quittant l'écran. */
window.addEventListener('hashchange', () => {
  if (R.aJour) delete D.classe;
  if (R.aJour && currentRoute() !== 'student/quiz') {
    R.aJour = false;
    oublier('maitrise', 'planning', 'courbe');
    paint();
  }
});

/* ------------------------------- tuteur ------------------------------- */
const GENRES = {
  question: ['q', 'Question guidée'],
  indice: ['h', 'Indice'],
  solution: ['s', 'Extrait du cours'],
  reussie: ['s', 'Idées clés retrouvées'],
  refus: ['h', 'Pas de réponse directe'],
  precision: ['q', 'À préciser'],
  relance: ['q', 'Continue'],
  hors_cours: ['h', 'Hors du cours'],
};
const cleTuteur = () => `mentora_tuteur_${moi.id}_${cours}`;
function garderTuteur() {
  try {
    sessionStorage.setItem(cleTuteur(), JSON.stringify([R.tuteur, R.tEtat]));
  } catch (e) {
    /* navigation privée */
  }
}
function reprendreTuteur() {
  try {
    [R.tuteur, R.tEtat] = JSON.parse(sessionStorage.getItem(cleTuteur())) || [[], null];
  } catch (e) {
    R.tuteur = [];
    R.tEtat = null;
  }
}
async function dire(texte) {
  if (R.envoi) return;
  R.envoi = true;
  if (texte) R.tuteur.push({ moi: true, texte });
  paint();
  try {
    const m = texte ? await api('POST', `${urlEtu()}/tuteur`, { texte }) : await api('POST', `${urlEtu()}/tuteur/indice`);
    R.tuteur.push(m);
    R.tEtat = m;
    garderTuteur();
  } catch (e) {
    toast(esc(e.message), 'err');
  }
  R.envoi = false;
  if (state.route === 'student/tutor') paint();
}
ecran(
  'student/tutor',
  { title: 'Tuteur socratique', crumb: 'Réponses tirées de ton cours', algo: 'BM25 · Naive Bayes' },
  ['graphe', 'maitrise'],
  () => {
    const t = R.tEtat || { indices: 0, etat: 'attente' };
    const bulle = m =>
      m.moi
        ? `<div class="msg me"><div class="av">Toi</div><div><div class="bubble">${esc(m.texte)}</div></div></div>`
        : `<div class="msg"><div class="av">M</div><div style="max-width:94%"><div class="turn turn-${GENRES[m.genre][0]}"><div class="tt">${GENRES[m.genre][1]}</div><div style="white-space:pre-wrap">${esc(m.texte)}</div>${m.page ? `<span class="cite">${ic('book', 9)}${esc(m.fichier)} · p.${m.page}</span>` : ''}</div></div></div>`;
    const actif = t.etat === 'en_cours';
    return (
      `${pageHead(
        'Tuteur socratique',
        'Il te guide, cite les pages du cours et ne donne pas la réponse directement.',
      )}<div class="tutor-shell"><div class="card tutor-box"><div class="tutor-head"><div class="th-n">Tuteur Mentora</div><span class="chip chip-accent" style="margin-left:auto">Indice ${t.indices} / 3</span></div><div class="tutor-body" id="tutorBody"><div class="msg"><div class="av">M</div><div class="bubble">Pose-moi une question sur le cours.</div></div>${R.tuteur.map(bulle).join('')}${R.envoi ? '<div class="typing"><i></i><i></i><i></i></div>' : ''}</div>` +
      `<div class="tutor-foot"><div class="hint-scale"><span class="hint-bars">${[0, 1, 2].map(i => `<i class="${i < t.indices ? 'on' : ''}"></i>`).join('')}</span><button class="btn btn-sm btn-ghost" style="margin-left:auto" data-indice${actif && !R.envoi ? '' : ' disabled'}>${t.indices >= 3 ? 'Voir l’extrait du cours' : 'Indice suivant'}</button></div><div class="composer"><textarea id="texteTuteur" rows="1" maxlength="1000" placeholder="Ta question, ou ton explication…" aria-label="Message au tuteur"></textarea><button class="send" data-envoyer aria-label="Envoyer"${R.envoi ? ' disabled' : ''}>${ic('send', 13)}</button></div>` +
      `<div class="sugg">${['Quelle différence entre un tuple et une liste ?', 'Comment parcourir un dictionnaire ?', 'Pourquoi faut-il indenter le code ?'].map(x => `<button data-exemple="${esc(x)}">${esc(x)}</button>`).join('')}</div></div></div>` +
      `<div class="stack"><div class="card card-pad">${cardHead('Ce que l’IA a compris', 'Dernière question')}<div class="pref-row"><span>Notion</span><b>${t.notion ? esc(nom(t.notion)) : '–'}</b></div><div class="pref-row"><span>Type (Naive Bayes)</span><b>${libelleType(t.type || '–')}</b></div></div><div class="card card-pad"><div class="guard">${ic('shield', 14)}<div>L’extrait du cours n’apparaît qu’après trois indices. Le tuteur repère des mots clés : vérifie toujours avec la page citée.</div></div></div></div></div>`
    );
  },
  () => {
    const z = $('#texteTuteur'),
      envoyer = () => {
        const v = z.value.trim();
        if (v) dire(v);
      };
    surClic('[data-envoyer]', envoyer);
    surClic('[data-indice]', () => dire(''));
    surClic('[data-exemple]', b => dire(b.dataset.exemple));
    z.addEventListener('keydown', e => {
      if (e.key === 'Enter' && !e.shiftKey) {
        e.preventDefault();
        envoyer();
      }
    });
    const b = $('#tutorBody');
    b.scrollTop = b.scrollHeight;
  },
);

/* ------------------------------- feynman ------------------------------- */
const VERDICTS = {
  couvert: ['green', 'checkCircle', 'Expliqué'],
  contradiction: ['amber', 'alert', 'À vérifier : peut-être le contraire'],
  manquant: ['red', 'xCircle', 'Pas encore expliqué'],
};
ecran(
  'student/feynman',
  { title: 'Mode Feynman', crumb: 'Explique, l’élève pose des questions', algo: 'LSA + mots clés' },
  ['graphe', 'maitrise', 'feynman'],
  () => {
    const ids = D.feynman.filter(notion);
    if (!ids.length)
      return `${pageHead('Mode Feynman', '')}<div class="card card-pad"><div class="empty"><div class="empty-ic">${ic('feynman', 20)}</div><h4>Aucune notion ouverte</h4><p>Le professeur doit valider les points clés d’au moins une notion.</p></div></div>`;
    if (!ids.includes(R.fNotion)) {
      R.fNotion = ids[0];
      R.fBilan = null;
      R.fTexte = '';
    }
    const b = R.fBilan,
      lettres = b ? b.score : 0;
    return (
      `${pageHead(
        'Mode Feynman',
        'Explique la notion avec tes mots, comme à quelqu’un qui n’a jamais programmé.',
      )}<div class="feyn-grid"><div class="card card-pad"><div class="field"><label for="fChoix">Notion à expliquer</label><select class="select" id="fChoix">${ids.map(i => `<option value="${i}"${i === R.fNotion ? ' selected' : ''}>${esc(nom(i))}</option>`).join('')}</select></div><textarea class="ta mt12" id="fTexte" rows="8" maxlength="3000" placeholder="Une idée par phrase…" aria-label="Ton explication">${esc(R.fTexte || '')}</textarea><button class="btn btn-primary mt8" data-expliquer${R.envoi ? ' disabled' : ''}>${R.envoi ? 'Analyse…' : 'Envoyer mon explication'}</button>${
        b
          ? `<div class="divider"></div><div class="row" style="justify-content:space-between"><span class="eyebrow">Points clés expliqués</span><b>${lettres} %</b></div><div class="gauge-bar mt8"><i style="width:${lettres}%"></i></div>`
          : ''
      }</div>` +
      `<div class="stack"><div class="card card-pad">${cardHead('L’élève curieux', 'Il ne connaît que ce que tu expliques')}<div class="chat" style="max-height:none">${!b ? `<div class="msg"><div class="av">M</div><div class="bubble">Explique-moi « ${esc(nom(R.fNotion))} ». Je n’y connais rien !</div></div>` : (b.questions.length ? b.questions : ['Merci, j’ai compris : tu as abordé tous les points attendus !']).map(q => `<div class="msg"><div class="av">M</div><div class="bubble">${esc(q)}</div></div>`).join('')}</div></div>${
        b
          ? `<div class="card card-pad">${cardHead('Bilan', 'L’IA compare des mots, pas le sens : vérifie avec la page')}${b.recopie ? `<div class="banner">${ic('info', 13)}<span>Une partie reprend le cours mot pour mot. Essaie avec tes propres mots.</span></div>` : ''}<div class="gap-list">${b.points
              .map(p => {
                const [c, i, t] = VERDICTS[p.etat];
                return `<div class="gap-item"><div class="gi" style="background:var(--${c}-bg);color:var(--${c}-ink)">${ic(i, 11)}</div><div><b>${t} · page ${p.page}</b><span>${p.etat === 'couvert' ? esc(p.point) : p.etat === 'contradiction' ? `Tu as écrit : « ${esc(p.phrase)} »` : p.indice ? `Piste : ${esc(p.indice)}` : 'Relis cette page'}</span></div></div>`;
              })
              .join('')}</div></div>`
          : ''
      }</div></div>`
    );
  },
  () => {
    const z = $('#fTexte');
    if (!z) return;
    z.addEventListener('input', () => {
      R.fTexte = z.value;
    });
    $('#fChoix').addEventListener('change', e => {
      R.fNotion = e.target.value;
      R.fBilan = null;
      R.fTexte = '';
      paint();
    });
    surClic('[data-expliquer]', async () => {
      if (R.envoi) return;
      const n = R.fNotion;
      R.fTexte = z.value;
      R.envoi = true;
      paint();
      try {
        const b = await api('POST', `${urlEtu()}/feynman`, { notion: n, texte: R.fTexte });
        if (R.fNotion === n) R.fBilan = b;
      } catch (e) {
        toast(esc(e.message), 'err');
      }
      R.envoi = false;
      if (state.route === 'student/feynman') paint();
    });
  },
);

/* ------------------------------- planning ------------------------------- */
const JOURS = ['Lun', 'Mar', 'Mer', 'Jeu', 'Ven', 'Sam', 'Dim'];
function reglages() {
  const p = D.planning && D.planning.preferences,
    j = p ? Object.entries(p.disponibilites) : [];
  return {
    examen: p ? p.examen : (coursActif() && coursActif().examen) || '',
    heure: j.length ? j[0][1][0].heure : '18:00',
    minutes: j.length ? j[0][1][0].minutes : 45,
    jours: j.length ? j.map(x => Number(x[0])) : [0, 1, 2, 3, 4, 5, 6],
  };
}
function cleJour(d) {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
}
ecran(
  'student/planning',
  { title: 'Planning de révision', crumb: 'Calculé jusqu’à l’examen', algo: 'SM-2' },
  ['graphe', 'maitrise', 'planning', 'courbe'],
  () => {
    const r = reglages(),
      ss = D.planning.sessions,
      rate = ss.filter(s => s.manquee),
      lundi = mondayOf(new Date());
    lundi.setDate(lundi.getDate() + 7 * R.semaine);
    const jours = JOURS.map((_, i) => {
        const d = new Date(lundi);
        d.setDate(d.getDate() + i);
        return d;
      }),
      auj = cleJour(new Date());
    const p = R.bilanPlan;
    return (
      `${
        pageHead('Planning de révision', 'Révisions espacées, prérequis d’abord, rien de nouveau la veille de l’examen.') +
        (rate.length
          ? `<div class="miss-banner" style="margin-bottom:12px">${ic('alert', 14)}<span>${rate.length} session(s) manquée(s). Recalcule pour les replacer, sans pénalité.</span></div>`
          : '')
      }<div class="grid gmain"><div class="stack"><div class="card card-pad"><div class="card-h"><div><h3>Semaine du ${lundi.toLocaleDateString('fr-FR', { day: 'numeric', month: 'long' })}</h3><p>${ss.length} sessions au total · clique sur une session à venir pour la déplacer</p></div><div class="ch-right"><button class="btn btn-sm" data-sem="-1" aria-label="Semaine précédente">${ic('arrowLeft', 12)}</button><button class="btn btn-sm" data-sem="1" aria-label="Semaine suivante">${ic('arrowRight', 12)}</button></div></div>` +
      `<div style="overflow-x:auto"><div style="display:grid;grid-template-columns:repeat(7,minmax(84px,1fr));gap:5px">${jours
        .map(
          (d, i) =>
            `<div style="min-height:110px;border:1px solid var(--line);border-radius:9px;padding:6px;${cleJour(d) === auj ? 'background:var(--accent-bg)' : ''}"><div class="eyebrow">${JOURS[i]} ${d.getDate()}</div>${ss
              .filter(s => s.debut.slice(0, 10) === cleJour(d))
              .map(
                s =>
                  `<div class="sess ${s.manquee ? 'sess-miss' : s.type === 'revision' ? 'sess-rev' : 'sess-quiz'}" style="height:auto;margin-top:5px;font-size:10px" title="${esc(nom(s.notion))}"${new Date(s.debut) > new Date() ? ` role="button" tabindex="0" data-deplacer="${esc(s.notion)}|${s.debut}"` : ''}><b style="font-size:10px">${s.epinglee ? '📌 ' : ''}${s.debut.slice(11, 16)} · ${s.manquee ? 'manquée' : s.type === 'revision' ? 'révision' : 'découverte'}</b><span style="white-space:normal">${esc(nom(s.notion))}</span></div>`,
              )
              .join('')}</div>`,
        )
        .join(
          '',
        )}</div></div></div>${carteCourbe()}${p && (p.non_couvertes.length || p.revisions_non_placees.length) ? `<div class="card card-pad" style="border-color:var(--amber-line)">${cardHead('Pas assez de temps', 'Ajoute des créneaux pour tout couvrir')}${p.non_couvertes.length ? `<div class="small"><b>${p.non_couvertes.length} notions non découvertes :</b> ${p.non_couvertes.map(x => esc(nom(x))).join(', ')}</div>` : ''}${p.revisions_non_placees.length ? `<div class="small mt8"><b>Révisions non placées :</b> ${p.revisions_non_placees.map(x => esc(nom(x))).join(', ')}</div>` : ''}</div>` : ''}</div>` +
      `<div class="card card-pad">${cardHead('Paramètres', 'Enregistrés avec ton planning')}<div class="field"><label for="pExamen">Date d’examen</label><input class="input" type="datetime-local" id="pExamen" value="${esc(r.examen)}"></div><div class="field mt12"><label for="pHeure">Heure de début</label><input class="input" type="time" id="pHeure" value="${esc(r.heure)}"></div><div class="field mt12"><label for="pMin">Minutes par jour</label><input class="input" type="number" min="12" max="600" id="pMin" value="${Number(r.minutes)}"></div><div class="field mt12"><label>Jours disponibles</label><div style="display:flex;flex-wrap:wrap;gap:8px">${JOURS.map((j, i) => `<label class="row small"><input type="checkbox" data-jour="${i}"${r.jours.includes(i) ? ' checked' : ''}> ${j}</label>`).join('')}</div></div><button class="btn btn-primary mt16" style="width:100%" data-calculer>${ss.length ? 'Recalculer' : 'Calculer mon planning'}</button><div class="small faint mt8">${why('planning', 'Comment est-il calculé ?')}</div></div></div>`
    );
  },
  () => {
    surClic('[data-deplacer]', b => {
      const [n, debut] = b.dataset.deplacer.split('|');
      openOverlay(
        `${modalHead('Déplacer la session', `${esc(nom(n))} · ${quand(debut)}`, 'calendar')}<div class="modal-b"><input class="input" type="datetime-local" id="dateModal" value="${debut.slice(0, 16)}" aria-label="Nouvelle date"><p class="small muted mt8">La session est épinglée ; recalcule ensuite pour réajuster les autres.</p></div><div class="modal-f"><button class="btn" data-close>Annuler</button><button class="btn btn-primary" id="ouiModal">Déplacer</button></div>`,
      );
      $('#ouiModal').addEventListener('click', async () => {
        const v = $('#dateModal').value;
        if (!v) return;
        const r = await agir(
          api('PATCH', `${urlEtu()}/planning`, { notion: n, debut, nouveau: v }),
          'Session déplacée',
          'planning',
        );
        if (r) closeOverlay();
      });
    });
    surClic('[data-sem]', b => {
      R.semaine += Number(b.dataset.sem);
      paint();
    });
    surClic('[data-calculer]', async () => {
      const r = {
        examen: $('#pExamen').value,
        heure: $('#pHeure').value,
        minutes: Number($('#pMin').value),
        jours: $$('[data-jour]')
          .filter(x => x.checked)
          .map(x => Number(x.dataset.jour)),
      };
      if (!r.examen || !r.heure || !r.jours.length || !(r.minutes >= 12 && r.minutes <= 600)) {
        toast('Vérifie la date, l’heure, les jours et les minutes (12 à 600)', 'err');
        return;
      }
      state.examDate = r.examen;
      const p = await agir(
        api('POST', `${urlEtu()}/planning`, {
          examen: r.examen,
          disponibilites: Object.fromEntries(r.jours.map(j => [j, [{ heure: r.heure, minutes: r.minutes }]])),
        }),
        'Planning calculé',
        'planning',
      );
      if (p) {
        oublier('courbe');
        R.bilanPlan = p;
        R.semaine = 0;
        paint();
      }
    });
  },
);

function whyModal(id) {
  const d = D.maitrise && D.maitrise.notions[id];
  if (d && notion(id)) {
    const pr = D.maitrise.priorites.find(p => p.notion === id),
      etape = (t, x) => `<div class="why-step"><div><b>${t}</b> — ${x}</div></div>`,
      noms = l => l.map(x => esc(nom(x))).join(', ');
    openOverlay(
      `${modalHead(`Pourquoi « ${esc(nom(id))} » ?`, 'Calculé sur tes réponses', 'info')}<div class="modal-b"><div class="why-grid">${etape(
        'Maîtrise (BKT)',
        d.evaluee ? `${Math.round(d.p * 100)} %` : 'non évaluée : 30 % supposés au départ',
      )}${etape(
        'Erreurs fréquentes',
        d.erreurs.length ? d.erreurs.map(x => `${esc(x[0])} (${x[1]})`).join(', ') : 'aucune enregistrée',
      )}${etape('Prérequis fragiles', noms(d.prerequis_fragiles) || 'aucun')}${etape(
        'Prérequis non évalués',
        noms(d.prerequis_non_evalues) || 'aucun',
      )}${etape('Priorité', pr ? `score ${pr.score}, rang ${D.maitrise.priorites.indexOf(pr) + 1}` : 'non prioritaire (maîtrisée ou sans question)')}</div></div><div class="modal-f"><button class="btn btn-primary" data-close>Fermer</button></div>`,
    );
    return;
  }
  if (id === 'planning') {
    openOverlay(
      `${modalHead('Comment ce planning est calculé ?', '', 'calendar')}<div class="modal-b"><div class="why-grid">${['SM-2 fixe la prochaine révision : 1 jour, 6 jours, puis de plus en plus loin.', 'Les notions prioritaires passent d’abord, après leurs prérequis.', 'Une session manquée est replacée sans alourdir les jours suivants.', 'Chaque session est supposée réussie : recalcule après un quiz.'].map(x => `<div class="why-step">${x}</div>`).join('')}</div></div><div class="modal-f"><button class="btn btn-primary" data-close>Compris</button></div>`,
    );
    return;
  }
  if (id === 'notif') {
    ouvrirNotifications();
    return;
  }
}
