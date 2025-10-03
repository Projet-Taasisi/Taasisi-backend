# Schéma de la base de données

Ce document décrit la structure de la base de données du système de gestion scolaire, organisée par entités principales et leurs relations.

## Diagramme ER

Un diagramme entité-relation complet est disponible dans le fichier `schema_er.png`.

## Entités principales

### Utilisateurs et authentification

#### Utilisateur
| Colonne | Type | Description | Contraintes |
|---------|------|-------------|------------|
| id | Integer | Identifiant unique | Clé primaire, auto-increment |
| email | String | Email de l'utilisateur | Unique, non-null |
| mot_de_passe_hash | String | Hash du mot de passe | Non-null |
| nom | String | Nom de famille | Non-null |
| prenom | String | Prénom | Non-null |
| role | Enum | Rôle dans le système | Non-null, valeurs: ADMIN, PREFET, DIRECTEUR_ETUDES, DIRECTEUR_DISCIPLINE, ENSEIGNANT, TITULAIRE, PARENT, ELEVE |
| telephone | String | Numéro de téléphone | |
| date_creation | DateTime | Date de création du compte | Non-null, défaut: now() |
| derniere_connexion | DateTime | Date de dernière connexion | |
| actif | Boolean | Statut du compte | Non-null, défaut: true |

#### Session
| Colonne | Type | Description | Contraintes |
|---------|------|-------------|------------|
| id | Integer | Identifiant unique | Clé primaire, auto-increment |
| utilisateur_id | Integer | Référence à l'utilisateur | Clé étrangère (Utilisateur.id), non-null |
| token | String | Token JWT | Non-null |
| date_creation | DateTime | Date de création | Non-null, défaut: now() |
| date_expiration | DateTime | Date d'expiration | Non-null |
| ip_adresse | String | Adresse IP de connexion | |
| user_agent | String | User-Agent du navigateur | |

### Organisation scolaire

#### Ecole
| Colonne | Type | Description | Contraintes |
|---------|------|-------------|------------|
| id | Integer | Identifiant unique | Clé primaire, auto-increment |
| nom | String | Nom de l'école | Non-null |
| adresse | String | Adresse physique | |
| telephone | String | Numéro de téléphone | |
| email | String | Email de contact | |
| prefecture_id | Integer | Référence au préfet | Clé étrangère (Utilisateur.id) |
| logo_url | String | URL du logo | |
| date_creation | DateTime | Date de création | Non-null, défaut: now() |

#### AnneeScolaire
| Colonne | Type | Description | Contraintes |
|---------|------|-------------|------------|
| id | Integer | Identifiant unique | Clé primaire, auto-increment |
| ecole_id | Integer | Référence à l'école | Clé étrangère (Ecole.id), non-null |
| libelle | String | Libellé (ex: "2024-2025") | Non-null |
| date_debut | Date | Date de début | Non-null |
| date_fin | Date | Date de fin | Non-null |
| active | Boolean | Année en cours | Non-null, défaut: false |

#### Periode
| Colonne | Type | Description | Contraintes |
|---------|------|-------------|------------|
| id | Integer | Identifiant unique | Clé primaire, auto-increment |
| annee_scolaire_id | Integer | Référence à l'année scolaire | Clé étrangère (AnneeScolaire.id), non-null |
| numero | Integer | Numéro de la période (1-4) | Non-null |
| semestre | Integer | Numéro du semestre (1-2) | Non-null |
| libelle | String | Libellé (ex: "1ère période") | Non-null |
| date_debut | Date | Date de début | Non-null |
| date_fin | Date | Date de fin | Non-null |
| date_remise_points | Date | Date limite de remise des points | Non-null |
| cloturee | Boolean | Période clôturée | Non-null, défaut: false |

#### Classe
| Colonne | Type | Description | Contraintes |
|---------|------|-------------|------------|
| id | Integer | Identifiant unique | Clé primaire, auto-increment |
| ecole_id | Integer | Référence à l'école | Clé étrangère (Ecole.id), non-null |
| annee_scolaire_id | Integer | Référence à l'année scolaire | Clé étrangère (AnneeScolaire.id), non-null |
| niveau | Enum | Niveau scolaire | Non-null, valeurs: SEPTIEME, HUITIEME, PREMIERE, DEUXIEME, TROISIEME |
| section | String | Section/Option (ex: "Scientifique") | |
| code | String | Code unique (ex: "7A") | Non-null, unique dans l'année |
| titulaire_id | Integer | Référence au titulaire | Clé étrangère (Utilisateur.id) |
| capacite | Integer | Capacité max d'élèves | |

