'use strict';
/* Cours en direct : WebSocket pour les messages, WebRTC pour la vidéo (sans serveur externe). */

const RTC = { iceServers: [] }; // aucun serveur tiers : même réseau local
const L = {
  ws: null,
  cours: null,
  role: null,
  etat: 'ferme',
  titre: '',
  debut: 0,
  connectes: 0,
  points: [],
  minis: [],
  questions: [],
  pairs: {},
  flux: null,
  camera: null,
  ecran: null,
  video: null,
  erreur: '',
  focus: false,
  absent: null,
  manques: [],
  recus: 0,
  relance: 0,
};
const mmss = s => `${String(Math.floor(s / 60)).padStart(2, '0')}:${String(s % 60).padStart(2, '0')}`;
function zone(id, html) {
  const z = document.getElementById(id);
  if (z) z.innerHTML = html;
  return z;
}

/* ------------------------------- connexion ------------------------------- */
function lvOuvrir(role) {
  if (L.ws && L.cours === cours && L.role === role && L.ws.readyState <= 1) return;
  lvFermer();
  Object.assign(L, {
    cours,
    role,
    etat: 'connexion',
    points: [],
    minis: [],
    questions: [],
    erreur: '',
    manques: [],
    focus: false,
    absent: null,
    connectes: 0,
  });
  const ws = (L.ws = new WebSocket(
    `${(location.protocol === 'https:' ? 'wss://' : 'ws://') + location.host}/api/live/${encodeURIComponent(cours)}`,
  ));
  ws.onmessage = e => {
    if (L.ws === ws) {
      L.relance = 0;
      lvRecevoir(JSON.parse(e.data));
    }
  };
  ws.onclose = e => {
    if (L.ws !== ws) return;
    L.ws = null;
    lvRaccrocherTous();
    if (e.code === 4401 || e.code === 4403 || e.code === 1008) {
      L.etat = 'refuse';
      lvPeindre();
      return;
    }
    L.etat = 'coupe';
    lvPeindre();
    // Coupure réseau : on réessaie, de moins en moins souvent.
    if (L.relance < 6 && moi)
      setTimeout(
        () => {
          if (!L.ws && moi && cours === L.cours && state.route === lvRoute(L.role)) lvOuvrir(L.role);
        },
        1000 * 2 ** L.relance++,
      );
  };
}
const lvRoute = role => (role === 'prof' ? 'teacher/teach-live' : 'student/live');
function lvEnvoyer(m) {
  if (L.ws && L.ws.readyState === 1) L.ws.send(JSON.stringify(m));
  else toast('Connexion au live perdue', 'err');
}
function lvFermer() {
  const ws = L.ws;
  L.ws = null;
  if (ws) ws.close();
  lvRaccrocherTous();
  lvCouperFlux();
  L.etat = 'ferme';
}
function lvRecevoir(m) {
  const e = L.etat;
  if (m.type === 'aucun') {
    L.etat = 'aucun';
    lvPeindre();
  } else if (m.type === 'etat') {
    Object.assign(L, {
      etat: 'direct',
      titre: m.titre,
      debut: Date.now() - 1000 * m.seconde,
      connectes: m.connectes,
      points: m.points,
      minis: m.minis,
      questions: m.questions || [],
    });
    if (L.role === 'prof') (m.eleves || []).forEach(lvAppeler);
    lvPeindre();
  } else if (m.type === 'arrivee') lvAppeler(m.pid);
  else if (m.type === 'depart') {
    lvRaccrocher(m.pid);
  } else if (m.type === 'signal') lvSignal(m.de || 'prof', m.data);
  else if (m.type === 'presence') {
    L.connectes = m.connectes;
    zone('lvConnectes', String(m.connectes));
  } else if (m.type === 'point') {
    L.points.push(m.point);
    if (L.absent) L.manques.push(m.point);
    lvPoints();
  } else if (m.type === 'mini') {
    const i = L.minis.findIndex(x => x.id === m.mini.id);
    if (i < 0) L.minis.push(m.mini);
    else L.minis[i] = m.mini;
    lvMinis();
  } else if (m.type === 'question') {
    L.questions.push(m.question);
    lvQuestions();
  } else if (m.type === 'question_recue') toast('Question envoyée, sans ton nom', 'ok');
  else if (m.type === 'prof_absent') {
    L.etat = 'attente';
    lvRaccrocherTous();
    lvStatut();
  } else if (m.type === 'remplace') {
    const ws = L.ws;
    L.ws = null;
    if (ws) ws.close();
    lvRaccrocherTous();
    lvCouperFlux();
    L.etat = 'remplace';
    lvPeindre();
  } else if (m.type === 'fin') {
    lvFermer();
    L.etat = 'fini';
    oublier('lives');
    relever();
    lvPeindre();
  } else if (m.type === 'erreur') toast(esc(m.texte), 'err');
  if (e === 'attente' && m.type === 'signal') {
    L.etat = 'direct';
    lvStatut();
  }
}

