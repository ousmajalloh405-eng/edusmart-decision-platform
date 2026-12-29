# encoding: utf-8
# Règles de nettoyage EduSmart, exécutées par le filtre « ruby » de Logstash.
#
# Entrée : { source, entite, id, ctrl: [...], data: { valeurs brutes } }
# Sortie : un document propre, avec toujours :
#   qualite      valide | corrigee | signalee | rejetee
#   corrections  formats harmonisés sans perte de sens (« OM » devient « Orange Money »)
#   anomalies    problèmes constatés
# Rien n'est supprimé : un document rejeté part dans l'index de quarantaine avec ses valeurs brutes.
require "time"
require "json"
require "ipaddr"
require "digest"

# Une anomalie bloquante rend la ligne inutilisable dans les calculs.
BLOQUANTES = %w[
  etudiant_inexistant inscription_inexistante montant_negatif montant_nul montant_aberrant
  score_negatif score_superieur_max quiz_inexistant progression_negative progression_superieure_100
  enseignant_doublon salaire_doublon enseignant_inexistant evenement_doublon date_illisible json_invalide
].freeze

SEXES = { "m" => "M", "homme" => "M", "masculin" => "M", "garçon" => "M", "h" => "M", "1" => "M",
          "f" => "F", "femme" => "F", "féminin" => "F", "fille" => "F", "0" => "F" }.freeze
MODES = { "om" => "Orange Money", "orange money" => "Orange Money", "wave" => "Wave", "espèces" => "Espèces",
          "chèque" => "Chèque", "virement" => "Virement", "banque" => "Virement",
          "bank transfer" => "Virement", "free money" => "Free Money", "carte bancaire" => "Carte bancaire" }.freeze
TRANCHES = { "1" => 1, "1ere" => 1, "1ère" => 1, "tranche 1" => 1, "2" => 2, "2eme" => 2, "2ème" => 2,
             "3" => 3, "3eme" => 3, "3ème" => 3 }.freeze
APPAREILS = { "mobile" => "Mobile", "téléphone" => "Mobile", "android" => "Mobile", "iphone" => "Mobile",
              "tablette" => "Tablette", "tablet" => "Tablette", "ipad" => "Tablette",
              "pc" => "Ordinateur", "ordinateur" => "Ordinateur", "desktop" => "Ordinateur" }.freeze
FILIERES = { "ia" => "Intelligence Artificielle", "ingénierie ia" => "Intelligence Artificielle",
             "ia advanced" => "Intelligence Artificielle" }.freeze
CATEGORIES = { "data" => "Data", "data science" => "Data", "sécurité" => "Sécurité" }.freeze
DEPARTEMENTS = { "data" => "Data", "développement data" => "Data", "data engineering" => "Data",
                 "dev web" => "Développement Web", "réseaux & télécoms" => "Réseaux et Télécoms",
                 "ia" => "Intelligence Artificielle", "cyber" => "Cybersécurité",
                 "fm gene" => "Formation Générale", "cloud" => "Cloud Computing" }.freeze
VILLES = { "dakar" => "Dakar", "dakarr" => "Dakar", "thiès" => "Thiès", "thies" => "Thiès",
           "st-louis" => "Saint-Louis", "saint-louis" => "Saint-Louis" }.freeze
SYSTEMES = { "android" => "Android", "ios" => "iOS" }.freeze
OUI_NON = { "oui" => true, "yes" => true, "1" => true, "true" => true,
            "non" => false, "no" => false, "0" => false, "false" => false }.freeze
FAMILLES = { "LOGIN" => "connexion", "LOGOUT" => "connexion", "QUIZ" => "quiz", "PAYMENT" => "paiement",
             "COURSE" => "apprentissage", "VIDEO" => "apprentissage", "RESOURCE" => "apprentissage",
             "MODULE" => "apprentissage", "ASSIGNMENT" => "apprentissage" }.freeze
