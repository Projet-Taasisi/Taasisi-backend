# API de Communications

Cette API gère toutes les fonctionnalités liées aux communications officielles, notifications et messages entre les différents acteurs du système scolaire.

## Base URL

`/api/v1/communications`

## Endpoints

### Communications officielles

#### Créer une nouvelle communication

```
POST /api/v1/communications/officielles
```

**Description**: Permet de créer une nouvelle communication officielle à destination du personnel, des parents ou des élèves.

**Rôles autorisés**: Préfet, Directeur des études, Directeur de discipline, Secrétaire

**Corps de la requête**:
```json
{
  "ecole_id": 1,
  "titre": "Modification du calendrier des examens",
  "contenu": "Suite aux récentes perturbations, nous vous informons que le calendrier des examens a été modifié comme suit...",
  "public_cible": "TOUS",
  "date_publication": "2025-05-26T08:00:00Z",
  "important": true,
  "pieces_jointes": [
    {
      "nom": "nouveau_calendrier.pdf",
      "contenu_base64": "base64_encoded_content_here",
      "type_mime": "application/pdf"
    }
  ]
}
```

**Réponse réussie (201 Created)**:
```json
{
  "success": true,
  "data": {
    "id": 123,
    "ecole_id": 1,
    "titre": "Modification du calendrier des examens",
    "contenu": "Suite aux récentes perturbations, nous vous informons que le calendrier des examens a été modifié comme suit...",
    "public_cible": "TOUS",
    "date_creation": "2025-05-25T14:30:00Z",
    "date_publication": "2025-05-26T08:00:00Z",
    "publiee_par": "Préfet",
    "important": true,
    "pieces_jointes": [
      {
        "id": 456,
        "nom": "nouveau_calendrier.pdf",
        "url": "/api/v1/communications/pieces-jointes/456",
        "type_mime": "application/pdf",
        "taille": 1250000
      }
    ],
    "statut": "PROGRAMMEE"
  },
  "message": "Communication créée et programmée pour publication"
}
```

#### Récupérer les communications

```
GET /api/v1/communications/officielles
```

**Description**: Récupère la liste des communications officielles selon les critères spécifiés.

**Rôles autorisés**: Tous les utilisateurs authentifiés

**Paramètres de requête**:
- `ecole_id` (obligatoire): ID de l'école concernée.
- `public_cible` (optionnel): Filtrer par public cible (TOUS, PERSONNEL, PARENTS, ELEVES).
- `date_debut` (optionnel): Date de début au format YYYY-MM-DD.
- `date_fin` (optionnel): Date de fin au format YYYY-MM-DD.
- `important` (optionnel): Filtrer les communications importantes (true, false).
- `archivees` (optionnel): Inclure les communications archivées (true, false). Par défaut: false.
- `page` (optionnel): Numéro de page pour la pagination. Par défaut: 1.
- `limit` (optionnel): Nombre d'éléments par page. Par défaut: 20.

**Réponse réussie (200 OK)**:
```json
{
  "success": true,
  "data": {
    "communications": [
      {
        "id": 123,
        "titre": "Modification du calendrier des examens",
        "apercu": "Suite aux récentes perturbations, nous vous informons que le calendrier des examens a été modifié...",
        "public_cible": "TOUS",
        "date_publication": "2025-05-26T08:00:00Z",
        "publiee_par": "Préfet",
        "important": true,
        "a_pieces_jointes": true,
        "statut": "PROGRAMMEE"
      },
      {
        "id": 122,
        "titre": "Réunion des parents d'élèves",
        "apercu": "Nous avons le plaisir de vous convier à la réunion des parents d'élèves qui se tiendra...",
        "public_cible": "PARENTS",
        "date_publication": "2025-05-20T10:00:00Z",
        "publiee_par": "Préfet",
        "important": false,
        "a_pieces_jointes": false,
        "statut": "PUBLIEE"
      },
      // ... autres communications
    ],
    "non_lues": 3
  },
  "pagination": {
    "page": 1,
    "limit": 20,
    "total_pages": 2,
    "total_items": 25
  }
}
```

#### Récupérer une communication spécifique

```
GET /api/v1/communications/officielles/{communication_id}
```

**Description**: Récupère les détails complets d'une communication officielle.