#### Eleve
| Colonne | Type | Description | Contraintes |
|---------|------|-------------|------------|
| id | Integer | Identifiant unique | Clé primaire, auto-increment |
| utilisateur_id | Integer | Référence à l'utilisateur | Clé étrangère (Utilisateur.id), non-null |
| classe_id | Integer | Référence à la classe | Clé étrangère (Classe.id), non-null |
| matricule | String | Matricule unique | Non-null, unique |
| date_naissance | Date | Date de naissance | Non-null |
| lieu_naissance | String | Lieu de naissance | |
| sexe | Enum | Genre | Non-null, valeurs: M, F |
| adresse | String | Adresse du domicile | |
| statut_paiement | Enum | Statut des frais scolaires | Non-null, valeurs: EN_REGLE, EN_RETARD, IMPAYE |
| date_inscription | Date | Date d'inscription | Non-null, défaut: now() |

#### EleveParent
| Colonne | Type | Description | Contraintes |
|---------|------|-------------|------------|
| id | Integer | Identifiant unique | Clé primaire, auto-increment |
| eleve_id | Integer | Référence à l'élève | Clé étrangère (Eleve.id), non-null |
| parent_id | Integer | Référence au parent | Clé étrangère (Utilisateur.id), non-null |
| relation | Enum | Type de relation | Non-null, valeurs: PERE, MERE, TUTEUR |

### Cours et horaires

#### Matiere
| Colonne | Type | Description | Contraintes |
|---------|------|-------------|------------|
| id | Integer | Identifiant unique | Clé primaire, auto-increment |
| code | String | Code de la matière | Non-null, unique |
| nom | String | Nom de la matière | Non-null |
| description | Text | Description | |

#### Cours
| Colonne | Type | Description | Contraintes |
|---------|------|-------------|------------|
| id | Integer | Identifiant unique | Clé primaire, auto-increment |
| matiere_id | Integer | Référence à la matière | Clé étrangère (Matiere.id), non-null |
| classe_id | Integer | Référence à la classe | Clé étrangère (Classe.id), non-null |
| enseignant_id | Integer | Référence à l'enseignant | Clé étrangère (Utilisateur.id), non-null |
| heures_semaine | Integer | Heures par semaine | Non-null |

#### Horaire
| Colonne | Type | Description | Contraintes |
|---------|------|-------------|------------|
| id | Integer | Identifiant unique | Clé primaire, auto-increment |
| cours_id | Integer | Référence au cours | Clé étrangère (Cours.id), non-null |
| jour_semaine | Enum | Jour de la semaine | Non-null, valeurs: LUNDI, MARDI, MERCREDI, JEUDI, VENDREDI, SAMEDI |
| heure_debut | Time | Heure de début | Non-null |
| heure_fin | Time | Heure de fin | Non-null |
| salle | String | Salle de classe | |

### Présences et absences

#### Presence
| Colonne | Type | Description | Contraintes |
|---------|------|-------------|------------|
| id | Integer | Identifiant unique | Clé primaire, auto-increment |
| cours_id | Integer | Référence au cours | Clé étrangère (Cours.id), non-null |
| date | Date | Date du cours | Non-null |
| enregistre_par | Integer | Référence à l'utilisateur | Clé étrangère (Utilisateur.id), non-null |
| enregistre_le | DateTime | Date d'enregistrement | Non-null, défaut: now() |

#### PresenceEleve
| Colonne | Type | Description | Contraintes |
|---------|------|-------------|------------|
| id | Integer | Identifiant unique | Clé primaire, auto-increment |
| presence_id | Integer | Référence à la présence | Clé étrangère (Presence.id), non-null |
| eleve_id | Integer | Référence à l'élève | Clé étrangère (Eleve.id), non-null |
| statut | Enum | Statut de présence | Non-null, valeurs: PRESENT, ABSENT, RETARD |
| heure_arrivee | Time | Heure d'arrivée si retard | |