# Le même événement, dit avec les mots du directeur
ACTIONS = { "LOGIN" => "S'est connecté", "LOGOUT" => "S'est déconnecté", "COURSE_OPENED" => "A ouvert un cours",
            "COURSE_COMPLETED" => "A terminé un cours", "VIDEO_STARTED" => "A commencé une vidéo",
            "VIDEO_FINISHED" => "A terminé une vidéo", "QUIZ_STARTED" => "A commencé un quiz",
            "QUIZ_SUBMITTED" => "A terminé un quiz", "PAYMENT_STARTED" => "A commencé un paiement",
            "PAYMENT_SUCCESS" => "A payé", "PAYMENT_FAILED" => "Paiement échoué",
            "RESOURCE_DOWNLOADED" => "A téléchargé un document", "SEARCH" => "A fait une recherche",
            "MODULE_STARTED" => "A commencé un module", "MODULE_COMPLETED" => "A terminé un module",
            "ASSIGNMENT_SUBMITTED" => "A rendu un devoir", "PROFILE_UPDATED" => "A modifié son profil" }.freeze
SANS_ACTIVITE = "Est reparti sans rien faire".freeze

def register(params)
  @reference = Time.parse("#{params['date_reference'] || '2026-07-31'} 23:59:59 UTC")
  @montant_max = (params["montant_max"] || 1_850_000).to_f # coût de la filière la plus chère
end

# --- Outils -----------------------------------------------------------------------------------

def anomalies
  Thread.current[:anomalies]
end

def corrections
  Thread.current[:corrections]
end

def vide?(v)
  v.nil? || v.to_s.strip.empty? || v.to_s.strip.downcase == "nan"
end

def texte(v)
  vide?(v) ? nil : v.to_s.strip.gsub(/\s+/, " ")
end

def nombre(v)
  vide?(v) ? nil : Float(v.to_s)
rescue ArgumentError
  nil
end

def entier(v)
  n = nombre(v)
  n && n.to_i
end

# Harmonise une valeur selon une table ; note la correction seulement si le texte a changé.
def harmoniser(table, valeur, nom)
  return nil if vide?(valeur)
  propre = table[texte(valeur).downcase] || texte(valeur)
  corrections << "#{nom}_harmonise" if propre.to_s != valeur.to_s
  propre
end

def oui_non(valeur)
  OUI_NON[texte(valeur).to_s.downcase]
end

# Accepte ISO, JJ/MM/AAAA, JJ-MM-AAAA, MM-JJ-AAAA (si le jour dépasse 12) et les secondes Unix.
def lire_date(v)
  t = texte(v)
  return nil if t.nil?
  if t =~ /\A\d{9,11}\z/
    corrections << "date_harmonisee"
    return Time.at(t.to_i).utc
  end
  if (m = t.match(%r{\A(\d{2})[/-](\d{2})[/-](\d{4})(?:[ T](\d{2}):(\d{2}):(\d{2}))?\z}))
    jour, mois = m[1].to_i, m[2].to_i
    jour, mois = mois, jour if mois > 12
    corrections << "date_harmonisee"
    raise ArgumentError unless Date.valid_date?(m[3].to_i, mois, jour)
    return Time.utc(m[3].to_i, mois, jour, m[4].to_i, m[5].to_i, m[6].to_i)
  end
  t = t.sub(" ", "T")
  t += "T00:00:00" unless t.include?("T")
  t += "Z" unless t =~ /(Z|[+-]\d{2}:?\d{2})\z/ # le Sénégal est à l'heure UTC
  Time.iso8601(t).utc
rescue ArgumentError
  anomalies << "date_illisible"
  nil
end

def telephone(v)
  return (anomalies << "telephone_manquant"; nil) if vide?(v)
  chiffres = v.to_s.gsub("(0)", "").gsub(/\D/, "").sub(/\A00/, "")
  propre = case chiffres
           when /\A221(7\d{8})\z/, /\A(7\d{8})\z/ then "+221#{Regexp.last_match(1)}"
           when /\A33([1-9]\d{8})\z/, /\A0([1-9]\d{8})\z/ then "+33#{Regexp.last_match(1)}"
           end
  return (anomalies << "telephone_invalide"; nil) if propre.nil?
  corrections << "telephone_harmonise" if propre != v.to_s
  propre
