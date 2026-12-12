/* Offline PWA registration & calm offline status indicator for Peru Reisgids
 * Works both on GitHub Pages (/peru-reis-site/) and locally (/).
 */
(function () {
  "use strict";

  const scriptEl =
    document.currentScript || document.querySelector("script[data-sw]");
  const swRel = (scriptEl && scriptEl.getAttribute("data-sw")) || "./sw.js";

  let swUrl;
  let rootUrl;
  try {
    swUrl = new URL(swRel, window.location.href);
    rootUrl = new URL("./", swUrl);
  } catch (_) {
    return;
  }

  const REQUIRED_CORE_GROUPS = [
    ["./index.html", "./"],
    ["./hotels/index.html", "./hotels/"],
    ["./voorbereiding/index.html", "./voorbereiding/"],
    ["./kaart/index.html", "./kaart/"],
    ["./data/trip.json"]
  ];

  let isCoreCached = false;
  let isRefreshing = false;
  let swRegistration = null;
  let infoOpen = false;

  function getEls() {
    return {
      btn: document.getElementById("pwaStatusBtn"),
      label: document.getElementById("pwaStatusLabel"),
      bar: document.getElementById("pwaInfoBar"),
      barText: document.getElementById("pwaInfoText"),
      refreshBtn: document.getElementById("pwaRefreshBtn"),
      footerNote: document.getElementById("pwaFooterNote")
    };
  }

  function ensureInfoBar() {
    if (document.getElementById("pwaInfoBar")) return;
    const topbar = document.querySelector(".topbar");
    if (!topbar) return;

    const bar = document.createElement("div");
    bar.className = "pwa-info-bar";
    bar.id = "pwaInfoBar";
    bar.hidden = true;
    bar.innerHTML =
      '<div class="pwa-info-inner">' +
        '<div class="pwa-info-copy" id="pwaInfoText"></div>' +
        '<div class="pwa-info-actions">' +
          '<button type="button" class="pwa-action-btn" id="pwaRefreshBtn">↻ Ververs offline kopie</button>' +
          '<button type="button" class="pwa-action-btn ghost" id="pwaCloseBtn" aria-label="Sluiten">Sluiten</button>' +
        "</div>" +
      "</div>";
    topbar.appendChild(bar);

    const refreshBtn = document.getElementById("pwaRefreshBtn");
    const closeBtn = document.getElementById("pwaCloseBtn");

    if (refreshBtn) {
      refreshBtn.addEventListener("click", function () {
        refreshOfflineCache();
      });
    }
    if (closeBtn) {
      closeBtn.addEventListener("click", function () {
        setInfoOpen(false);
      });
    }
  }

  function setInfoOpen(open) {
    ensureInfoBar();
    infoOpen = Boolean(open);
    const els = getEls();
    if (els.bar) els.bar.hidden = !infoOpen;
    if (els.btn) els.btn.setAttribute("aria-expanded", infoOpen ? "true" : "false");
    renderStatus();
  }

  async function checkAllCoreCached() {
    if (!("caches" in window)) return false;
    try {
      for (const candidates of REQUIRED_CORE_GROUPS) {
        let matched = false;
        for (const rel of candidates) {
          const full = new URL(rel, rootUrl).href;
          const hit = await window.caches.match(full);
          if (hit) {
            matched = true;
            break;
          }
        }
        if (!matched) return false;
      }
      return true;
    } catch (_) {
      return false;
    }
  }

  function countSavedChecklists() {
    let packCount = 0;
    let planCount = 0;
    try {
      const pack = JSON.parse(localStorage.getItem("peru-pack-v1") || "{}");
      packCount = Object.values(pack).filter(Boolean).length;
    } catch (_) {}
    try {
      const plan = JSON.parse(localStorage.getItem("peru-plan-v1") || "{}");
      planCount = Object.values(plan).filter(Boolean).length;
    } catch (_) {}
    return { packCount: packCount, planCount: planCount };
  }

  function renderStatus() {
    const els = getEls();
    const online = navigator.onLine !== false;
    const saved = countSavedChecklists();
    const savedSummary =
      saved.packCount + saved.planCount > 0
        ? " Je afvinklijstjes (" +
          saved.planCount +
          " acties, " +
          saved.packCount +
          " paklijst-items) staan veilig in je browseropslag."
        : " Afvinklijstjes op Inpakken & Regelen worden automatisch lokaal op dit toestel bewaard.";

    if (els.btn && els.label) {
      if (!online) {
        els.btn.hidden = false;
        els.btn.dataset.state = "offline";
        els.label.textContent = "Offline modus";
        els.btn.title = "Geen internetverbinding — offline kopie actief";
      } else if (isRefreshing) {
        els.btn.hidden = false;
        els.btn.dataset.state = "syncing";
        els.label.textContent = "Offline bijwerken…";
        els.btn.title = "Bezig met verversen van alle offline pagina's";
      } else if (isCoreCached) {
        els.btn.hidden = false;
        els.btn.dataset.state = "ready";
        els.label.textContent = "Offline bewaard ✓";
        els.btn.title = "Alle 4 pagina's en reisdata zijn offline opgeslagen op dit toestel";
      } else if ("serviceWorker" in navigator) {
        els.btn.hidden = false;
        els.btn.dataset.state = "syncing";
        els.label.textContent = "Offline opslaan…";
        els.btn.title = "Reisgids wordt klaargezet voor offline gebruik";
      }
    }

    if (els.barText) {
      const iosTip =
        ' <span class="pwa-tip-muted">Tip voor op reis: zet op je beginscherm via Safari <strong>Deel → Zet op beginscherm</strong>.</span>';
      if (!online) {
        els.barText.innerHTML =
          "<strong>Offline modus actief</strong> — geen bereik nodig. " +
          (isCoreCached
            ? "Alle 4 pagina's, foto's en <code>data/trip.json</code> laden direct vanuit het geheugen van je telefoon."
            : "Je bekijkt de lokaal bewaarde weergave.") +
          savedSummary;
      } else if (isCoreCached) {
        els.barText.innerHTML =
          "<strong>Klaar voor de Andes zonder bereik ✓</strong> — alle 4 pagina's, hotelfoto's en <code>data/trip.json</code> staan offline op dit toestel." +
          savedSummary +
          iosTip;
      } else {
        els.barText.innerHTML =
          "<strong>Offline kopie wordt voorbereid…</strong> Zodra alle 4 pagina's en <code>data/trip.json</code> binnen zijn verschijnt <em>Offline bewaard ✓</em>." +
          iosTip;
      }
    }

    if (els.refreshBtn) {
      els.refreshBtn.disabled = !online || isRefreshing;
      els.refreshBtn.textContent = isRefreshing
        ? "Bezig met verversen…"
        : "↻ Ververs offline kopie";
    }

    if (els.footerNote) {
      if (!online) {
        els.footerNote.textContent = "Offline modus • werkt zonder bereik";
      } else if (isCoreCached) {
        els.footerNote.textContent = "Offline bewaard ✓ (alle 4 pagina's + trip.json)";
      } else {
        els.footerNote.textContent = "Offline voorbereiden…";
      }
    }
  }

  async function refreshVerification() {
    isCoreCached = await checkAllCoreCached();
    renderStatus();
  }

  async function refreshOfflineCache() {
    if (navigator.onLine === false || isRefreshing) return;
    isRefreshing = true;
    renderStatus();

    try {
      if (swRegistration) {
        await swRegistration.update();
      }
      const controller =
        navigator.serviceWorker &&
        (navigator.serviceWorker.controller ||
          (swRegistration && swRegistration.active));
      if (controller) {
        controller.postMessage({ type: "REFRESH_CORE_CACHE" });
      }
      await new Promise(function (r) {
        setTimeout(r, 450);
      });
    } catch (_) {
    } finally {
      isRefreshing = false;
      await refreshVerification();
    }
  }

  function bindUi() {
    const els = getEls();
    if (els.btn && !els.btn.dataset.bound) {
      els.btn.dataset.bound = "1";
      els.btn.addEventListener("click", function () {
        setInfoOpen(!infoOpen);
      });
    }
    renderStatus();
  }

  async function registerPwa() {
    bindUi();
    await refreshVerification();

    if (!("serviceWorker" in navigator)) {
      renderStatus();
      return;
    }

    navigator.serviceWorker.addEventListener("message", function (event) {
      const data = event.data || {};
      if (data.type === "PERU_SW_READY" || data.type === "PERU_CACHE_REFRESHED") {
        isRefreshing = false;
        refreshVerification();
      }
    });

    navigator.serviceWorker.addEventListener("controllerchange", function () {
      refreshVerification();
    });

    try {
      swRegistration = await navigator.serviceWorker.register(swUrl.href, {
        scope: rootUrl.pathname
      });

      if (swRegistration.installing) {
        swRegistration.installing.addEventListener("statechange", function () {
          refreshVerification();
        });
      }
      swRegistration.addEventListener("updatefound", function () {
        const installing = swRegistration.installing;
        if (installing) {
          installing.addEventListener("statechange", function () {
            refreshVerification();
          });
        }
      });

      await navigator.serviceWorker.ready;
      await refreshVerification();
    } catch (_) {
      renderStatus();
    }
  }

  window.addEventListener("online", function () {
    refreshVerification();
  });

  window.addEventListener("offline", function () {
    renderStatus();
  });

  window.addEventListener("storage", function () {
    if (infoOpen) renderStatus();
  });

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", registerPwa);
  } else {
    registerPwa();
  }
})();
