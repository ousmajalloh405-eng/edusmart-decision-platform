"""Ouvre chaque tableau de bord Kibana dans un navigateur, vérifie l'absence d'erreur et le photographie."""
import sys
from playwright.sync_api import sync_playwright

KB, DOSSIER = "http://localhost:5601", sys.argv[1]
erreurs = []
with sync_playwright() as p:
    page = p.chromium.launch().new_page(viewport={"width": 1440, "height": 1400})
    for nom in ("directeur", "qualite", "pilotage", "direct", "fiches", "cours"):
        page.goto(f"{KB}/app/dashboards#/view/edusmart-{nom}?embed=true&show-time-filter=true", timeout=120_000)
        page.wait_for_selector('[data-test-subj="embeddablePanel"], [data-test-subj="dashboardPanel"]', timeout=120_000)
        page.wait_for_timeout(25_000)
        page.screenshot(path=f"{DOSSIER}/{nom}.png")
        ko = page.locator('[data-test-subj="embeddableError"], [data-test-subj="embeddable-lens-failure"], [data-test-subj="errorMessageMarkdown"]').count()
        print(nom, "panneaux en erreur :", ko)
        if ko:
            erreurs.append(nom)
sys.exit(1 if erreurs else 0)