**Rôles autorisés**: Tous les utilisateurs authentifiés (avec contrôle d'accès selon le public cible)

**Paramètres de chemin**:
- `communication_id`: ID de la communication concernée.

**Réponse réussie (200 OK)**:
```json
{
  "success": true,
  "data": {
    "id": 123,
    "ecole_id": 1,
    "titre": "Modification du calendrier des examens",
    "contenu": "Suite aux récentes perturbations, nous vous informons que le calendrier des examens a été modifié comme suit...\n\nVeuillez consulter le document joint pour le nouveau planning.",
    "contenu_html": "<p>Suite aux récentes perturbations, nous vous informons que le calendrier des examens a été modifié comme suit...</p><p>Veuillez consulter le document joint pour le nouveau planning.</p>",
    "public_cible": "TOUS",
    "date_creation": "2025-05-25T14:30:00Z",
    "date_publication": "2025-05-26T08:00:00Z",
    "publiee_par": {
      "id": 567,
      "nom": "Dupont",
      "prenom": "Michel",
      "role": "PREFET"
    },
    "important": true,
    "pieces_jointes": [
      {
        "id": 456,
        "nom": "nouveau_calendrier.pdf",
        "url": "/api/v1/communications/pieces-jointes/456",
        "type_mime": "application/pdf",
        "taille": 1250000
      }
    ],
    "statut": "PROGRAMMEE",
    "lu": false
  }
}
```

#### Marquer une communication comme lue

```
POST /api/v1/communications/officielles/{communication_id}/lecture
```

**Description**: Marque une communication comme lue par l'utilisateur actuel.

**Rôles autorisés**: Tous les utilisateurs authentifiés

**Paramètres de chemin**:
- `communication_id`: ID de la communication concernée.

**Réponse réussie (200 OK)**:
```json
{
  "success": true,
  "data": {
    "communication_id": 123,
    "lu": true,
    "date_lecture": "2025-05-25T15:45:00Z"
  },
  "message": "Communication marquée comme lue"
}
```

#### Modifier une communication

```
PUT /api/v1/communications/officielles/{communication_id}
```

**Description**: Modifie une communication existante (uniquement si elle n'est pas encore publiée).

**Rôles autorisés**: Préfet, Directeur des études, Directeur de discipline, Secrétaire (auteur de la communication)

**Paramètres de chemin**:
- `communication_id`: ID de la communication concernée.

**Corps de la requête**:
```json
{
  "titre": "MISE À JOUR - Modification du calendrier des examens",
  "contenu": "Suite aux récentes perturbations, nous vous informons que le calendrier des examens a été modifié comme suit...\n\nNOTE IMPORTANTE: Les examens de mathématiques sont reportés au 15 juin.",
  "public_cible": "TOUS",
  "date_publication": "2025-05-26T08:00:00Z",
  "important": true
}
```

**Réponse réussie (200 OK)**:
```json
{
  "success": true,
  "data": {
    "id": 123,
    "titre": "MISE À JOUR - Modification du calendrier des examens",
    "contenu": "Suite aux récentes perturbations, nous vous informons que le calendrier des examens a été modifié comme suit...\n\nNOTE IMPORTANTE: Les examens de mathématiques sont reportés au 15 juin.",
    "public_cible": "TOUS",
    "date_publication": "2025-05-26T08:00:00Z",
    "important": true,
    "modifie_par": "Préfet",
    "date_modification": "2025-05-25T16:00:00Z"
  },
  "message": "Communication mise à jour avec succès"
}
```

#### Archiver une communication

```
PATCH /api/v1/communications/officielles/{communication_id}/archivage
```

**Description**: Archive ou désarchive une communication.

**Rôles autorisés**: Préfet, Directeur des études, Directeur de discipline, Secrétaire (auteur de la communication)

**Paramètres de chemin**:
- `communication_id`: ID de la communication concernée.

**Corps de la requête**:
```json
{
  "archivee": true
}
```

**Réponse réussie (200 OK)**:
```json
{
  "success": true,
  "data": {
    "communication_id": 123,
    "archivee": true,
    "date_archivage": "2025-06-10T09:00:00Z"
  },
  "message": "Communication archivée avec succès"
}
```

### Notifications

#### Récupérer les notifications de l'utilisateur

```
GET /api/v1/communications/notifications
```

**Description**: Récupère les notifications de l'utilisateur actuel.

**Rôles autorisés**: Tous les utilisateurs authentifiés

**Paramètres de requête**:
- `lues` (optionnel): Filtrer les notifications lues (true) ou non lues (false). Par défaut: toutes.
- `type` (optionnel): Filtrer par type de notification (ABSENCE, RETARD, INFRACTION, PAIEMENT, BULLETIN, ANNONCE).
- `page` (optionnel): Numéro de page pour la pagination. Par défaut: 1.
- `limit` (optionnel): Nombre d'éléments par page. Par défaut: 20.

**Réponse réussie (200 OK)**:
```json
{
  "success": true,
  "data": {
    "notifications": [
      {
        "id": 789,
        "type": "ABSENCE",
        "titre": "Absence de votre enfant",
        "apercu": "Votre enfant Marie Dubois était absent le 25 mai 2025",
        "date_envoi": "2025-05-25T10:30:00Z",
        "lue": false,
        "urgent": true
      },
      {
        "id": 788,
        "type": "BULLETIN",
        "titre": "Bulletin de la première période",
        "apercu": "Le bulletin de la première période est maintenant disponible",
        "date_envoi": "2025-05-20T09:00:00Z",
        "lue": true,
        "urgent": false
      },
      // ... autres notifications
    ],
    "non_lues": 5
  },
  "pagination": {
    "page": 1,
    "limit": 20,
    "total_pages": 1,
    "total_items": 15
  }
}
```

#### Récupérer une notification spécifique

```
GET /api/v1/communications/notifications/{notification_id}
```

**Description**: Récupère les détails complets d'une notification.

**Rôles autorisés**: Utilisateur destinataire de la notification

**Paramètres de chemin**:
- `notification_id`: ID de la notification concernée.

**Réponse réussie (200 OK)**:
```json
{
  "success": true,
  "data": {
    "id": 789,
    "type": "ABSENCE",
    "titre": "Absence de votre enfant",
    "contenu": "Madame, Monsieur,\n\nNous vous informons que votre enfant Marie Dubois était absent le 25 mai 2025.\n\nNous vous prions de bien vouloir justifier cette absence dans les plus brefs délais.\n\nCordialement,\nLe Directeur de Discipline",
    "contenu_html": "<p>Madame, Monsieur,</p><p>Nous vous informons que votre enfant Marie Dubois était absent le 25 mai 2025.</p><p>Nous vous prions de bien vouloir justifier cette absence dans les plus brefs délais.</p><p>Cordialement,<br>Le Directeur de Discipline</p>",
    "expediteur": {
      "id": 567,
      "nom": "Martin",
      "prenom": "Jacques",
      "role": "DIRECTEUR_DISCIPLINE"
    },
    "date_envoi": "2025-05-25T10:30:00Z",
    "lue": false,
    "date_lecture": null,
    "urgent": true,
    "reference": {
      "type": "ABSENCE",
      "id": 456,
      "date": "2025-05-25",
      "eleve": {
        "id": 101,
        "nom": "Dubois",
        "prenom": "Marie",
        "classe": "8B"
      }
    },
    "actions": [
      {
        "type": "JUSTIFIER",
        "libelle": "Justifier l'absence",
        "url": "/api/v1/presences/absences/456/justification"
      }
    ]
  }
}
```

#### Marquer une notification comme lue

```
PATCH /api/v1/communications/notifications/{notification_id}/lecture
```

**Description**: Marque une notification comme lue.

**Rôles autorisés**: Utilisateur destinataire de la notification

**Paramètres de chemin**:
- `notification_id`: ID de la notification concernée.

**Réponse réussie (200 OK)**:
```json
{
  "success": true,
  "data": {
    "notification_id": 789,
    "lue": true,
    "date_lecture": "2025-05-25T11:15:00Z"
  },
  "message": "Notification marquée comme lue"
}
```

#### Créer une notification

```
POST /api/v1/communications/notifications
```

**Description**: Crée une nouvelle notification pour un utilisateur.

**Rôles autorisés**: Système, Préfet, Directeur des études, Directeur de discipline, Titulaire

**Corps de la requête**:
```json
{
  "destinataire_id": 234,
  "type": "ABSENCE",
  "titre": "Absence de votre enfant",
  "contenu": "Madame, Monsieur,\n\nNous vous informons que votre enfant Marie Dubois était absent le 25 mai 2025.\n\nNous vous prions de bien vouloir justifier cette absence dans les plus brefs délais.\n\nCordialement,\nLe Directeur de Discipline",
  "urgent": true,
  "reference_id": 456,
  "actions": [
    {
      "type": "JUSTIFIER",
      "libelle": "Justifier l'absence",
      "url": "/api/v1/presences/absences/456/justification"
    }
  ]
}
```

**Réponse réussie (201 Created)**:
```json
{
  "success": true,
  "data": {
    "id": 789,
    "destinataire_id": 234,
    "type": "ABSENCE",
    "titre": "Absence de votre enfant",
    "date_envoi": "2025-05-25T10:30:00Z",
    "urgent": true
  },
  "message": "Notification créée avec succès"
}
```

### Messages

#### Envoyer un message

```
POST /api/v1/communications/messages
```

**Description**: Envoie un message à un autre utilisateur du système.

**Rôles autorisés**: Tous les utilisateurs authentifiés

**Corps de la requête**:
```json
{
  "destinataire_id": 567,
  "sujet": "Question concernant l'examen de mathématiques",
  "contenu": "Bonjour,\n\nJ'aurais besoin de précisions concernant l'examen de mathématiques prévu la semaine prochaine.\n\nCordialement,\nJean Dupont",
  "reponse_a": null
}
```

**Réponse réussie (201 Created)**:
```json
{
  "success": true,
  "data": {
    "id": 901,
    "destinataire": {
      "id": 567,
      "nom": "Martin",
      "prenom": "Jacques"
    },
    "sujet": "Question concernant l'examen de mathématiques",
    "date_envoi": "2025-05-25T16:30:00Z",
    "reponse_a": null
  },
  "message": "Message envoyé avec succès"
}
```

#### Récupérer les messages reçus

```
GET /api/v1/communications/messages/recus
```

**Description**: Récupère les messages reçus par l'utilisateur actuel.

**Rôles autorisés**: Tous les utilisateurs authentifiés

**Paramètres de requête**:
- `lus` (optionnel): Filtrer les messages lus (true) ou non lus (false). Par défaut: tous.
- `expediteur_id` (optionnel): Filtrer par expéditeur.
- `page` (optionnel): Numéro de page pour la pagination. Par défaut: 1.
- `limit` (optionnel): Nombre d'éléments par page. Par défaut: 20.

**Réponse réussie (200 OK)**:
```json
{
  "success": true,
  "data": {
    "messages": [
      {
        "id": 901,
        "expediteur": {
          "id": 123,
          "nom": "Dupont",
          "prenom": "Jean"
        },
        "sujet": "Question concernant l'examen de mathématiques",
        "apercu": "Bonjour, J'aurais besoin de précisions concernant l'examen de mathématiques prévu la semaine prochaine...",
        "date_envoi": "2025-05-25T16:30:00Z",
        "lu": false,
        "a_reponses": false
      },
      // ... autres messages
    ],
    "non_lus": 3
  },
  "pagination": {
    "page": 1,
    "limit": 20,
    "total_pages": 1,
    "total_items": 12
  }
}
```

#### Récupérer les messages envoyés

```
GET /api/v1/communications/messages/envoyes
```

**Description**: Récupère les messages envoyés par l'utilisateur actuel.

**Rôles autorisés**: Tous les utilisateurs authentifiés

**Paramètres de requête**:
- `destinataire_id` (optionnel): Filtrer par destinataire.
- `page` (optionnel): Numéro de page pour la pagination. Par défaut: 1.
- `limit` (optionnel): Nombre d'éléments par page. Par défaut: 20.

**Réponse réussie (200 OK)**:
```json
{
  "success": true,
  "data": {
    "messages": [
      {
        "id": 900,
        "destinataire": {
          "id": 345,
          "nom": "Bernard",
          "prenom": "Marie"
        },
        "sujet": "Réunion de préparation",
        "apercu": "Bonjour Marie, Je vous confirme la réunion de préparation prévue demain à 14h...",
        "date_envoi": "2025-05-24T11:45:00Z",
        "lu": true,
        "a_reponses": true
      },
      // ... autres messages
    ]
  },
  "pagination": {
    "page": 1,
    "limit": 20,
    "total_pages": 1,
    "total_items": 8
  }
}
```

#### Récupérer un message spécifique

```
GET /api/v1/communications/messages/{message_id}
```

**Description**: Récupère les détails complets d'un message.

**Rôles autorisés**: Expéditeur ou destinataire du message

**Paramètres de chemin**:
- `message_id`: ID du message concerné.

**Réponse réussie (200 OK)**:
```json
{
  "success": true,
  "data": {
    "id": 901,
    "expediteur": {
      "id": 123,
      "nom": "Dupont",
      "prenom": "Jean",
      "role": "PARENT"
    },
    "destinataire": {
      "id": 567,
      "nom": "Martin",
      "prenom": "Jacques",
      "role": "ENSEIGNANT"
    },
    "sujet": "Question concernant l'examen de mathématiques",
    "contenu": "Bonjour,\n\nJ'aurais besoin de précisions concernant l'examen de mathématiques prévu la semaine prochaine.\n\nCordialement,\nJean Dupont",
    "contenu_html": "<p>Bonjour,</p><p>J'aurais besoin de précisions concernant l'examen de mathématiques prévu la semaine prochaine.</p><p>Cordialement,<br>Jean Dupont</p>",
    "date_envoi": "2025-05-25T16:30:00Z",
    "lu": true,
    "date_lecture": "2025-05-25T17:00:00Z",
    "reponse_a": null,
    "conversation": [
      {
        "id": 901,
        "expediteur_id": 123,
        "date_envoi": "2025-05-25T16:30:00Z",
        "apercu": "Bonjour, J'aurais besoin de précisions concernant l'examen de mathématiques..."
      },
      {
        "id": 902,
        "expediteur_id": 567,
        "date_envoi": "2025-05-25T17:15:00Z",
        "apercu": "Bonjour, L'examen portera sur les chapitres 5 à 8 du manuel..."
      }
    ]
  }
}
```

#### Marquer un message comme lu

```
PATCH /api/v1/communications/messages/{message_id}/lecture
```

**Description**: Marque un message comme lu.

**Rôles autorisés**: Destinataire du message

**Paramètres de chemin**:
- `message_id`: ID du message concerné.

**Réponse réussie (200 OK)**:
```json
{
  "success": true,
  "data": {
    "message_id": 901,
    "lu": true,
    "date_lecture": "2025-05-25T17:00:00Z"
  },
  "message": "Message marqué comme lu"
}
```

### Pièces jointes

#### Télécharger une pièce jointe

```
GET /api/v1/communications/pieces-jointes/{piece_jointe_id}
```

**Description**: Télécharge une pièce jointe.

**Rôles autorisés**: Utilisateurs ayant accès à la communication/notification associée

**Paramètres de chemin**:
- `piece_jointe_id`: ID de la pièce jointe concernée.

**Réponse réussie (200 OK)**:
Le fichier binaire est retourné avec les en-têtes HTTP appropriés.

## Modèles de données

### Communication
```json
{
  "id": 123,
  "ecole_id": 1,
  "titre": "Modification du calendrier des examens",
  "contenu": "Suite aux récentes perturbations...",
  "date_creation": "2025-05-25T14:30:00Z",
  "date_publication": "2025-05-26T08:00:00Z",
  "publiee_par": "user_id",
  "public_cible": "TOUS",
  "important": true,
  "document_url": "/storage/communications/123.pdf",
  "archivee": false
}
```

### Notification
```json
{
  "id": 789,
  "destinataire_id": 234,
  "expediteur_id": 567,
  "type": "ABSENCE",
  "titre": "Absence de votre enfant",
  "contenu": "Madame, Monsieur, Nous vous informons...",
  "date_envoi": "2025-05-25T10:30:00Z",
  "lue": false,
  "date_lecture": null,
  "urgent": true,
  "reference_id": 456
}
```

### Message
```json
{
  "id": 901,
  "expediteur_id": 123,
  "destinataire_id": 567,
  "sujet": "Question concernant l'examen de mathématiques",
  "contenu": "Bonjour, J'aurais besoin de précisions...",
  "date_envoi": "2025-05-25T16:30:00Z",
  "lu": false,
  "date_lecture": null,
  "reponse_a": null
}
```

### PieceJointe
```json
{
  "id": 456,
  "reference_type": "COMMUNICATION",
  "reference_id": 123,
  "nom": "nouveau_calendrier.pdf",
  "chemin_stockage": "/storage/pieces_jointes/456.pdf",
  "type_mime": "application/pdf",
  "taille": 1250000,
  "date_ajout": "2025-05-25T14:30:00Z"
}
```

## Codes d'erreur

- `COMMUNICATION_NOT_FOUND`: La communication spécifiée n'existe pas
- `NOTIFICATION_NOT_FOUND`: La notification spécifiée n'existe pas
- `MESSAGE_NOT_FOUND`: Le message spécifié n'existe pas
- `PIECE_JOINTE_NOT_FOUND`: La pièce jointe spécifiée n'existe pas
- `UNAUTHORIZED_ACCESS`: Accès non autorisé à cette ressource
- `ALREADY_PUBLISHED`: La communication est déjà publiée et ne peut être modifiée
- `INVALID_RECIPIENT`: Le destinataire spécifié est invalide
- `ATTACHMENT_TOO_LARGE`: La pièce jointe est trop volumineuse
- `INVALID_MIME_TYPE`: Type de fichier non autorisé pour les pièces jointes
