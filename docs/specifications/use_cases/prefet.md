# Cas d'utilisation : Préfet

## Description du rôle
Le préfet est responsable de la supervision des enseignants, du suivi de leurs prestations et de la gestion globale de l'établissement scolaire. Il occupe le plus haut rang dans la hiérarchie administrative de l'école.

## Cas d'utilisation principaux

### 1. Supervision des enseignants
| ID | UC-PRF-001 |
|----|-----------|
| **Nom** | Supervision et évaluation des enseignants |
| **Acteur principal** | Préfet |
| **Acteurs secondaires** | Enseignants, Directeur des études |
| **Description** | Le préfet supervise et évalue les performances des enseignants |
| **Préconditions** | Le préfet est authentifié avec les droits appropriés |
| **Flux principal** | 1. Le préfet accède au tableau de bord de supervision<br>2. Le système affiche la liste des enseignants avec leurs indicateurs de performance<br>3. Le préfet sélectionne un enseignant<br>4. Le système affiche les détails de performance et les évaluations précédentes |
| **Flux alternatifs** | - Le préfet peut filtrer par département ou matière<br>- Le préfet peut ajouter une nouvelle évaluation |
| **Postconditions** | Les données de supervision sont affichées ou mises à jour |
| **Exigences non-fonctionnelles** | Interface intuitive permettant une vue d'ensemble rapide |

### 2. Gestion des communications officielles
| ID | UC-PRF-002 |
|----|-----------|
| **Nom** | Diffusion de communications officielles |
| **Acteur principal** | Préfet |
| **Acteurs secondaires** | Système, Personnel, Parents, Élèves |
| **Description** | Le préfet rédige et diffuse des communications officielles à différents groupes |
| **Préconditions** | Le préfet est authentifié |
| **Flux principal** | 1. Le préfet rédige une nouvelle communication<br>2. Le préfet sélectionne les destinataires (personnel, parents, élèves)<br>3. Le préfet soumet la communication<br>4. Le système diffuse la communication aux destinataires |
| **Flux alternatifs** | - Programmation d'une diffusion différée<br>- Enregistrement comme brouillon |
| **Postconditions** | - Communication diffusée<br>- Archivage dans le système |
| **Exigences non-fonctionnelles** | - Diffusion à tous les destinataires en moins de 10 minutes |

### 3. Consultation des statistiques globales
| ID | UC-PRF-003 |
|----|-----------|
| **Nom** | Analyse des performances globales de l'école |
| **Acteur principal** | Préfet |
| **Description** | Le préfet consulte les statistiques globales sur les performances académiques et administratives |
| **Préconditions** | Les données sont disponibles dans le système |
| **Flux principal** | 1. Le préfet accède au tableau de bord analytique<br>2. Le système génère des visualisations des indicateurs clés<br>3. Le préfet peut explorer les différentes dimensions (académique, discipline, finances) |
| **Flux alternatifs** | - Comparaison avec les années précédentes<br>- Export des rapports au format PDF |
| **Postconditions** | Statistiques affichées |

### 4. Validation des décisions administratives
| ID | UC-PRF-004 |
|----|-----------|
| **Nom** | Approbation des décisions administratives importantes |
| **Acteur principal** | Préfet |
| **Acteurs secondaires** | Directeur des études, Directeur de discipline, Comptable |
| **Description** | Le préfet valide les décisions administratives importantes soumises par d'autres responsables |
| **Préconditions** | Des décisions sont en attente d'approbation |
| **Flux principal** | 1. Le préfet accède à son tableau de bord des approbations<br>2. Le système liste les décisions en attente<br>3. Le préfet examine chaque décision<br>4. Le préfet approuve ou rejette la décision |
| **Flux alternatifs** | - Demande d'informations complémentaires<br>- Délégation de la décision |
| **Postconditions** | - Décision traitée<br>- Notification envoyée au demandeur |

### 5. Planification des événements scolaires
| ID | UC-PRF-005 |
|----|-----------|
| **Nom** | Planification et supervision des événements scolaires |
| **Acteur principal** | Préfet |
| **Acteurs secondaires** | Système, Personnel |
| **Description** | Le préfet planifie et supervise les événements importants du calendrier scolaire |
| **Préconditions** | L'année scolaire est active |
| **Flux principal** | 1. Le préfet accède au calendrier des événements<br>2. Le préfet crée ou modifie un événement<br>3. Le préfet assigne des responsabilités<br>4. Le système enregistre et diffuse l'information |
| **Flux alternatifs** | - Modification d'événements existants<br>- Annulation d'événements |
| **Postconditions** | Calendrier mis à jour et communications envoyées |

## Exigences générales

### Exigences fonctionnelles
- Le système doit permettre la supervision de tous les membres du personnel
- Le système doit faciliter la diffusion de communications à différents publics
- Le système doit fournir des tableaux de bord analytiques pour la prise de décision
- Le système doit gérer un processus d'approbation pour les décisions importantes
- Le système doit supporter la planification des événements scolaires

### Exigences non-fonctionnelles
- L'interface doit être sobre et professionnelle
- Le système doit être disponible 99.9% du temps
- Les données sensibles doivent être strictement protégées
- L'interface doit s'adapter aux différents appareils (responsive)

## Diagramme de flux simplifié
```
Préfet -> Supervision du personnel -> Évaluation des enseignants
                                   -> Suivi des performances
                                   
      -> Communications -> Rédaction
                        -> Diffusion
                        -> Archivage
                        
      -> Tableaux de bord -> Statistiques académiques
                          -> Statistiques disciplinaires
                          -> Statistiques financières
                          
      -> Approbations -> Révision des demandes
                      -> Décision
                      -> Notification
                      
      -> Événements -> Planification
                    -> Assignation
                    -> Suivi
```
