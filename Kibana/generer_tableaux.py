"""Construit tableaux_de_bord.ndjson, le fichier importé dans Kibana.

Écrire les tableaux de bord en code permet de les relire, de les versionner et de les recréer
à l'identique sur une autre machine.  Usage : python Kibana/generer_tableaux.py
"""
import json
import os

objets = []
BLEU, ROUGE = "#257de0", "#dc3c3d"
# Une valeur garde la même couleur sur tous les graphiques
COULEURS = {
    "qualite": {"valide": "#0aac23", "corrigee": "#257de0", "signalee": "#fbb315", "rejetee": "#dc3c3d"},
    "appareil": {"Mobile": "#257de0", "Ordinateur": "#f47230", "Tablette": "#00b894"},
    "famille": {"connexion": "#257de0", "apprentissage": "#f47230", "quiz": "#00b894", "paiement": "#f2a600", "autre": "#ee7fac"},
    "type_cours": {"Vidéo": "#257de0", "PDF": "#f47230", "TP": "#00b894", "Projet": "#f2a600"},
    "ville": {"Dakar": "#257de0", "Thiès": "#f47230", "Saint-Louis": "#00b894"},
}
# Noms lisibles des champs dans les listes de Kibana
LIBELLES = {"@timestamp": "Date", "etudiant": "Étudiant", "action": "Action", "detail": "Détail", "ville": "Ville", "score": "Note",
            "score_max": "Note maximale", "score_pct": "Note (%)", "categorie": "Matière", "niveau": "Niveau"}
# Le code technique reste dans les données ; Kibana affiche la phrase
PHRASES = {
    "qualite": {"valide": "Valide", "corrigee": "Corrigée", "signalee": "Signalée", "rejetee": "Rejetée"},
    "source": {"postgresql": "PostgreSQL (scolarité)", "mysql": "MySQL (cours et notes)", "mongodb": "MongoDB (mobile)",
               "csv": "CSV (RH)", "redis": "Redis (sessions)", "tempsreel": "Temps réel"},
    "famille": {"connexion": "Connexion", "apprentissage": "Cours et vidéos", "quiz": "Quiz", "paiement": "Paiement", "autre": "Autre"},
    "statut": {"VALIDE": "Validé", "REFUSE": "Refusé", "ECHEC": "Échoué", "INCONNU": "Inconnu", "PUBLIE": "Publié",
               "BROUILLON": "Brouillon", "ARCHIVE": "Archivé"},
    "sexe": {"M": "Hommes", "F": "Femmes"},
    "signaux": {"peu_de_connexions": "Se connecte peu", "progression_faible": "Avance lentement", "moyenne_basse": "Moyenne basse"},
    "anomalies": {
        "score_superieur_max": "Note au-dessus du maximum", "tentative_invalide": "Numéro de tentative faux",
        "etudiant_absent_mysql": "Étudiant inconnu de la plateforme", "score_negatif": "Note négative",
        "deconnexion_manquante": "Déconnexion non enregistrée", "dernier_cours_inexistant": "Dernier cours introuvable",
        "version_manquante": "Version de l'app absente", "ip_manquante": "Adresse IP absente", "duree_negative": "Durée négative",
        "etudiant_non_identifie": "Étudiant non identifié", "reduction_hors_limites": "Réduction impossible",
        "identifiant_duplique": "Identifiant en double", "bourse_non_renseignee": "Bourse non renseignée",
        "progression_superieure_100": "Progression au-dessus de 100 %", "ip_invalide": "Adresse IP fausse",
        "statut_manquant": "Statut absent", "statut_inconnu": "Statut inconnu", "montant_negatif": "Paiement négatif",
        "inscription_inexistante": "Paiement sans inscription", "etudiant_inexistant": "Inscription sans étudiant"},
    "corrections": {
        "code_etudiant_harmonise": "Code étudiant", "systeme_harmonise": "Système du téléphone", "ville_harmonise": "Ville",
        "categorie_harmonise": "Matière", "version_harmonise": "Version de l'app", "duree_recalculee": "Durée recalculée",
        "appareil_harmonise": "Appareil", "date_harmonisee": "Format de date", "mode_paiement_harmonise": "Mode de paiement",
        "tranche_harmonise": "Tranche de paiement", "telephone_harmonise": "Téléphone", "sexe_harmonise": "Sexe",
        "type_inscription_harmonise": "Type d'inscription", "region_harmonise": "Région", "departement_harmonise": "Département"},
}


