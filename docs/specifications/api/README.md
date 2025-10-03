# Spécification de l'API

Ce document décrit les endpoints API du système de gestion scolaire, organisés par domaine fonctionnel et rôle d'utilisateur.

## Structure générale de l'API

L'API est organisée selon une architecture RESTful avec les conventions suivantes :

- Base URL: `/api/v1`
- Format de réponse: JSON
- Authentification: JWT via header `Authorization: Bearer {token}`
- Gestion des erreurs: Codes HTTP standards + détails JSON
- Pagination: Paramètres `page` et `limit` pour les listes

## Index des API par domaine

- [API d'authentification](./auth.md)
- [API de gestion des présences](./presences.md)
- [API de gestion des points](./points.md)
- [API de discipline](./discipline.md)
- [API des communications](./communications.md)
- [API de gestion académique](./academique.md)
- [API de rapports](./rapports.md)
- [API pour les parents](./parents.md)
- [API pour les administrateurs](./admin.md)

## Standards et conventions

### Format des requêtes

- GET: Récupération de ressources
- POST: Création de nouvelles ressources
- PUT: Mise à jour complète d'une ressource
- PATCH: Mise à jour partielle d'une ressource
- DELETE: Suppression d'une ressource

### Format des réponses

#### Réponse réussie (2xx)
```json
{
  "success": true,
  "data": { ... },
  "message": "Description optionnelle du succès"
}
```

#### Réponse d'erreur (4xx, 5xx)
```json
{
  "success": false,
  "error": {
    "code": "ERROR_CODE",
    "message": "Description de l'erreur",
    "details": { ... }
  }
}
```

### Gestion de la pagination

Pour les endpoints retournant des listes, la pagination est implémentée comme suit:

```json
{
  "success": true,
  "data": [ ... ],
  "pagination": {
    "total": 100,
    "page": 2,
    "limit": 20,
    "pages": 5
  }
}
```

### Filtrage et tri

- Filtrage: Via paramètres de requête, ex: `/api/v1/eleves?classe=7A&statut=actif`
- Tri: Via paramètre `sort`, ex: `/api/v1/eleves?sort=nom,prenom,-date_inscription`

### Validation des données

Toutes les entrées sont validées selon les schémas Pydantic spécifiés dans la documentation de chaque endpoint.

## Sécurité et contrôle d'accès

L'accès aux endpoints est contrôlé par rôle:

- Préfet: Accès complet à toutes les ressources
- Directeur des études: Accès aux ressources académiques et d'évaluation
- Directeur de discipline: Accès aux présences et données disciplinaires
- Enseignant: Accès limité aux classes et matières assignées
- Parent: Accès uniquement aux données de leurs enfants
- Élève: Accès en lecture seule à leurs propres données

## Exemples d'utilisation

Des exemples d'utilisation sont fournis pour chaque endpoint dans leur documentation respective.

## Versioning

L'API utilise un versionnement dans l'URL (v1) pour permettre des évolutions futures sans casser la compatibilité.
