# School Management System - Project Structure

## Overview

The School Management System is organized as a microservices architecture, where each functional domain is implemented as a separate service. This approach allows for better maintainability, scalability, and independent development of each component.

## Microservices Structure

```
/home/fsociety/Projets/Ecole/
├── backend/                             # Backend services
│   ├── gateway/                         # API Gateway service
│   │   ├── main.py                      # Entry point
│   │   ├── requirements.txt             # Dependencies
│   │   ├── app/
│   │   │   ├── api/                     # API routes
│   │   │   ├── core/                    # Core functionality
│   │   │   └── middleware/              # Middleware components
│   │
│   ├── auth-service/                    # Authentication service
│   │   ├── main.py                      # Entry point
│   │   ├── requirements.txt             # Dependencies
│   │   ├── app/
│   │   │   ├── api/                     # API routes
│   │   │   ├── models/                  # Data models
│   │   │   ├── schemas/                 # Pydantic schemas
│   │   │   └── services/                # Business logic
│   │
│   ├── school-service/                  # School management service
│   │   ├── main.py
│   │   ├── requirements.txt
│   │   ├── app/
│   │   │   ├── api/                     # API routes
│   │   │   ├── models/                  # Data models
│   │   │   ├── schemas/                 # Pydantic schemas
│   │   │   └── services/                # Business logic
│   │
│   ├── attendance-service/              # Attendance management service
│   │   ├── main.py
│   │   ├── requirements.txt
│   │   ├── app/
│   │   │   ├── api/                     # API routes
│   │   │   ├── models/                  # Data models
│   │   │   ├── schemas/                 # Pydantic schemas
│   │   │   └── services/                # Business logic
│   │
│   ├── evaluation-service/              # Academic evaluation service
│   │   ├── main.py
│   │   ├── requirements.txt
│   │   ├── app/
│   │   │   ├── api/                     # API routes
│   │   │   ├── models/                  # Data models
│   │   │   ├── schemas/                 # Pydantic schemas
│   │   │   └── services/                # Business logic
│   │
│   ├── discipline-service/              # Discipline management service
│   │   ├── main.py
│   │   ├── requirements.txt
│   │   ├── app/
│   │   │   ├── api/                     # API routes
│   │   │   ├── models/                  # Data models
│   │   │   ├── schemas/                 # Pydantic schemas
│   │   │   └── services/                # Business logic
│   │
│   ├── communication-service/           # Communication service
│   │   ├── main.py
│   │   ├── requirements.txt
│   │   ├── app/
│   │   │   ├── api/                     # API routes
│   │   │   ├── models/                  # Data models
│   │   │   ├── schemas/                 # Pydantic schemas
│   │   │   └── services/                # Business logic
│   │
│   ├── accounting-service/              # Accounting and fees service
│   │   ├── main.py
│   │   ├── requirements.txt
│   │   ├── app/
│   │   │   ├── api/                     # API routes
│   │   │   ├── models/                  # Data models
│   │   │   ├── schemas/                 # Pydantic schemas
│   │   │   └── services/                # Business logic
│   │
│   └── shared/                          # Shared code and utilities
│       ├── models/                      # Shared data models
│       ├── schemas/                     # Shared Pydantic schemas
│       └── utils/                       # Utility functions
│
├── frontend/                            # Frontend applications
│   ├── web-admin/                       # React admin interface
│   │   ├── package.json
│   │   ├── vite.config.ts
│   │   └── src/
│   │       ├── components/              # Reusable components
│   │       ├── contexts/                # React contexts
│   │       ├── pages/                   # Page components
│   │       ├── services/                # API services
│   │       └── utils/                   # Utility functions
│   │
│   └── mobile/                          # Flutter mobile application
│       ├── pubspec.yaml
│       └── lib/
│           ├── models/                  # Data models
│           ├── screens/                 # UI screens
│           ├── services/                # API services
│           └── widgets/                 # Reusable widgets
│
├── docs/                                # Documentation
│   ├── specifications/                  # API specifications
│   ├── diagrams/                        # Architecture diagrams
│   └── guides/                          # Development guides
│
├── scripts/                             # Utility scripts
│   ├── setup.sh                         # Setup script
│   └── deploy.sh                        # Deployment script
│
├── docker/                              # Docker configuration
│   ├── docker-compose.yml               # Service composition
│   └── services/                        # Service-specific Dockerfiles
│
└── README.md                            # Project overview
```

## Microservice Responsibilities

### 1. API Gateway
- Routes requests to appropriate microservices
- Handles authentication verification
- Manages cross-service requests
- Implements rate limiting and monitoring

### 2. Auth Service
- User authentication and authorization
- User registration and profile management
- Role-based access control
- JWT token generation and validation

### 3. School Service
- School, class, and academic year management
- Student enrollment and management
- Teacher assignment and management
- Schedule and curriculum management

### 4. Attendance Service
- Student attendance recording and tracking
- Absence and tardiness monitoring
- Attendance reports and statistics
- Automated notifications for absences

### 5. Evaluation Service
- Academic evaluation management
- Grade recording and calculation
- Report card generation
- Performance analytics

### 6. Discipline Service
- Disciplinary incident recording
- Sanction management
- Behavior tracking and reporting
- Parental notifications for disciplinary actions

### 7. Communication Service
- Official communications management
- Messaging between users (teachers, parents, administrators)
- Notification dispatch (SMS, email)
- Communication history and tracking

### 8. Accounting Service
- School fee management
- Payment tracking and receipts
- Financial reporting
- Payment verification for grade access

## Communication Between Microservices

Microservices communicate primarily through:
1. REST API calls for synchronous operations
2. Message queues for asynchronous operations
3. Shared databases for specific scenarios (carefully managed)

## Data Management

Each microservice has its own database, but shares common reference data through:
1. Database replication for read-only reference data
2. API calls for real-time data
3. Event-driven updates for maintaining consistency

## Deployment Strategy

The system can be deployed using:
1. Docker containers for each microservice
2. Kubernetes for orchestration in production
3. CI/CD pipelines for automated testing and deployment