#### Absence
| Colonne | Type | Description | Contraintes |
|---------|------|-------------|------------|
| id | Integer | Identifiant unique | Clé primaire, auto-increment |
| presence_eleve_id | Integer | Référence à la présence élève | Clé étrangère (PresenceEleve.id), non-null |
| justifiee | Boolean | Absence justifiée | Non-null, défaut: false |
| notifiee | Boolean | Parents notifiés | Non-null, défaut: false |
| notification_date | DateTime | Date de notification | |

#### Justification
| Colonne | Type | Description | Contraintes |
|---------|------|-------------|------------|
| id | Integer | Identifiant unique | Clé primaire, auto-increment |
| absence_id | Integer | Référence à l'absence | Clé étrangère (Absence.id), non-null |
| parent_id | Integer | Référence au parent | Clé étrangère (Utilisateur.id), non-null |
| date_soumission | DateTime | Date de soumission | Non-null, défaut: now() |
| motif | String | Motif de l'absence | Non-null |
| details | Text | Détails supplémentaires | |
| document_url | String | URL du document justificatif | |
| statut | Enum | Statut de validation | Non-null, valeurs: EN_ATTENTE, ACCEPTEE, REFUSEE |
| traite_par | Integer | Référence à l'utilisateur | Clé étrangère (Utilisateur.id) |
| date_traitement | DateTime | Date de traitement | |

### Évaluations et points

#### TypeEvaluation
| Colonne | Type | Description | Contraintes |
|---------|------|-------------|------------|
| id | Integer | Identifiant unique | Clé primaire, auto-increment |
| code | String | Code du type | Non-null, unique |
| nom | String | Nom du type | Non-null |
| ponderation | Float | Coefficient de pondération | Non-null, défaut: 1.0 |

#### Evaluation
| Colonne | Type | Description | Contraintes |
|---------|------|-------------|------------|
| id | Integer | Identifiant unique | Clé primaire, auto-increment |
| cours_id | Integer | Référence au cours | Clé étrangère (Cours.id), non-null |
| type_id | Integer | Référence au type d'évaluation | Clé étrangère (TypeEvaluation.id), non-null |
| periode_id | Integer | Référence à la période | Clé étrangère (Periode.id), non-null |
| date | Date | Date de l'évaluation | Non-null |
| titre | String | Titre de l'évaluation | Non-null |
| description | Text | Description | |
| maximum | Float | Note maximum | Non-null, défaut: 20.0 |
| publiee | Boolean | Évaluation publiée | Non-null, défaut: false |

#### Point
| Colonne | Type | Description | Contraintes |
|---------|------|-------------|------------|
| id | Integer | Identifiant unique | Clé primaire, auto-increment |
| evaluation_id | Integer | Référence à l'évaluation | Clé étrangère (Evaluation.id), non-null |
| eleve_id | Integer | Référence à l'élève | Clé étrangère (Eleve.id), non-null |
| valeur | Float | Valeur du point | Non-null |
| commentaire | Text | Commentaire de l'enseignant | |
| enregistre_par | Integer | Référence à l'utilisateur | Clé étrangère (Utilisateur.id), non-null |
| enregistre_le | DateTime | Date d'enregistrement | Non-null, défaut: now() |
| modifie_par | Integer | Référence à l'utilisateur | Clé étrangère (Utilisateur.id) |
| modifie_le | DateTime | Date de modification | |

#### Bulletin
| Colonne | Type | Description | Contraintes |
|---------|------|-------------|------------|
| id | Integer | Identifiant unique | Clé primaire, auto-increment |
| eleve_id | Integer | Référence à l'élève | Clé étrangère (Eleve.id), non-null |
| periode_id | Integer | Référence à la période | Clé étrangère (Periode.id), non-null |
| moyenne_generale | Float | Moyenne générale | |
| rang | Integer | Classement dans la classe | |
| commentaire_general | Text | Commentaire du titulaire | |
| commentaire_directeur | Text | Commentaire du directeur | |
| genere_par | Integer | Référence à l'utilisateur | Clé étrangère (Utilisateur.id), non-null |
| genere_le | DateTime | Date de génération | Non-null, défaut: now() |
| publie | Boolean | Bulletin publié | Non-null, défaut: false |
| url_pdf | String | URL du PDF généré | |

