"""Construit tableaux_de_bord.ndjson, le fichier importé dans Kibana.

Écrire les tableaux de bord en code permet de les relire, de les versionner et de les recréer
à l'identique sur une autre machine.  Usage : python Kibana/generer_tableaux.py
"""
import json
import os

objets = []
BLEU = "#1565C0"
QUALITES = {"valide": "#2E7D32", "corrigee": "#64B5F6", "signalee": "#F9A825", "rejetee": "#C62828"}


def couleurs_qualite():
    """La même couleur pour la même qualité sur tous les graphiques."""
    return {"assignments": [{"rule": {"type": "matchExactly", "values": [nom]}, "touched": True,
                             "color": {"type": "colorCode", "colorCode": code}} for nom, code in QUALITES.items()],
            "specialAssignments": [{"rule": {"type": "other"}, "color": {"type": "loop"}, "touched": False}],
            "paletteId": "eui_amsterdam_color_blind", "colorMode": {"type": "categorical"}}


# Noms lisibles des champs dans les listes de Kibana
LIBELLES = {"etudiant": "Étudiant", "action": "Action", "code_cours": "Cours", "ville": "Ville", "score": "Note",
            "score_max": "Note maximale", "score_pct": "Note (%)", "categorie": "Matière", "niveau": "Niveau"}


def vue(ident, motif, temps, nom):
    libelles = json.dumps({c: {"customLabel": n} for c, n in LIBELLES.items()}, ensure_ascii=False)
    objets.append({"type": "index-pattern", "id": ident, "typeMigrationVersion": "8.0.0", "coreMigrationVersion": "8.8.0",
                   "attributes": {"title": motif, "name": nom, "timeFieldName": temps, "allowNoIndex": True,
                                  "fieldAttrs": libelles}, "references": []})


def nombre(titre):
    return {"label": titre, "customLabel": True, "dataType": "number", "operationType": "count", "isBucketed": False,
            "scale": "ratio", "sourceField": "___records___", "params": {"emptyAsNull": False}}


def mesure(titre, operation, champ, format_=None):
    params = {"emptyAsNull": True}
    if format_:
        params["format"] = {"id": "number", "params": {"decimals": format_ - 1}}
    return {"label": titre, "customLabel": True, "dataType": "number", "operationType": operation, "isBucketed": False,
            "scale": "ratio", "sourceField": champ, "params": params}


def filtrer(colonne, kql):
    return {**colonne, "filter": {"language": "kuery", "query": kql}}


def termes(titre, champ, taille=10):
    return {"label": titre, "customLabel": True, "dataType": "string", "operationType": "terms", "isBucketed": True,
            "scale": "ordinal", "sourceField": champ,
            "params": {"size": taille, "orderBy": {"type": "column", "columnId": "m0"}, "orderDirection": "desc",
                       "otherBucket": False, "missingBucket": False, "parentFormat": {"id": "terms"}}}


def temps(titre="Date", intervalle="auto"):
    return {"label": titre, "customLabel": True, "dataType": "date", "operationType": "date_histogram", "isBucketed": True,
            "scale": "interval", "sourceField": "@timestamp",
            "params": {"interval": intervalle, "includeEmptyRows": False, "dropPartials": False}}


