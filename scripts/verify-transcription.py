import base64
import io
import os
import runpy
import time
import subprocess
import sys
import wave
from pathlib import Path

import requests

helpers = runpy.run_path(
    str(Path(__file__).with_name("verify-edge.py"))
)

sign_in = helpers["sign_in"]
expect = helpers["expect"]

EDGE = "http://localhost:9000"
RECORDINGS = f"{EDGE}/recording/recordings"
WORK = f"{EDGE}/transcription/work"


VERIFY_COMPOSE = sys.argv[1:2] == ["--compose"]
VERIFY_KUBERNETES = sys.argv[1:2] == ["--kubernetes"]
VERIFY_NOTIFICATIONS = VERIFY_COMPOSE or VERIFY_KUBERNETES


def verify_notification(recording_id, notification_type):
    if not VERIFY_NOTIFICATIONS:
        return

    query = (
        "SELECT count(*) FROM notification "
        f"WHERE recording_id = {int(recording_id)} "
        f"AND notification_type = '{notification_type}';"
    )

    command = [
        "docker", "compose",
        "-f", "docker/docker-compose.yml",
        *sys.argv[2:],
        "exec", "-T", "postgres",
        "psql", "-U", "user", "-d", "notification",
        "-qAt", "-v", "ON_ERROR_STOP=1",
        "-c", query
    ]

    if VERIFY_KUBERNETES:
        command = [
            "kubectl", "--context", "living-voices",
            "exec", "deployment/postgres", "--",
            "psql", "-U", "user", "-d", "notification",
            "-qAt", "-v", "ON_ERROR_STOP=1",
            "-c", query
        ]

    for attempt in range(10):
        result = subprocess.check_output(
            command, text=True, timeout=10
        ).strip()

        if result == "1":
            print(
                f"{notification_type} notification "
                f"for recording {recording_id}: PASS"
            )
            return

        if result != "0":
            raise SystemExit(
                f"Unexpected notification count: {result}"
            )

        time.sleep(1)

    raise SystemExit(
        f"Missing {notification_type} notification "
        f"for recording {recording_id}"
    )


def csrf(session):
    token = session.cookies.get(
        "XSRF-TOKEN",
        domain="localhost.local",
        path="/"
    )
    if not token:
        raise SystemExit("Missing CSRF cookie")
    return {"X-XSRF-TOKEN": token}

with requests.Session() as committee, \
     requests.Session() as transcriber, \
     requests.Session() as translator:

    sign_in(committee, "committee1")
    sign_in(transcriber, "transcriber1")
    sign_in(translator, "translator1")

    if VERIFY_NOTIFICATIONS:
        expect(
            committee.get(
                f"{EDGE}/notification/whoami",
                timeout=10,
                allow_redirects=False
            ),
            200,
            "Notification Service through Edge"
        ).json()


    audio = io.BytesIO()

    with wave.open(audio, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(8000)
        wav.writeframes(bytes(1600))

    recording = expect(
        committee.post(
            RECORDINGS,
            headers=csrf(committee),
            json={
                "title": "Docker Compose transcription test",
                "languageId": int(os.environ["LV_LANGUAGE_ID"]),
                "recording": base64.b64encode(
                    audio.getvalue()
                ).decode("ascii"),
                "consentGranted": True,
                "isPublic": True
            },
            timeout=15
        ),
        201,
        "Create recording through Edge"
    ).json()

    recording_id = recording["id"]
    work = None

    for attempt in range(10):
        response = transcriber.get(WORK, timeout=10)
        response.raise_for_status()

        work = next(
            (
                item for item in response.json()
                if item["recordingId"] == recording_id
                and "TRANSCRIPTION" in item["availableTypes"]
            ),
            None
        )

        if work:
            break

        time.sleep(1)

    if not work:
        raise SystemExit("RabbitMQ work creation failed")

    print("RabbitMQ work creation: PASS")

    verify_notification(recording_id, "TRANSCRIPTION")

    work_url = f"{WORK}/{work['id']}"

    expect(
        translator.post(
            work_url + "/claim",
            headers=csrf(translator),
            json={"type": "TRANSLATION"},
            timeout=10
        ),
        409,
        "Reject premature translation"
    )

    expect(
        transcriber.post(
            work_url + "/claim",
            headers=csrf(transcriber),
            json={"type": "TRANSCRIPTION"},
            timeout=10
        ),
        200,
        "Claim transcription"
    )

    expect(
        transcriber.put(
            work_url + "/transcription",
            headers=csrf(transcriber),
            json={"content": "Living Voices test transcription"},
            timeout=10
        ),
        200,
        "Submit transcription"
    )

    verify_notification(recording_id, "TRANSLATION")

    expect(
        translator.post(
            work_url + "/claim",
            headers=csrf(translator),
            json={"type": "TRANSLATION"},
            timeout=10
        ),
        200,
        "Claim translation"
    )

    expect(
        translator.put(
            work_url + "/translation",
            headers=csrf(translator),
            json={"content": "Traduccion de prueba"},
            timeout=10
        ),
        200,
        "Submit translation"
    )

    completed = expect(
        translator.get(work_url, timeout=10),
        200,
        "Retrieve completed work"
    ).json()

    assert completed["transcribedText"] == \
        "Living Voices test transcription"

    assert completed["translatedText"] == \
        "Traduccion de prueba"

    print("Verify saved content: PASS")

    expect(
        committee.put(
            f"{RECORDINGS}/{recording_id}/consent",
            headers=csrf(committee),
            json={
                "consentGranted": False,
                "isPublic": True
            },
            timeout=10
        ),
        200,
        "Revoke consent"
    )

    expect(
        transcriber.get(work_url, timeout=10),
        403,
        "Deny transcriber after revocation"
    )

    expect(
        translator.get(work_url, timeout=10),
        403,
        "Deny translator after revocation"
    )

    print("ALL TRANSCRIPTION INTEGRATION CHECKS PASSED")
