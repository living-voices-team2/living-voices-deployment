"""Exercise the local Living Voices deployment through its public gateway."""

import json
import os
import base64
import io
import wave
from html.parser import HTMLParser
from pathlib import Path

import requests

EDGE = "http://localhost:9000"
KEYCLOAK = "http://keycloak:8080"
REALM = Path(__file__).resolve().parents[1] / "keycloak" / "realm-config.json"


class LoginForm(HTMLParser):
    action = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "form" and attrs.get("id") == "kc-form-login":
            self.action = attrs.get("action")


def expect(response, status, step):
    if response.status_code != status:
        raise SystemExit(f"{step}: expected {status}, received {response.status_code}")
    print(f"{step}: {status}", flush=True)
    return response


def sign_in(session, username):
    session.trust_env = False
    login = session.get(f"{EDGE}/oauth2/authorization/keycloak", timeout=15)
    form = LoginForm()
    form.feed(login.text)
    if not form.action or not form.action.startswith(f"{KEYCLOAK}/realms/LivingVoices/login-actions/"):
        raise SystemExit("Expected the local Keycloak login form")
    users = json.loads(REALM.read_text())["users"]
    user = next(user for user in users if user["username"] == username)
    password = next(item["value"] for item in user["credentials"] if item["type"] == "password")
    reply = session.post(form.action, data={"username": username, "password": password},
                         allow_redirects=False, timeout=15)
    callback = reply.headers.get("Location", "")
    if reply.status_code not in (302, 303) or callback.split("?", 1)[0] != f"{EDGE}/login/oauth2/code/keycloak":
        raise SystemExit(f"Keycloak did not return {username} to the local Edge callback")
    session.get(callback, allow_redirects=False, timeout=15)
    identity = expect(session.get(f"{EDGE}/user", timeout=10), 200, f"Sign in as {username}")
    if identity.json()["username"] != username:
        raise SystemExit(f"Edge returned an unexpected user for {username}")


def verify(committee, learner):
    recordings = f"{EDGE}/recording/recordings"
    entries = f"{EDGE}/dictionary/entries"
    audio = io.BytesIO()

    with wave.open(audio, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(8000)
        wav.writeframes(bytes(1600))

    recording = {
        "title": "LV-108 verification",
        "languageId": int(os.environ["LV_LANGUAGE_ID"]),
        "recording": base64.b64encode(audio.getvalue()).decode("ascii"),
        "isPublic": True,
        "consentGranted": True
    }
    expect(committee.post(recordings, json=recording, timeout=10), 403, "Write without CSRF header")
    token = committee.cookies.get("XSRF-TOKEN", domain="localhost.local", path="/")
    if not token:
        raise SystemExit("Edge did not issue an XSRF-TOKEN cookie after login")
    headers = {"X-XSRF-TOKEN": token}
    source = expect(committee.post(recordings, json=recording, headers=headers, timeout=10),
                    201, "Create recording through Edge").json()
    item = {"word": f"river-{source['id']}", "translation": "river",
            "recordingId": source["id"], "transcriptionId": 3}
    entry = expect(committee.post(entries, json=item, headers=headers, timeout=10),
                   201, "Create dictionary entry through Edge").json()
    url = f"{entries}/{entry['id']}"
    search = {"query": item["word"]}
    visible = expect(learner.get(url, timeout=10), 200, "Read permitted entry").json()
    hits = expect(learner.get(entries, params=search, timeout=10), 200, "Search permitted entries").json()
    if visible["word"] != item["word"] or not any(hit["id"] == entry["id"] for hit in hits):
        raise SystemExit("The learner could not retrieve the entry made in this run")
    expect(committee.put(f"{recordings}/{source['id']}/consent", headers=headers,
                         json={"consentGranted": False, "isPublic": False}, timeout=10),
           200, "Revoke recording consent through Edge")
    expect(learner.get(url, timeout=10), 404, "Read after revocation")
    hits = expect(learner.get(entries, params=search, timeout=10), 200, "Search after revocation").json()
    if any(hit["id"] == entry["id"] for hit in hits):
        raise SystemExit("Search still returned the revoked entry")
    expect(committee.post(entries, json=item, headers=headers, timeout=10), 403, "Write after revocation")


if __name__ == "__main__":
    with requests.Session() as committee, requests.Session() as learner:
        sign_in(committee, "committee1")
        sign_in(learner, "learner1")
        verify(committee, learner)