def lens(ident, titre, donnees, genre, mesures, axes=(), requete="", serie=None):
    """genre : metric, barres, barres_v, courbe, aires, anneau ou table. Le 2e axe découpe par couleur."""
    colonnes = {f"x{i}": a for i, a in enumerate(axes)} | {f"m{i}": m for i, m in enumerate(mesures)}
    acces_m = [f"m{i}" for i in range(len(mesures))]
    if genre == "metric":
        type_, visu = "lnsMetric", {"layerId": "c1", "layerType": "data", "metricAccessor": "m0"}
    elif genre == "anneau":
        type_, visu = "lnsPie", {"shape": "donut", "layers": [{
            "layerId": "c1", "layerType": "data", "primaryGroups": ["x0"], "metrics": ["m0"],
            "numberDisplay": "percent", "categoryDisplay": "default", "legendDisplay": "default", "nestedLegend": False}]}
        if axes[0]["sourceField"] == "qualite":
            visu["layers"][0]["colorMapping"] = couleurs_qualite()
    elif genre == "table":
        type_, visu = "lnsDatatable", {"layerId": "c1", "layerType": "data", "columns": [
            {"columnId": c, "width": 260} if c == "x0" and axes[0]["sourceField"] == "titre.brut" else {"columnId": c} for c in colonnes]}
    else:
        forme = {"barres": "bar_horizontal_stacked", "barres_v": "bar_stacked", "courbe": "line", "aires": "area_stacked"}[genre]
        couche = {"layerId": "c1", "layerType": "data", "accessors": acces_m, "xAccessor": "x0", "seriesType": forme,
                  "position": "top", "showGridlines": False}
        if len(axes) > 1:
            couche["splitAccessor"] = "x1"
            if axes[1]["sourceField"] == "qualite":
                couche["colorMapping"] = couleurs_qualite()
        else:
            couche["yConfig"] = [{"forAccessor": m, "color": c} for m, c in zip(acces_m, (BLEU, "#C62828"))]
        type_, visu = "lnsXY", {
            "legend": {"isVisible": len(axes) > 1 or len(mesures) > 1, "position": "right"}, "valueLabels": "hide",
            "fittingFunction": "None", "preferredSeriesType": forme, "layers": [couche],
            "axisTitlesVisibilitySettings": {"x": False, "yLeft": False, "yRight": False}}
    objets.append({"type": "lens", "id": ident, "typeMigrationVersion": "8.9.0", "coreMigrationVersion": "8.8.0",
                   "attributes": {"title": titre, "visualizationType": type_, "state": {
                       "visualization": visu, "query": {"language": "kuery", "query": requete}, "filters": [],
                       "datasourceStates": {"formBased": {"layers": {"c1": {
                           "columnOrder": list(colonnes), "columns": colonnes, "incompleteColumns": {}}}}},
                       "internalReferences": [], "adHocDataViews": {}}},
                   "references": [{"type": "index-pattern", "id": donnees, "name": "indexpattern-datasource-layer-c1"}]})
    return ident


def journal(ident, titre, donnees, colonnes, requete):
    """Liste des lignes une par une, la plus récente en premier."""
    source = {"query": {"language": "kuery", "query": requete}, "filter": [],
              "indexRefName": "kibanaSavedObjectMeta.searchSourceJSON.index"}
    objets.append({"type": "search", "id": ident, "typeMigrationVersion": "10.5.0", "coreMigrationVersion": "8.8.0",
                   "attributes": {"title": titre, "description": "", "columns": colonnes, "sort": [["@timestamp", "desc"]],
                                  "grid": {}, "hideChart": True, "rowHeight": 1, "isTextBasedQuery": False,
                                  "timeRestore": False, "kibanaSavedObjectMeta": {"searchSourceJSON": json.dumps(source)}},
                   "references": [{"type": "index-pattern", "id": donnees, "name": source["indexRefName"]}]})
    return ident


