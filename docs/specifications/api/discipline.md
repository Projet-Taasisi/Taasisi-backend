# API de Gestion de la Discipline

Cette API gère les fonctionnalités liées à la discipline scolaire, principalement destinée au directeur de discipline pour assurer le suivi du comportement des élèves et la gestion des infractions disciplinaires.

## Base URL

`/api/v1/discipline`

## Endpoints

### Infractions

#### Enregistrer une nouvelle infraction

```
POST /api/v1/discipline/infractions
```

**Description**: Permet d'enregistrer une nouvelle infraction disciplinaire pour un élève.

**Rôles autorisés**: Directeur de discipline, Préfet, Enseignant (signalement initial)

**Corps de la requête**:
```json
{
  "eleve_id": 123,
  "type_id": 2,
  "date_infraction": "2025-05-25",
  "lieu": "Cour de récréation",
  "description": "Altercation verbale avec un autre élève",
  "details_supplementaires": "L'élève a refusé de s'excuser après plusieurs demandes",
  "temoin_ids": [456, 789],
  "signalement_immediat": true
}
```

**Réponse réussie (201 Created)**:
```json
{
  "success": true,
  "data": {
    "id": 567,
    "eleve": {
      "id": 123,
      "nom": "Dupont",
      "prenom": "Jean",
      "classe": "7A"
    },
    "type": {
      "id": 2,
      "code": "ALTERCATION",
      "description": "Altercation verbale ou physique",
      "gravite": "MOYENNE"
    },
    "date_infraction": "2025-05-25",
    "lieu": "Cour de récréation",
    "description": "Altercation verbale avec un autre élève",
    "details_supplementaires": "L'élève a refusé de s'excuser après plusieurs demandes",
    "rapporteur": "M. Bernard",
    "date_rapport": "2025-05-25T09:30:00Z",
    "statut": "EN_ATTENTE",
    "notification_parents": false
  },
  "message": "Infraction enregistrée avec succès"
}
```

#### Récupérer les infractions d'un élève

```
GET /api/v1/discipline/eleves/{eleve_id}/infractions
```

**Description**: Récupère l'historique des infractions disciplinaires d'un élève.

