/* Synchronisation : toutes les 5 s tant que la page est visible, et dès le retour au premier plan.
   Si l'état du serveur a changé, la page se recharge ; sauf si l'utilisateur est en train de saisir
   quelque chose (panier, PIN, formulaire) : un bandeau propose alors de recharger. */
(function () {
  var meta = document.querySelector('meta[name="etat"]');
  if (!meta) return;
  var version = meta.content, echecs = 0, enCours = false;

  function bandeau(id, texte, action) {
    var el = document.getElementById(id);
    if (!el) {
      el = document.createElement('div');
      el.id = id;
      el.className = 'bandeau ' + (action ? 'maj' : 'hors');
      var main = document.querySelector('main');
      main.parentNode.insertBefore(el, main);
    }
    el.textContent = texte;
    el.onclick = action || null;
    return el;
  }
  function retirer(id) { var el = document.getElementById(id); if (el) el.remove(); }

  function saisieEnCours() {
    var champs = document.querySelectorAll('input, select, textarea');
    for (var i = 0; i < champs.length; i++) {
      var e = champs[i];
      if (e.type === 'hidden') { if (e.name.indexOf('qty_') === 0 && e.value !== '0') return true; continue; }
      if (e.type === 'checkbox' || e.type === 'radio') { if (e.checked !== e.defaultChecked) return true; continue; }
      if (e.type === 'button' || e.type === 'submit') continue;
      if (e.value !== e.defaultValue) return true;
    }
    return false;
  }

  function verifier() {
    if (enCours || document.hidden) return;
    enCours = true;
    fetch('/api/etat', { cache: 'no-store' })
      .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
      .then(function (d) {
        echecs = 0; retirer('bandeau-hors');
        if (d.v !== version) {
          if (saisieEnCours()) bandeau('bandeau-maj', 'Mise à jour disponible — toucher pour recharger', function () { location.reload(); });
          else location.reload();
        } else { retirer('bandeau-maj'); }
      })
      .catch(function () {
        if (++echecs >= 2) bandeau('bandeau-hors', '⚠ Serveur injoignable (WireGuard actif ?) — nouvelle tentative…');
      })
      .then(function () { enCours = false; });
  }

  setInterval(verifier, 5000);
  document.addEventListener('visibilitychange', function () { if (!document.hidden) verifier(); });
  window.addEventListener('pageshow', function (e) { if (e.persisted) verifier(); });
  window.etoilesSyncNow = verifier;   // appelé par l'appli Android au retour au premier plan
})();