def tableau(ident, titre, description, panneaux, debut, fin, rafraichir=None, choix=None):
    """choix : (titre, champ, vue de données) d'un menu qui filtre tout le tableau.
    panneaux : liste de (visualisation, largeur sur 48, hauteur[, début, fin]). Placement de gauche à droite."""
    x = y = haut = 0
    sortie, references = [], []
    genres = {o["id"]: o["type"] for o in objets}
    chiffres = {o["id"] for o in objets if o["attributes"].get("visualizationType") == "lnsMetric"}
    for n, (visu, largeur, hauteur, *periode) in enumerate(panneaux):
        if x + largeur > 48:
            x, y, haut = 0, y + haut, 0
        p = f"p{n}"
        config = {"enhancements": {}}
        if visu in chiffres:
            config["hidePanelTitles"] = True  # le chiffre porte déjà son libellé
        if periode:  # période propre à ce graphique
            config["timeRange"] = {"from": periode[0], "to": periode[1]}
        sortie.append({"type": genres[visu], "panelIndex": p, "gridData": {"x": x, "y": y, "w": largeur, "h": hauteur, "i": p},
                       "embeddableConfig": config, "panelRefName": f"panel_{p}"})
        references.append({"type": genres[visu], "id": visu, "name": f"{p}:panel_{p}"})
        x, haut = x + largeur, max(haut, hauteur)
    attributs = {"title": titre, "description": description, "panelsJSON": json.dumps(sortie),
                 "optionsJSON": json.dumps({"useMargins": True, "syncColors": True, "hidePanelTitles": False}),
                 "timeRestore": True, "timeFrom": debut, "timeTo": fin,
                 "kibanaSavedObjectMeta": {"searchSourceJSON": json.dumps({"query": {"query": "", "language": "kuery"}, "filter": []})}}
    attributs["refreshInterval"] = {"pause": not rafraichir, "value": rafraichir or 60000}
    if choix:
        nom, champ, vue_ = choix
        attributs["controlGroupInput"] = {
            "controlStyle": "oneLine", "chainingSystem": "HIERARCHICAL", "showApplySelections": False,
            "ignoreParentSettingsJSON": json.dumps({"ignoreFilters": False, "ignoreQuery": False, "ignoreTimerange": False, "ignoreValidations": False}),
            "panelsJSON": json.dumps({"choix": {"type": "optionsListControl", "order": 0, "grow": True, "width": "large", "explicitInput": {
                "id": "choix", "fieldName": champ, "title": nom, "selectedOptions": [], "searchTechnique": "wildcard",
                "sort": {"by": "_key", "direction": "asc"}}}})}
        references.append({"type": "index-pattern", "id": vue_, "name": "controlGroup_choix:optionsListDataView"})
    objets.append({"type": "dashboard", "id": ident, "typeMigrationVersion": "10.2.0", "coreMigrationVersion": "8.8.0",
                   "attributes": attributs, "references": references})


T, D, F = "edusmart-tout", "edusmart-direct", "edusmart-fiches"
vue(T, "edusmart-*", "@timestamp", "EduSmart - toutes les sources")
vue(D, "edusmart-tempsreel-*", "@timestamp", "EduSmart - temps réel")
vue(F, "etudiants-360", "derniere_activite", "EduSmart - fiches étudiants")

BATCH = 'not source : "tempsreel"'
tableau("edusmart-qualite", "EduSmart 1 - Qualité des données",
        "Ce que les 5 sources contiennent vraiment : lignes utilisables, signalées ou rejetées, et pourquoi.", [
            (lens("q1", "Lignes reçues", T, "metric", [nombre("Lignes reçues")], requete=BATCH), 12, 6),
            (lens("q2", "Lignes valides ou corrigées", T, "metric", [nombre("Valides ou corrigées")],
                  requete=f'{BATCH} and qualite : ("valide" or "corrigee")'), 12, 6),
            (lens("q3", "Lignes signalées", T, "metric", [nombre("Signalées, gardées")], requete=f'{BATCH} and qualite : "signalee"'), 12, 6),
            (lens("q4", "Lignes en quarantaine", T, "metric", [nombre("En quarantaine")], requete=f'{BATCH} and qualite : "rejetee"'), 12, 6),
            (lens("q5", "Répartition par qualité", T, "anneau", [nombre("Lignes")], [termes("Qualité", "qualite")], BATCH), 16, 14),
            (lens("q6", "Anomalies les plus fréquentes", T, "barres", [nombre("Lignes")], [termes("Anomalie", "anomalies", 15)], BATCH), 32, 14),
            (lens("q7", "Qualité par source", T, "barres", [nombre("Lignes")],
                  [termes("Source", "source"), termes("Qualité", "qualite")], BATCH), 24, 14),
            (lens("q8", "Corrections automatiques", T, "barres", [nombre("Lignes")], [termes("Correction", "corrections", 15)], BATCH), 24, 14),
            (lens("q9", "Détail par entité", T, "table", [nombre("Lignes")],
                  [termes("Source", "source", 10), termes("Entité", "entite", 30), termes("Qualité", "qualite", 4)], BATCH), 48, 16),
        ], "1950-01-01T00:00:00.000Z", "2050-01-01T00:00:00.000Z")

