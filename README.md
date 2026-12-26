# 🇵🇪 Peru Reisgids (GitHub Pages)

Publieke website voor onze reis naar Peru (**27 dec 2026 – 23 jan 2027**). Alle pagina's worden gevoed vanuit **één centraal databestand** ([`data/trip.json`](data/trip.json)) zodat route, hoogtes, hotels, vluchten en paklijst altijd op één plek worden bijgehouden.

## Live pagina's
- **✨ Reisgids & Hoogtetijdlijn:** https://djspilot.github.io/peru-reis-site/
- **🏨 Verblijf & Dagplan (geboekte hotels, vervoer vanaf vliegveld, dagplan Lima & Arequipa):** https://djspilot.github.io/peru-reis-site/hotels/
- **🧭 Opties (hotel-alternatieven, open nachten & Deel 2-vergelijker):** https://djspilot.github.io/peru-reis-site/opties/
- **🎒 Inpakken (12 kg), Vluchten & Regelen:** https://djspilot.github.io/peru-reis-site/voorbereiding/
- **🍽️ Eten & Proberen (bucketlist):** https://djspilot.github.io/peru-reis-site/eten/
- **🗺️ Interactieve Leaflet-kaart:** https://djspilot.github.io/peru-reis-site/kaart/

## Architectuur & Privacy
- **Single Source of Truth:** pas [`data/trip.json`](data/trip.json) aan en alle 6 pagina's tonen automatisch dezelfde up-to-date gegevens.
- **Automatische privacy- & validatiecheck:** [`scripts/check_site.py`](scripts/check_site.py) controleert (lokaal én via GitHub Actions bij elke push) dat `data/trip.json` geldig is én dat er nooit boekingscodes, e-tickets, polisnummers, achternamen of e-mailadressen in deze publieke repo terechtkomen.
- Persoonlijke boekingsdetails, paspoort-todo's en budget staan veilig in de private repo `djspilot/peru-reis`.
