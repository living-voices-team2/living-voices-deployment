# Living Voices — Kubernetes Demonstrations

## Environment

- Date: December 11, 2026
- Cluster: living-voices (minikube)
- Kubernetes: v1.37.0
- Driver: Docker
- Resources: 4 CPUs and 6000 MB memory
- Deployment tooling: Kustomize and Tilt
- Application runtime: Java 21
- Metrics server: enabled and operational

## Deployment Verification

All nine workloads successfully reached Ready status:

- PostgreSQL
- Redis
- RabbitMQ
- Keycloak
- Edge Service
- Recording Service
- Transcription Service
- Dictionary Service
- Notification Service

All nine containers have CPU and memory requests and limits.
Application deployments include startup, readiness and
liveness probes and graceful shutdown hooks.

Server-side Kubernetes manifest validation passed.

The Edge readiness endpoint returned HTTP 200.

All 29 integration checks passed through Kubernetes,
including a second run after resource limits were applied.

## Demonstration 1 — Rolling Updates

Transcription Service was scaled to two replicas.

Commands:

    kubectl --context living-voices scale deployment/transcription-service --replicas=2
    kubectl --context living-voices rollout restart deployment/transcription-service
    kubectl --context living-voices rollout status deployment/transcription-service

Authenticated traffic was generated inside the cluster
using eight concurrent workers against the /work endpoint
for approximately 60 seconds.

The load generator is available at:

    scripts/demonstrations/load-test.py

### Results

| Metric | With preStop | Without preStop |
|---|---:|---:|
| Duration | 60.18s | 60.06s |
| Requests | 2185 | 2168 |
| HTTP 200 | 2185 | 2152 |
| Connection errors | 0 | 16 |
| Success rate | 100% | 99.26% |

The first restart began at 01:10:04 EST, approximately
48 seconds before the load-test output was finalized.

The second measured restart began at 01:20:07 EST
and completed at 01:20:28 EST, during the load-test
window of 01:19:52–01:20:53 EST.

An additional run without preStop returned 2196 successful
requests and zero failures. Removing preStop does not
guarantee failures during every rollout.

### Explanation

The five-second preStop delay allows Kubernetes routing
updates to propagate before application shutdown.
Without the delay, requests can encounter terminating
connections during a rolling update.

The original preStop hook was restored after testing.

## Demonstration 2 — Self-Healing

Transcription and Dictionary Services were each scaled
to two replicas. One pod from each service was deleted
while authenticated requests continued through Edge.

Commands:

    kubectl --context living-voices scale deployment/transcription-service deployment/dictionary-service --replicas=2
    python3 scripts/demonstrations/self-healing.py

### Results

| Service | Replacement readiness | Successful requests | Failed requests |
|---|---:|---:|---:|
| Transcription | 11.00s | 62 | 0 |
| Dictionary | 10.99s | 65 | 0 |

Kubernetes automatically created replacement pods.
The remaining ready replicas continued serving traffic.

All 127 monitored requests succeeded.

## Demonstration 3 — Degradation and Recovery

Dictionary Service synchronously checks recording access
with Recording Service before exposing dictionary content.

The test created a synthetic recording and dictionary entry
and verified learner access through Edge.

Commands:

    kubectl --context living-voices scale deployment/recording-service --replicas=0
    kubectl --context living-voices scale deployment/recording-service --replicas=1

The automated demonstration performs these operations
and restores Recording Service in a finally block.

    python3 scripts/demonstrations/degradation.py

### Results

- Authorized access before outage: HTTP 200
- Outage requests: 10
- Safely denied requests: 10 (HTTP 404)
- First successful recovery request: HTTP 200
- Recovery after Recording became ready: 0.49 seconds
- Additional successful recovery requests: 2
- Dictionary pod UID unchanged throughout the demonstration

### Circuit Breaker Evidence

Actual Dictionary Service logs (UTC):

    06:50:25.701 CLOSED to OPEN
    06:50:41.891 OPEN to HALF_OPEN
    06:50:42.478 HALF_OPEN to CLOSED

The circuit breaker remained open for approximately
16.19 seconds, consistent with its configured 15-second
waiting period and subsequent request timing.

### Explanation

Dictionary Service fails closed when the authoritative
Recording Service cannot verify consent and authorization.

The circuit breaker prevents repeated unsuccessful
network calls while the dependency is unavailable.
After Recording Service recovers, successful trial calls
allow the circuit breaker to close.

Recovery did not require restarting Dictionary Service.

## Conclusion

All three mandatory Kubernetes demonstrations were
successfully performed on the local development cluster.

The system demonstrated rolling deployment behavior,
automatic pod replacement, safe authorization fallback,
and automatic recovery of synchronous communication.

These measurements describe the tested local environment
and do not establish production availability guarantees.

## Final Sprint 2 Verification — December 11, 2026

All seven repositories were cloned from their main branches
into a separate development directory.

Verification results:

- Seven clean GitHub repository clones.
- Kubernetes server-side manifest validation passed.
- Docker Compose configuration validation passed.
- All five application images rebuilt successfully from source.
- All nine Kubernetes workloads reached Ready status.
- Zero pod restarts during the verification.
- Edge readiness returned HTTP 200.
- All 29 Kubernetes integration checks passed.
- HPA reported CPU utilization of 10% against a 70% target.
- All three RabbitMQ queues had one active consumer.
- Zero ready or unacknowledged RabbitMQ messages.
- All six existing main-branch GitHub Actions workflows passed.

The full integration output is available in
evidence/kubernetes/lv-friday-integration.log.

This verification used freshly cloned source code but reused
the existing Kubernetes platform and persistent database.
Independent verification on another team member's machine
remains a separate requirement.

## Reproducing the Demonstrations

Run these demonstrations only in the local development
environment with Tilt running.

First prepare the development fixtures:

    bash scripts/verify-kubernetes.sh

### Self-Healing

The script requires exactly two ready replicas of
Transcription Service and Dictionary Service.

Temporarily disable Dictionary HPA reconciliation before
manually scaling Dictionary Service. Restore the HPA
after completing the demonstration.

Wait for both replicas of each deployment to become ready
before executing:

    python3 scripts/demonstrations/self-healing.py

Restore the normal replica configuration afterward.

### Degradation and Recovery

Run with one ready Dictionary Service replica and one
ready Recording Service replica:

    python3 scripts/demonstrations/degradation.py

The script requires the English language fixture and
creates synthetic recording and dictionary data.

The dictionary entry uses a synthetic transcription
reference. This demonstration verifies recording access,
safe degradation and recovery, rather than transcription
referential integrity.

The script restores Recording Service in a finally block.

### Rolling Update

The load-test script must execute inside Kubernetes.

It uses eight concurrent workers and sends authenticated
requests to Transcription Service for approximately
60 seconds.

Supply the development transcriber password through
the LV_LOAD_PASSWORD environment variable.

Scale Transcription Service to two ready replicas before
starting the load test, and initiate a rolling restart
while requests are running.

Restore the original preStop hook and replica configuration
after completing the comparison.
