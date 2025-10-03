# Cas d'utilisation : Directeur de Discipline

## Description du rôle
Le directeur de discipline est responsable du suivi de la ponctualité et de la fréquentation des élèves, de la gestion de la discipline et du signalement des retards aux parents.

## Cas d'utilisation principaux

### 1. Suivi des absences et retards
| ID | UC-DD-001 |
|----|-----------|
| **Nom** | Consultation du tableau de bord des absences |
| **Acteur principal** | Directeur de discipline |
| **Acteurs secondaires** | Système |
| **Description** | Le directeur consulte les statistiques journalières des absences et retards |
| **Préconditions** | Le directeur est authentifié avec les droits appropriés |
| **Flux principal** | 1. Le directeur accède au tableau de bord<br>2. Le système affiche les statistiques du jour<br>3. Le système présente le classement des classes par taux de présence<br>4. Le système liste les élèves avec absences consécutives |
| **Flux alternatifs** | - Le directeur peut filtrer les données par niveau de classe<br>- Le directeur peut sélectionner une date différente |
| **Postconditions** | Les données d'absences sont affichées |
| **Exigences non-fonctionnelles** | Temps de chargement < 2 secondes |

### 2. Notification aux parents
| ID | UC-DD-002 |
|----|-----------|
| **Nom** | Envoi de notifications d'absence aux parents |
| **Acteur principal** | Directeur de discipline |
| **Acteurs secondaires** | Système, Parents |
| **Description** | Le directeur envoie des notifications aux parents d'élèves absents |
| **Préconditions** | - Le directeur est authentifié<br>- Des absences sont enregistrées dans le système |
| **Flux principal** | 1. Le directeur identifie un élève absent<br>2. Le directeur déclenche l'envoi d'une notification<br>3. Le système envoie la notification aux parents<br>4. Le système confirme l'envoi |
| **Flux alternatifs** | - Notification à tous les parents d'élèves absents en une seule action<br>- Échec de l'envoi avec message d'erreur |
| **Postconditions** | - Notification envoyée<br>- L'action est enregistrée dans le journal du système |
| **Exigences non-fonctionnelles** | - Notification délivrée en moins de 5 minutes |

### 3. Comparaison des taux de présence entre classes
| ID | UC-DD-003 |
|----|-----------|
| **Nom** | Analyse comparative des taux de présence |
| **Acteur principal** | Directeur de discipline |
| **Description** | Le directeur compare les statistiques d'assiduité entre différentes classes |
| **Préconditions** | Les données de présence sont disponibles |
| **Flux principal** | 1. Le directeur sélectionne plusieurs classes à comparer<br>2. Le système génère un graphique comparatif<br>3. Le système affiche les tendances et statistiques |
| **Flux alternatifs** | - Comparaison sur une période personnalisée<br>- Export des données en format CSV |
| **Postconditions** | Données comparatives affichées |

### 4. Gestion des actions disciplinaires
| ID | UC-DD-004 |
|----|-----------|
| **Nom** | Création d'infractions disciplinaires |
| **Acteur principal** | Directeur de discipline |
| **Acteurs secondaires** | Élève, Parents |
| **Description** | Le directeur enregistre une infraction disciplinaire suite à des absences répétées |
| **Préconditions** | L'élève a des absences non justifiées |
| **Flux principal** | 1. Le directeur sélectionne un élève<br>2. Le directeur crée une nouvelle infraction<br>3. Le système enregistre l'infraction<br>4. Le système notifie les parents |
| **Flux alternatifs** | - Génération d'une convocation pour les parents<br>- Programmation d'un entretien |
| **Postconditions** | - Infraction enregistrée dans le dossier de l'élève<br>- Parents notifiés |

### 5. Consultation de l'historique d'assiduité
| ID | UC-DD-005 |
|----|-----------|
| **Nom** | Consultation de l'historique d'un élève |
| **Acteur principal** | Directeur de discipline |
| **Description** | Le directeur consulte l'historique complet d'assiduité d'un élève |
| **Préconditions** | L'élève est enregistré dans le système |
| **Flux principal** | 1. Le directeur recherche un élève<br>2. Le directeur accède à son historique d'assiduité<br>3. Le système affiche les absences, retards et justifications |
| **Flux alternatifs** | - Filtrage par période<br>- Visualisation des tendances |
| **Postconditions** | Historique affiché |

## Exigences générales

### Exigences fonctionnelles
- Le système doit permettre de filtrer les données par niveau de classe (7ème, 8ème, 1ère-3ème des humanités)
- Le système doit signaler les cas critiques (5 jours ou plus d'absences consécutives)
- Le système doit permettre l'envoi de notifications aux parents individuellement ou en masse
- Le système doit enregistrer toutes les actions disciplinaires dans un journal

### Exigences non-fonctionnelles
- Le système doit charger les données de présence en moins de 3 secondes
- L'interface doit être accessible sur ordinateur et tablette
- Les notifications doivent être envoyées en temps réel
- Les données sensibles doivent être protégées conformément aux règles de confidentialité

## Diagramme de flux simplifié
```
Directeur de discipline -> Tableau de bord -> Visualisation des absences
                                          -> Classement des classes
                                          -> Liste des absences consécutives
                                          -> Envoi de notifications
                                          -> Actions disciplinaires
```