/* ------------------------------- WebRTC ------------------------------- */
function lvPair(cle) {
  lvRaccrocher(cle);
  const pc = new RTCPeerConnection(RTC),
    p = (L.pairs[cle] = { pc, attente: [] });
  pc.onicecandidate = e => {
    if (e.candidate) lvEnvoyer({ type: 'signal', vers: cle === 'prof' ? undefined : cle, data: { ice: e.candidate } });
  };
  pc.onconnectionstatechange = () => {
    if (pc.connectionState === 'failed') {
      if (L.role === 'prof') lvAppeler(cle);
      else lvStatut('Vidéo impossible : vérifie que tu es sur le même réseau que le professeur.');
    }
    if (pc.connectionState === 'connected') lvStatut();
  };
  return p;
}
async function lvAppeler(pid) {
  // professeur -> un étudiant
  const essais = (L.pairs[pid] ? L.pairs[pid].essais || 0 : 0) + 1;
  if (essais > 3) return;
  const p = lvPair(pid);
  p.essais = essais;
  p.video = p.pc.addTransceiver('video', { direction: 'sendonly' });
  p.audio = p.pc.addTransceiver('audio', { direction: 'sendonly' });
  await lvBrancher(p);
  try {
    await p.pc.setLocalDescription(await p.pc.createOffer());
    lvEnvoyer({ type: 'signal', vers: pid, data: { sdp: p.pc.localDescription } });
  } catch (e) {
    lvRaccrocher(pid);
  }
}
async function lvBrancher(p) {
  const v = (L.ecran || L.camera) && (L.ecran || L.camera).getVideoTracks()[0],
    a = L.camera && L.camera.getAudioTracks()[0];
  try {
    await p.video.sender.replaceTrack(v || null);
    await p.audio.sender.replaceTrack(a || null);
  } catch (e) {
    /* pair fermé */
  }
}
async function lvSignal(de, data) {
  if (!data) return;
  let p = L.pairs[de];
  try {
    if (data.sdp && L.role === 'eleve') {
      p = lvPair('prof');
      const flux = new MediaStream();
      p.pc.ontrack = e => {
        flux.addTrack(e.track);
        const v = lvVideo();
        if (v.srcObject !== flux) {
          v.srcObject = flux;
          v.muted = !L.son;
        }
        v.play().catch(() => {});
      };
      await p.pc.setRemoteDescription(data.sdp);
      await p.pc.setLocalDescription(await p.pc.createAnswer());
      lvEnvoyer({ type: 'signal', data: { sdp: p.pc.localDescription } });
    } else if (data.sdp && p) await p.pc.setRemoteDescription(data.sdp);
    else if (data.ice && p) {
      if (!p.pc.remoteDescription) {
        p.attente.push(data.ice);
        return;
      }
      await p.pc.addIceCandidate(data.ice);
    }
    if (data.sdp && p) for (const c of p.attente.splice(0)) await p.pc.addIceCandidate(c);
  } catch (e) {
    console.warn('WebRTC', e.message);
  }
}
function lvRaccrocher(cle) {
  const p = L.pairs[cle];
  if (p) {
    p.pc.onicecandidate = p.pc.onconnectionstatechange = null;
    p.pc.close();
    delete L.pairs[cle];
  }
}
function lvRaccrocherTous() {
  Object.keys(L.pairs).forEach(lvRaccrocher);
  if (L.role === 'eleve' && L.video) L.video.srcObject = null;
}
function lvCouperFlux() {
  [L.camera, L.ecran].forEach(f => f && f.getTracks().forEach(t => t.stop()));
  L.camera = L.ecran = null;
  if (L.video) L.video.srcObject = null;
}
function lvVideo() {
  // un seul élément, déplacé d'un rendu à l'autre
  if (!L.video) {
    const v = (L.video = document.createElement('video'));
    v.autoplay = v.playsInline = true;
    v.muted = true;
    v.style.cssText = 'width:100%;height:100%;object-fit:contain;background:#2E2947';
  }
  return L.video;
}
async function lvDiffuser() {
  await Promise.all(Object.values(L.pairs).map(lvBrancher));
  const v = lvVideo();
  v.muted = true;
  v.srcObject = L.ecran || L.camera;
  v.play().catch(() => {});
  lvBoutons();
  lvStatut();
}
async function lvCamera() {
  if (L.camera) {
    L.camera.getTracks().forEach(t => t.stop());
    L.camera = null;
    await lvDiffuser();
    return;
  }
  if (!navigator.mediaDevices) {
    toast('Caméra indisponible : ouvre Mentora sur http://localhost:8000 ou en HTTPS', 'err');
    return;
  }
  try {
    L.camera = await navigator.mediaDevices.getUserMedia({
      video: { width: { ideal: 960 }, frameRate: { max: 20 } },
      audio: { echoCancellation: true },
    });
  } catch (e) {
    try {
      L.camera = await navigator.mediaDevices.getUserMedia({ audio: true });
      toast('Pas de caméra : son seul');
    } catch (x) {
      toast('Accès à la caméra et au micro refusé', 'err');
      return;
    }
  }
  await lvDiffuser();
}
async function lvEcran() {
  if (L.ecran) {
    L.ecran.getTracks().forEach(t => t.stop());
    L.ecran = null;
    await lvDiffuser();
    return;
  }
  try {
    L.ecran = await navigator.mediaDevices.getDisplayMedia({ video: { frameRate: { max: 12 } } });
  } catch (e) {
    toast('Partage d’écran annulé', 'err');
    return;
  }
  L.ecran.getVideoTracks()[0].contentHint = 'detail'; // texte lisible avant fluidité
  L.ecran.getVideoTracks()[0].onended = () => {
    L.ecran = null;
    lvDiffuser();
  };
  await lvDiffuser();
}
function lvMuet() {
  const t = L.camera && L.camera.getAudioTracks()[0];
  if (t) {
    t.enabled = !t.enabled;
    lvBoutons();
  }
}

