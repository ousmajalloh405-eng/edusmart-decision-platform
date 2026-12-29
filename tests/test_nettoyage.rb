# encoding: utf-8
# Vérifie les règles de nettoyage sans démarrer Logstash :  ruby tests/test_nettoyage.rb
require_relative "faux_logstash"

$echecs = 0
$total = 0

def passer(entite, data, ctrl: [], source: "test")
  ev = FauxEvent.new({ "source" => source, "entite" => entite, "id" => "1", "ctrl" => ctrl, "data" => data })
  NETTOYEUR.filter(ev)
  [ev.to_hash, ev.meta]
end

def verifier(nom, obtenu, attendu)
  $total += 1
  return if obtenu == attendu
  $echecs += 1
  puts "ÉCHEC #{nom}\n  attendu : #{attendu.inspect}\n  obtenu  : #{obtenu.inspect}"
end

ETUDIANT = { "matricule" => "ETU01001", "sexe" => "F", "telephone" => "771161954", "date_naissance" => "2000-09-17",
             "region" => "Dakar", "email" => "a@example.org" }.freeze

# Harmonisation du sexe
{ "Masculin" => "M", "Homme" => "M", "1" => "M", "Femme" => "F", "0" => "F" }.each do |brut, propre|
  h, = passer("etudiants", ETUDIANT.merge("sexe" => brut))
  verifier("sexe #{brut}", [h["sexe"], h["corrections"].include?("sexe_harmonise")], [propre, true])
end
h, = passer("etudiants", ETUDIANT.merge("sexe" => ""))
verifier("sexe vide", [h["sexe"], h["anomalies"], h["qualite"]], [nil, ["sexe_manquant"], "signalee"])

# Téléphones : trois écritures du même numéro
%w[771161954 +221771161954 00221771161954].each do |brut|
  verifier("téléphone #{brut}", passer("etudiants", ETUDIANT.merge("telephone" => brut))[0]["telephone"], "+221771161954")
end
verifier("téléphone français", passer("enseignants", { "teacher_code" => "T", "telephone" => "+33 (0)1 48 33 80 96" })[0]["telephone"], "+33148338096")
h, = passer("etudiants", ETUDIANT.merge("date_naissance" => "2027-01-01"))
verifier("naissance future", [h["date_naissance"], h["anomalies"]], [nil, ["date_naissance_invalide"]])

# Paiements
PAIEMENT = { "montant" => 50_000.0, "mode_paiement" => "OM", "statut" => "VALIDE", "tranche" => "Tranche 1", "date_paiement" => "2026-02-08" }.freeze
h, m = passer("paiements", PAIEMENT, source: "postgresql")
verifier("paiement corrigé", [h["mode_paiement"], h["tranche"], h["qualite"], m["index"]], ["Orange Money", 1, "corrigee", "edusmart-postgresql-paiements"])
{ -15_000.0 => "montant_negatif", 0.0 => "montant_nul", 15_000_000.0 => "montant_aberrant" }.each do |montant, code|
  h, m = passer("paiements", PAIEMENT.merge("montant" => montant))
  verifier(code, [h["anomalies"], h["qualite"], m["index"]], [[code], "rejetee", "edusmart-quarantaine"])
  verifier("#{code} : valeur brute gardée", h["brut"]["montant"], montant.to_s)
end
h, m = passer("paiements", PAIEMENT, ctrl: ["inscription_inexistante"])
verifier("paiement orphelin", m["index"], "edusmart-quarantaine")

# Notes : le score se juge par rapport au maximum du quiz
NOTE = { "student_code" => "LMS-00154", "score" => 30, "score_max" => 60, "tentative" => 1, "valide" => 1, "date_passage" => "2026-01-05T10:00:00" }.freeze
h, = passer("notes", NOTE)
verifier("note valide", [h["etudiant"], h["score_pct"], h["valide"], h["qualite"]], ["LMS-000154", 50.0, true, "corrigee"])
verifier("score trop haut", passer("notes", NOTE.merge("score" => 61))[0]["anomalies"], ["score_superieur_max"])
verifier("score négatif", passer("notes", NOTE.merge("score" => -1))[0]["qualite"], "rejetee")
h, = passer("notes", NOTE.merge("tentative" => -2))
verifier("tentative", [h["tentative"], h["qualite"]], [nil, "signalee"])

# Même étudiant dans MySQL et Redis malgré un nombre de zéros différent
verifier("code LMS commun", passer("notes", NOTE)[0]["etudiant"], passer("derniers_cours", { "student_code" => "LMS-000154" })[0]["etudiant"])

# Progression MySQL et Redis
verifier("progression 125 %", passer("progression", { "student_code" => "LMS-1", "pourcentage" => 125 })[0]["qualite"], "rejetee")
verifier("progression Redis", passer("progression", { "student_code" => "LMS-1", "module" => "m", "progress" => "72" })[0]["progression"], 72.0)

