'use strict';
/* Exercices de code (dataset MBPP), corrigés par le bac à sable du service IA. Cours de Python seulement. */

const estPython = () => (coursActif() || {}).langage === 'python';
const NIVEAU_CODE = { 1: 'court', 2: 'moyen', 3: 'long' };

async function changerExercice(params) {
  R.codeRes = null;
  R.codeSol = null;
  try {
    D.exercice = await api('GET', `${urlEtu()}/exercice?${new URLSearchParams(params)}`);
    R.code = null; // brouillon tapé : {id, texte}
  } catch (e) {
    toast(esc(e.message), 'err');
  }
  paint();
}

function resultatCode(r) {
  if (!r) return '';
  if (r.refuse) return `<div class="feedback fb-no"><div class="fbt">${ic('xCircle', 13)}Code refusé avant exécution</div><p>${esc(r.refuse)}</p></div>`;
  if (r.delai_depasse) return `<div class="feedback fb-no"><div class="fbt">${ic('xCircle', 13)}Arrêté après 4 secondes</div><p>Ton code ne s’arrête pas : vérifie la condition de tes boucles while.</p></div>`;
  if (r.erreur) return `<div class="feedback fb-no"><div class="fbt">${ic('xCircle', 13)}Erreur dans ton code</div><p class="mono">${esc(r.erreur)}</p></div>`;
  const ok = r.tests.filter(t => t.ok).length;
  const m = r.maitrise;
  return (
    `<div class="feedback ${r.reussi ? 'fb-ok' : 'fb-no'}"><div class="fbt">${ic(r.reussi ? 'checkCircle' : 'xCircle', 13)}${r.reussi ? 'Tous les tests passent' : `${ok} test(s) sur ${r.tests.length}`}</div>` +
    r.tests
      .map(t => `<div class="row small" style="align-items:flex-start;gap:6px;margin-top:4px">${ic(t.ok ? 'check' : 'close', 12)}<div style="min-width:0"><code class="mono" style="word-break:break-all">${esc(t.test)}</code>${t.ok ? '' : `<div class="t-red">${esc(t.erreur)}</div>`}</div></div>`)
      .join('') +
    (m ? `<p class="mt8">Maîtrise de « ${esc(nom(m.notion))} » : ${Math.round(m.avant * 100)} % → ${Math.round(m.apres * 100)} %</p>` : '') +
    (r.reussi ? `<button class="btn btn-sm btn-primary mt8" data-suivant>Exercice suivant</button>` : '') +
    '</div>'
  );
}