/* ------------------------------- mode focus (local) ------------------------------- */
function lvAbsence(absent) {
  if (L.role !== 'eleve' || !L.focus || L.etat !== 'direct') return;
  if (absent && !L.absent) {
    L.absent = Date.now();
  } else if (!absent && L.absent) {
    const s = Math.round((Date.now() - L.absent) / 1000);
    L.absent = null;
    if (L.manques.length)
      openOverlay(
        `${modalHead('Pendant ton absence', `${mmss(s)} · calculé dans ton navigateur, rien n’est envoyé`, 'eye')}<div class="modal-b">${L.manques.map(p => `<div class="why-step" style="margin-bottom:6px"><b>${mmss(p.t)}</b> ${esc(p.texte)}</div>`).join('')}</div><div class="modal-f"><button class="btn btn-primary" data-close>Compris</button></div>`,
      );
    L.manques = [];
  }
}
document.addEventListener('visibilitychange', () => lvAbsence(document.hidden));

/* ------------------------------- rendu ------------------------------- */
function lvPeindre() {
  if (state.route === lvRoute(L.role)) paint();
}
function lvStatut(texte) {
  const t =
    texte ||
    {
      direct:
        L.role === 'eleve' && !(L.pairs.prof && L.pairs.prof.pc.connectionState === 'connected')
          ? 'Connexion à la vidéo…'
          : 'En direct',
      attente: 'Le professeur est déconnecté, on l’attend…',
    }[L.etat] ||
    '';
  zone('lvStatut', esc(t));
}
function lvPoints() {
  zone(
    'lvPoints',
    L.points.map(p => `<div class="tr-line"><span class="tr-t">${mmss(p.t)}</span><span>${esc(p.texte)}</span></div>`).join('') ||
      '<div class="log-empty">Aucun point pour l’instant.</div>',
  );
}
function lvQuestions() {
  zone(
    'lvQuestions',
    L.questions
      .slice()
      .reverse()
      .map(q => `<div class="qgroup"><div class="qg-t">${esc(q.texte)}</div><div class="qg-m">${mmss(q.t)}</div></div>`)
      .join('') || '<div class="log-empty">Aucune question.</div>',
  );
}
function lvResultats(m) {
  const t = Math.max(
    1,
    m.comptes.reduce((a, b) => a + b, 0),
  );
  return m.options
    .map(
      (o, i) =>
        `<div class="cause-row" style="grid-template-columns:minmax(90px,1fr) 1fr 34px"><span class="cr-l${i === m.bonne ? ' t-green' : ''}" title="${esc(o)}">${i === m.bonne ? '✓ ' : ''}${esc(o)}</span><span class="bar"><i class="m-${i === m.bonne ? 'green' : 'accent'}" style="width:${(100 * m.comptes[i]) / t}%"></i></span><span class="cr-v">${m.comptes[i]}</span></div>`,
    )
    .join('');
}
function lvMinis() {
  const ouverte = L.minis.some(m => m.ouverte);
  const z = zone(
    'lvMinis',
    L.minis
      .slice()
      .reverse()
      .map(
        m =>
          `<div class="qgroup"><div class="qg-t">${esc(m.texte)}</div><div class="qg-m" style="margin-bottom:5px">${m.reponses} réponse(s)${L.role === 'prof' ? ` sur ${L.connectes}` : ''} · ${m.ouverte ? 'ouverte' : 'fermée'}</div>${
            m.comptes
              ? lvResultats(m)
              : m.options
                  .map(
                    (o, i) =>
                      `<button class="opt" data-mini="${m.id}" data-c="${i}"${m.mon_choix !== null ? ' disabled' : ''} style="${m.mon_choix === i ? 'border-color:var(--accent)' : ''}"><span class="ok">${'ABCDEF'[i]}</span><span class="ot">${esc(o)}</span></button>`,
                  )
                  .join('')
          }${m.ouverte && L.role === 'prof' ? '<button class="btn btn-sm mt8" data-fermer-mini>Fermer et montrer la réponse</button>' : ''}</div>`,
      )
      .join('') || '<div class="log-empty">Aucune mini-question.</div>',
  );
  if (!z) return;
  z.querySelectorAll('[data-mini]').forEach(b =>
    b.addEventListener('click', () => lvEnvoyer({ type: 'repondre', id: Number(b.dataset.mini), choix: Number(b.dataset.c) })),
  );
  z.querySelectorAll('[data-fermer-mini]').forEach(b => b.addEventListener('click', () => lvEnvoyer({ type: 'fermer_mini' })));
  const n = $('#lvNouvelleMini');
  if (n) n.disabled = ouverte;
}
function lvBoutons() {
  const t = L.camera && L.camera.getAudioTracks()[0];
  zone(
    'lvBoutons',
    `<button class="btn btn-sm${L.camera ? ' btn-soft' : ''}" data-lv="camera">${ic('video', 12)}${L.camera ? 'Couper caméra et micro' : 'Caméra et micro'}</button><button class="btn btn-sm${L.ecran ? ' btn-soft' : ''}" data-lv="ecran">${ic('layers', 12)}${L.ecran ? 'Arrêter le partage' : 'Partager l’écran'}</button>${t ? `<button class="btn btn-sm" data-lv="muet">${t.enabled ? 'Couper le son' : 'Remettre le son'}</button>` : ''}`,
  );
  surClic('[data-lv]', b => ({ camera: lvCamera, ecran: lvEcran, muet: lvMuet })[b.dataset.lv]());
}
const lvCadre = () =>
  `<div class="card card-pad"><div class="video" id="lvCadre"><div class="vlabel"><i></i><span id="lvHorloge">00:00</span></div></div><div class="row mt8"><span class="small muted" id="lvStatut" role="status"></span><span class="chip chip-line" style="margin-left:auto">${ic('users', 10)}<span id="lvConnectes">${L.connectes}</span> connecté(s)</span></div>`;