def couleurs(champ):
    return {"assignments": [{"rule": {"type": "matchExactly", "values": [v]}, "touched": True,
                             "color": {"type": "colorCode", "colorCode": c}} for v, c in COULEURS[champ].items()],
            "specialAssignments": [{"rule": {"type": "other"}, "color": {"type": "loop"}, "touched": False}],
            "paletteId": "eui_amsterdam_color_blind", "colorMode": {"type": "categorical"}}


def vue(ident, motif, temps, nom):
    libelles = json.dumps({c: {"customLabel": n} for c, n in LIBELLES.items()}, ensure_ascii=False)
    formats = {c: {"id": "static_lookup", "params": {"lookupEntries": [{"key": k, "value": v} for k, v in t.items()]}}
               for c, t in PHRASES.items()}
    formats["@timestamp"] = {"id": "date", "params": {"pattern": "DD/MM/YYYY HH:mm:ss"}}
    champ_temps = {"timeFieldName": temps} if temps else {}
    objets.append({"type": "index-pattern", "id": ident, "typeMigrationVersion": "8.0.0", "coreMigrationVersion": "8.8.0",
                   "attributes": {"title": motif, "name": nom, **champ_temps, "allowNoIndex": True,
                                  "fieldAttrs": libelles, "fieldFormatMap": json.dumps(formats, ensure_ascii=False)}, "references": []})


def derniere_fois(titre="Heure"):
    return {"label": titre, "customLabel": True, "dataType": "date", "operationType": "max", "isBucketed": False,
            "scale": "ratio", "sourceField": "@timestamp", "params": {"emptyAsNull": True}}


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


def tranches(titre, champ):
    return {"label": titre, "customLabel": True, "dataType": "number", "operationType": "range", "isBucketed": True,
            "scale": "interval", "sourceField": champ,
            "params": {"type": "histogram", "ranges": [{"from": 0, "to": 1000, "label": ""}], "maxBars": 10, "includeEmptyRows": True}}


def temps(titre="Date", intervalle="auto"):
    return {"label": titre, "customLabel": True, "dataType": "date", "operationType": "date_histogram", "isBucketed": True,
            "scale": "interval", "sourceField": "@timestamp",
            "params": {"interval": intervalle, "includeEmptyRows": False, "dropPartials": False}}


