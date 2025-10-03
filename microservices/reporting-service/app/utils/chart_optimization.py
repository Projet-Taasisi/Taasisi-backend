"""Utilitaires pour optimiser la génération de graphiques avec de grands ensembles de données"""

import logging
from typing import Dict, List, Any, Optional, Union, Tuple
from datetime import datetime, timedelta
import numpy as np
import pandas as pd

from app.core.config import settings

# Logger
logger = logging.getLogger(settings.SERVICE_NAME)


def optimize_time_series_data(data: List[Dict[str, Any]], time_key: str, value_keys: List[str], 
                            max_points: int = 100) -> List[Dict[str, Any]]:
    """
    Optimise les données de série temporelle pour les graphiques en réduisant le nombre de points
    tout en préservant les tendances importantes.
    
    Args:
        data: Liste de dictionnaires contenant les données temporelles
        time_key: Clé contenant la valeur temporelle (date/datetime) dans les dictionnaires
        value_keys: Liste des clés contenant les valeurs numériques à optimiser
        max_points: Nombre maximum de points à conserver
        
    Returns:
        Liste optimisée de dictionnaires
    """
    if not data or len(data) <= max_points:
        return data  # Aucune optimisation nécessaire
    
    try:
        # Convertir en DataFrame pandas pour faciliter le traitement
        df = pd.DataFrame(data)
        
        # Déterminer le facteur de réduction
        reduction_factor = max(1, len(df) // max_points)
        
        # Si les données sont déjà ordonnées par temps, nous pouvons utiliser des méthodes d'échantillonnage
        if reduction_factor > 1:
            # Méthode 1: Échantillonnage adaptatif - conserver les points importants
            # On divise les données en segments et on garde les min, max et moyennes
            result = []
            
            for i in range(0, len(df), reduction_factor):
                segment = df.iloc[i:min(i+reduction_factor, len(df))]
                
                if len(segment) > 0:
                    # Prendre le premier point pour le temps
                    base_point = segment.iloc[0].to_dict()
                    
                    # Pour chaque valeur numérique, calculer les statistiques importantes
                    for key in value_keys:
                        if key in segment.columns:
                            # Conserver la valeur réelle pour le point de temps
                            base_point[key] = segment[key].iloc[0]
                            
                            # Ajouter les statistiques supplémentaires si nécessaire
                            if len(segment) > 1:
                                # On peut stocker les min/max/avg si nécessaire dans des métadonnées
                                base_point[f"{key}_min"] = segment[key].min()
                                base_point[f"{key}_max"] = segment[key].max()
                                base_point[f"{key}_avg"] = segment[key].mean()
                    
                    result.append(base_point)
            
            return result
        else:
            return data
    except Exception as e:
        logger.error(f"Error optimizing time series data: {str(e)}")
        return data  # En cas d'erreur, retourner les données originales


def downsample_categorical_data(data: List[Dict[str, Any]], category_key: str, value_key: str, 
                               max_categories: int = 10, other_label: str = "Autres") -> List[Dict[str, Any]]:
    """
    Réduit le nombre de catégories dans les données catégorielles en regroupant 
    les catégories mineures sous 'Autres'.
    
    Args:
        data: Liste de dictionnaires avec les données catégorielles
        category_key: Clé contenant la catégorie
        value_key: Clé contenant la valeur numérique
        max_categories: Nombre maximum de catégories à conserver
        other_label: Libellé pour la catégorie regroupant les autres
        
    Returns:
        Liste optimisée de dictionnaires
    """
    if not data or len(data) <= max_categories:
        return data
    
    try:
        # Convertir en DataFrame
        df = pd.DataFrame(data)
        
        # Regrouper par catégorie et sommer les valeurs
        grouped = df.groupby(category_key).agg({value_key: 'sum'}).reset_index()
        
        # Trier par valeur décroissante
        sorted_data = grouped.sort_values(by=value_key, ascending=False)
        
        # Conserver les top catégories et regrouper les autres
        top_categories = sorted_data.iloc[:max_categories-1]
        
        # Vérifier s'il y a des catégories restantes à regrouper
        if len(sorted_data) > max_categories-1:
            other_sum = sorted_data.iloc[max_categories-1:][value_key].sum()
            
            # Créer un nouveau DataFrame avec les principales catégories
            result_df = pd.concat([
                top_categories,
                pd.DataFrame({category_key: [other_label], value_key: [other_sum]})
            ])
            
            return result_df.to_dict('records')
        else:
            return sorted_data.to_dict('records')
    except Exception as e:
        logger.error(f"Error downsampling categorical data: {str(e)}")
        return data


def optimize_large_dataset(data: pd.DataFrame, max_rows: int = 1000) -> pd.DataFrame:
    """
    Optimise un grand ensemble de données pour l'analyse et la visualisation.
    
    Args:
        data: DataFrame pandas contenant les données
        max_rows: Nombre maximum de lignes à conserver
        
    Returns:
        DataFrame optimisé
    """
    if len(data) <= max_rows:
        return data
    
    try:
        # Stratégie : échantillonnage stratifié pour conserver la distribution
        # Pour les données avec des groupes distincts, nous échantillonnons proportionnellement
        
        # Si le DataFrame a moins de colonnes, utiliser un échantillonnage simple
        if len(data.columns) <= 5:
            # Échantillonnage simple avec préservation de l'index
            return data.sample(max_rows).sort_index()
        
        # Pour les DataFrames plus complexes, essayer un échantillonnage stratifié
        # si nous avons des colonnes catégorielles
        categorical_cols = data.select_dtypes(include=['object', 'category']).columns
        
        if len(categorical_cols) > 0:
            # Utiliser la première colonne catégorielle pour la stratification
            strat_col = categorical_cols[0]
            
            # Calculer le nombre d'échantillons par groupe
            groups = data[strat_col].value_counts(normalize=True)
            
            # Échantillonner chaque groupe proportionnellement
            result = pd.DataFrame()
            for group, proportion in groups.items():
                group_data = data[data[strat_col] == group]
                n_samples = int(max_rows * proportion)
                if n_samples > 0:
                    group_sample = group_data.sample(min(n_samples, len(group_data)))
                    result = pd.concat([result, group_sample])
            
            # S'assurer de ne pas dépasser max_rows
            if len(result) > max_rows:
                result = result.sample(max_rows)
            
            return result.sort_index()
        else:
            # Si pas de colonne catégorielle, utiliser un échantillonnage systématique
            # qui préserve mieux la forme des données que l'échantillonnage aléatoire
            step = len(data) // max_rows
            return data.iloc[::step].head(max_rows)
    
    except Exception as e:
        logger.error(f"Error optimizing large dataset: {str(e)}")
        # En cas d'erreur, revenir à un échantillonnage simple
        return data.sample(min(max_rows, len(data)))