setInterval(() => {
  if (L.etat === 'direct' || L.etat === 'attente')
    zone('lvHorloge', mmss(Math.max(0, Math.floor((Date.now() - L.debut) / 1000))));
}, 1000);
function lvMonter() {
  const c = $('#lvCadre');
  if (c) {
    c.prepend(lvVideo());
    const v = lvVideo();
    v.style.position = 'absolute';
    v.style.inset = '0';
    if (v.srcObject) v.play().catch(() => {});
  }
  lvPoints();
  lvMinis();
  lvQuestions();
  lvStatut();
}
function lvHistorique() {
  if (!('lives' in D)) {
    charger(['lives']);
    return '';
  }
  return `<div class="eyebrow mt20" style="margin-bottom:8px">Lives passés</div><div class="stack">${
    D.lives
      .map(
        l =>
          `<details class="card card-pad"><summary style="cursor:pointer"><b>${esc(l.titre)}</b> <span class="small muted">${quand(l.debut)} · ${l.participants} participant(s)</span></summary>${
            l.resume.length
              ? `<div class="eyebrow mt12">Résumé (TextRank)</div>${l.resume.map((r, i) => `<div class="row small" style="padding:3px 0"><span class="badge">${i + 1}</span><span>${esc(r.texte)}${r.source ? ` <span class="cite">${ic('book', 9)}${esc(r.source.fichier)} · p.${r.source.page}</span>` : ''}</span></div>`).join('')}`
              : ''
          }${
            l.points.length
              ? `<div class="eyebrow mt12">Tous les points</div>${l.points.map(p => `<div class="tr-line"><span class="tr-t">${mmss(p.t)}</span><span>${esc(p.texte)}</span></div>`).join('')}`
              : '<p class="small muted mt8">Aucun point noté.</p>'
          }${l.minis.length ? `<div class="eyebrow mt12">Mini-questions</div>${l.minis.map(m => `<div class="qgroup"><div class="qg-t">${esc(m.texte)}</div>${lvResultats(m)}</div>`).join('')}` : ''}</details>`,
      )
      .join('') || '<div class="card card-pad small muted">Aucun live terminé.</div>'
  }</div>`;
}
const lvVide = (titre, texte) =>
  `<div class="card card-pad"><div class="empty"><div class="empty-ic">${ic('video', 20)}</div><h4>${titre}</h4><p>${texte}</p></div></div>`;