ecran(
  'student/code',
  { title: 'Exercices de code', crumb: 'Écris du Python, Mentora le teste', algo: 'MBPP · bac à sable' },
  ['graphe', 'exercice'],
  () => {
    if (!estPython())
      return `${pageHead('Exercices de code', '')}<div class="card card-pad"><div class="empty"><div class="empty-ic">${ic('edit', 20)}</div><h4>Réservé aux cours de Python</h4><p>Les exercices viennent du dataset MBPP (Python) et sont exécutés par un interpréteur Python.</p></div></div>`;
    const e = D.exercice.exercice;
    const choix = `<select class="select" id="codeNotion" aria-label="Notion" style="width:auto;max-width:240px"><option value="">Notion conseillée</option>${D.graphe.map(n => `<option value="${n.id}">${esc(n.label)}</option>`).join('')}</select>`;
    const tete = pageHead(
      'Exercices de code',
      `${D.exercice.reussis} exercice(s) réussi(s). Énoncés du dataset MBPP (Google), en anglais.`,
      `<div class="row" style="flex-wrap:wrap">${choix}<button class="btn btn-sm" data-autre>${ic('refresh', 12)}Autre exercice</button></div>`,
    );
    if (!e) return `${tete}<div class="card card-pad"><div class="empty"><div class="empty-ic">${ic('checkCircle', 20)}</div><h4>Aucun exercice disponible ici</h4><p>Choisis une autre notion.</p></div></div>`;
    const code = R.code && R.code.id === e.id ? R.code.texte : e.brouillon ?? e.squelette;
    return (
      `${tete}<div class="grid gmain"><div class="card card-pad"><div class="q-top"><span class="q-step">Exercice ${e.id}</span><span class="q-notion">${NIVEAU_CODE[e.niveau]}</span>${e.notions.map(n => `<span class="q-notion">${esc(nom(n))}</span>`).join('')}${e.reussi ? '<span class="chip chip-green">Réussi</span>' : ''}</div>` +
      `<div class="q-text" lang="en">${esc(e.enonce)}</div><div class="eyebrow mt12" style="margin-bottom:4px">Tests à faire passer</div>${blocCode(e.tests.join('\n'))}` +
      `<label class="eyebrow" for="codeTexte" style="display:block;margin-bottom:4px">Ton code</label><textarea class="ta mono" id="codeTexte" rows="12" spellcheck="false" maxlength="5000" style="font-size:12.5px;line-height:1.5;tab-size:4">${esc(code)}</textarea>` +
      `<div class="row mt8" style="flex-wrap:wrap"><button class="btn btn-primary" data-verifier${R.envoi ? ' disabled' : ''}>${R.envoi ? 'Exécution…' : 'Vérifier'}</button><button class="btn" data-solution>Voir la solution</button>${e.tentatives ? `<span class="small faint">${e.tentatives} essai(s)</span>` : ''}</div>` +
      `${resultatCode(R.codeRes)}${R.codeSol ? `<div class="eyebrow mt12" style="margin-bottom:4px">Solution du dataset</div>${blocCode(R.codeSol)}<button class="btn btn-sm btn-primary" data-suivant>Exercice suivant</button>` : ''}</div>` +
      `<div class="stack"><div class="card card-pad">${cardHead('Comment ça marche', '')}<p class="small muted">Complète la fonction puis clique sur Vérifier. Ton code est exécuté à part, 4 secondes au plus, sans import ni accès aux fichiers. Réussir un exercice augmente ta maîtrise de sa notion principale ; regarder la solution avant de réussir compte comme une erreur.</p></div>` +
      `<div class="card card-pad">${cardHead('Astuce', '')}<p class="small muted">La touche Tab insère 4 espaces. Les tests montrent exactement ce que ta fonction doit renvoyer.</p></div></div></div>`
    );
  },
  () => {
    if (!estPython() || !D.exercice.exercice) return;
    const e = D.exercice.exercice,
      zone = $('#codeTexte');
    const sel = $('#codeNotion');
    sel.addEventListener('change', () => sel.value && changerExercice({ notion: sel.value }));
    surClic('[data-autre]', () => changerExercice({ nouveau: true }));
    surClic('[data-suivant]', () => changerExercice({ nouveau: true }));
    const garder = () => (R.code = { id: e.id, texte: zone.value });
    zone.addEventListener('input', garder);
    zone.addEventListener('keydown', ev => {
      if (ev.key !== 'Tab') return;
      ev.preventDefault();
      zone.setRangeText('    ', zone.selectionStart, zone.selectionEnd, 'end');
      garder();
    });
    surClic('[data-verifier]', async () => {
      garder();
      R.envoi = true;
      paint();
      try {
        R.codeRes = await api('POST', `${urlEtu()}/exercice/${e.id}/verifier`, { code: zone.value });
        e.tentatives = R.codeRes.tentatives;
        e.brouillon = R.code.texte;
        if (R.codeRes.reussi) {
          e.reussi = true;
          if (R.codeRes.maitrise) D.exercice.reussis += 1;
          oublier('maitrise');
        }
      } catch (x) {
        toast(esc(x.message), 'err');
      }
      R.envoi = false;
      paint();
    });
    surClic('[data-solution]', () => {
      const voir = async () => {
        try {
          const s = await api('POST', `${urlEtu()}/exercice/${e.id}/solution`);
          R.codeSol = s.solution;
          if (s.maitrise) oublier('maitrise');
        } catch (x) {
          toast(esc(x.message), 'err');
        }
        paint();
      };
      if (e.reussi || e.solution_vue) voir();
      else confirmer('Voir la solution ?', 'Si tu n’as pas encore réussi, cela comptera comme une erreur pour ta maîtrise de la notion.', 'Voir la solution', voir);
    });
  },
);