INS, PAI = 'entite : "inscriptions" and not qualite : "rejetee"', 'entite : "paiements" and not qualite : "rejetee"'
tableau("edusmart-pilotage", "EduSmart 2 - Pilotage",
        "Activité académique, pédagogique, financière et RH, calculée sans les lignes rejetées.", [
            (lens("p1", "Étudiants", T, "metric", [nombre("Étudiants au fichier")], requete='entite : "etudiants"'), 12, 6),
            (lens("p2", "Inscriptions", T, "metric", [nombre("Inscriptions exploitables")], requete=INS), 12, 6),
            (lens("p3", "Encaissements validés", T, "metric", [mesure("FCFA encaissés (statut VALIDE)", "sum", "montant", 1)],
                  requete=f'{PAI} and statut : "VALIDE"'), 12, 6),
            (lens("p4", "Score moyen", T, "metric", [mesure("Score moyen aux quiz (%)", "average", "score_pct", 2)],
                  requete='entite : "notes" and not qualite : "rejetee"'), 12, 6),
            (lens("p5", "Inscriptions par filière", T, "barres", [nombre("Inscriptions")], [termes("Filière", "filiere")], INS), 24, 14),
            (lens("p6", "Inscriptions par région", T, "barres", [nombre("Inscriptions")], [termes("Région", "region", 14)], INS), 24, 14),
            (lens("p7", "Montants validés par mode de paiement", T, "barres", [mesure("FCFA", "sum", "montant", 1)],
                  [termes("Mode", "mode_paiement")], f'{PAI} and statut : "VALIDE"'), 24, 12),
            (lens("p8", "Score moyen par catégorie de module (%)", T, "barres", [mesure("Score moyen", "average", "score_pct", 2)],
                  [termes("Catégorie", "categorie")], 'entite : "notes" and not qualite : "rejetee"'), 24, 12),
            (lens("p9", "Connexions à la plateforme par mois et par appareil", T, "barres_v", [nombre("Connexions")],
                  [temps("Mois", "1M"), termes("Appareil", "appareil", 3)], 'entite : "temps_connexion"'), 24, 14,
             "2025-07-01T00:00:00.000Z", "2026-08-31T00:00:00.000Z"),
            (lens("p10", "Masse salariale nette par année (FCFA)", T, "barres_v", [mesure("Salaires nets", "sum", "salaire_net", 1)],
                  [temps("Année", "1y")], 'entite : "salaires" and not qualite : "rejetee"'), 24, 14),
        ], "1975-01-01T00:00:00.000Z", "2030-01-01T00:00:00.000Z")