# Connexions : la durée est recalculée à partir des deux dates
CNX = { "student_code" => "LMS-00001", "date_connexion" => "2026-02-26T17:50:12", "appareil" => "iPad", "adresse_ip" => "10.0.0.1" }.freeze
h, = passer("temps_connexion", CNX.merge("date_deconnexion" => "2026-02-26T20:38:12", "duree_minutes" => -5))
verifier("durée recalculée", [h["duree_minutes"], h["appareil"], h["anomalies"]], [168, "Tablette", []])
h, = passer("temps_connexion", CNX.merge("duree_minutes" => -5, "adresse_ip" => ""))
verifier("connexion incomplète", [h["duree_minutes"], h["anomalies"]], [nil, %w[deconnexion_manquante duree_negative ip_manquante]])

# Dates en plusieurs formats, toutes ramenées à la même heure UTC
["2026-07-05T08:30:00", "05/07/2026 08:30:00", "1783240200"].each do |brut|
  h, = passer("events", { "event_type" => "LOGIN", "timestamp" => brut, "student_code" => "LMS-1", "ip_address" => "1.2.3.4", "app_version" => "v2.4" })
  verifier("date #{brut}", h["date_evenement"], "2026-07-05T08:30:00.000Z")
end
verifier("date MM-JJ-AAAA", passer("absences", { "teacher_code" => "T", "annee" => "12-25-2024" })[0]["date_evenement"], "2024-12-25T00:00:00.000Z")
verifier("date illisible", passer("absences", { "teacher_code" => "T", "annee" => "31-02-2024" })[0]["qualite"], "rejetee")

# Événements mobiles
EVT = { "event_type" => "LOGIN", "timestamp" => "2026-07-05T08:30:00", "student_code" => "LMS-1", "ip_address" => "999.999.999.999",
        "app_version" => "v2.4", "city" => "dakarr", "operating_system" => "ANDROID", "duration_seconds" => -3 }.freeze
h, = passer("events", EVT)
verifier("événement", [h["ville"], h["systeme"], h["version_app"], h["ip"], h["duree_secondes"], h["anomalies"]],
         ["Dakar", "Android", "2.4.0", nil, nil, %w[duree_negative ip_invalide]])
verifier("action lisible", h["action"], "S'est connecté")
h, = passer("events", EVT.merge("event_type" => "QUIZ_SUBMITTED", "metadata" => { "score" => 15 }))
verifier("quiz terminé", [h["action"], h["detail"], h["score"], h["score_pct"]], ["A terminé un quiz", "Note : 15 / 20", 15.0, 75.0])
h, = passer("events", EVT.merge("event_type" => "PAYMENT_SUCCESS", "metadata" => { "amount_cfa" => 25000 }))
verifier("paiement lisible", [h["action"], h["detail"]], ["A payé", "25 000 FCFA"])
h, = passer("events", EVT.merge("event_type" => "COURSE_COMPLETED", "course_code" => "COURSE-12"))
verifier("cours lisible", [h["action"], h["detail"]], ["A terminé un cours", "Cours n° 12"])
h, = passer("events", EVT.merge("event_type" => "MODULE_COMPLETED", "module_code" => "MOD-007", "course_code" => "COURSE-3"))
verifier("module lisible", [h["action"], h["detail"], h["famille"]], ["A terminé un module", "Module n° 7", "apprentissage"])
h, = passer("events", EVT.merge("event_type" => "ASSIGNMENT_SUBMITTED", "course_code" => "COURSE-3"))
verifier("devoir lisible", [h["action"], h["detail"]], ["A rendu un devoir", "Cours n° 3"])

# Une session sans aucune action entre la connexion et la déconnexion
def session(numero, *types)
  types.map { |t| passer("events", EVT.merge("event_type" => t, "session_id" => numero), source: "tempsreel")[0]["action"] }.last
end
verifier("reparti sans rien faire", session("s1", "LOGIN", "LOGOUT"), "Est reparti sans rien faire")
verifier("reparti après un quiz", session("s2", "LOGIN", "QUIZ_STARTED", "LOGOUT"), "S'est déconnecté")
verifier("début de session inconnu", session("s3", "LOGOUT"), "S'est déconnecté")

h, = passer("events", EVT.reject { |c, _| c == "student_code" })
verifier("sans étudiant", h["anomalies"].include?("etudiant_non_identifie"), true)

# Flux temps réel : l'événement arrive à la racine, envoyé par Filebeat
ev = FauxEvent.new(EVT.merge("event_id" => "e1", "event_type" => "PAYMENT_SUCCESS", "metadata" => { "payment_provider" => "OM", "amount_cfa" => 5000 }))
NETTOYEUR.filter(ev)
verifier("temps réel", [ev.meta["index"], ev.meta["id"], ev.get("montant"), ev.get("mode_paiement")],
         ["edusmart-tempsreel-paiement", "tempsreel-events-e1", 5000.0, "Orange Money"])

# Une ligne illisible n'est pas perdue
ev = FauxEvent.new({ "message" => "pas du json" })
NETTOYEUR.filter(ev)
verifier("ligne illisible", [ev.meta["index"], ev.get("brut")["ligne"], ev.get("anomalies")], ["edusmart-quarantaine", "pas du json", ["json_invalide"]])

puts "#{$total - $echecs} / #{$total} vérifications réussies"
exit($echecs.zero? ? 0 : 1)
