
# Living Voices Deployment

Shared development infrastructure and application deployment for the Living Voices project.

[Run the Sprint 2 Kubernetes environment with Tilt](docs/local-kubernetes.md)

## Prerequisites

- Docker Desktop
- Docker Compose
- Java 21 (for host-based development and Tilt)
- Python 3 (for integration verification)
- Git
- HTTPie or cURL

## 1. Configure Keycloak Hostname

Add the following entry to your system hosts file:

    127.0.0.1 keycloak

### macOS and Linux

    echo "127.0.0.1 keycloak" | sudo tee -a /etc/hosts

Skip this command if the entry already exists.

### Windows

Open Notepad as Administrator and edit:

    C:\Windows\System32\drivers\etc\hosts

Add the hostname entry and save the file.

## 2. Start the Application with Docker Compose

Clone these repositories into the same parent directory:

- living-voices-deployment
- edge-service
- recording-service
- transcription-service
- dictionary-service
- notification-service

From the deployment repository root, run:

    docker compose -f docker/docker-compose.yml up --build -d --wait

Docker Compose builds the Java applications directly from source.
No manual Java application startup is required.

Verify container status:

    docker compose -f docker/docker-compose.yml ps

Verify gateway health:

    curl http://localhost:9000/actuator/health

### Application Services

| Service | Internal Host | Port |
|---|---|---|
| Edge | edge-service | 9000 |
| Recording | recording-service | 9001 |
| Transcription | transcription-service | 9002 |
| Dictionary | dictionary-service | 9003 |
| Notification | notification-service | 9004 |

Business service requests are routed through Edge.

### Integration Verification

Install the Python dependency:

    python3 -m pip install requests

Run the verification:

    bash scripts/verify-compose.sh

The verification script prepares a development language fixture
and checks:

- Keycloak authentication
- CSRF protection
- Recording registration with audio
- RabbitMQ work creation through Notification Service
- Notification Service routing through Edge
- Transcription and translation notification persistence
- Transcription claiming and submission
- Translation claiming and submission
- Dictionary creation, retrieval, and search
- Consent revocation and access restrictions

Expected final output:

    ===== ALL INTEGRATION CHECKS PASSED =====

All 29 checks passed in the existing Docker Compose environment
with Notification Service integrated.

The earlier 26-check workflow also passed in a fresh environment
using previously built application images.

Existing PostgreSQL installations created before Notification Service
was added may require creating the notification database manually.
Fresh installations create it automatically.

### Current Limitations

Recording Service publishes RecordingRegistered to RabbitMQ.
Notification Service creates a transcription notification and
publishes TranscriptionRequested to Transcription Service.
When transcription is completed, Transcription Service publishes
TranscriptionCompleted and Notification Service stores a translation notification.

Notifications are persisted in PostgreSQL; individual message
delivery is not implemented.

The verification script inserts a development language fixture
because recording registration requires an existing language ID.

### Infrastructure-Only Development

To start only infrastructure:

    docker compose -f docker/docker-compose.yml up -d postgres redis rabbitmq keycloak

## 3. Platform Services

| Service | Host | Port |
|---|---|---|
| PostgreSQL | localhost | 5432 |
| Redis | localhost | 6379 |
| RabbitMQ | localhost | 5672 |
| RabbitMQ Management | localhost | 15672 |
| Keycloak | keycloak | 8080 |

### PostgreSQL

Username: user

Password: password

The following databases are initialized automatically on a fresh PostgreSQL data directory:

- recording
- transcription
- dictionary
- notification

Connection URLs:

    jdbc:postgresql://localhost:5432/recording
    jdbc:postgresql://localhost:5432/transcription
    jdbc:postgresql://localhost:5432/dictionary
    jdbc:postgresql://localhost:5432/notification

### Redis

    localhost:6379

### RabbitMQ

Username: user

Password: password

Management dashboard:

    http://localhost:15672

### Keycloak

Administration console:

    http://keycloak:8080/admin/

Administrator username: admin

Administrator password: password

Realm: LivingVoices

Issuer URI:

    http://keycloak:8080/realms/LivingVoices

## 4. Authentication Configuration

### Development Users

| Username | Password | Role |
|---|---|---|
| learner1 | password | learner |
| committee1 | password | committee |

### Edge Service Client

- Client ID: edge-service
- Client secret: living-voices-dev-edge-secret
- Client type: Confidential

### Testing Client

- Client ID: living-voices-test
- Client type: Public
- Direct access grants: Enabled

Both clients include a realm role mapper that exposes roles
through the JWT `roles` claim.

## 5. Generate Test Access Tokens

### Learner Token

    LEARNER_TOKEN=$(curl -s -X POST \
      http://keycloak:8080/realms/LivingVoices/protocol/openid-connect/token \
      -d "grant_type=password" \
      -d "client_id=living-voices-test" \
      -d "username=learner1" \
      -d "password=password" \
      | python3 -c 'import json,sys; print(json.load(sys.stdin)["access_token"])')

### Committee Token

    COMMITTEE_TOKEN=$(curl -s -X POST \
      http://keycloak:8080/realms/LivingVoices/protocol/openid-connect/token \
      -d "grant_type=password" \
      -d "client_id=living-voices-test" \
      -d "username=committee1" \
      -d "password=password" \
      | python3 -c 'import json,sys; print(json.load(sys.stdin)["access_token"])')

These commands require Python 3 and a compatible shell.

Access tokens expire after five minutes.

## 6. Verify Infrastructure

Check PostgreSQL databases:

    docker exec postgres psql -U user -c '\l'

Check Redis:

    docker exec redis redis-cli ping

Expected Redis response:

    PONG

Check Keycloak logs:

    docker logs --tail 100 keycloak

Verify the Keycloak issuer:

    curl -s http://keycloak:8080/realms/LivingVoices/.well-known/openid-configuration

## 7. Stop the Platform

Stop all application and infrastructure containers without removing them:

    docker compose -f docker/docker-compose.yml stop

Restart the application and infrastructure:

    docker compose -f docker/docker-compose.yml up -d

## 8. Troubleshooting

### Port Already in Use

Ensure that another local PostgreSQL, Redis, RabbitMQ,
or Keycloak instance is not occupying the required ports.

On macOS or Linux, check PostgreSQL port usage:

    sudo lsof -nP -iTCP:5432 -sTCP:LISTEN

### Keycloak Hostname Not Resolving

Confirm that the hosts file contains:

    127.0.0.1 keycloak

### Keycloak Realm Not Imported

Check the Keycloak container logs and confirm that
keycloak/realm-config.json exists.

Keycloak startup import skips realms that already exist.
Changes to the JSON file may require a fresh local realm
or manual configuration updates.

## 9. Security Notice

All credentials, client secrets, test accounts, and configuration
settings in this repository are intended exclusively for local
development and testing.

Do not expose these services publicly or reuse these credentials
in a production environment.