tableau("edusmart-direct", "EduSmart 3 - Temps réel",
        "Événements produits en ce moment, transportés par Filebeat puis Logstash.", [
            (lens("d1", "Événements", D, "metric", [nombre("Événements, 15 dernières minutes")]), 12, 6),
            (lens("d2", "Étudiants actifs", D, "metric", [mesure("Étudiants actifs", "unique_count", "etudiant")]), 12, 6),
            (lens("d3", "Paiements réussis", D, "metric", [mesure("FCFA payés", "sum", "montant", 1)],
                  requete='type_evenement : "PAYMENT_SUCCESS"'), 12, 6),
            (lens("d4", "Événements avec anomalie", D, "metric", [nombre("Événements signalés")], requete='qualite : "signalee"'), 12, 6),
            (lens("d5", "Arrivée des événements par famille", D, "aires", [nombre("Événements")],
                  [temps("Heure"), termes("Famille", "famille", 5)]), 48, 14),
            (lens("d6", "Types d'événements", D, "barres", [nombre("Événements")], [termes("Type", "type_evenement", 14)]), 24, 14),
            (lens("d7", "Événements par ville", D, "anneau", [nombre("Événements")], [termes("Ville", "ville", 5)]), 24, 14),
            (lens("d8", "Qui est actif en ce moment", D, "table", [nombre("Événements")],
                  [termes("Étudiant", "etudiant", 20), termes("Ville", "ville", 1)]), 24, 14),
            (lens("d9", "Cours ouverts en ce moment", D, "barres", [nombre("Ouvertures")],
                  [termes("Cours", "code_cours", 10)], 'type_evenement : "COURSE_OPENED"'), 24, 14),
        ], "now-15m", "now", 5000)

tableau("edusmart-fiches", "EduSmart 4 - Fiches étudiants",
        "Une fiche par étudiant LMS. Les signaux invitent à regarder un dossier, ils ne jugent pas l'étudiant.", [
            (lens("f1", "Fiches", F, "metric", [nombre("Fiches étudiants")]), 16, 6),
            (lens("f2", "Présents dans plusieurs sources", F, "metric", [nombre("Présents dans 2 sources ou plus")],
                  requete="nb_sources >= 2"), 16, 6),
            (lens("f3", "Dossiers à regarder", F, "metric", [nombre("Au moins 2 signaux")], requete="a_examiner : true"), 16, 6),
            (lens("f4", "Signaux", F, "barres", [nombre("Étudiants")], [termes("Signal", "signaux")]), 24, 14),
            (lens("f5", "Dossiers à regarder en premier", F, "table", [
                mesure("Nombre de signaux", "max", "nb_signaux", 1), mesure("Score moyen (%)", "average", "notes.moyenne_pct", 2),
                mesure("Progression (%)", "average", "parcours.progression", 2), mesure("Minutes de connexion", "sum", "connexions.minutes", 1)],
                [termes("Étudiant", "etudiant", 50)], "a_examiner : true"), 24, 14),
        ], "2020-01-01T00:00:00.000Z", "2030-01-01T00:00:00.000Z")

COURS, QUIZ = 'entite : "cours" and not qualite : "rejetee"', 'entite : "quiz" and not qualite : "rejetee"'
PASSAGES = 'entite : "notes" and not qualite : "rejetee"'
SESSIONS = 'source : "redis" and entite : "sessions" and statut : "ONLINE" and not qualite : "rejetee"'
CONNEXIONS = 'entite : "temps_connexion" and not qualite : "rejetee"'
tableau("edusmart-cours", "EduSmart 5 - Cours, quiz et connexions",
        "Le catalogue de cours, les passages de quiz et les étudiants qui se connectent à la plateforme.", [
            (lens("c1", "Cours", T, "metric", [nombre("Cours au catalogue")], requete=COURS), 12, 6),
            (lens("c2", "Quiz", T, "metric", [nombre("Quiz au catalogue")], requete=QUIZ), 12, 6),
            (lens("c3", "Passages de quiz", T, "metric", [nombre("Passages de quiz exploitables")], requete=PASSAGES), 12, 6),
            (lens("c4", "Sessions ouvertes", T, "metric", [nombre("Sessions ouvertes (export Redis)")], requete=SESSIONS), 12, 6),
            (lens("c5", "Cours par catégorie et par type", T, "barres", [nombre("Cours")],
                  [termes("Catégorie", "categorie"), termes("Type", "type_cours", 6)], COURS), 24, 14),
            (lens("c6", "Quiz réussis et échoués par catégorie", T, "barres", [
                # La colonne « valide » de la source contredit souvent la note : on se fie à la note.
                filtrer(nombre("Réussis (50 % ou plus)"), "score_pct >= 50"), filtrer(nombre("Échoués"), "score_pct < 50")],
                [termes("Catégorie", "categorie")], PASSAGES), 24, 14),
            (lens("c7", "Étudiants les plus connectés", T, "table", [
                nombre("Connexions"), mesure("Minutes au total", "sum", "duree_minutes", 1)],
                [termes("Étudiant", "etudiant", 50)], CONNEXIONS), 24, 14),
            (lens("c8", "Sessions ouvertes par appareil (export Redis)", T, "anneau", [nombre("Sessions")],
                  [termes("Appareil", "appareil", 5)], SESSIONS), 24, 14),
            (lens("c9", "Liste des cours", T, "table", [mesure("Durée (minutes)", "max", "duree_minutes", 1)],
                  [termes("Titre", "titre.brut", 100), termes("Catégorie", "categorie", 1), termes("Type", "type_cours", 1),
                   termes("Statut", "statut", 1)], COURS), 30, 16),
            (lens("c10", "Liste des quiz", T, "table", [
                mesure("Questions", "max", "nb_questions", 1), mesure("Durée (minutes)", "max", "duree_minutes", 1)],
                [termes("Titre", "titre.brut", 100)], QUIZ), 18, 16),
        ], "1950-01-01T00:00:00.000Z", "2050-01-01T00:00:00.000Z")

