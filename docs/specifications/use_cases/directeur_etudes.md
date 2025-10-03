# Cas d'utilisation : Directeur des Études

## Description du rôle
Le directeur des études (également appelé inspecteur) est responsable de l'élaboration des horaires, de la recherche des manuels scolaires, de l'évaluation de la qualité des enseignants et de la collaboration avec le préfet. Il gère également le processus académique et l'évaluation des élèves.

## Cas d'utilisation principaux

### 1. Gestion des horaires de cours
| ID | UC-DE-001 |
|----|-----------|
| **Nom** | Élaboration et gestion des horaires |
| **Acteur principal** | Directeur des études |
| **Acteurs secondaires** | Enseignants, Système |
| **Description** | Le directeur des études élabore et ajuste les horaires de cours pour toutes les classes |
| **Préconditions** | Les enseignants et matières sont enregistrés dans le système |
| **Flux principal** | 1. Le directeur accède au module de gestion des horaires<br>2. Le système affiche les grilles horaires existantes<br>3. Le directeur crée ou modifie un horaire<br>4. Le système vérifie les conflits (salles, enseignants)<br>5. Le directeur valide l'horaire |
| **Flux alternatifs** | - Résolution des conflits détectés<br>- Génération automatique d'horaires |
| **Postconditions** | Horaires mis à jour et publiés |
| **Exigences non-fonctionnelles** | Détection en temps réel des conflits d'horaires |

### 2. Gestion des manuels scolaires
| ID | UC-DE-002 |
|----|-----------|
| **Nom** | Sélection et gestion des manuels scolaires |
| **Acteur principal** | Directeur des études |
| **Acteurs secondaires** | Enseignants |
| **Description** | Le directeur recherche, évalue et sélectionne les manuels scolaires appropriés pour chaque cours |
| **Préconditions** | Les cours sont définis dans le système |
| **Flux principal** | 1. Le directeur accède au catalogue de manuels<br>2. Le directeur recherche des manuels par matière/niveau<br>3. Le directeur examine les détails et évaluations<br>4. Le directeur associe un manuel à un cours |
| **Flux alternatifs** | - Ajout d'un nouveau manuel au catalogue<br>- Importation de ressources numériques |
| **Postconditions** | - Manuels assignés aux cours<br>- Liste de manuels générée pour les parents |

### 3. Évaluation des enseignants
| ID | UC-DE-003 |
|----|-----------|
| **Nom** | Évaluation de la qualité des enseignants |
| **Acteur principal** | Directeur des études |
| **Acteurs secondaires** | Enseignants, Préfet |
| **Description** | Le directeur évalue la qualité pédagogique des enseignants |
| **Préconditions** | Les enseignants sont actifs dans le système |
| **Flux principal** | 1. Le directeur accède au module d'évaluation<br>2. Le directeur sélectionne un enseignant<br>3. Le directeur complète la grille d'évaluation<br>4. Le système calcule les scores et archivé l'évaluation |
| **Flux alternatifs** | - Programmation d'observations en classe<br>- Collecte de feedback des élèves |
| **Postconditions** | Évaluation enregistrée et résultats accessibles au préfet |

### 4. Gestion des périodes et résultats scolaires
| ID | UC-DE-004 |
|----|-----------|
| **Nom** | Gestion des périodes d'évaluation et résultats |
| **Acteur principal** | Directeur des études |
| **Acteurs secondaires** | Enseignants, Titulaires, Système |
| **Description** | Le directeur gère les périodes d'évaluation et supervise la remise des points |
| **Préconditions** | L'année scolaire est configurée avec ses périodes |
| **Flux principal** | 1. Le directeur définit/active une période d'évaluation<br>2. Le système notifie les enseignants pour la remise des points<br>3. Le directeur suit la progression des remises<br>4. Le directeur clôture la période et valide les résultats |
| **Flux alternatifs** | - Réouverture exceptionnelle pour corrections<br>- Gestion des élèves en situation particulière |
| **Postconditions** | - Période clôturée<br>- Bulletins générés |
| **Exigences non-fonctionnelles** | Sécurité renforcée pour la modification des points |

### 5. Préparation des bulletins et palmarès
| ID | UC-DE-005 |
|----|-----------|
| **Nom** | Génération des bulletins et du palmarès |
| **Acteur principal** | Directeur des études |
| **Acteurs secondaires** | Système, Titulaires |
| **Description** | Le directeur génère les bulletins individuels et le palmarès général |
| **Préconditions** | Les points sont validés pour la période concernée |
| **Flux principal** | 1. Le directeur accède au module des bulletins<br>2. Le directeur sélectionne la période/classe<br>3. Le système génère les bulletins selon le modèle établi<br>4. Le directeur valide et publie les bulletins |
| **Flux alternatifs** | - Personnalisation des commentaires<br>- Génération du palmarès par classe/niveau |
| **Postconditions** | - Bulletins prêts pour distribution<br>- Palmarès publié |
| **Exigences non-fonctionnelles** | Les bulletins ne sont pas visibles pour les élèves non en règle avec les frais de scolarité |

## Exigences générales

### Exigences fonctionnelles
- Le système doit permettre la gestion complète du cycle académique (4 périodes divisées en 2 semestres)
- Le système doit suivre le processus de remise des points (enseignants → titulaires → directeur des études)
- Le système doit empêcher la modification des points après clôture (sauf par le directeur des études)
- Le système doit gérer la publication des résultats aux moments clés (1ère période, 1er semestre, 3ème période, 2ème semestre)
- Le système doit supporter la génération de différents types de rapports académiques

### Exigences non-fonctionnelles
- Haute disponibilité pendant les périodes critiques (remise des points, génération des bulletins)
- Protection contre les manipulations non autorisées des notes
- Archivage sécurisé des résultats académiques
- Temps de génération des bulletins inférieur à 5 minutes pour une classe complète

## Diagramme de flux simplifié
```
Directeur des études -> Gestion horaires -> Création/modification
                                         -> Résolution conflits
                                         -> Publication
                     
                     -> Manuels scolaires -> Recherche
                                          -> Évaluation
                                          -> Assignation
                     
                     -> Évaluation enseignants -> Observations
                                               -> Notation
                                               -> Feedback
                     
                     -> Périodes académiques -> Activation
                                             -> Suivi remise points
                                             -> Clôture
                     
                     -> Bulletins/Palmarès -> Génération
                                           -> Validation
                                           -> Publication
```