**Rôles autorisés**: Directeur de discipline, Préfet, Titulaire (de la classe), Parent (de l'élève)

**Paramètres de chemin**:
- `eleve_id`: ID de l'élève concerné.

**Paramètres de requête**:
- `date_debut` (optionnel): Date de début au format YYYY-MM-DD.
- `date_fin` (optionnel): Date de fin au format YYYY-MM-DD.
- `gravite` (optionnel): Filtrer par niveau de gravité (LEGERE, MOYENNE, GRAVE, TRES_GRAVE).

**Réponse réussie (200 OK)**:
```json
{
  "success": true,
  "data": {
    "eleve": {
      "id": 123,
      "nom": "Dupont",
      "prenom": "Jean",
      "classe": "7A"
    },
    "infractions": [
      {
        "id": 567,
        "type": {
          "id": 2,
          "code": "ALTERCATION",
          "description": "Altercation verbale ou physique",
          "gravite": "MOYENNE"
        },
        "date_infraction": "2025-05-25",
        "lieu": "Cour de récréation",
        "description": "Altercation verbale avec un autre élève",
        "rapporteur": "M. Bernard",
        "statut": "TRAITEE",
        "sanctions": [
          {
            "id": 890,
            "type": "AVERTISSEMENT",
            "description": "Avertissement écrit avec engagement de non-récidive",
            "date_debut": "2025-05-26",
            "date_fin": null,
            "statut": "TERMINEE"
          }
        ]
      },
      // ... autres infractions
    ],
    "statistiques": {
      "total": 3,
      "legeres": 1,
      "moyennes": 2,
      "graves": 0,
      "tres_graves": 0,
      "en_cours": 1,
      "cloturees": 2
    }
  }
}
```

#### Traiter une infraction

```
PATCH /api/v1/discipline/infractions/{infraction_id}/traitement
```

**Description**: Permet au directeur de discipline de traiter une infraction enregistrée.

**Rôles autorisés**: Directeur de discipline, Préfet

**Paramètres de chemin**:
- `infraction_id`: ID de l'infraction concernée.

**Corps de la requête**:
```json
{
  "decision": "Une sanction disciplinaire est appliquée suite à cette infraction",
  "notification_parents": true,
  "convoquer_parents": false,
  "statut": "TRAITEE"
}
```

**Réponse réussie (200 OK)**:
```json
{
  "success": true,
  "data": {
    "infraction_id": 567,
    "statut": "TRAITEE",
    "traite_par": "Directeur de Discipline",
    "date_traitement": "2025-05-25T14:15:00Z",
    "notification_envoyee": true
  },
  "message": "Infraction traitée avec succès"
}
```

### Sanctions

#### Appliquer une sanction

```
POST /api/v1/discipline/infractions/{infraction_id}/sanctions
```

**Description**: Permet d'appliquer une sanction disciplinaire suite à une infraction.

**Rôles autorisés**: Directeur de discipline, Préfet

**Paramètres de chemin**:
- `infraction_id`: ID de l'infraction concernée.

**Corps de la requête**:
```json
{
  "type_sanction": "AVERTISSEMENT",
  "description": "Avertissement écrit avec engagement de non-récidive",
  "date_debut": "2025-05-26",
  "date_fin": null,
  "details": "L'élève devra présenter des excuses écrites",
  "notification_parents": true
}
```

**Réponse réussie (201 Created)**:
```json
{
  "success": true,
  "data": {
    "id": 890,
    "infraction_id": 567,
    "type_sanction": "AVERTISSEMENT",
    "description": "Avertissement écrit avec engagement de non-récidive",
    "date_debut": "2025-05-26",
    "date_fin": null,
    "details": "L'élève devra présenter des excuses écrites",
    "decidee_par": "Directeur de Discipline",
    "date_decision": "2025-05-25T14:20:00Z",
    "statut": "EN_ATTENTE",
    "notification_envoyee": true
  },
  "message": "Sanction appliquée avec succès"
}
```

#### Suivre l'exécution d'une sanction

```
PATCH /api/v1/discipline/sanctions/{sanction_id}/statut
```

**Description**: Permet de mettre à jour le statut d'exécution d'une sanction.

**Rôles autorisés**: Directeur de discipline, Préfet

**Paramètres de chemin**:
- `sanction_id`: ID de la sanction concernée.

**Corps de la requête**:
```json
{
  "statut": "TERMINEE",
  "commentaire": "Sanction exécutée correctement. Excuses présentées."
}
```

**Réponse réussie (200 OK)**:
```json
{
  "success": true,
  "data": {
    "sanction_id": 890,
    "statut": "TERMINEE",
    "mis_a_jour_par": "Directeur de Discipline",
    "date_mise_a_jour": "2025-05-27T10:00:00Z"
  },
  "message": "Statut de la sanction mis à jour"
}
```

### Convocations

#### Convoquer les parents

```
POST /api/v1/discipline/eleves/{eleve_id}/convocations
```

**Description**: Permet de générer une convocation pour les parents d'un élève.

**Rôles autorisés**: Directeur de discipline, Préfet, Titulaire (de la classe)

**Paramètres de chemin**:
- `eleve_id`: ID de l'élève concerné.

**Corps de la requête**:
```json
{
  "motif": "Discussion sur le comportement récent",
  "details": "Suite aux récentes infractions disciplinaires, nous souhaitons vous rencontrer pour discuter de mesures d'accompagnement",
  "date_convocation": "2025-05-30T14:00:00Z",
  "lieu": "Bureau du directeur de discipline",
  "infraction_ids": [567],
  "urgent": true
}
```

**Réponse réussie (201 Created)**:
```json
{
  "success": true,
  "data": {
    "id": 345,
    "eleve": {
      "id": 123,
      "nom": "Dupont",
      "prenom": "Jean",
      "classe": "7A"
    },
    "motif": "Discussion sur le comportement récent",
    "details": "Suite aux récentes infractions disciplinaires, nous souhaitons vous rencontrer pour discuter de mesures d'accompagnement",
    "date_convocation": "2025-05-30T14:00:00Z",
    "lieu": "Bureau du directeur de discipline",
    "emise_par": "Directeur de Discipline",
    "date_emission": "2025-05-25T15:00:00Z",
    "statut": "ENVOYEE",
    "notification_envoyee": true,
    "url_pdf": "/api/v1/discipline/convocations/345/pdf"
  },
  "message": "Convocation émise et notification envoyée aux parents"
}
```

#### Gérer le statut d'une convocation

```
PATCH /api/v1/discipline/convocations/{convocation_id}/statut
```

**Description**: Permet de mettre à jour le statut d'une convocation.

**Rôles autorisés**: Directeur de discipline, Préfet, Titulaire (de la classe)

**Paramètres de chemin**:
- `convocation_id`: ID de la convocation concernée.

**Corps de la requête**:
```json
{
  "statut": "HONOREE",
  "date_rencontre": "2025-05-30T14:00:00Z",
  "commentaire": "Les parents se sont présentés et ont été très coopératifs",
  "decision": "Un suivi hebdomadaire du comportement sera mis en place"
}
```

**Réponse réussie (200 OK)**:
```json
{
  "success": true,
  "data": {
    "convocation_id": 345,
    "statut": "HONOREE",
    "date_rencontre": "2025-05-30T14:00:00Z",
    "mis_a_jour_par": "Directeur de Discipline",
    "date_mise_a_jour": "2025-05-30T15:30:00Z"
  },
  "message": "Statut de la convocation mis à jour"
}
```

### Rapports et statistiques

#### Obtenir les statistiques disciplinaires d'une classe

```
GET /api/v1/discipline/statistiques/classe/{classe_id}
```

**Description**: Récupère les statistiques disciplinaires pour une classe spécifique.

**Rôles autorisés**: Directeur de discipline, Préfet, Titulaire (de la classe)

**Paramètres de chemin**:
- `classe_id`: ID de la classe concernée.

**Paramètres de requête**:
- `periode_id` (optionnel): Filtrer par période.
- `date_debut` (optionnel): Date de début au format YYYY-MM-DD.
- `date_fin` (optionnel): Date de fin au format YYYY-MM-DD.

**Réponse réussie (200 OK)**:
```json
{
  "success": true,
  "data": {
    "classe": {
      "id": 456,
      "code": "7A",
      "titulaire": "Mme Martin"
    },
    "periode": {
      "debut": "2025-05-01",
      "fin": "2025-05-31"
    },
    "statistiques": {
      "total_infractions": 15,
      "par_gravite": {
        "LEGERE": 8,
        "MOYENNE": 5,
        "GRAVE": 2,
        "TRES_GRAVE": 0
      },
      "par_type": [
        {"type": "RETARD_REPETITIF", "count": 5},
        {"type": "ALTERCATION", "count": 4},
        {"type": "DEVOIR_NON_FAIT", "count": 3},
        {"type": "PERTURBATION_COURS", "count": 2},
        {"type": "FRAUDE", "count": 1}
      ],
      "eleves_avec_infractions": 7,
      "pourcentage_classe": 28,
      "eleve_plus_infractions": {
        "eleve_id": 123,
        "nom": "Dupont",
        "prenom": "Jean",
        "count": 4
      }
    },
    "evolution": [
      {"semaine": "2025-05-01", "count": 3},
      {"semaine": "2025-05-08", "count": 5},
      {"semaine": "2025-05-15", "count": 4},
      {"semaine": "2025-05-22", "count": 3}
    ]
  }
}
```

#### Générer un rapport disciplinaire pour un élève

```
GET /api/v1/discipline/rapports/eleve/{eleve_id}
```

**Description**: Génère un rapport disciplinaire complet pour un élève.

**Rôles autorisés**: Directeur de discipline, Préfet, Titulaire (de la classe), Parent (de l'élève)

**Paramètres de chemin**:
- `eleve_id`: ID de l'élève concerné.

**Paramètres de requête**:
- `annee_scolaire_id` (optionnel): ID de l'année scolaire concernée. Par défaut, l'année en cours.
- `format` (optionnel): Format de sortie (json, pdf). Par défaut: json.

**Réponse réussie (200 OK)**:
```json
{
  "success": true,
  "data": {
    "eleve": {
      "id": 123,
      "nom": "Dupont",
      "prenom": "Jean",
      "classe": "7A",
      "titulaire": "Mme Martin"
    },
    "annee_scolaire": "2024-2025",
    "infractions": {
      "total": 6,
      "par_periode": [
        {"periode": "1ère période", "count": 2},
        {"periode": "2ème période", "count": 1},
        {"periode": "3ème période", "count": 3},
        {"periode": "4ème période", "count": 0}
      ],
      "par_gravite": {
        "LEGERE": 3,
        "MOYENNE": 2,
        "GRAVE": 1,
        "TRES_GRAVE": 0
      },
      "details": [
        // ... détails des infractions
      ]
    },
    "sanctions": {
      "total": 3,
      "types": [
        {"type": "AVERTISSEMENT", "count": 2},
        {"type": "RETENUE", "count": 1}
      ],
      "details": [
        // ... détails des sanctions
      ]
    },
    "convocations": {
      "total": 1,
      "honorees": 1,
      "non_honorees": 0,
      "details": [
        // ... détails des convocations
      ]
    },
    "tendance": "AMÉLIORATION",
    "commentaire_general": "L'élève a montré une amélioration significative de son comportement au cours du dernier trimestre.",
    "date_generation": "2025-05-25T16:00:00Z",
    "genere_par": "Directeur de Discipline",
    "url_pdf": "/api/v1/discipline/rapports/eleve/123?format=pdf"
  }
}
```

### Journal des actions disciplinaires

#### Enregistrer une action disciplinaire

```
POST /api/v1/discipline/actions/log
```

**Description**: Enregistre une action disciplinaire dans le journal du système.

**Rôles autorisés**: Directeur de discipline, Préfet, Titulaire, Système

**Corps de la requête**:
```json
{
  "eleve_id": 123,
  "type_action": "notification_absence",
  "date": "2025-05-25T10:30:00Z",
  "utilisateur": "directeur_discipline",
  "details": "Notification envoyée pour 3 absences consécutives"
}
```

**Réponse réussie (201 Created)**:
```json
{
  "success": true,
  "data": {
    "id": 1234,
    "eleve_id": 123,
    "type_action": "notification_absence",
    "date": "2025-05-25T10:30:00Z",
    "utilisateur": "directeur_discipline",
    "details": "Notification envoyée pour 3 absences consécutives"
  },
  "message": "Action disciplinaire enregistrée"
}
```

#### Consulter le journal des actions disciplinaires

```
GET /api/v1/discipline/actions/journal
```

**Description**: Récupère le journal des actions disciplinaires.

**Rôles autorisés**: Directeur de discipline, Préfet

**Paramètres de requête**:
- `eleve_id` (optionnel): Filtrer par élève.
- `type_action` (optionnel): Filtrer par type d'action.
- `date_debut` (optionnel): Date de début au format YYYY-MM-DD.
- `date_fin` (optionnel): Date de fin au format YYYY-MM-DD.
- `page` (optionnel): Numéro de page pour la pagination. Par défaut: 1.
- `limit` (optionnel): Nombre d'éléments par page. Par défaut: 20.

**Réponse réussie (200 OK)**:
```json
{
  "success": true,
  "data": {
    "actions": [
      {
        "id": 1234,
        "eleve": {
          "id": 123,
          "nom": "Dupont",
          "prenom": "Jean",
          "classe": "7A"
        },
        "type_action": "notification_absence",
        "date": "2025-05-25T10:30:00Z",
        "utilisateur": "directeur_discipline",
        "details": "Notification envoyée pour 3 absences consécutives"
      },
      // ... autres actions
    ],
    "total": 45
  },
  "pagination": {
    "page": 1,
    "limit": 20,
    "total_pages": 3,
    "total_items": 45
  }
}
```

## Modèles de données

### Infraction
```json
{
  "id": 567,
  "eleve_id": 123,
  "type_id": 2,
  "date_infraction": "2025-05-25",
  "lieu": "Cour de récréation",
  "description": "Altercation verbale avec un autre élève",
  "details_supplementaires": "L'élève a refusé de s'excuser après plusieurs demandes",
  "rapporteur_id": "user_id",
  "date_rapport": "2025-05-25T09:30:00Z",
  "statut": "EN_ATTENTE",
  "decision": null,
  "traite_par": null,
  "date_traitement": null,
  "parents_notifies": false,
  "notification_date": null
}
```

### Sanction
```json
{
  "id": 890,
  "infraction_id": 567,
  "type_sanction": "AVERTISSEMENT",
  "description": "Avertissement écrit avec engagement de non-récidive",
  "details": "L'élève devra présenter des excuses écrites",
  "date_debut": "2025-05-26",
  "date_fin": null,
  "decidee_par": "user_id",
  "date_decision": "2025-05-25T14:20:00Z",
  "statut": "EN_ATTENTE",
  "commentaire": null,
  "mis_a_jour_par": null,
  "date_mise_a_jour": null
}
```

### Convocation
```json
{
  "id": 345,
  "eleve_id": 123,
  "motif": "Discussion sur le comportement récent",
  "details": "Suite aux récentes infractions disciplinaires...",
  "date_convocation": "2025-05-30T14:00:00Z",
  "lieu": "Bureau du directeur de discipline",
  "emise_par": "user_id",
  "date_emission": "2025-05-25T15:00:00Z",
  "statut": "ENVOYEE",
  "date_rencontre": null,
  "commentaire": null,
  "decision": null,
  "notification_envoyee": true,
  "notification_date": "2025-05-25T15:05:00Z",
  "url_pdf": "/storage/convocations/345.pdf"
}
```

### ActionDisciplinaire
```json
{
  "id": 1234,
  "eleve_id": 123,
  "type_action": "notification_absence",
  "date": "2025-05-25T10:30:00Z",
  "utilisateur": "directeur_discipline",
  "details": "Notification envoyée pour 3 absences consécutives"
}
```

## Codes d'erreur

- `INFRACTION_NOT_FOUND`: L'infraction spécifiée n'existe pas
- `SANCTION_ALREADY_APPLIED`: Une sanction a déjà été appliquée pour cette infraction
- `INSUFFICIENT_PERMISSIONS`: Permissions insuffisantes pour cette action
- `INVALID_INFRACTION_STATUS`: Statut d'infraction invalide pour cette opération
- `PARENT_NOTIFICATION_FAILED`: Échec de la notification aux parents
- `CONVOCATION_DATE_INVALID`: Date de convocation invalide
- `STUDENT_NOT_FOUND`: L'élève spécifié n'existe pas
- `ACTION_LOG_FAILED`: Échec de l'enregistrement dans le journal des actions