def lens(ident, titre, donnees, genre, mesures, axes=(), requete="", teinte=None, icone=None, seuils=None, recents=False):
    """genre : metric, barres, barres_v, courbe, aires, anneau ou table. Le 2e axe découpe par couleur.
    teinte et icone : pour un chiffre. seuils : {colonne: [(couleur, à partir de), ...]} pour une table."""
    colonnes = {f"x{i}": a for i, a in enumerate(axes)} | {f"m{i}": m for i, m in enumerate(mesures)}
    acces_m = [f"m{i}" for i in range(len(mesures))]
    if genre == "metric":
        type_, visu = "lnsMetric", {"layerId": "c1", "layerType": "data", "metricAccessor": "m0"}
        if teinte:
            visu |= {"color": teinte, "icon": icone or "empty", "iconAlign": "right", "titlesTextAlign": "left", "valuesTextAlign": "left"}
    elif genre == "anneau":
        type_, visu = "lnsPie", {"shape": "donut", "layers": [{
            "layerId": "c1", "layerType": "data", "primaryGroups": ["x0"], "metrics": ["m0"],
            "numberDisplay": "percent", "categoryDisplay": "default", "legendDisplay": "default", "nestedLegend": False}]}
        if axes[0]["sourceField"] in COULEURS:
            visu["layers"][0]["colorMapping"] = couleurs(axes[0]["sourceField"])
    elif genre == "table":
        type_, visu = "lnsDatatable", {"layerId": "c1", "layerType": "data", "columns": [
            {"columnId": c, "width": 260} if c == "x0" and axes[0]["sourceField"] == "titre.brut" else {"columnId": c} for c in colonnes]}
        if recents:  # le plus récent en haut
            visu["sorting"] = {"columnId": "m0", "direction": "desc"}
            visu["columns"] = [{"columnId": "m0", "width": 165}] + visu["columns"][:-1]
        for colonne in visu["columns"]:
            if colonne["columnId"] in (seuils or {}):
                paliers = seuils[colonne["columnId"]]
                bornes = [d for _, d in paliers[1:]] + [100]
                colonne |= {"colorMode": "cell", "palette": {"type": "palette", "name": "custom", "params": {
                    "name": "custom", "steps": len(paliers), "reverse": False, "rangeType": "number", "rangeMin": 0, "rangeMax": 100,
                    "progression": "fixed", "continuity": "all",
                    "colorStops": [{"color": c, "stop": d} for c, d in paliers],
                    "stops": [{"color": c, "stop": f} for (c, _), f in zip(paliers, bornes)]}}}
    else:
        forme = {"barres": "bar_horizontal_stacked", "barres_v": "bar_stacked", "courbe": "line", "aires": "area_stacked"}[genre]
        couche = {"layerId": "c1", "layerType": "data", "accessors": acces_m, "xAccessor": "x0", "seriesType": forme,
                  "position": "top", "showGridlines": False}
        if len(axes) > 1:
            couche["splitAccessor"] = "x1"
            if axes[1]["sourceField"] in COULEURS:
                couche["colorMapping"] = couleurs(axes[1]["sourceField"])
        else:
            couche["yConfig"] = [{"forAccessor": m, "color": c} for m, c in zip(acces_m, (BLEU, ROUGE))]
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


def texte(ident, markdown, y, hauteur):
    """Un encart de texte sur toute la largeur."""
    return {"type": "visualization", "panelIndex": ident, "gridData": {"x": 0, "y": y, "w": 48, "h": hauteur, "i": ident},
            "embeddableConfig": {"hidePanelTitles": True, "enhancements": {}, "savedVis": {
                "title": "", "description": "", "type": "markdown", "uiState": {},
                "params": {"markdown": markdown, "fontSize": 12, "openLinksInNewTab": False},
                "data": {"aggs": [], "searchSource": {"query": {"query": "", "language": "kuery"}, "filter": []}}}}}


def tableau(ident, titre, description, panneaux, debut, fin, rafraichir=None, choix=None):
    """choix : (titre, champ, vue de données) d'un menu qui filtre tout le tableau.
    panneaux : liste de (visualisation, largeur sur 48, hauteur[, début, fin]). Placement de gauche à droite."""
    x = y = haut = 0
    sortie, references = [], []
    genres = {o["id"]: o["type"] for o in objets}
    chiffres = {o["id"] for o in objets if o["attributes"].get("visualizationType") == "lnsMetric"}
    liens = " · ".join(f"**{t}**" if i == ident else f"[{t}](#/view/{i})" for i, t in MENU.items())
    bandeau = f"## {titre.split(' - ')[-1]}\n{description}\n\n{liens}"
    sortie.append(texte("menu", bandeau, 0, 6))
    y = 6
    for n, (visu, largeur, hauteur, *periode) in enumerate(panneaux):
        if x + largeur > 48:
            x, y, haut = 0, y + haut, 0
        p = f"p{n}"
        if visu.startswith("#"):  # un titre de partie, pas une visualisation
            sortie.append(texte(p, visu, y, hauteur))
            x, haut = 48, hauteur
            continue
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
            "ignoreParentSettingsJSON": json.dumps({"ignoreFilters": False, "ignoreQuery": False, "ignoreTimerange": True, "ignoreValidations": False}),
            "panelsJSON": json.dumps({"choix": {"type": "optionsListControl", "order": 0, "grow": True, "width": "large", "explicitInput": {
                "id": "choix", "fieldName": champ, "title": nom, "selectedOptions": [], "searchTechnique": "wildcard",
                "sort": {"by": "_key", "direction": "asc"}}}})}
        references.append({"type": "index-pattern", "id": vue_, "name": "controlGroup_choix:optionsListDataView"})
    objets.append({"type": "dashboard", "id": ident, "typeMigrationVersion": "10.2.0", "coreMigrationVersion": "8.8.0",
                   "attributes": attributs, "references": references})


