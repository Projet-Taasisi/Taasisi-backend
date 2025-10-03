# API de Gestion des Points

Cette API gère toutes les fonctionnalités liées à l'évaluation des élèves, à l'enregistrement des points et à la génération des bulletins, principalement utilisée par les enseignants et le directeur des études.

## Base URL

`/api/v1/points`

## Endpoints

### Évaluations

#### Créer une nouvelle évaluation

```
POST /api/v1/points/evaluations
```

**Description**: Permet à un enseignant de créer une nouvelle évaluation pour un cours.

**Rôles autorisés**: Enseignant, Directeur des études

**Corps de la requête**:
```json
{
  "cours_id": 123,
  "type_id": 2,
  "periode_id": 1,
  "date": "2025-06-15",
  "titre": "Interrogation sur les équations différentielles",
  "description": "Chapitre 5 du manuel: résolution des équations différentielles du premier ordre",
  "maximum": 20.0,
  "publiee": false
}
```

**Réponse réussie (201 Created)**:
```json
{
  "success": true,
  "data": {
    "id": 456,
    "cours_id": 123,
    "type_id": 2,
    "periode_id": 1,
    "date": "2025-06-15",
    "titre": "Interrogation sur les équations différentielles",
    "description": "Chapitre 5 du manuel: résolution des équations différentielles du premier ordre",
    "maximum": 20.0,
    "publiee": false,
    "created_at": "2025-05-25T10:15:30Z"
  },
  "message": "Évaluation créée avec succès"
}
```

#### Récupérer les évaluations d'un cours

```
GET /api/v1/points/cours/{cours_id}/evaluations
```

**Description**: Récupère toutes les évaluations pour un cours spécifique.

**Rôles autorisés**: Enseignant (du cours), Directeur des études, Titulaire (de la classe), Préfet

**Paramètres de chemin**:
- `cours_id`: ID du cours concerné.

**Paramètres de requête**:
- `periode_id` (optionnel): Filtrer par période.
- `publiees` (optionnel): Filtrer les évaluations publiées (true) ou non publiées (false).

**Réponse réussie (200 OK)**:
```json
{
  "success": true,
  "data": {
    "evaluations": [
      {
        "id": 456,
        "cours_id": 123,
        "type": {
          "id": 2,
          "code": "INTERRO",
          "nom": "Interrogation",
          "ponderation": 1.0
        },
        "periode": {
          "id": 1,
          "numero": 1,
          "libelle": "1ère période"
        },
        "date": "2025-06-15",
        "titre": "Interrogation sur les équations différentielles",
        "description": "Chapitre 5 du manuel",
        "maximum": 20.0,
        "publiee": false,
        "moyenne_classe": 12.5,
        "points_enregistres": 18,
        "points_manquants": 2
      },
      // ... autres évaluations
    ],
    "total": 5
  }
}
```

#### Publier/dépublier une évaluation

```
PATCH /api/v1/points/evaluations/{evaluation_id}/publication
```

**Description**: Modifie le statut de publication d'une évaluation.

**Rôles autorisés**: Enseignant (du cours), Directeur des études

**Paramètres de chemin**:
- `evaluation_id`: ID de l'évaluation concernée.

**Corps de la requête**:
```json
{
  "publiee": true
}
```

**Réponse réussie (200 OK)**:
```json
{
  "success": true,
  "data": {
    "id": 456,
    "publiee": true,
    "updated_at": "2025-05-25T14:30:00Z"
  },
  "message": "Statut de publication mis à jour"
}
```

### Points

#### Enregistrer les points d'une évaluation

```
POST /api/v1/points/evaluations/{evaluation_id}/points
```

**Description**: Permet à un enseignant d'enregistrer les points des élèves pour une évaluation.

**Rôles autorisés**: Enseignant (du cours), Directeur des études

**Paramètres de chemin**:
- `evaluation_id`: ID de l'évaluation concernée.

**Corps de la requête**:
```json
{
  "points": [
    {
      "eleve_id": 101,
      "valeur": 16.5,
      "commentaire": "Excellent travail"
    },
    {
      "eleve_id": 102,
      "valeur": 12.0,
      "commentaire": "Quelques erreurs de calcul"
    },
    // ... autres élèves
  ]
}
```

**Réponse réussie (200 OK)**:
```json
{
  "success": true,
  "data": {
    "enregistres": 15,
    "evaluation_id": 456,
    "updated_at": "2025-05-25T15:20:00Z"
  },
  "message": "Points enregistrés avec succès"
}
```