const LV_MESSAGES = {
  ferme: ['Connexion…', ''],
  connexion: ['Connexion…', ''],
  coupe: ['Connexion perdue', 'Nouvelle tentative en cours.'],
  refuse: ['Accès refusé', 'Reconnecte-toi, ou vérifie que ce cours t’est attribué.'],
  remplace: ['Live ouvert dans un autre onglet', 'Recharge cette page pour le reprendre ici.'],
  fini: ['Live terminé', 'Le résumé est ci-dessous.'],
  aucun: ['Aucun live en cours', 'Cette page s’actualise quand le professeur commence.'],
};

route('student/live', {
  title: 'Cours en direct',
  crumb: 'Vidéo, points clés et mini-questions',
  render: () => {
    if (!coursActif()) return pageSansCours();
    if (L.etat !== 'fini') lvOuvrir('eleve');
    if (L.etat !== 'direct' && L.etat !== 'attente')
      return pageHead('Cours en direct', esc(nomCours())) + lvVide(...LV_MESSAGES[L.etat]) + lvHistorique();
    return (
      `${pageHead(esc(L.titre), esc(nomCours()), '<span class="pill pill-live"><span class="dot"></span>LIVE</span>')}<div class="live-grid"><div class="stack">${lvCadre()}<div class="row mt8"><button class="btn btn-sm" id="lvSon">${L.son ? 'Couper le son' : 'Activer le son'}</button></div></div><div class="card card-pad">${cardHead('Points clés', 'Notés par le professeur')}<div class="tr-list" id="lvPoints"></div></div></div>` +
      `<div class="stack"><div class="card card-pad">${cardHead('Mini-questions', 'Réponses anonymes')}<div id="lvMinis"></div></div><form class="card card-pad" id="lvFormQ">${cardHead('Poser une question', 'Sans ton nom')}<div class="row"><input class="input" id="lvQ" maxlength="300" required aria-label="Ta question"><button class="btn btn-sm btn-primary">Envoyer</button></div></form>` +
      `<div class="card card-pad focus-card"><div class="toggle-line"><div><b class="small">Mode focus</b><div class="tiny muted">Si tu changes d’onglet, tu retrouves les points manqués. Calculé ici, rien n’est envoyé.</div></div><button class="switch" id="lvFocus" role="switch" aria-checked="${L.focus}" aria-label="Mode focus"></button></div></div></div></div>`
    );
  },
  init: () => {
    lvMonter();
    const f = $('#lvFormQ');
    if (!f) return;
    f.addEventListener('submit', e => {
      e.preventDefault();
      const v = $('#lvQ').value.trim();
      if (v) {
        lvEnvoyer({ type: 'question', texte: v });
        $('#lvQ').value = '';
      }
    });
    $('#lvSon').addEventListener('click', e => {
      L.son = !L.son;
      lvVideo().muted = !L.son;
      lvVideo()
        .play()
        .catch(() => {});
      e.target.textContent = L.son ? 'Couper le son' : 'Activer le son';
    });
    $('#lvFocus').addEventListener('click', e => {
      L.focus = !L.focus;
      e.currentTarget.setAttribute('aria-checked', String(L.focus));
    });
  },
});