MENU = {"edusmart-directeur": "Directeur", "edusmart-qualite": "Qualité", "edusmart-pilotage": "Pilotage",
        "edusmart-direct": "Temps réel", "edusmart-fiches": "Fiches étudiants", "edusmart-cours": "Cours et quiz",
        "edusmart-sources": "Les 5 sources"}
# Fonds clairs des grands chiffres : le texte reste noir et lisible
CIEL, VERT, AMBRE, ROSE = "#cce3fd", "#d3f2d8", "#fdebc2", "#fbd5d5"
NOTE = [("#fbd5d5", 0), ("#fdebc2", 40), ("#d3f2d8", 50)]
T, D, F = "edusmart-tout", "edusmart-direct", "edusmart-fiches"
vue(T, "edusmart-*", "@timestamp", "EduSmart - toutes les sources")
vue(D, "edusmart-tempsreel-*", "@timestamp", "EduSmart - temps réel")
vue(F, "etudiants-360", "derniere_activite", "EduSmart - fiches étudiants")
# Sans champ de date : le menu du directeur propose tous les étudiants, même absents depuis longtemps
ANNUAIRE = "edusmart-annuaire"
vue(ANNUAIRE, "etudiants-360", None, "EduSmart - annuaire des étudiants")

BATCH = 'not source : "tempsreel"'
tableau("edusmart-qualite", "EduSmart 1 - Qualité des données",
        "Ce que les 5 sources contiennent vraiment : lignes utilisables, signalées ou rejetées, et pourquoi.", [
            (lens("q1", "Lignes reçues", T, "metric", [nombre("Lignes reçues")], requete=BATCH, teinte=CIEL, icone="storage"), 12, 6),
            (lens("q2", "Lignes valides ou corrigées", T, "metric", [nombre("Valides ou corrigées")],
                  requete=f'{BATCH} and qualite : ("valide" or "corrigee")', teinte=VERT, icone="checkInCircleFilled"), 12, 6),
            (lens("q3", "Lignes signalées", T, "metric", [nombre("Signalées, gardées")], requete=f'{BATCH} and qualite : "signalee"', teinte=AMBRE, icone="flag"), 12, 6),
            (lens("q4", "Lignes en quarantaine", T, "metric", [nombre("En quarantaine")], requete=f'{BATCH} and qualite : "rejetee"', teinte=ROSE, icone="alert"), 12, 6),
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
            (lens("p1", "Étudiants", T, "metric", [nombre("Étudiants au fichier")], requete='entite : "etudiants"', teinte=CIEL, icone="users"), 12, 6),
            (lens("p2", "Inscriptions", T, "metric", [nombre("Inscriptions exploitables")], requete=INS, teinte=CIEL, icone="document"), 12, 6),
            (lens("p3", "Encaissements validés", T, "metric", [mesure("FCFA encaissés (statut VALIDE)", "sum", "montant", 1)],
                  requete=f'{PAI} and statut : "VALIDE"', teinte=VERT, icone="currency"), 12, 6),
            (lens("p4", "Score moyen", T, "metric", [mesure("Score moyen aux quiz (%)", "average", "score_pct", 2)],
                  requete='entite : "notes" and not qualite : "rejetee"', teinte=AMBRE, icone="starFilled"), 12, 6),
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
            (lens("d1", "Événements", D, "metric", [nombre("Événements, 15 dernières minutes")], teinte=CIEL, icone="bolt"), 12, 6),
            (lens("d2", "Étudiants actifs", D, "metric", [mesure("Étudiants actifs", "unique_count", "etudiant")], teinte=CIEL, icone="users"), 12, 6),
            (lens("d3", "Paiements réussis", D, "metric", [mesure("FCFA payés", "sum", "montant", 1)],
                  requete='type_evenement : "PAYMENT_SUCCESS"', teinte=VERT, icone="currency"), 12, 6),
            (lens("d4", "Événements avec anomalie", D, "metric", [nombre("Événements signalés")], requete='qualite : "signalee"', teinte=AMBRE, icone="flag"), 12, 6),
            (lens("d5", "Arrivée des événements par famille", D, "aires", [nombre("Événements")],
                  [temps("Heure"), termes("Famille", "famille", 5)]), 48, 14),
            (lens("d6", "Types d'événements", D, "barres", [nombre("Événements")], [termes("Action", "action", 14)]), 24, 14),
            (lens("d7", "Événements par ville", D, "anneau", [nombre("Événements")], [termes("Ville", "ville", 5)]), 24, 14),
            (lens("d8", "Qui est actif en ce moment", D, "table", [nombre("Événements")],
                  [termes("Étudiant", "etudiant", 20), termes("Ville", "ville", 1)]), 24, 14),
            (lens("d9", "Cours ouverts en ce moment", D, "barres", [nombre("Ouvertures")],
                  [termes("Cours", "code_cours", 10)], 'type_evenement : "COURSE_OPENED"'), 24, 14),
        ], "now-15m", "now", 5000)