end

def adresse_ip(v)
  return (anomalies << "ip_manquante"; nil) if vide?(v)
  IPAddr.new(v.to_s.strip)
  v.to_s.strip
rescue IPAddr::Error
  anomalies << "ip_invalide"
  nil
end

# LMS-00154 et LMS-000154 sont le même étudiant : on garde 6 chiffres partout.
def code_lms(v)
  return (anomalies << "etudiant_non_identifie"; nil) if vide?(v)
  m = v.to_s.strip.match(/\ALMS-(\d+)\z/)
  return (anomalies << "code_etudiant_invalide"; texte(v)) if m.nil?
  propre = format("LMS-%06d", m[1].to_i)
  corrections << "code_etudiant_harmonise" if propre != v
  propre
end

def controler_futur(date, code)
  anomalies << code if date && date > @reference
end

# --- Règles par entité ------------------------------------------------------------------------
# Chaque méthode rend [champs propres, date de l'événement].

def e_filieres(d)
  duree = entier(d["duree_mois"])
  anomalies << "duree_aberrante" if duree && duree > 60
  [{ "code_filiere" => d["code_filiere"], "filiere" => harmoniser(FILIERES, d["nom_filiere"], "filiere"),
     "departement" => texte(d["departement"]), "niveau" => d["niveau"], "statut" => d["statut"],
     "duree_mois" => duree, "cout_total" => nombre(d["cout_total"]) }, nil]
end

def e_classes(d)
  annee = texte(d["annee_academique"]).to_s.tr("/", "-")
  corrections << "annee_harmonisee" if annee != d["annee_academique"]
  salle = texte(d["salle"]).to_s.sub(/\ASalle\s*/i, "").delete("-")
  corrections << "salle_harmonisee" if salle != d["salle"]
  [{ "code_classe" => d["code_classe"], "nom_classe" => d["nom_classe"], "annee_academique" => annee,
     "salle" => salle, "capacite" => entier(d["capacite"]), "responsable" => texte(d["responsable"]),
     "filiere" => harmoniser(FILIERES, d["nom_filiere"], "filiere") }, nil]
end

def e_etudiants(d)
  naissance = lire_date(d["date_naissance"])
  # Une plateforme de formation : né dans le futur ou moins de 15 ans signale une erreur de saisie.
  if naissance && naissance > @reference - (15 * 365.25 * 86_400)
    anomalies << "date_naissance_invalide"
    naissance = nil
  end
  anomalies << "sexe_manquant" if vide?(d["sexe"])
  region = texte(d["region"])
  if region && region != region.sub(/\A./) { |c| c.upcase }
    region = region.sub(/\A./) { |c| c.upcase }
    corrections << "region_harmonise"
  end
  creation = lire_date(d["date_creation"])
  [{ "matricule" => d["matricule"], "nom" => texte(d["nom"]), "prenom" => texte(d["prenom"]),
     "sexe" => harmoniser(SEXES, d["sexe"], "sexe"), "telephone" => telephone(d["telephone"]),
     "email" => texte(d["email"]).to_s.downcase, "adresse" => texte(d["adresse"]), "ville" => texte(d["ville"]),
     "region" => region, "pays" => d["pays"], "date_naissance" => naissance && naissance.strftime("%Y-%m-%d"),
     "age" => naissance && ((@reference - naissance) / (365.25 * 86_400)).floor }, creation]
end

