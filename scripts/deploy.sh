#!/bin/bash
# Deployment script for the School Management System

set -e  # Exit on error

# Colors for terminal output
GREEN='\033[0;32m'
YELLOW='\033[0;33m'
RED='\033[0;31m'
NC='\033[0m' # No Color

echo -e "${GREEN}Starting deployment for School Management System...${NC}"

# Check if .env file exists
if [ ! -f .env ]; then
    echo -e "${RED}Error: .env file not found. Please run setup.sh first.${NC}"
    exit 1
fi

# Load environment variables
source .env

# Build Docker images
echo -e "${GREEN}Building Docker images...${NC}"
docker-compose build

# Deploy with Docker Compose
echo -e "${GREEN}Deploying services with Docker Compose...${NC}"
docker-compose up -d

# Check service status
echo -e "${GREEN}Checking service status...${NC}"
docker-compose ps

echo -e "${GREEN}Deployment completed successfully!${NC}"
echo -e "${YELLOW}Services are now running:${NC}"
echo -e "- API Gateway: http://localhost:8000"
echo -e "- API Documentation: http://localhost:8000/api/docs"
echo -e ""
echo -e "${YELLOW}To monitor logs:${NC}"
echo -e "    docker-compose logs -f"
echo -e ""
echo -e "${YELLOW}To stop all services:${NC}"
echo -e "    docker-compose down"
