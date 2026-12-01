'use strict';
/* Dernier script : premier affichage, puis vérification de la session. */

paint();
api('GET', '/moi').then(
  u => {
    pret = true;
    connecte(u);
  },
  e => {
    pret = true;
    paint();
    if (e.status !== 401) toast(esc(e.message), 'err');
  },
);