### Discipline

#### InfractionType
| Colonne | Type | Description | Contraintes |
|---------|------|-------------|------------|
| id | Integer | Identifiant unique | Clé primaire, auto-increment |
| code | String | Code du type | Non-null, unique |
| description | String | Description | Non-null |
| gravite | Enum | Niveau de gravité | Non-null, valeurs: LEGERE, MOYENNE, GRAVE, TRES_GRAVE |

#### Infraction
| Colonne | Type | Description | Contraintes |
|---------|------|-------------|------------|
| id | Integer | Identifiant unique | Clé primaire, auto-increment |
| eleve_id | Integer | Référence à l'élève | Clé étrangère (Eleve.id), non-null |
| type_id | Integer | Référence au type d'infraction | Clé étrangère (InfractionType.id), non-null |
| date_infraction | Date | Date de l'infraction | Non-null |
| lieu | String | Lieu de l'infraction | |
| description | Text | Description détaillée | Non-null |
| rapporteur_id | Integer | Référence à l'utilisateur | Clé étrangère (Utilisateur.id), non-null |
| date_rapport | DateTime | Date du rapport | Non-null, défaut: now() |
| parents_notifies | Boolean | Parents notifiés | Non-null, défaut: false |
| notification_date | DateTime | Date de notification | |

#### Sanction
| Colonne | Type | Description | Contraintes |
|---------|------|-------------|------------|
| id | Integer | Identifiant unique | Clé primaire, auto-increment |
| infraction_id | Integer | Référence à l'infraction | Clé étrangère (Infraction.id), non-null |
| type_sanction | Enum | Type de sanction | Non-null, valeurs: AVERTISSEMENT, BLAME, EXCLUSION_TEMPORAIRE, EXCLUSION_DEFINITIVE, TRAVAIL_SUPPLEMENTAIRE, RETENUE |
| description | Text | Description détaillée | Non-null |
| date_debut | Date | Date de début | Non-null |
| date_fin | Date | Date de fin | |
| decidee_par | Integer | Référence à l'utilisateur | Clé étrangère (Utilisateur.id), non-null |
| date_decision | DateTime | Date de la décision | Non-null, défaut: now() |
| statut | Enum | Statut d'exécution | Non-null, valeurs: EN_ATTENTE, EN_COURS, TERMINEE, ANNULEE |

### Communications

#### Notification
| Colonne | Type | Description | Contraintes |
|---------|------|-------------|------------|
| id | Integer | Identifiant unique | Clé primaire, auto-increment |
| destinataire_id | Integer | Référence à l'utilisateur | Clé étrangère (Utilisateur.id), non-null |
| expediteur_id | Integer | Référence à l'utilisateur | Clé étrangère (Utilisateur.id) |
| type | Enum | Type de notification | Non-null, valeurs: ABSENCE, RETARD, INFRACTION, PAIEMENT, BULLETIN, ANNONCE |
| titre | String | Titre de la notification | Non-null |
| contenu | Text | Contenu détaillé | Non-null |
| date_envoi | DateTime | Date d'envoi | Non-null, défaut: now() |
| lue | Boolean | Notification lue | Non-null, défaut: false |
| date_lecture | DateTime | Date de lecture | |
| urgent | Boolean | Notification urgente | Non-null, défaut: false |
| reference_id | Integer | ID de référence selon type | | 

#### Communication
| Colonne | Type | Description | Contraintes |
|---------|------|-------------|------------|
| id | Integer | Identifiant unique | Clé primaire, auto-increment |
| ecole_id | Integer | Référence à l'école | Clé étrangère (Ecole.id), non-null |
| titre | String | Titre de la communication | Non-null |
| contenu | Text | Contenu détaillé | Non-null |
| date_creation | DateTime | Date de création | Non-null, défaut: now() |
| date_publication | DateTime | Date de publication | |
| publiee_par | Integer | Référence à l'utilisateur | Clé étrangère (Utilisateur.id), non-null |
| public_cible | Enum | Public visé | Non-null, valeurs: TOUS, PERSONNEL, PARENTS, ELEVES |
| document_url | String | URL du document joint | |
| archivee | Boolean | Communication archivée | Non-null, défaut: false |