#### Récupérer les points d'un élève pour une période

```
GET /api/v1/points/eleves/{eleve_id}/periode/{periode_id}
```

**Description**: Récupère tous les points d'un élève pour une période spécifique.

**Rôles autorisés**: Enseignant (de l'élève), Titulaire (de la classe), Directeur des études, Préfet, Parent (de l'élève), Élève (lui-même)

**Paramètres de chemin**:
- `eleve_id`: ID de l'élève concerné.
- `periode_id`: ID de la période concernée.

**Réponse réussie (200 OK)**:
```json
{
  "success": true,
  "data": {
    "eleve": {
      "id": 101,
      "nom": "Dubois",
      "prenom": "Marie",
      "classe": "8B"
    },
    "periode": {
      "id": 1,
      "numero": 1,
      "libelle": "1ère période"
    },
    "points": [
      {
        "id": 789,
        "evaluation": {
          "id": 456,
          "titre": "Interrogation sur les équations différentielles",
          "date": "2025-06-15",
          "maximum": 20.0,
          "cours": {
            "id": 123,
            "matiere": "Mathématiques"
          }
        },
        "valeur": 16.5,
        "pourcentage": 82.5,
        "commentaire": "Excellent travail",
        "enregistre_le": "2025-05-25T15:20:00Z"
      },
      // ... autres points
    ],
    "moyennes_par_cours": [
      {
        "cours_id": 123,
        "matiere": "Mathématiques",
        "moyenne": 15.3,
        "ponderation": 4,
        "rang": 2
      },
      // ... autres cours
    ],
    "moyenne_generale": 14.8,
    "rang_classe": 3,
    "statut_paiement": "EN_REGLE"
  }
}
```

**Réponse pour élève non en règle**:  
Si l'élève n'est pas en règle avec les frais de scolarité et que la demande provient de l'élève ou du parent, les points ne seront pas inclus dans la réponse.

```json
{
  "success": true,
  "data": {
    "eleve": {
      "id": 101,
      "nom": "Dubois",
      "prenom": "Marie",
      "classe": "8B"
    },
    "periode": {
      "id": 1,
      "numero": 1,
      "libelle": "1ère période"
    },
    "message": "Les points ne sont pas disponibles. Veuillez régulariser votre situation administrative.",
    "statut_paiement": "EN_RETARD"
  }
}
```

### Bulletins

#### Générer les bulletins d'une classe

```
POST /api/v1/points/bulletins/classe/{classe_id}/periode/{periode_id}
```

**Description**: Génère les bulletins pour tous les élèves d'une classe pour une période spécifique.

**Rôles autorisés**: Directeur des études, Titulaire (de la classe), Préfet

**Paramètres de chemin**:
- `classe_id`: ID de la classe concernée.
- `periode_id`: ID de la période concernée.

**Corps de la requête**:
```json
{
  "inclure_commentaires": true,
  "commentaire_general": "Bulletins de la première période"
}
```

**Réponse réussie (200 OK)**:
```json
{
  "success": true,
  "data": {
    "bulletins_generes": 25,
    "classe_id": 456,
    "periode_id": 1,
    "date_generation": "2025-05-25T16:30:00Z"
  },
  "message": "Bulletins générés avec succès"
}
```

#### Récupérer le bulletin d'un élève

```
GET /api/v1/points/bulletins/eleve/{eleve_id}/periode/{periode_id}
```

**Description**: Récupère le bulletin d'un élève pour une période spécifique.