def e_inscriptions(d)
  quand = lire_date(d["date_inscription"])
  controler_futur(quand, "date_future")
  reduction = nombre(d["reduction"])
  if reduction && !reduction.between?(0, 100)
    anomalies << "reduction_hors_limites"
    reduction = nil
  end
  type = texte(d["type_inscription"])
  if type.nil?
    anomalies << "type_inscription_manquant"
  else
    propre = type.downcase.start_with?("r") ? "Réinscription" : "Nouvelle"
    corrections << "type_inscription_harmonise" if propre != d["type_inscription"]
    type = propre
  end
  anomalies << "statut_inconnu" if d["statut"] == "UNKNOWN"
  anomalies << "bourse_non_renseignee" if d["bourse"].nil?
  [{ "id_etudiant" => d["id_etudiant"], "code_classe" => d["code_classe"], "annee_academique" => d["annee_academique"].to_s.tr("/", "-"),
     "filiere" => harmoniser(FILIERES, d["nom_filiere"], "filiere"), "niveau" => d["niveau"], "region" => texte(d["region"]).to_s.sub(/\Ak/, "K"),
     "statut" => d["statut"] == "UNKNOWN" ? "INCONNU" : d["statut"], "type_inscription" => type,
     "bourse" => d["bourse"], "reduction" => reduction }, quand]
end

def e_paiements(d)
  montant = nombre(d["montant"])
  anomalies << "montant_negatif" if montant && montant < 0
  anomalies << "montant_nul" if montant && montant.zero?
  anomalies << "montant_aberrant" if montant && montant > @montant_max
  anomalies << "statut_manquant" if vide?(d["statut"])
  [{ "id_inscription" => d["id_inscription"], "id_etudiant" => d["id_etudiant"], "reference" => d["reference"],
     "filiere" => harmoniser(FILIERES, d["nom_filiere"], "filiere"), "code_classe" => d["code_classe"],
     "montant" => montant, "mode_paiement" => harmoniser(MODES, d["mode_paiement"], "mode_paiement"),
     "statut" => texte(d["statut"]) || "INCONNU", "tranche" => harmoniser(TRANCHES, d["tranche"], "tranche") },
   lire_date(d["date_paiement"])]
end

def e_modules(d)
  [{ "code_module" => d["code_module"], "nom_module" => texte(d["nom_module"]), "niveau" => d["niveau"],
     "categorie" => harmoniser(CATEGORIES, d["categorie"], "categorie"), "duree_heures" => entier(d["duree_heures"]),
     "actif" => oui_non(d["actif"]) }, nil]
end

def e_cours(d)
  [{ "id_module" => d["id_module"], "titre" => texte(d["titre"]), "ordre" => entier(d["ordre"]),
     "duree_minutes" => entier(d["duree_minutes"]), "type_cours" => d["type_cours"], "statut" => d["statut"],
     "categorie" => harmoniser(CATEGORIES, d["categorie"], "categorie") }, nil]
end

def e_quiz(d)
  duree = entier(d["duree_minutes"])
  if duree && !duree.between?(1, 180)
    anomalies << (duree < 1 ? "duree_negative_ou_nulle" : "duree_aberrante")
    duree = nil
  end
  [{ "id_cours" => d["id_cours"], "titre" => texte(d["titre"]), "nb_questions" => entier(d["nb_questions"]),
     "score_max" => nombre(d["score_max"]), "duree_minutes" => duree }, nil]
end

def controler_score(score, maximum)
  anomalies << "score_negatif" if score && score < 0
  anomalies << "score_superieur_max" if score && maximum && score > maximum
  score && maximum && maximum > 0 ? (100.0 * score / maximum).round(2) : nil
end

def e_notes(d)
  score, maximum = nombre(d["score"]), nombre(d["score_max"])
  anomalies << "quiz_inexistant" if maximum.nil?
  tentative = entier(d["tentative"])
  if tentative && tentative < 1
    anomalies << "tentative_invalide"
    tentative = nil
  end
  [{ "etudiant" => code_lms(d["student_code"]), "id_quiz" => d["id_quiz"], "score" => score, "score_max" => maximum,
     "score_pct" => controler_score(score, maximum), "tentative" => tentative, "valide" => oui_non(d["valide"]),
     "categorie" => harmoniser(CATEGORIES, d["categorie"], "categorie"), "niveau" => d["niveau"] }, lire_date(d["date_passage"])]
end

