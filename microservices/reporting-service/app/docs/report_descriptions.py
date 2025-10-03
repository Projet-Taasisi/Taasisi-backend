"""Descriptions du00e9taillu00e9es des types de rapports pour la documentation API"""

from app.models.reports import ReportType

# Descriptions complu00e8tes des types de rapports
REPORT_TYPE_DESCRIPTIONS = {
    ReportType.PERFORMANCE_CLASSE: {
        "title": "Rapport de performance par classe",
        "description": """Ce rapport analyse les performances acadu00e9miques d'une classe spu00e9cifique pour une pu00e9riode donnu00e9e.
        
Il fournit une vue d'ensemble des ru00e9sultats de la classe, incluant les moyennes gu00e9nu00e9rales, le taux de ru00e9ussite,
la ru00e9partition des notes, et les performances par matiu00e8re. Il identifie u00e9galement les u00e9lu00e8ves les plus performants
et ceux en difficultu00e9.
        
Si l'option est activu00e9e, le rapport peut inclure une comparaison avec les pu00e9riodes pru00e9cu00e9dentes pour montrer
l'u00e9volution des performances.""",
        "parameters": {
            "classe_id": "ID de la classe u00e0 analyser (obligatoire)",
            "periode_id": "ID de la pu00e9riode u00e0 analyser (optionnel)",
            "matiere_ids": "Liste des IDs des matiu00e8res u00e0 inclure (optionnel)",
            "include_trend": "Inclure l'u00e9volution des tendances (du00e9faut: false)",
            "compare_with_previous": "Comparer avec la pu00e9riode pru00e9cu00e9dente (du00e9faut: false)"
        },
        "target_roles": ["ROLE_PREFET", "ROLE_DIRECTEUR_ETUDES", "ROLE_TITULAIRE", "ROLE_ENSEIGNANT"],
        "output_formats": ["PDF", "Excel", "CSV", "PNG (graphiques)"]
    },
    
    ReportType.PROGRESSION_ELEVE: {
        "title": "Rapport de progression d'u00e9lu00e8ve",
        "description": """Ce rapport suit la progression acadu00e9mique d'un u00e9lu00e8ve spu00e9cifique sur plusieurs pu00e9riodes.
        
Il montre l'u00e9volution des moyennes gu00e9nu00e9rales de l'u00e9lu00e8ve, sa progression dans chaque matiu00e8re, et l'u00e9volution de
son classement. Le rapport identifie les points forts et les points faibles de l'u00e9lu00e8ve, ainsi que les matiu00e8res
nu00e9cessitant une attention particuliu00e8re.
        
Si les options sont activu00e9es, le rapport peut u00e9galement inclure des informations sur l'assiduitu00e9 et le comportement
de l'u00e9lu00e8ve.""",
        "parameters": {
            "eleve_id": "ID de l'u00e9lu00e8ve u00e0 analyser (obligatoire)",
            "periode_ids": "Liste des IDs des pu00e9riodes u00e0 inclure (obligatoire)",
            "matiere_ids": "Liste des IDs des matiu00e8res u00e0 inclure (optionnel)",
            "include_behavior": "Inclure les donnu00e9es de comportement (du00e9faut: false)",
            "include_attendance": "Inclure les donnu00e9es de pru00e9sence (du00e9faut: false)"
        },
        "target_roles": ["ROLE_PREFET", "ROLE_DIRECTEUR_ETUDES", "ROLE_TITULAIRE", "ROLE_ENSEIGNANT"],
        "output_formats": ["PDF", "Excel", "PNG (graphiques)"]
    },
    
    ReportType.ASSIDUITE: {
        "title": "Rapport d'assiduitu00e9",
        "description": """Ce rapport analyse les pru00e9sences, absences et retards des u00e9lu00e8ves pour une classe ou un u00e9lu00e8ve spu00e9cifique.
        
Il calcule le taux de pru00e9sence global, identifie les tendances des absences et retards (quotidiennes, hebdomadaires
ou mensuelles), et met en u00e9vidence les pu00e9riodes problu00e9matiques. Pour une classe, il identifie u00e9galement les u00e9lu00e8ves
fru00e9quemment absents ou en retard.
        
Ce rapport est particuliu00e8rement utile pour le Directeur de discipline, responsable du suivi de la ponctualitu00e9
et de la fru00e9quentation des u00e9lu00e8ves.""",
        "parameters": {
            "classe_id": "ID de la classe (optionnel si eleve_id est fourni)",
            "eleve_id": "ID de l'u00e9lu00e8ve (optionnel si classe_id est fourni)",
            "start_date": "Date de du00e9but de la pu00e9riode d'analyse (obligatoire)",
            "end_date": "Date de fin de la pu00e9riode d'analyse (obligatoire)",
            "group_by": "Regroupement des donnu00e9es: 'day', 'week', 'month' (du00e9faut: 'day')"
        },
        "target_roles": ["ROLE_PREFET", "ROLE_DIRECTEUR_ETUDES", "ROLE_DIRECTEUR_DISCIPLINE", "ROLE_TITULAIRE"],
        "output_formats": ["PDF", "Excel", "CSV", "PNG (graphiques)"]
    },
    
    ReportType.DISCIPLINE: {
        "title": "Rapport de discipline",
        "description": """Ce rapport analyse les incidents disciplinaires pour une classe ou un u00e9lu00e8ve spu00e9cifique.
        
Il pru00e9sente le nombre total d'incidents, les types d'incidents, leur ru00e9partition par classe, et identifie les
u00e9lu00e8ves fru00e9quemment impliquu00e9s. Le rapport montre u00e9galement l'u00e9volution des incidents dans le temps.
        
Ce rapport est essentiel pour le Directeur de discipline, qui gu00e8re la discipline et signale les problu00e8mes
de comportement.""",
        "parameters": {
            "classe_id": "ID de la classe (optionnel si eleve_id est fourni)",
            "eleve_id": "ID de l'u00e9lu00e8ve (optionnel si classe_id est fourni)",
            "start_date": "Date de du00e9but de la pu00e9riode d'analyse (obligatoire)",
            "end_date": "Date de fin de la pu00e9riode d'analyse (obligatoire)",
            "incident_types": "Liste des types d'incidents u00e0 inclure (optionnel)"
        },
        "target_roles": ["ROLE_PREFET", "ROLE_DIRECTEUR_DISCIPLINE", "ROLE_TITULAIRE"],
        "output_formats": ["PDF", "Excel", "CSV", "PNG (graphiques)"]
    },
    
    ReportType.CHARGE_TRAVAIL_ENSEIGNANT: {
        "title": "Rapport de charge de travail des enseignants",
        "description": """Ce rapport analyse la charge de travail des enseignants pour une pu00e9riode spu00e9cifique.
        
Il pru00e9sente le nombre d'heures d'enseignement, le nombre de classes et d'u00e9lu00e8ves pris en charge, le nombre
d'u00e9valuations cru00e9u00e9es, et la ru00e9partition des cours. Ce rapport permet d'u00e9valuer l'u00e9quilibre de la charge de
travail entre les enseignants.
        
Ce rapport est particuliu00e8rement utile pour le Pru00e9fet, qui supervise les enseignants et suit leurs prestations,
et pour le Directeur des u00e9tudes, qui u00e9labore les horaires et u00e9value la qualitu00e9 des enseignants.""",
        "parameters": {
            "enseignant_id": "ID de l'enseignant (optionnel pour une analyse individuelle)",
            "periode_id": "ID de la pu00e9riode u00e0 analyser (optionnel)",
            "include_absences": "Inclure les donnu00e9es d'absence des enseignants (du00e9faut: false)",
            "include_evaluations": "Inclure les donnu00e9es d'u00e9valuation (du00e9faut: false)"
        },
        "target_roles": ["ROLE_PREFET", "ROLE_DIRECTEUR_ETUDES"],
        "output_formats": ["PDF", "Excel", "CSV", "PNG (graphiques)"]
    },
    
    ReportType.COMPARAISON_PERIODES: {
        "title": "Rapport de comparaison entre pu00e9riodes",
        "description": """Ce rapport compare les performances acadu00e9miques entre diffu00e9rentes pu00e9riodes.
        
Il montre l'u00e9volution des moyennes gu00e9nu00e9rales, la variation du taux de ru00e9ussite, la progression par matiu00e8re,
et identifie les tendances significatives. Ce rapport est particuliu00e8rement utile pour u00e9valuer l'efficacitu00e9
des interventions pu00e9dagogiques au fil du temps.
        
Dans le contexte des u00e9coles de RDC, ce rapport permet de suivre la progression entre les 4 pu00e9riodes de l'annu00e9e
scolaire, divisu00e9es en 2 semestres.""",
        "parameters": {
            "classe_id": "ID de la classe (optionnel pour une analyse globale)",
            "periode_ids": "Liste des IDs des pu00e9riodes u00e0 comparer (obligatoire)",
            "matiere_ids": "Liste des IDs des matiu00e8res u00e0 inclure (optionnel)",
            "metric": "Mu00e9trique u00e0 comparer: 'moyenne', 'taux_reussite', etc. (du00e9faut: 'moyenne')"
        },
        "target_roles": ["ROLE_PREFET", "ROLE_DIRECTEUR_ETUDES", "ROLE_SECRETAIRE"],
        "output_formats": ["PDF", "Excel", "CSV", "PNG (graphiques)"]
    },
    
    ReportType.TENDANCES_ANNUELLES: {
        "title": "Rapport de tendances annuelles",
        "description": """Ce rapport analyse les tendances acadu00e9miques sur plusieurs annu00e9es scolaires.
        
Il pru00e9sente l'u00e9volution des performances acadu00e9miques, les taux de ru00e9ussite au fil des ans, et la comparaison
entre les diffu00e9rentes promotions. Ce rapport aide u00e0 identifier les tendances u00e0 long terme et u00e0 u00e9valuer l'impact
des changements pu00e9dagogiques ou organisationnels sur plusieurs annu00e9es.
        
Particuliu00e8rement utile pour la direction de l'u00e9cole, ce rapport permet une vision stratu00e9gique de l'u00e9volution
de l'u00e9tablissement.""",
        "parameters": {
            "annee_scolaire_ids": "Liste des IDs des annu00e9es scolaires u00e0 analyser (obligatoire)",
            "classe_ids": "Liste des IDs des classes u00e0 inclure (optionnel)",
            "matiere_ids": "Liste des IDs des matiu00e8res u00e0 inclure (optionnel)",
            "metric": "Mu00e9trique u00e0 analyser: 'moyenne', 'taux_reussite', etc. (du00e9faut: 'moyenne')"
        },
        "target_roles": ["ROLE_PREFET", "ROLE_DIRECTEUR_ETUDES", "ROLE_SECRETAIRE"],
        "output_formats": ["PDF", "Excel", "CSV", "PNG (graphiques)"]
    },
    
    ReportType.FINANCIER: {
        "title": "Rapport financier",
        "description": """Ce rapport analyse les donnu00e9es financiu00e8res de l'u00e9cole pour une pu00e9riode spu00e9cifique.
        
Il pru00e9sente les frais scolaires peru00e7us, le taux de paiement par classe, les u00e9lu00e8ves avec arriu00e9ru00e9s, et les
tendances des paiements. Ce rapport est essentiel pour la gestion financiu00e8re de l'u00e9cole.
        
Particuliu00e8rement utile pour le Comptable, qui gu00e8re les finances avec des montants variables selon les niveaux
de classes et options, et pour le Pru00e9fet, qui supervise l'ensemble des opu00e9rations de l'u00e9cole.""",
        "parameters": {
            "start_date": "Date de du00e9but de la pu00e9riode d'analyse (obligatoire)",
            "end_date": "Date de fin de la pu00e9riode d'analyse (obligatoire)",
            "classe_ids": "Liste des IDs des classes u00e0 inclure (optionnel)",
            "payment_types": "Types de paiements u00e0 inclure (optionnel)",
            "group_by": "Regroupement des donnu00e9es: 'day', 'week', 'month' (du00e9faut: 'month')"
        },
        "target_roles": ["ROLE_PREFET", "ROLE_COMPTABLE"],
        "output_formats": ["PDF", "Excel", "CSV", "PNG (graphiques)"]
    }
}