tableau("edusmart-fiches", "EduSmart 4 - Fiches étudiants",
        "Une fiche par étudiant LMS. Les signaux invitent à regarder un dossier, ils ne jugent pas l'étudiant.", [
            (lens("f1", "Fiches", F, "metric", [nombre("Fiches étudiants")], teinte=CIEL, icone="users"), 16, 6),
            (lens("f2", "Présents dans plusieurs sources", F, "metric", [nombre("Présents dans 2 sources ou plus")],
                  requete="nb_sources >= 2", teinte=VERT, icone="link"), 16, 6),
            (lens("f3", "Dossiers à regarder", F, "metric", [nombre("Au moins 2 signaux")], requete="a_examiner : true", teinte=AMBRE, icone="flag"), 16, 6),
            (lens("f4", "Signaux", F, "barres", [nombre("Étudiants")], [termes("Signal", "signaux")]), 24, 14),
            (lens("f5", "Dossiers à regarder en premier", F, "table", [
                mesure("Nombre de signaux", "max", "nb_signaux", 1), mesure("Score moyen (%)", "average", "notes.moyenne_pct", 2),
                mesure("Progression (%)", "average", "parcours.progression", 2), mesure("Minutes de connexion", "sum", "connexions.minutes", 1)],
                [termes("Étudiant", "etudiant", 50)], "a_examiner : true", seuils={"m1": NOTE}), 24, 14),
        ], "2020-01-01T00:00:00.000Z", "2030-01-01T00:00:00.000Z")