def controler_progression(valeur)
  n = nombre(valeur)
  anomalies << "progression_negative" if n && n < 0
  anomalies << "progression_superieure_100" if n && n > 100
  n
end

def e_progression(d)
  if d.key?("module") # Redis : progression du moment
    return [{ "etudiant" => code_lms(d["student_code"]), "id_module" => d["module"], "id_cours" => d["course"],
              "progression" => controler_progression(d["progress"]) }, lire_date(d["last_update"])]
  end
  [{ "etudiant" => code_lms(d["student_code"]), "id_module" => d["id_module"], "progression" => controler_progression(d["pourcentage"]),
     "categorie" => harmoniser(CATEGORIES, d["categorie"], "categorie") }, lire_date(d["date_maj"])]
end

def e_temps_connexion(d)
  debut, fin = lire_date(d["date_connexion"]), lire_date(d["date_deconnexion"])
  duree = entier(d["duree_minutes"])
  if fin.nil?
    anomalies << "deconnexion_manquante"
    if duree && duree < 0
      anomalies << "duree_negative"
      duree = nil
    end
  elsif debut
    # Les deux dates sont plus fiables que la durée saisie : on la recalcule.
    calculee = ((fin - debut) / 60).round
    corrections << "duree_recalculee" if calculee != duree
    duree = calculee
  end
  [{ "etudiant" => code_lms(d["student_code"]), "duree_minutes" => duree,
     "appareil" => harmoniser(APPAREILS, d["appareil"], "appareil"), "navigateur" => d["navigateur"],
     "ip" => adresse_ip(d["adresse_ip"]) }, debut]
end

def e_enseignants(d)
  anomalies << "grade_manquant" if vide?(d["grade"])
  anomalies << "email_manquant" if vide?(d["email"])
  [{ "enseignant" => d["teacher_code"], "nom" => texte(d["nom"]), "prenom" => texte(d["prenom"]),
     "sexe" => harmoniser(SEXES, d["sexe"], "sexe"), "telephone" => telephone(d["telephone"]),
     "email" => texte(d["email"]), "specialite" => texte(d["specialite"]), "grade" => texte(d["grade"]),
     "statut" => d["statut"] }, lire_date(d["date_embauche"])]
end

def e_departements(d)
  anomalies << "budget_manquant" if vide?(d["budget_annuel"])
  anomalies << "batiment_manquant" if vide?(d["batiment"])
  batiment = texte(d["batiment"]) && texte(d["batiment"]).sub(/\ABat(\.|iment)\s/, "Bâtiment ")
  corrections << "batiment_harmonise" if batiment != texte(d["batiment"])
  [{ "departement" => harmoniser(DEPARTEMENTS, d["nom_departement"], "departement"), "enseignant" => d["responsable"],
     "budget_annuel" => nombre(d["budget_annuel"]), "batiment" => batiment }, nil]
end

MOIS = %w[janvier février mars avril mai juin juillet août septembre octobre novembre décembre].freeze

def e_salaires(d)
  base, primes, retenues, net = %w[salaire_base primes retenues salaire_net].map { |c| nombre(d[c]) }
  if [base, primes, retenues, net].all? && (base + primes - retenues - net).abs > 0.02
    anomalies << "salaire_net_incoherent"
  end
  anomalies << "mode_paiement_manquant" if vide?(d["mode_paiement"])
  mois = MOIS.index(texte(d["mois"]).to_s.downcase)
  [{ "enseignant" => d["teacher_code"], "salaire_base" => base, "primes" => primes, "retenues" => retenues,
     "salaire_net" => net, "mode_paiement" => harmoniser(MODES, d["mode_paiement"], "mode_paiement") },
   mois && Time.utc(d["annee"].to_i, mois + 1, 1)]
end

def e_absences(d)
  # Le fichier livré nomme « annee » la colonne qui contient en réalité la date d'absence.
  [{ "enseignant" => d["teacher_code"], "motif" => texte(d["motif"]), "duree_heures" => entier(d["duree_heures"]),
     "justifiee" => oui_non(d["justifiee"]), "remplace" => oui_non(d["remplace"]) },
   lire_date(d["date_absence"] || d["annee"])]
