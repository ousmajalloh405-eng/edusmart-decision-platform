-- Source 2 : plateforme pédagogique (base edusmart_learning)
-- Schéma du groupe MySQL. Pas de clé étrangère sur progression : des modules
-- et des cours inexistants y ont été introduits volontairement.
CREATE TABLE IF NOT EXISTS modules (
  id_module CHAR(36) PRIMARY KEY, code_module VARCHAR(20), nom_module VARCHAR(150),
  categorie VARCHAR(100), niveau VARCHAR(30), duree_heures INT, actif BOOLEAN) DEFAULT CHARSET=utf8mb4;
CREATE TABLE IF NOT EXISTS cours (
  id_cours CHAR(36) PRIMARY KEY, id_module CHAR(36), titre VARCHAR(200), ordre INT,
  duree_minutes INT, type_cours VARCHAR(30), statut VARCHAR(20), INDEX(id_module)) DEFAULT CHARSET=utf8mb4;
CREATE TABLE IF NOT EXISTS quiz (
  id_quiz CHAR(36) PRIMARY KEY, id_cours CHAR(36), titre VARCHAR(150), nb_questions INT,
  score_max DECIMAL(5,2), duree_minutes INT, INDEX(id_cours)) DEFAULT CHARSET=utf8mb4;
CREATE TABLE IF NOT EXISTS notes (
  id_note CHAR(36) PRIMARY KEY, id_quiz CHAR(36), student_code VARCHAR(30), date_passage DATETIME,
  score DECIMAL(6,2), tentative INT, valide BOOLEAN, INDEX(id_quiz), INDEX(student_code)) DEFAULT CHARSET=utf8mb4;
CREATE TABLE IF NOT EXISTS progression (
  id_progression CHAR(36) PRIMARY KEY, student_code VARCHAR(30), id_module CHAR(36),
  pourcentage DECIMAL(6,2), dernier_cours CHAR(36), date_maj DATETIME, INDEX(student_code)) DEFAULT CHARSET=utf8mb4;
CREATE TABLE IF NOT EXISTS temps_connexion (
  id_connexion CHAR(36) PRIMARY KEY, student_code VARCHAR(30), date_connexion DATETIME,
  date_deconnexion DATETIME NULL, duree_minutes INT, appareil VARCHAR(50), navigateur VARCHAR(50),
  adresse_ip VARCHAR(45), INDEX(student_code)) DEFAULT CHARSET=utf8mb4;