COURS, QUIZ = 'entite : "cours" and not qualite : "rejetee"', 'entite : "quiz" and not qualite : "rejetee"'
PASSAGES = 'entite : "notes" and not qualite : "rejetee"'
SESSIONS = 'source : "redis" and entite : "sessions" and statut : "ONLINE" and not qualite : "rejetee"'
CONNEXIONS = 'entite : "temps_connexion" and not qualite : "rejetee"'
tableau("edusmart-cours", "EduSmart 5 - Cours, quiz et connexions",
        "Le catalogue de cours, les passages de quiz et les étudiants qui se connectent à la plateforme.", [
            (lens("c1", "Cours", T, "metric", [nombre("Cours au catalogue")], requete=COURS, teinte=CIEL, icone="document"), 12, 6),
            (lens("c2", "Quiz", T, "metric", [nombre("Quiz au catalogue")], requete=QUIZ, teinte=CIEL, icone="editorComment"), 12, 6),
            (lens("c3", "Passages de quiz", T, "metric", [nombre("Passages de quiz exploitables")], requete=PASSAGES, teinte=VERT, icone="checkInCircleFilled"), 12, 6),
            (lens("c4", "Sessions ouvertes", T, "metric", [nombre("Sessions ouvertes (export Redis)")], requete=SESSIONS, teinte=AMBRE, icone="online"), 12, 6),
            (lens("c5", "Cours par catégorie et par type", T, "barres", [nombre("Cours")],
                  [termes("Catégorie", "categorie"), termes("Type", "type_cours", 6)], COURS), 24, 14),
            (lens("c6", "Quiz réussis (50 % ou plus) et échoués par matière", T, "barres", [
                # La colonne « valide » de la source contredit souvent la note : on se fie à la note.
                filtrer(nombre("Réussis"), "score_pct >= 50"), filtrer(nombre("Échoués"), "score_pct < 50")],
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

TOUT = ("2000-01-01T00:00:00.000Z", "2030-01-01T00:00:00.000Z")


def chiffre(ident, titre, action, teinte, icone):
    return lens(ident, titre, D, "metric", [nombre(titre)], requete=f'action : "{action}"', teinte=teinte, icone=icone), 12, 5


def qui(ident, titre, action, precision=None):
    """Les étudiants qui viennent de faire cette action, le plus récent en premier."""
    axes = [termes("Étudiant", "etudiant", 50)] + ([termes(precision, "detail", 1)] if precision else [termes("Ville", "ville", 1)])
    return lens(ident, titre, D, "table", [derniere_fois()], axes, f'action : "{action}"', recents=True), 16, 11


tableau("edusmart-directeur", "EduSmart 0 - Vue du directeur",
        "Qui fait quoi dans l'école, sur les 15 dernières minutes. Le menu du haut suit un seul étudiant.", [
            chiffre("b1", "Se sont connectés", "S'est connecté", CIEL, "users"),
            chiffre("b2", "Repartis sans rien faire", "Est reparti sans rien faire", AMBRE, "flag"),
            chiffre("b3", "Quiz terminés", "A terminé un quiz", VERT, "document"),
            chiffre("b4", "Devoirs rendus", "A rendu un devoir", VERT, "document"),
            chiffre("b12", "Cours terminés", "A terminé un cours", VERT, "checkInCircleFilled"),
            chiffre("b13", "Modules commencés", "A commencé un module", CIEL, "play"),
            chiffre("b14", "Modules terminés", "A terminé un module", VERT, "checkInCircleFilled"),
            chiffre("b15", "Paiements réussis", "A payé", VERT, "currency"),
            qui("e1", "Viennent de se connecter", "S'est connecté"),
            qui("e2", "Repartis sans rien faire", "Est reparti sans rien faire"),
            qui("e3", "Ont payé", "A payé", "Montant"),
            qui("e4", "Ont terminé un quiz", "A terminé un quiz", "Résultat"),
            qui("e5", "Ont rendu un devoir", "A rendu un devoir", "Devoir"),
            qui("e6", "Ont terminé un cours", "A terminé un cours", "Cours"),
            qui("e7", "Ont commencé un module", "A commencé un module", "Module"),
            qui("e8", "Ont terminé un module", "A terminé un module", "Module"),
            qui("e9", "Paiements échoués", "Paiement échoué", "Montant"),
            (journal("b5", "Tout ce qui se passe, action par action", D, ["etudiant", "action", "detail", "ville"], "etudiant : *"), 48, 14),
            (lens("b6", "Bilan de chaque étudiant depuis le début", F, "table", [
                mesure("Quiz passés", "sum", "notes.nombre", 1), mesure("Note moyenne (%)", "average", "notes.moyenne_pct", 2),
                mesure("Progression (%)", "average", "parcours.progression", 2), mesure("Connexions", "sum", "connexions.nombre", 1),
                mesure("Minutes en ligne", "sum", "connexions.minutes", 1)], [termes("Étudiant", "etudiant", 100)],
                seuils={"m1": NOTE}), 48, 14, *TOUT),
            (journal("b7", "Toutes les notes aux quiz", T, ["etudiant", "categorie", "niveau", "score", "score_max", "score_pct"],
                     PASSAGES), 48, 14, *TOUT),
        ], "now-15m", "now", 10000, ("Choisir un étudiant", "etudiant", ANNUAIRE))

def source(base, entite):
    return f'source : "{base}" and entite : "{entite}" and not qualite : "rejetee"'


def compte(ident, titre, requete, teinte, icone):
    return lens(ident, titre, T, "metric", [nombre(titre)], requete=requete, teinte=teinte, icone=icone), 16, 5


tableau("edusmart-sources", "EduSmart 6 - Les 5 sources",
        "Ce que contient chaque source, expliqué simplement. Les lignes rejetées ne sont pas comptées.", [
            ("### 1. PostgreSQL, la scolarité\nQui est inscrit, dans quelle filière, et qui a payé.", 48, 4),
            compte("s1", "Étudiants au fichier", source("postgresql", "etudiants"), CIEL, "users"),
            compte("s2", "Inscriptions", source("postgresql", "inscriptions"), CIEL, "document"),
            compte("s3", "Paiements", source("postgresql", "paiements"), VERT, "currency"),
            (lens("s4", "Hommes et femmes", T, "anneau", [nombre("Étudiants")], [termes("Sexe", "sexe", 2)], source("postgresql", "etudiants")), 16, 11),
            ("p5", 16, 11),
            (lens("s5", "Que deviennent les paiements ?", T, "barres", [nombre("Paiements")], [termes("Statut", "statut", 6)], source("postgresql", "paiements")), 16, 11),

            ("### 2. MySQL, la plateforme de cours\nLes cours, les quiz, les notes et le temps passé en ligne.", 48, 4),
            compte("s6", "Cours", COURS, CIEL, "document"),
            compte("s7", "Quiz", QUIZ, CIEL, "document"),
            compte("s8", "Notes", PASSAGES, VERT, "starFilled"),
            ("c5", 24, 12),
            ("c6", 24, 12),

            ("### 3. Fichiers CSV, les ressources humaines\nLes enseignants, leurs salaires et leurs absences.", 48, 4),
            compte("s9", "Enseignants", source("csv", "enseignants"), CIEL, "users"),
            compte("s10", "Bulletins de salaire", source("csv", "salaires"), VERT, "currency"),
            compte("s11", "Absences", source("csv", "absences"), AMBRE, "flag"),
            (lens("s12", "Enseignants par grade", T, "barres", [nombre("Enseignants")], [termes("Grade", "grade", 8)], source("csv", "enseignants")), 24, 12),
            (lens("s13", "Absences justifiées ou non, par année", T, "barres_v", [
                filtrer(nombre("Justifiées"), "justifiee : true"), filtrer(nombre("Non justifiées"), "justifiee : false")],
                [temps("Année", "1y")], source("csv", "absences")), 24, 12, "2015-01-01T00:00:00.000Z", "2027-01-01T00:00:00.000Z"),

            ("### 4. MongoDB, l'application mobile\nChaque geste de l'étudiant sur son téléphone.", 48, 4),
            (lens("s14", "Ce que font les étudiants sur mobile", T, "barres", [nombre("Actions")], [termes("Action", "action", 14)], source("mongodb", "events")), 32, 14),
            (lens("s15", "D'où se connectent-ils ?", T, "anneau", [nombre("Actions")], [termes("Ville", "ville", 5)], source("mongodb", "events")), 16, 14),

            ("### 5. Redis, la mémoire du direct\nQui est en ligne, les meilleurs aux quiz et les messages reçus, au moment de l'export.", 48, 4),
            compte("s16", "Étudiants en ligne", SESSIONS, CIEL, "online"),
            compte("s17", "Scores au classement", source("redis", "classements"), VERT, "starFilled"),
            compte("s18", "Étudiants avec des messages", source("redis", "notifications"), CIEL, "email"),
            (lens("s19", "Les meilleurs aux quiz", T, "table", [mesure("Meilleure note (%)", "max", "score_pct", 1)],
                  [termes("Étudiant", "etudiant", 20)], source("redis", "classements")), 16, 12),
            (lens("s20", "Messages envoyés", T, "barres", [nombre("Étudiants")], [termes("Message", "messages", 6)], source("redis", "notifications")), 16, 12),
            ("c8", 16, 12),
        ], "1950-01-01T00:00:00.000Z", "2050-01-01T00:00:00.000Z")

if __name__ == "__main__":
    chemin = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tableaux_de_bord.ndjson")
    with open(chemin, "w", encoding="utf-8") as f:
        f.writelines(json.dumps(o, ensure_ascii=False) + "\n" for o in objets)
    print(f"{len(objets)} objets écrits dans {chemin}")