end

# Ce que l'action concerne, en une phrase courte
def detail(type, d, score, montant)
  return "Module n° #{d['module_code'].delete('^0-9').to_i}" if type.start_with?("MODULE") && d["module_code"].is_a?(String)
  cours = d["course_code"]
  return "Note : #{score.to_i} / 20" if score && score.between?(0, 20)
  return "Cours #{cours.sub('COURSE-', 'n° ')}" if cours.is_a?(String) && !cours.empty?
  return "#{montant.to_i.to_s.gsub(/(\d)(?=(\d{3})+$)/, '\\1 ')} FCFA" if montant && montant > 0
  "-"
end

def e_events(d)
  version = texte(d["app_version"])
  if version.nil?
    anomalies << "version_manquante"
  elsif version =~ /\Av?(\d+\.\d+)(\.\d+)?(-.+)?\z/
    propre = "#{Regexp.last_match(1)}#{Regexp.last_match(2) || '.0'}#{Regexp.last_match(3)}"
    corrections << "version_harmonise" if propre != version
    version = propre
  end
  duree = entier(d["duration_seconds"])
  if duree && duree < 0
    anomalies << "duree_negative"
    duree = nil
  end
  meta = d["metadata"].is_a?(Hash) ? d["metadata"] : {}
  type = d["event_type"].to_s.upcase
  anomalies << "type_evenement_manquant" if type.empty?
  score = nombre(meta["score"] || d["score"])
  montant = nombre(meta["amount_cfa"])
  [{ "etudiant" => code_lms(d["student_code"]), "type_evenement" => type, "action" => ACTIONS[type] || type,
     "detail" => detail(type, d, score, montant),
     "famille" => FAMILLES[type.split("_").first] || "autre",
     "session_id" => d["session_id"], "code_module" => d["module_code"], "code_cours" => d["course_code"],
     "code_quiz" => d["quiz_code"], "appareil" => d["device"], "systeme" => harmoniser(SYSTEMES, d["operating_system"], "systeme"),
     "version_app" => version, "ip" => adresse_ip(d["ip_address"]), "ville" => harmoniser(VILLES, d["city"], "ville"),
     "pays" => d["country"], "duree_secondes" => duree, "succes" => d["success"],
     "score" => score, "score_pct" => type == "QUIZ_SUBMITTED" ? controler_score(score, 20.0) : nil,
     "montant" => montant, "mode_paiement" => harmoniser(MODES, meta["payment_provider"], "mode_paiement"),
     "code_erreur" => meta["error_code"], "reseau" => meta["network"] }, lire_date(d["timestamp"])]
end

def e_events_doublons(d)
  e_events(d)
end

def e_sessions(d)
  debut, derniere = lire_date(d["login_time"]), lire_date(d["last_activity"])
  if debut && derniere
    anomalies << "session_expiree_presente" if derniere - debut > 3600
    anomalies << "aucune_activite_recente" if d["status"] == "ONLINE" && (derniere - debut).abs < 1
  end
  [{ "etudiant" => code_lms(d["student_code"]), "statut" => d["status"], "ttl_secondes" => entier(d["ttl"]),
     "appareil" => harmoniser(APPAREILS, d["device"], "appareil"), "ip" => adresse_ip(d["ip"]) }, debut]
end

def e_derniers_cours(d)
  [{ "etudiant" => code_lms(d["student_code"]), "id_cours" => d["course"] }, nil]
end

def e_classements(d)
  score, maximum = nombre(d["score"]), nombre(d["score_max"])
  [{ "etudiant" => code_lms(d["student_code"]), "id_quiz" => d["quiz"], "score" => score, "score_max" => maximum,
     "score_pct" => controler_score(score, maximum), "rang" => entier(d["rang"]) }, nil]
end