#### Message
| Colonne | Type | Description | Contraintes |
|---------|------|-------------|------------|
| id | Integer | Identifiant unique | Clé primaire, auto-increment |
| expediteur_id | Integer | Référence à l'utilisateur | Clé étrangère (Utilisateur.id), non-null |
| destinataire_id | Integer | Référence à l'utilisateur | Clé étrangère (Utilisateur.id), non-null |
| sujet | String | Sujet du message | Non-null |
| contenu | Text | Contenu du message | Non-null |
| date_envoi | DateTime | Date d'envoi | Non-null, défaut: now() |
| lu | Boolean | Message lu | Non-null, défaut: false |
| date_lecture | DateTime | Date de lecture | |
| reponse_a | Integer | Référence au message | Clé étrangère (Message.id) |

## Relations et contraintes

### Clés étrangères
- Utilisateur (role=PREFET) ← Ecole (prefecture_id)
- Utilisateur (role=TITULAIRE) ← Classe (titulaire_id)
- Utilisateur (role=ENSEIGNANT) ← Cours (enseignant_id)
- Utilisateur (role=PARENT) ← EleveParent (parent_id)
- Utilisateur (role=ELEVE) ← Eleve (utilisateur_id)
- Utilisateur → Session (utilisateur_id)
- Utilisateur → Notification (destinataire_id, expediteur_id)
- Utilisateur → Message (expediteur_id, destinataire_id)
- Ecole → AnneeScolaire (ecole_id)
- Ecole → Classe (ecole_id)
- Ecole → Communication (ecole_id)
- AnneeScolaire → Periode (annee_scolaire_id)
- AnneeScolaire → Classe (annee_scolaire_id)
- Classe → Eleve (classe_id)
- Classe → Cours (classe_id)
- Eleve → EleveParent (eleve_id)
- Eleve → PresenceEleve (eleve_id)
- Eleve → Point (eleve_id)
- Eleve → Bulletin (eleve_id)
- Eleve → Infraction (eleve_id)
- Matiere → Cours (matiere_id)
- Cours → Horaire (cours_id)
- Cours → Presence (cours_id)
- Cours → Evaluation (cours_id)
- Presence → PresenceEleve (presence_id)
- PresenceEleve → Absence (presence_eleve_id)
- Absence → Justification (absence_id)
- TypeEvaluation → Evaluation (type_id)
- Evaluation → Point (evaluation_id)
- Periode → Evaluation (periode_id)
- Periode → Bulletin (periode_id)
- InfractionType → Infraction (type_id)
- Infraction → Sanction (infraction_id)
- Message → Message (reponse_a)

### Contraintes d'intégrité
- Les dates de début et fin d'une année scolaire doivent être cohérentes
- Les dates de début et fin d'une période doivent être à l'intérieur de l'année scolaire correspondante
- Les heures de début et fin d'un horaire doivent être valides (début < fin)
- Un élève ne peut pas être présent et absent en même temps
- Les points d'un élève doivent être compris entre 0 et le maximum défini pour l'évaluation
- Une justification ne peut être soumise que par un parent de l'élève concerné

## Indexation
Pour optimiser les performances, les index suivants sont créés:
- Index sur Utilisateur.email
- Index sur Eleve.matricule
- Index sur AnneeScolaire.active
- Index sur Periode.cloturee
- Index sur Classe.code, Classe.annee_scolaire_id
- Index sur Presence.date, Presence.cours_id
- Index sur PresenceEleve.presence_id, PresenceEleve.eleve_id
- Index sur Absence.justifiee
- Index sur Point.evaluation_id, Point.eleve_id
- Index sur Bulletin.eleve_id, Bulletin.periode_id
- Index sur Notification.destinataire_id, Notification.lue
- Index sur Message.destinataire_id, Message.lu

## Triggers et automatisations
- Mise à jour automatique de la moyenne générale dans Bulletin quand les points sont modifiés
- Calcul automatique du rang dans la classe pour chaque bulletin généré
- Création automatique d'un enregistrement Absence quand PresenceEleve a statut=ABSENT
- Mise à jour du statut des notifications à "lue" quand date_lecture est définie

## Migrations
Les migrations de la base de données sont gérées avec Alembic et versionnées dans le dépôt Git.
