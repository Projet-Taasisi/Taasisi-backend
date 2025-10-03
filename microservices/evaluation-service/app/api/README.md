# Documentation des API du Service d'Évaluation

Ce document définit les contrats d'API pour le service d'évaluation, incluant les points de terminaison disponibles, les méthodes HTTP supportées, et les formats de requête et de réponse.

## Structure générale des points de terminaison

Tous les points de terminaison suivent la structure de base suivante :

```
/api/v1/{ressource}
```

Les principales ressources du service d'évaluation sont :
- `/api/v1/evaluations` - Gestion des évaluations (interrogations, devoirs, examens)
- `/api/v1/bulletins` - Gestion des bulletins scolaires
- `/api/v1/periodes` - Gestion des périodes académiques
- `/api/v1/validations` - Processus de validation et modifications post-clôture

## Format des réponses

Toutes les réponses API suivent un format standardisé :

- Succès (200/201) : Le corps de la réponse contient directement les données demandées
- Erreur (4xx/5xx) : Le corps de la réponse contient un objet avec les champs `detail` et éventuellement `errors`

## Authentification et Autorisation

Tous les points de terminaison nécessitent une authentification via JWT. Les différents niveaux d'accès sont :
- Enseignant : Création et modification de ses propres évaluations et notes
- Titulaire : Accès aux bulletins et évaluations de sa classe
- Directeur des études : Modifications post-clôture et supervision globale
- Préfet : Accès complet en lecture et écriture

## Points de terminaison détaillés

### Évaluations

#### GET /evaluations
Récupère la liste des évaluations avec filtres optionnels.

**Paramètres de requête :**
- `cours_id` : Filtrer par cours
- `enseignant_id` : Filtrer par enseignant
- `periode_id` : Filtrer par période
- `type_evaluation` : Filtrer par type (INTERROGATION, DEVOIR, EXAMEN)
- `est_cloturee` : Filtrer par statut de clôture (true/false)
- `date_debut` : Date de début pour filtrer (YYYY-MM-DD)
- `date_fin` : Date de fin pour filtrer (YYYY-MM-DD)

**Rôle requis :** Tout utilisateur authentifié

#### GET /evaluations/{id}
Récupère les détails d'une évaluation spécifique avec ses statistiques.

**Rôle requis :** Tout utilisateur authentifié

#### POST /evaluations
Crée une nouvelle évaluation.

**Corps de la requête :**
```json
{
  "titre": "Interrogation de mathématiques",
  "description": "Chapitre 3: Équations différentielles",
  "cours_id": 1,
  "enseignant_id": 5,
  "periode_id": 2,
  "date": "2025-06-10",
  "type": "INTERROGATION",
  "ponderation": 20,
  "tenant_id": "ecole_123"
}
```

**Rôle requis :** Enseignant ou supérieur

#### PUT /evaluations/{id}
Met à jour une évaluation existante.

**Rôle requis :** Enseignant créateur ou supérieur

#### DELETE /evaluations/{id}
Supprime une évaluation.

**Rôle requis :** Directeur des études ou supérieur

#### POST /evaluations/{id}/cloturer
Clôture une évaluation, empêchant les modifications ultérieures.

**Rôle requis :** Enseignant créateur ou supérieur

### Notes

#### POST /evaluations/notes
Crée une nouvelle note d'évaluation.

**Corps de la requête :**
```json
{
  "evaluation_id": 1,
  "eleve_id": 42,
  "valeur": 15.5,
  "commentaire": "Bon travail",
  "tenant_id": "ecole_123"
}
```

**Rôle requis :** Enseignant ou supérieur

#### POST /evaluations/notes/batch
Crée plusieurs notes d'évaluation en une seule requête.

**Rôle requis :** Enseignant ou supérieur

#### GET /evaluations/notes/{id}
Récupère les détails d'une note spécifique.

**Rôle requis :** Tout utilisateur authentifié

#### PUT /evaluations/notes/{id}
Met à jour une note existante, avec justification obligatoire si la période est clôturée.

**Rôle requis :** Enseignant créateur ou supérieur

### Bulletins et Périodes

Des points d'accès similaires existent pour la gestion des bulletins et des périodes académiques. Référez-vous à la documentation spécifique dans les fichiers correspondants pour plus de détails.

### Audit et Traçabilité

#### GET /evaluations/notes/audit
Récupère l'historique des modifications de notes avec filtres optionnels.

**Paramètres de requête :**
- `note_id` : Filtrer par ID de note
- `date_debut` : Filtrer par date de début
- `date_fin` : Filtrer par date de fin
- `user_id` : Filtrer par utilisateur ayant effectué la modification

**Rôle requis :** Directeur des études ou supérieur