def e_notifications(d)
  [{ "etudiant" => code_lms(d["student_code"]), "messages" => d["messages"], "nb_messages" => d["nb_messages"],
     "nb_repetes" => d["nb_repetes"] }, nil]
end

def e_compteurs(d)
  [d.reject { |cle, _| cle == "_id" }, nil]
end

# --- Assemblage -------------------------------------------------------------------------------

ENTITES = %w[filieres classes etudiants inscriptions paiements modules cours quiz notes progression temps_connexion
             enseignants departements salaires absences events events_doublons sessions derniers_cours classements
             notifications compteurs].freeze

def traiter(source, entite, ctrl, data)
  # Logstash traite plusieurs documents en parallèle : chaque fil d'exécution a ses propres listes.
  Thread.current[:corrections] = []
  Thread.current[:anomalies] = Array(ctrl).dup
  propre, quand = ENTITES.include?(entite) && data.is_a?(Hash) ? send("e_#{entite}", data) : [{}, nil]
  anomalies << "json_invalide" if propre.empty?
  anomalies.uniq!
  corrections.uniq!
  qualite = if (anomalies & BLOQUANTES).any? then "rejetee"
            elsif anomalies.any? then "signalee"
            elsif corrections.any? then "corrigee"
            else "valide"
            end
  propre = propre.reject { |_, v| v.nil? || v == "" }
  propre.merge!("source" => source, "entite" => entite, "qualite" => qualite, "anomalies" => anomalies,
                "nb_anomalies" => anomalies.size, "corrections" => corrections)
  propre["date_evenement"] = quand.strftime("%Y-%m-%dT%H:%M:%S.%LZ") if quand
  [propre, qualite]
end

# Compte les actions de chaque session en cours, pour repérer un étudiant qui se connecte puis repart
# sans rien faire. Le pipeline temps réel a un seul fil d'exécution : l'ordre des événements est gardé.
def suivre_session(propre)
  @sessions ||= {}
  session = propre["session_id"]
  return if session.nil?
  case propre["type_evenement"]
  when "LOGIN"
    @sessions.shift if @sessions.size >= 10_000 # sessions jamais fermées : la plus ancienne sort
    @sessions[session] = 0
  when "LOGOUT"
    propre["action"] = SANS_ACTIVITE if @sessions.delete(session) == 0
  else
    @sessions[session] += 1 if @sessions.key?(session)
  end
end

def filter(event)
  source, entite, ctrl, data = %w[source entite ctrl data].map { |c| event.get(c) }
  identifiant = event.get("id")
  if source.nil? && event.get("event_type") # flux temps réel envoyé par Filebeat : l'événement est à la racine
    source, entite, ctrl = "tempsreel", "events", []
    identifiant = event.get("event_id")
    data = event.to_hash.reject { |cle, _| cle.start_with?("@") }
  end
  brut = data || { "ligne" => event.get("message").to_s }
  propre, qualite = traiter(source || "inconnue", entite || "inconnue", ctrl, data)
  suivre_session(propre) if source == "tempsreel"
  event.to_hash.keys.each { |cle| event.remove(cle) unless cle.start_with?("@") }
  event.remove("@version")
  propre.each { |cle, v| event.set(cle, v) }

  if qualite == "rejetee"
    # Valeurs brutes en texte : elles restent lisibles même si leur type est faux.
    event.set("brut", brut.reject { |c, _| c == "_id" }.map { |c, v| [c, v.is_a?(String) ? v : v.to_json] }.to_h)
    event.set("[@metadata][index]", "edusmart-quarantaine")
  else
    suffixe = source == "tempsreel" ? propre["famille"] : entite.tr("_", "-")
    event.set("[@metadata][index]", "edusmart-#{source}-#{suffixe}")
  end
  # Identifiant stable : relancer le pipeline remplace les documents au lieu de les dupliquer.
  identifiant ||= Digest::SHA1.hexdigest(brut.to_json)
  event.set("[@metadata][id]", "#{source || 'inconnue'}-#{entite || 'inconnue'}-#{identifiant}")
  [event]
end
