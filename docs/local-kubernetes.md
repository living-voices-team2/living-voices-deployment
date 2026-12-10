# Living Voices on minikube

Place `living-voices-deployment`, `edge-service`, `recording-service`, `transcription-service`, and `dictionary-service` in the same parent directory. Check out the dictionary branch containing the entries API. Notification can join the assembly once its repository contains a runnable service.

Use Bash with a JDK 21, Docker, minikube, kubectl and Tilt. The hostname `keycloak` must resolve to `127.0.0.1` on the machine running the browser for the local login flow. The cluster resolves the same name through its Keycloak Service. Ports 9000, 8080 and 15672 must be available.

From the deployment repository:

```bash
minikube start -p living-voices --driver=docker --cpus=3 --memory=4900 --keep-context
kubectl kustomize kubernetes/environments/development | kubectl --context living-voices apply --dry-run=server -f - -o name
tilt up --context living-voices
```

Tilt uses the Gradle wrapper in each neighboring repository to build a Spring Boot JAR and loads its image into the named local cluster. It forwards Edge on port 9000, Keycloak on 8080 and RabbitMQ management on 15672. PostgreSQL uses a persistent volume. The development Secret uses the local Compose and realm credentials.

Check the workloads and sign in at the gateway:

```bash
kubectl --context living-voices get pods
curl --fail http://localhost:9000/actuator/health/readiness
```

Open `http://localhost:9000/oauth2/authorization/keycloak` in your browser, then open `http://localhost:9000/dictionary/entries` in that session. To run the readiness check from a fresh checkout without the Tilt UI, use `tilt ci --context living-voices --timeout=15m`. Its port forwards end when it exits. To pause the cluster after closing Tilt, run `minikube stop -p living-voices`.

### Verify the authenticated dictionary flow

With Tilt running and the local Keycloak hostname configured, run the following from the deployment repository with Python 3 and the `requests` package installed.

```bash
python3 scripts/verify-edge.py
```

The check signs in with the two test accounts from the development realm. It expects Edge to reject a write without a CSRF header, then creates a test recording and dictionary entry using the CSRF cookie and header. It verifies learner access before and after the committee member revokes consent. Each successful run leaves one revoked test recording and its entry in the local database.
