-- Source 1 : gestion académique (base edusmart_academic)
-- Les contraintes UNIQUE, CHECK et FOREIGN KEY du cahier des charges sont
-- volontairement absentes : les données livrées les violent (anomalies demandées).
-- Les contrôles sont faits plus loin, pour isoler les anomalies sans les perdre.
CREATE TABLE IF NOT EXISTS filieres (
  id_filiere UUID PRIMARY KEY, code_filiere TEXT, nom_filiere TEXT, departement TEXT,
  niveau TEXT, duree_mois INTEGER, cout_total NUMERIC(12,2), statut TEXT);
CREATE TABLE IF NOT EXISTS classes (
  id_classe UUID PRIMARY KEY, code_classe TEXT, nom_classe TEXT, id_filiere UUID,
  annee_academique TEXT, capacite INTEGER, salle TEXT, responsable TEXT);
CREATE TABLE IF NOT EXISTS etudiants (
  id_etudiant UUID PRIMARY KEY, matricule TEXT, nom TEXT, prenom TEXT, sexe TEXT,
  date_naissance DATE, telephone TEXT, email TEXT, adresse TEXT, ville TEXT,
  region TEXT, pays TEXT, date_creation TIMESTAMP);
CREATE TABLE IF NOT EXISTS inscriptions (
  id_inscription UUID PRIMARY KEY, id_etudiant UUID, id_classe UUID, date_inscription DATE,
  statut TEXT, type_inscription TEXT, bourse BOOLEAN, reduction NUMERIC(6,2));
CREATE TABLE IF NOT EXISTS paiements (
  id_paiement UUID PRIMARY KEY, id_inscription UUID, reference TEXT, date_paiement DATE,
  montant NUMERIC(14,2), mode_paiement TEXT, statut TEXT, tranche TEXT);
CREATE INDEX IF NOT EXISTS idx_inscriptions_etudiant ON inscriptions(id_etudiant);
CREATE INDEX IF NOT EXISTS idx_paiements_inscription ON paiements(id_inscription);
