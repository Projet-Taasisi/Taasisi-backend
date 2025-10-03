#!/bin/bash
"""
Script de configuration centralisé pour la Plateforme École.

Usage:
    ./scripts/setup.sh                    # Configuration complète
    ./scripts/setup.sh --docker-only      # Docker uniquement
    ./scripts/setup.sh --dev-only         # Environnement dev uniquement
    ./scripts/setup.sh --seed-data        # Inclure les données de test
"""

set -e  # Exit on error

# Colors for terminal output
GREEN='\033[0;32m'
YELLOW='\033[0;33m'
RED='\033[0;31m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Configuration
PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACKEND_DIR="$PROJECT_ROOT/backend"
DOCKER_DIR="$BACKEND_DIR/docker"

# Parse arguments
DOCKER_ONLY=false
DEV_ONLY=false
SEED_DATA=false

while [[ $# -gt 0 ]]; do
    case $1 in
        --docker-only)
            DOCKER_ONLY=true
            shift
            ;;
        --dev-only)
            DEV_ONLY=true
            shift
            ;;
        --seed-data)
            SEED_DATA=true
            shift
            ;;
        -h|--help)
            echo "Usage: $0 [--docker-only] [--dev-only] [--seed-data]"
            exit 0
            ;;
        *)
            echo "Unknown option $1"
            exit 1
            ;;
    esac
done

echo -e "${BLUE}🏫 Configuration de la Plateforme École${NC}"
echo -e "${BLUE}======================================${NC}"

# Function to check prerequisites
check_prerequisites() {
    echo -e "${YELLOW}🔍 Vérification des prérequis...${NC}"
    
    # Check Docker
    if ! command -v docker &> /dev/null; then
        echo -e "${RED}❌ Docker n'est pas installé${NC}"
        exit 1
    fi
    
    if ! command -v docker compose &> /dev/null; then
        echo -e "${RED}❌ Docker Compose n'est pas installé${NC}"
        exit 1
    fi
    
    # Check Python
    if ! command -v python3 &> /dev/null; then
        echo -e "${RED}❌ Python 3 n'est pas installé${NC}"
        exit 1
    fi
    
    echo -e "${GREEN}✅ Prérequis validés${NC}"
}

# Function to setup environment files
setup_environment() {
    echo -e "${YELLOW}📝 Configuration des fichiers d'environnement...${NC}"
    
    # Root .env
    if [ ! -f "$PROJECT_ROOT/.env" ]; then
        cp "$PROJECT_ROOT/.env.example" "$PROJECT_ROOT/.env"
        echo -e "${GREEN}✅ Créé .env principal${NC}"
    fi
    
    # Backend .env
    if [ ! -f "$BACKEND_DIR/.env" ]; then
        cp "$BACKEND_DIR/.env.example" "$BACKEND_DIR/.env"
        echo -e "${GREEN}✅ Créé .env backend${NC}"
    fi
    
    echo -e "${YELLOW}⚠️ Pensez à configurer les variables d'environnement dans les fichiers .env${NC}"
}

# Function to setup Docker environment
setup_docker() {
    echo -e "${YELLOW}🐳 Configuration de l'environnement Docker...${NC}"
    
    cd "$DOCKER_DIR"
    
    # Build all services
    echo -e "${YELLOW}🏗️ Construction des images Docker...${NC}"
    docker compose build --parallel
    
    # Start infrastructure services first
    echo -e "${YELLOW}🚀 Démarrage de l'infrastructure...${NC}"
    docker compose up -d redis auth-db school-db evaluation-db communication-db accounting-db reporting-db
    
    # Wait for databases
    echo -e "${YELLOW}⏳ Attente de l'initialisation des bases de données...${NC}"
    sleep 10
    
    # Start application services
    echo -e "${YELLOW}🚀 Démarrage des services applicatifs...${NC}"
    docker compose up -d
    
    # Wait for services to be ready
    echo -e "${YELLOW}⏳ Attente du démarrage des services...${NC}"
    sleep 30
    
    # Test services
    test_services
    
    cd "$PROJECT_ROOT"
}

# Function to setup development environment
setup_development() {
    echo -e "${YELLOW}💻 Configuration de l'environnement de développement...${NC}"
    
    # Create main virtual environment
    if [ ! -d "$BACKEND_DIR/.venv" ]; then
        echo -e "${YELLOW}🐍 Création de l'environnement virtuel principal...${NC}"
        cd "$BACKEND_DIR"
        python3 -m venv .venv
        source .venv/bin/activate
        pip install --upgrade pip
        pip install -r requirements.txt
        pip install -r requirements-dev.txt 2>/dev/null || true
        deactivate
        cd "$PROJECT_ROOT"
        echo -e "${GREEN}✅ Environnement virtuel principal créé${NC}"
    fi
    
    # Setup pre-commit hooks
    if [ -f "$PROJECT_ROOT/.pre-commit-config.yaml" ]; then
        echo -e "${YELLOW}🔧 Installation des hooks pre-commit...${NC}"
        cd "$BACKEND_DIR"
        source .venv/bin/activate
        pip install pre-commit
        pre-commit install
        deactivate
        cd "$PROJECT_ROOT"
        echo -e "${GREEN}✅ Hooks pre-commit installés${NC}"
    fi
}