route('teacher/teach-live', {
  title: 'Live',
  crumb: 'Diffusion directe, sans serveur externe',
  render: () => {
    if (!coursActif()) return pageSansCours();
    if (L.etat !== 'fini' && L.etat !== 'remplace') lvOuvrir('prof');
    if (L.etat === 'aucun' || L.etat === 'fini')
      return `${pageHead('Lancer un live', esc(nomCours()))}<div class="grid g2"><form class="card card-pad" id="lvForm">${cardHead(L.etat === 'fini' ? 'Live terminé. En lancer un autre ?' : 'Nouveau live', 'Les inscrits reçoivent une notification')}${champ('lvTitre', 'Titre', 'text', 'off', 'required maxlength="120"')}<button class="btn btn-primary mt12">${ic('play', 13)}Lancer</button></form><div class="card card-pad">${cardHead('Bon à savoir', '')}<ul class="small muted" style="display:grid;gap:6px"><li>• La vidéo part directement vers chaque étudiant : même réseau, une dizaine de personnes au plus.</li><li>• Note les points clés : ils servent au résumé.</li><li>• Rien n’est enregistré en vidéo ou en audio.</li></ul></div></div>${lvHistorique()}`;
    if (L.etat !== 'direct' && L.etat !== 'attente')
      return pageHead('Live', esc(nomCours())) + lvVide(...LV_MESSAGES[L.etat]) + lvHistorique();
    return (
      `${pageHead(esc(L.titre), esc(nomCours()), '<span class="pill pill-live"><span class="dot"></span>EN DIRECT</span><button class="btn btn-sm btn-danger" id="lvFin">Terminer</button>')}<div class="live-grid"><div class="stack">${lvCadre()}<div class="row mt8" id="lvBoutons" style="flex-wrap:wrap"></div></div><form class="card card-pad" id="lvFormP">${cardHead('Points clés', 'Une phrase par idée, pour le résumé')}<div class="row"><input class="input" id="lvP" maxlength="400" required aria-label="Point clé"><button class="btn btn-sm btn-primary">Ajouter</button></div><div class="tr-list mt8" id="lvPoints"></div></form></div>` +
      `<div class="stack"><div class="card card-pad">${cardHead('Mini-questions', 'Résultats anonymes', `<button class="btn btn-sm" id="lvNouvelleMini">${ic('plus', 11)}Nouvelle</button>`)}<div id="lvMinis"></div></div><div class="card card-pad">${cardHead('Questions des étudiants', 'Anonymes')}<div id="lvQuestions" style="max-height:260px;overflow:auto"></div></div></div></div>`
    );
  },
  init: () => {
    const f = $('#lvForm');
    if (f)
      f.addEventListener('submit', e => {
        e.preventDefault();
        const titre = $('#lvTitre').value;
        if (L.etat === 'fini') {
          L.etat = 'ferme';
          lvOuvrir('prof');
          L.ws.addEventListener('open', () => lvEnvoyer({ type: 'demarrer', titre }));
        } else lvEnvoyer({ type: 'demarrer', titre });
      });
    if (!$('#lvFin')) return;
    lvMonter();
    lvBoutons();
    $('#lvFin').addEventListener('click', () =>
      confirmer('Terminer le live ?', 'Le résumé est calculé et les étudiants sont déconnectés.', 'Terminer', () =>
        lvEnvoyer({ type: 'terminer' }),
      ),
    );
    $('#lvFormP').addEventListener('submit', e => {
      e.preventDefault();
      const v = $('#lvP').value.trim();
      if (v) {
        lvEnvoyer({ type: 'point', texte: v });
        $('#lvP').value = '';
      }
    });
    $('#lvNouvelleMini').addEventListener('click', () => {
      openOverlay(
        `${modalHead('Mini-question', 'Coche la bonne réponse', 'quiz')}<form id="formMini"><div class="modal-b"><input class="input" id="nTexte" maxlength="300" required placeholder="Question" aria-label="Question">${[0, 1, 2, 3].map(i => `<div class="row mt8"><input type="radio" name="bonne" value="${i}"${i ? '' : ' checked'} aria-label="Bonne réponse ${i + 1}"><input class="input" data-o maxlength="150"${i < 2 ? ' required' : ''} placeholder="Option ${i + 1}${i > 1 ? ' (facultative)' : ''}" aria-label="Option ${i + 1}"></div>`).join('')}</div><div class="modal-f"><button type="button" class="btn" data-close>Annuler</button><button class="btn btn-primary">Lancer</button></div></form>`,
      );
      $('#formMini').addEventListener('submit', e => {
        e.preventDefault();
        const os = $$('[data-o]').map(x => x.value.trim()),
          b = Number($('[name=bonne]:checked').value);
        if (!os[b]) {
          toast('La bonne réponse est vide', 'err');
          return;
        }
        lvEnvoyer({
          type: 'mini',
          texte: $('#nTexte').value,
          options: os.filter(Boolean),
          bonne: os.slice(0, b).filter(Boolean).length,
        });
        closeOverlay();
      });
    });
  },
});