DIRECT = ("now-15m", "now")
FINI_QUIZ, FINI_COURS = 'type_evenement : "QUIZ_SUBMITTED"', 'type_evenement : "COURSE_COMPLETED"'
tableau("edusmart-directeur", "EduSmart 0 - Vue du directeur",
        "Qui se connecte, qui termine un cours ou un quiz, et avec quelle note. Le menu du haut suit un seul étudiant.", [
            (lens("b1", "Connectés", D, "metric", [mesure("Étudiants connectés (15 min)", "unique_count", "etudiant")],
                  requete='type_evenement : "LOGIN"'), 12, 6, *DIRECT),
            (lens("b2", "Cours terminés", D, "metric", [nombre("Cours terminés (15 min)")], requete=FINI_COURS), 12, 6, *DIRECT),
            (lens("b3", "Quiz terminés", D, "metric", [nombre("Quiz terminés (15 min)")], requete=FINI_QUIZ), 12, 6, *DIRECT),
            (lens("b4", "Note moyenne", D, "metric", [mesure("Note moyenne sur 20 (15 min)", "average", "score", 2)],
                  requete=f"{FINI_QUIZ} and score <= 20"), 12, 6, *DIRECT),
            (journal("b5", "Ce que font les étudiants, en direct", D, ["etudiant", "action", "code_cours", "score", "ville"],
                     "etudiant : *"), 48, 16, *DIRECT),
            (lens("b6", "Bilan de chaque étudiant", F, "table", [
                mesure("Quiz passés", "sum", "notes.nombre", 1), mesure("Note moyenne (%)", "average", "notes.moyenne_pct", 2),
                mesure("Progression (%)", "average", "parcours.progression", 2), mesure("Connexions", "sum", "connexions.nombre", 1),
                mesure("Minutes en ligne", "sum", "connexions.minutes", 1)], [termes("Étudiant", "etudiant", 100)]), 48, 14),
            (journal("b7", "Notes aux quiz, une par une", T, ["etudiant", "categorie", "niveau", "score", "score_max", "score_pct"],
                     PASSAGES), 48, 16),
        ], "2000-01-01T00:00:00.000Z", "2030-01-01T00:00:00.000Z", 30000, ("Choisir un étudiant", "etudiant", T))

if __name__ == "__main__":
    chemin = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tableaux_de_bord.ndjson")
    with open(chemin, "w", encoding="utf-8") as f:
        f.writelines(json.dumps(o, ensure_ascii=False) + "\n" for o in objets)
    print(f"{len(objets)} objets écrits dans {chemin}")
