// Enregistre le service worker de la PWA (installation sur l'écran d'accueil, page hors ligne).
if ("serviceWorker" in navigator) {
  window.addEventListener("load", () => {
    navigator.serviceWorker.register("/sw.js").catch(() => {});
  });
}
