# 🇵🇪 Peru Reisgids (GitHub Pages)

Publieke website voor onze reis naar Peru (**27 dec 2026 – 23 jan 2027**). Alle pagina's worden gevoed vanuit **één centraal databestand** ([`data/trip.json`](data/trip.json)) zodat route, hoogtes, hotels, vluchten en paklijst altijd op één plek worden bijgehouden.

## Live pagina's
- **✨ Reisgids & Hoogtetijdlijn:** https://djspilot.github.io/peru-reis-site/
- **🏨 Hotels Arequipa (Oud & Nieuw):** https://djspilot.github.io/peru-reis-site/hotels/
- **🎒 Inpakken (12 kg), Vluchten & Regelen:** https://djspilot.github.io/peru-reis-site/voorbereiding/
- **🗺️ Interactieve Leaflet-kaart:** https://djspilot.github.io/peru-reis-site/kaart/

## Architectuur & Privacy
- **Single Source of Truth:** pas [`data/trip.json`](data/trip.json) aan en alle 4 pagina's tonen automatisch dezelfde up-to-date gegevens.
- **Offline-First PWA voor in de Andes:** [`sw.js`](sw.js) en [`manifest.webmanifest`](manifest.webmanifest) bewaren alle 4 pagina's, hotelfoto's en `data/trip.json` automatisch offline (zowel op `/peru-reis-site/` als lokaal op `/`), inclusief iOS Home Screen-icoon, behoud van `localStorage` afvinklijstjes en een offline GPS-etappeoverzicht (`geo:`, Organic Maps, Apple Maps & Google Maps) op `/kaart/`.
- **Automatische privacy- & validatiecheck:** [`scripts/check_site.py`](scripts/check_site.py) en [`scripts/test_offline_pwa.py`](scripts/test_offline_pwa.py) controleren (lokaal én via GitHub Actions bij elke push) dat `data/trip.json`, `sw.js` en `manifest.webmanifest` geldig zijn én dat er nooit boekingscodes, e-tickets, polisnummers, achternamen of e-mailadressen in deze publieke repo terechtkomen.
- Persoonlijke boekingsdetails, paspoort-todo's en budget staan veilig in de private repo `djspilot/peru-reis`.