/* L'étudiant quitte la page ou change de cours : on ferme. Le professeur garde son live en naviguant. */
window.addEventListener('hashchange', () => {
  const r = currentRoute();
  if (L.role === 'eleve' && r !== 'student/live') lvFermer();
  if (L.etat === 'fini' && r !== lvRoute(L.role)) L.etat = 'ferme';
});
window.addEventListener('beforeunload', e => {
  if (L.role === 'prof' && L.etat === 'direct') e.preventDefault();
});
/* Étiquette LIVE du menu, et arrivée d'un live pendant qu'on attend sur la page. */
setInterval(async () => {
  if (!moi || !cours || moi.role === 'admin') return;
  try {
    const r = await api('GET', `/cours/${cours}/live`);
    lvTag(r.en_cours);
    if (r.en_cours && L.etat === 'aucun' && L.role === 'eleve') lvEnvoyer({ type: 'rejoindre' });
  } catch (e) {
    /* au prochain passage */
  }
}, 5000);
function lvTag(on) {
  const i = NAV.student[0].items.find(x => x.id === 'live');
  if (!i || !!i.tag === on) return;
  if (on) i.tag = 'LIVE';
  else delete i.tag;
  const b = $('[data-go="student/live"].nav-item');
  if (b) {
    const t = b.querySelector('.nav-tag');
    if (t) t.remove();
    if (on) b.insertAdjacentHTML('beforeend', '<span class="nav-tag">LIVE</span>');
  }
}