**Rôles autorisés**: Directeur des études, Titulaire (de la classe), Préfet, Parent (de l'élève), Élève (lui-même)

**Paramètres de chemin**:
- `eleve_id`: ID de l'élève concerné.
- `periode_id`: ID de la période concernée.

**Paramètres de requête**:
- `format` (optionnel): Format de sortie (json, pdf). Par défaut: json.

**Réponse réussie (200 OK)**:
```json
{
  "success": true,
  "data": {
    "bulletin": {
      "id": 321,
      "eleve": {
        "id": 101,
        "nom": "Dubois",
        "prenom": "Marie",
        "classe": "8B"
      },
      "periode": {
        "id": 1,
        "numero": 1,
        "libelle": "1ère période",
        "annee_scolaire": "2024-2025"
      },
      "resultats_par_cours": [
        {
          "cours_id": 123,
          "matiere": "Mathématiques",
          "enseignant": "M. Bernard",
          "ponderation": 4,
          "moyenne": 15.3,
          "pourcentage": 76.5,
          "rang": 2,
          "appreciation": "Bon travail, poursuivez vos efforts"
        },
        // ... autres cours
      ],
      "moyenne_generale": 14.8,
      "pourcentage_general": 74.0,
      "rang_classe": 3,
      "effectif_classe": 25,
      "absences_justifiees": 2,
      "absences_non_justifiees": 1,
      "retards": 3,
      "commentaire_general": "Élève sérieuse et appliquée. Poursuivez vos efforts.",
      "commentaire_directeur": "Bon début d'année. Continuez ainsi.",
      "date_generation": "2025-05-25T16:30:00Z",
      "date_publication": "2025-05-28T10:00:00Z",
      "url_pdf": "/api/v1/points/bulletins/eleve/101/periode/1?format=pdf"
    },
    "statut_paiement": "EN_REGLE"
  }
}
```

**Réponse pour élève non en règle**:  
Si l'élève n'est pas en règle avec les frais de scolarité et que la demande provient de l'élève ou du parent, les résultats détaillés ne seront pas inclus dans la réponse.

```json
{
  "success": true,
  "data": {
    "message": "Le bulletin n'est pas disponible. Veuillez régulariser votre situation administrative.",
    "statut_paiement": "EN_RETARD"
  }
}
```

#### Publier les bulletins d'une classe

```
PATCH /api/v1/points/bulletins/classe/{classe_id}/periode/{periode_id}/publication
```

**Description**: Publie les bulletins d'une classe pour une période spécifique.

**Rôles autorisés**: Directeur des études, Préfet

**Paramètres de chemin**:
- `classe_id`: ID de la classe concernée.
- `periode_id`: ID de la période concernée.

**Corps de la requête**:
```json
{
  "publier": true,
  "notification": true,
  "message_notification": "Les bulletins de la première période sont disponibles"
}
```

**Réponse réussie (200 OK)**:
```json
{
  "success": true,
  "data": {
    "bulletins_publies": 25,
    "notifications_envoyees": 25,
    "date_publication": "2025-05-28T10:00:00Z"
  },
  "message": "Bulletins publiés avec succès"
}
```

### Périodes et clôture

#### Clôturer une période

```
PATCH /api/v1/points/periodes/{periode_id}/cloture
```

**Description**: Clôture une période, empêchant toute modification ultérieure des points (sauf par le directeur des études).

**Rôles autorisés**: Directeur des études, Préfet

**Paramètres de chemin**:
- `periode_id`: ID de la période concernée.

**Corps de la requête**:
```json
{
  "cloturee": true,
  "commentaire": "Clôture de la première période"
}
```

**Réponse réussie (200 OK)**:
```json
{
  "success": true,
  "data": {
    "periode_id": 1,
    "cloturee": true,
    "date_cloture": "2025-05-30T12:00:00Z"
  },
  "message": "Période clôturée avec succès"
}
```

#### Réouvrir exceptionnellement une période

```
PATCH /api/v1/points/periodes/{periode_id}/reouverture
```

**Description**: Réouvre exceptionnellement une période clôturée pour permettre des corrections.

**Rôles autorisés**: Directeur des études, Préfet

**Paramètres de chemin**:
- `periode_id`: ID de la période concernée.

**Corps de la requête**:
```json
{
  "motif": "Correction d'erreurs dans les points de mathématiques",
  "duree_heures": 24
}
```

**Réponse réussie (200 OK)**:
```json
{
  "success": true,
  "data": {
    "periode_id": 1,
    "reouverture_jusqu'a": "2025-05-31T12:00:00Z",
    "motif": "Correction d'erreurs dans les points de mathématiques"
  },
  "message": "Période réouverte temporairement"
}
```

### Palmarès et statistiques

#### Générer le palmarès d'une classe

```
GET /api/v1/points/palmares/classe/{classe_id}/periode/{periode_id}
```

**Description**: Génère le palmarès d'une classe pour une période spécifique.

**Rôles autorisés**: Directeur des études, Titulaire (de la classe), Préfet, Enseignant (de la classe)

**Paramètres de chemin**:
- `classe_id`: ID de la classe concernée.
- `periode_id`: ID de la période concernée.

**Paramètres de requête**:
- `format` (optionnel): Format de sortie (json, pdf, excel). Par défaut: json.

**Réponse réussie (200 OK)**:
```json
{
  "success": true,
  "data": {
    "classe": {
      "id": 456,
      "code": "8B",
      "niveau": "HUITIEME",
      "titulaire": "M. Martin"
    },
    "periode": {
      "id": 1,
      "numero": 1,
      "libelle": "1ère période",
      "annee_scolaire": "2024-2025"
    },
    "eleves": [
      {
        "rang": 1,
        "eleve_id": 105,
        "nom": "Petit",
        "prenom": "Thomas",
        "moyenne": 16.2,
        "pourcentage": 81.0,
        "appreciation": "Excellent"
      },
      {
        "rang": 2,
        "eleve_id": 103,
        "nom": "Martin",
        "prenom": "Pierre",
        "moyenne": 15.8,
        "pourcentage": 79.0,
        "appreciation": "Très bien"
      },
      // ... autres élèves
    ],
    "statistiques": {
      "effectif": 25,
      "moyenne_classe": 13.5,
      "reussite": 80,
      "meilleure_moyenne": 16.2,
      "moins_bonne_moyenne": 8.5
    },
    "date_generation": "2025-05-25T17:15:00Z"
  }
}
```

#### Obtenir les statistiques de performance par matière

```
GET /api/v1/points/statistiques/classe/{classe_id}/periode/{periode_id}/matieres
```

**Description**: Récupère les statistiques de performance par matière pour une classe.

**Rôles autorisés**: Directeur des études, Titulaire (de la classe), Préfet, Enseignant (de la classe)

**Paramètres de chemin**:
- `classe_id`: ID de la classe concernée.
- `periode_id`: ID de la période concernée.

**Réponse réussie (200 OK)**:
```json
{
  "success": true,
  "data": {
    "classe": {
      "id": 456,
      "code": "8B"
    },
    "periode": {
      "id": 1,
      "numero": 1,
      "libelle": "1ère période"
    },
    "matieres": [
      {
        "matiere_id": 1,
        "nom": "Mathématiques",
        "moyenne": 14.2,
        "pourcentage_reussite": 85,
        "meilleure_note": 19.0,
        "moins_bonne_note": 7.5
      },
      {
        "matiere_id": 2,
        "nom": "Français",
        "moyenne": 12.8,
        "pourcentage_reussite": 75,
        "meilleure_note": 18.0,
        "moins_bonne_note": 6.0
      },
      // ... autres matières
    ]
  }
}
```

## Modèles de données

### Évaluation
```json
{
  "id": 456,
  "cours_id": 123,
  "type_id": 2,
  "periode_id": 1,
  "date": "2025-06-15",
  "titre": "Interrogation sur les équations différentielles",
  "description": "Chapitre 5 du manuel",
  "maximum": 20.0,
  "publiee": false,
  "created_at": "2025-05-25T10:15:30Z",
  "updated_at": "2025-05-25T10:15:30Z"
}
```

### Point
```json
{
  "id": 789,
  "evaluation_id": 456,
  "eleve_id": 101,
  "valeur": 16.5,
  "commentaire": "Excellent travail",
  "enregistre_par": "user_id",
  "enregistre_le": "2025-05-25T15:20:00Z",
  "modifie_par": null,
  "modifie_le": null
}
```

### Bulletin
```json
{
  "id": 321,
  "eleve_id": 101,
  "periode_id": 1,
  "moyenne_generale": 14.8,
  "rang": 3,
  "commentaire_general": "Élève sérieuse et appliquée. Poursuivez vos efforts.",
  "commentaire_directeur": "Bon début d'année. Continuez ainsi.",
  "genere_par": "user_id",
  "genere_le": "2025-05-25T16:30:00Z",
  "publie": true,
  "date_publication": "2025-05-28T10:00:00Z",
  "url_pdf": "/storage/bulletins/321.pdf"
}
```

## Codes d'erreur

- `EVALUATION_NOT_FOUND`: L'évaluation spécifiée n'existe pas
- `PERIOD_CLOSED`: La période est clôturée, modification impossible
- `INSUFFICIENT_PERMISSIONS`: Permissions insuffisantes pour cette action
- `INVALID_POINTS`: Les points soumis sont invalides (hors plage)
- `STUDENT_NOT_IN_CLASS`: L'élève n'appartient pas à cette classe
- `PAYMENT_STATUS_RESTRICTED`: Accès restreint en raison du statut de paiement
- `BULLETINS_ALREADY_PUBLISHED`: Les bulletins sont déjà publiés
- `EVALUATION_NOT_COMPLETE`: L'évaluation n'est pas complète (points manquants)
