# Living Voices on minikube

## Prerequisites

- Java 21
- Docker Desktop
- minikube
- kubectl
- Tilt
- Python 3 with requests installed
- Git

## Repository Layout

Clone the following repositories into the same parent directory:

- living-voices-deployment
- edge-service
- recording-service
- transcription-service
- dictionary-service
- notification-service

Use the integrated Sprint 2 versions of all repositories.

## Local Networking

The hostname keycloak must resolve to 127.0.0.1 on
the development machine.

Inside Kubernetes, the same hostname resolves through
the Keycloak Service.

Ports 9000, 8080 and 15672 must be available.

Stop the Docker Compose environment before starting
Kubernetes:

    docker compose -f docker/docker-compose.yml stop

## Start Kubernetes

From the deployment repository:

    minikube start -p living-voices --driver=docker --cpus=4 --memory=6000
    minikube addons enable metrics-server -p living-voices

Validate the manifests:

    kubectl kustomize kubernetes/environments/development | kubectl --context living-voices apply --dry-run=server -f - -o name

Start Tilt:

    tilt up --context living-voices

Tilt builds all five application images using the Gradle
wrappers in the neighboring repositories.

It deploys the applications and shared platform services.

## Local Endpoints

| Component | Address |
|---|---|
| Edge Service | http://localhost:9000 |
| Keycloak | http://keycloak:8080 |
| RabbitMQ management | http://localhost:15672 |
| Tilt dashboard | http://localhost:10350 |

Business services communicate through internal
Kubernetes Services.

PostgreSQL uses a persistent volume.

## Verify Deployment

    kubectl --context living-voices get pods
    kubectl --context living-voices get deployments
    kubectl --context living-voices top pods
    kubectl --context living-voices get hpa
    curl --fail http://localhost:9000/actuator/health/readiness

All nine application and platform workloads should be ready.

## Integration Verification

With Tilt running:

    python3 -m pip install requests
    bash scripts/verify-kubernetes.sh

The verification script prepares a development language
fixture and checks the following:

- Authentication and role-based access
- CSRF protection
- Recording registration
- Dictionary creation, retrieval and search
- Asynchronous notification delivery
- Transcription work creation
- Transcription and translation submission
- Consent revocation and authorization denial

The full suite passed 29 checks on the local cluster.

The tests create synthetic development data.

## Horizontal Pod Autoscaling

The development environment currently configures an HPA
for Dictionary Service:

- Minimum replicas: 1
- Maximum replicas: 3
- Target CPU utilization: 70%

The HPA successfully received metrics from metrics-server.

Dictionary Service is the provisional scaling target,
pending confirmation against the original project description.

## Kubernetes Demonstrations

See kubernetes.md for measured results from:

- Rolling updates with and without preStop
- Automatic pod replacement
- Dependency failure and recovery
- Circuit breaker state transitions

Reproduction scripts are available in scripts/demonstrations.

## Continuous Integration

GitHub Actions assembles and validates each Kubernetes
environment using Kustomize and kubeconform.

## Stop the Environment

Exit Tilt using Ctrl+C, then run:

    minikube stop -p living-voices

This preserves the cluster for subsequent development.
