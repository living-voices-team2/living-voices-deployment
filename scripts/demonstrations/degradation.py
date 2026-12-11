import base64
import io
import runpy
import subprocess
import time
import wave
from pathlib import Path

import requests

helpers = runpy.run_path(
    str(Path.cwd() / "scripts/verify-edge.py")
)

sign_in = helpers["sign_in"]
expect = helpers["expect"]

K = ["kubectl", "--context", "living-voices"]
EDGE = "http://localhost:9000"

recordings = f"{EDGE}/recording/recordings"
entries = f"{EDGE}/dictionary/entries"

language_id = int(subprocess.check_output(
    K + [
        "exec", "deployment/postgres", "--",
        "psql", "-U", "user", "-d", "recording",
        "-qAt", "-c",
        "SELECT id FROM language WHERE name = 'English' LIMIT 1;"
    ],
    text=True
).strip())


def scale(replicas):
    subprocess.run(
        K + [
            "scale", "deployment/recording-service",
            f"--replicas={replicas}"
        ],
        check=True
    )


def dictionary_uid():
    return subprocess.check_output(
        K + [
            "get", "pods", "-l", "app=dictionary-service",
            "-o", "jsonpath={.items[0].metadata.uid}"
        ],
        text=True
    )


with requests.Session() as committee, \
     requests.Session() as learner:

    sign_in(committee, "committee1")
    sign_in(learner, "learner1")

    csrf = committee.cookies.get(
        "XSRF-TOKEN",
        domain="localhost.local",
        path="/"
    )

    headers = {"X-XSRF-TOKEN": csrf}

    audio = io.BytesIO()

    with wave.open(audio, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(8000)
        wav.writeframes(bytes(1600))

    recording = expect(
        committee.post(
            recordings,
            headers=headers,
            json={
                "title": "Kubernetes degradation demonstration",
                "languageId": language_id,
                "recording": base64.b64encode(
                    audio.getvalue()
                ).decode("ascii"),
                "isPublic": True,
                "consentGranted": True
            },
            timeout=15
        ),
        201,
        "Create demonstration recording"
    ).json()

    entry = expect(
        committee.post(
            entries,
            headers=headers,
            json={
                "word": f"recovery-{recording['id']}",
                "translation": "recovery",
                "recordingId": recording["id"],
                "transcriptionId": 3
            },
            timeout=15
        ),
        201,
        "Create demonstration dictionary entry"
    ).json()

    url = f"{entries}/{entry['id']}"

    expect(
        learner.get(url, timeout=10),
        200,
        "Baseline authorized access"
    )

    original_uid = dictionary_uid()

    print("\n===== SIMULATE RECORDING OUTAGE =====", flush=True)

    try:
        scale(0)

        for _ in range(90):
            names = subprocess.check_output(
                K + [
                    "get", "pods",
                    "-l", "app=recording-service",
                    "-o", "name"
                ],
                text=True
            ).strip()

            if not names:
                break

            time.sleep(1)
        else:
            raise RuntimeError("Recording pods did not terminate")

        for attempt in range(1, 11):
            start = time.monotonic()

            response = learner.get(
                url,
                timeout=15,
                allow_redirects=False
            )

            elapsed = time.monotonic() - start

            print(
                f"Outage request {attempt}: "
                f"HTTP {response.status_code}, "
                f"{elapsed:.3f}s",
                flush=True
            )

            if response.status_code not in (403, 404, 503):
                raise RuntimeError(
                    "Expected safe authorization denial"
                )

            time.sleep(0.5)

        print("\n===== DICTIONARY LOGS =====", flush=True)

        subprocess.run(
            K + [
                "logs", "deployment/dictionary-service",
                "--since=3m"
            ],
            check=True
        )

    finally:
        print("\n===== RESTORE RECORDING SERVICE =====", flush=True)
        scale(1)

        subprocess.run(
            K + [
                "rollout", "status",
                "deployment/recording-service",
                "--timeout=180s"
            ],
            check=True
        )

    print("\n===== VERIFY RECOVERY =====", flush=True)

    start = time.monotonic()

    for attempt in range(1, 61):
        response = learner.get(
            url,
            timeout=15,
            allow_redirects=False
        )

        print(
            f"Recovery attempt {attempt}: "
            f"HTTP {response.status_code}",
            flush=True
        )

        if response.status_code == 200:
            if response.json()["id"] != entry["id"]:
                raise RuntimeError("Unexpected dictionary entry")

            print(
                "Recovery after Recording became ready:",
                round(time.monotonic() - start, 2),
                "seconds"
            )
            break

        time.sleep(2)
    else:
        raise RuntimeError("Dictionary access did not recover")

    for attempt in range(1, 3):
        response = learner.get(
            url, timeout=15, allow_redirects=False
        )

        expect(
            response, 200,
            f"Additional recovery request {attempt}"
        )

    assert dictionary_uid() == original_uid, \
        "Dictionary pod changed during demonstration"

    print("Dictionary pod unchanged: PASS")
    print("Safe degradation and recovery: PASS")