# Function to test services
test_services() {
    echo -e "${YELLOW}🧪 Test des services...${NC}"
    
    local services=(
        "8000:Gateway"
        "8001:Auth Service"
        "8002:School Service"
        "8004:Evaluation Service"
        "8006:Communication Service"
        "8007:Comptabilité Service"
        "8009:Reporting Service"
    )
    
    for service in "${services[@]}"; do
        IFS=':' read -r port name <<< "$service"
        if curl -s -f "http://localhost:$port/health" > /dev/null; then
            echo -e "${GREEN}✅ $name ($port)${NC}"
        else
            echo -e "${RED}❌ $name ($port)${NC}"
        fi
    done
}

# Function to seed data
seed_test_data() {
    echo -e "${YELLOW}🌱 Initialisation des données de test...${NC}"
    
    cd "$BACKEND_DIR"
    source .venv/bin/activate
    
    # Install faker if not present
    pip install faker requests
    
    # Run seed script
    python scripts/seed_data.py --env development
    
    deactivate
    cd "$PROJECT_ROOT"
    
    echo -e "${GREEN}✅ Données de test initialisées${NC}"
}

# Function to run tests
run_tests() {
    echo -e "${YELLOW}🧪 Exécution des tests...${NC}"
    
    cd "$BACKEND_DIR"
    source .venv/bin/activate
    
    # Run comprehensive tests
    python test_docker_complete.py
    
    deactivate
    cd "$PROJECT_ROOT"
}

# Function to display summary
display_summary() {
    echo -e "\n${BLUE}📋 RÉSUMÉ DE LA CONFIGURATION${NC}"
    echo -e "${BLUE}=============================${NC}"
    
    if [ "$DOCKER_ONLY" = true ]; then
        echo -e "${GREEN}✅ Environnement Docker configuré${NC}"
    elif [ "$DEV_ONLY" = true ]; then
        echo -e "${GREEN}✅ Environnement de développement configuré${NC}"
    else
        echo -e "${GREEN}✅ Configuration complète terminée${NC}"
    fi
    
    echo -e "\n${YELLOW}🚀 COMMANDES UTILES${NC}"
    echo -e "${YELLOW}==================${NC}"
    
    echo -e "\n${BLUE}Docker:${NC}"
    echo -e "  Démarrer tous les services:    ${GREEN}cd backend/docker && docker compose up -d${NC}"
    echo -e "  Arrêter tous les services:     ${GREEN}cd backend/docker && docker compose down${NC}"
    echo -e "  Voir les logs:                 ${GREEN}cd backend/docker && docker compose logs -f${NC}"
    echo -e "  Reconstruire:                  ${GREEN}cd backend/docker && docker compose build --no-cache${NC}"
    
    echo -e "\n${BLUE}Développement:${NC}"
    echo -e "  Activer l'environnement:       ${GREEN}cd backend && source .venv/bin/activate${NC}"
    echo -e "  Lancer les tests:              ${GREEN}python backend/test_docker_complete.py${NC}"
    echo -e "  Initialiser les données:       ${GREEN}python backend/scripts/seed_data.py --env development${NC}"
    echo -e "  Linter le code:                ${GREEN}cd backend && ruff check .${NC}"
    
    echo -e "\n${BLUE}URLs des services:${NC}"
    echo -e "  Gateway:           ${GREEN}http://localhost:8000${NC}"
    echo -e "  Auth Service:      ${GREEN}http://localhost:8001/docs${NC}"
    echo -e "  School Service:    ${GREEN}http://localhost:8002/docs${NC}"
    echo -e "  Evaluation:        ${GREEN}http://localhost:8004/docs${NC}"
    echo -e "  Communication:     ${GREEN}http://localhost:8006/docs${NC}"
    echo -e "  Comptabilité:      ${GREEN}http://localhost:8007/docs${NC}"
    echo -e "  Reporting:         ${GREEN}http://localhost:8009/docs${NC}"
    
    if [ "$SEED_DATA" = true ]; then
        echo -e "\n${GREEN}✅ Données de test initialisées${NC}"
        echo -e "  Comptes de test disponibles dans le rapport généré"
    fi
    
    echo -e "\n${YELLOW}📚 Documentation:${NC}"
    echo -e "  README principal:              ${GREEN}README.md${NC}"
    echo -e "  Guide de contribution:         ${GREEN}CONTRIBUTING.md${NC}"
    echo -e "  Documentation API:             ${GREEN}backend/docs/api/${NC}"
}

# Main execution
main() {
    check_prerequisites
    setup_environment
    
    if [ "$DOCKER_ONLY" = true ]; then
        setup_docker
    elif [ "$DEV_ONLY" = true ]; then
        setup_development
    else
        setup_docker
        setup_development
        run_tests
    fi
    
    if [ "$SEED_DATA" = true ]; then
        seed_test_data
    fi
    
    display_summary
}

# Execute main function
main "$@"
