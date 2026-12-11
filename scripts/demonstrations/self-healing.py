import json
import runpy
import subprocess
import threading
import time
from collections import Counter
from pathlib import Path

import requests

helpers = runpy.run_path(
    str(Path.cwd() / "scripts/verify-edge.py")
)

sign_in = helpers["sign_in"]

K = ["kubectl", "--context", "living-voices"]


def pods(service):
    output = subprocess.check_output(
        K + ["get", "pods", "-l", f"app={service}", "-o", "json"],
        text=True,
        timeout=15
    )
    return json.loads(output)["items"]


def ready(pod):
    return (
        not pod["metadata"].get("deletionTimestamp")
        and any(
            c["type"] == "Ready" and c["status"] == "True"
            for c in pod.get("status", {}).get("conditions", [])
        )
    )


def demonstrate(service, username, endpoint):
    print(f"\n===== {service} =====", flush=True)

    with requests.Session() as session:
        sign_in(session, username)

        url = f"http://localhost:9000{endpoint}"

        response = session.get(url, timeout=10)

        if response.status_code != 200:
            raise RuntimeError(
                f"Preflight failed: {response.status_code}"
            )

        original = [p for p in pods(service) if ready(p)]

        if len(original) != 2:
            raise RuntimeError("Expected two ready replicas")

        original_ids = {
            p["metadata"]["uid"] for p in original
        }

        victim = original[0]["metadata"]["name"]

        results = Counter()
        stop = threading.Event()

        def monitor():
            while not stop.is_set():
                try:
                    response = session.get(
                        url,
                        timeout=5,
                        allow_redirects=False
                    )
                    results[str(response.status_code)] += 1
                except requests.RequestException:
                    results["CONNECTION_ERROR"] += 1

                stop.wait(0.25)

        worker = threading.Thread(target=monitor)
        worker.start()

        try:
            time.sleep(2)

            print(f"Deleting pod: {victim}", flush=True)

            start = time.monotonic()

            subprocess.run(
                K + ["delete", "pod", victim, "--wait=false"],
                check=True,
                timeout=20
            )

            while time.monotonic() - start < 180:
                current = pods(service)

                replacements = [
                    p for p in current
                    if p["metadata"]["uid"] not in original_ids
                    and ready(p)
                ]

                if replacements:
                    print(
                        "Replacement:",
                        replacements[0]["metadata"]["name"]
                    )
                    print(
                        "Time until ready:",
                        round(time.monotonic() - start, 2),
                        "seconds"
                    )
                    break

                time.sleep(1)
            else:
                raise RuntimeError("Replacement readiness timed out")

            time.sleep(5)

        finally:
            stop.set()
            worker.join()

        total = sum(results.values())

        print("Status codes:", dict(results))
        print("Total requests:", total)
        print("Successful requests:", results["200"])
        print("Failed requests:", total - results["200"])


demonstrate(
    "transcription-service",
    "transcriber1",
    "/transcription/work"
)

demonstrate(
    "dictionary-service",
    "learner1",
    "/dictionary/entries"
)
