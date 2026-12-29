"""Ouvre chaque tableau de bord Kibana dans un navigateur, vérifie l'absence d'erreur et le photographie."""
import sys
from playwright.sync_api import sync_playwright

KB, DOSSIER = "http://localhost:5601", sys.argv[1]
erreurs = []
with sync_playwright() as p:
    page = p.chromium.launch().new_page(viewport={"width": 1440, "height": 2150})
    for nom in ("directeur", "qualite", "pilotage", "direct", "fiches", "cours", "sources"):
        page.set_viewport_size({"width": 1440, "height": 3000 if nom == "sources" else 2150})
        page.goto(f"{KB}/app/dashboards#/view/edusmart-{nom}?embed=true&show-time-filter=true", timeout=120_000)
        page.wait_for_selector('[data-test-subj="embeddablePanel"], [data-test-subj="dashboardPanel"]', timeout=120_000)
        page.wait_for_timeout(25_000)
        page.screenshot(path=f"{DOSSIER}/{nom}.png")
        ko = page.locator('[data-test-subj="embeddableError"], [data-test-subj="embeddable-lens-failure"], [data-test-subj="errorMessageMarkdown"]').count()
        print(nom, "panneaux en erreur :", ko)
        if ko:
            erreurs.append(nom)
    # Le menu du directeur doit filtrer tout le tableau sur un seul étudiant
    code = "LMS-006428"
    page.goto(f"{KB}/app/dashboards#/view/edusmart-directeur?embed=true&show-time-filter=true", timeout=120_000)
    page.wait_for_timeout(20_000)
    page.locator('[data-test-subj^="optionsList-control-"]').first.click()
    page.locator('[data-test-subj="optionsList-control-search-input"]').fill(code)
    page.locator(f'[data-test-subj="optionsList-control-selection-{code}"]').click(timeout=60_000)
    page.keyboard.press("Escape")
    page.wait_for_timeout(20_000)
    page.screenshot(path=f"{DOSSIER}/suivi.png")
    autres = {t for t in page.locator('[data-test-subj="dshDashboardViewport"], body').last.inner_text().split() if t.startswith("LMS-")} - {code}
    print("suivi autres étudiants affichés :", len(autres))
    if autres:
        erreurs.append("suivi")
sys.exit(1 if erreurs else 0)
