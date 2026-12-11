import urllib.request
import urllib.parse
import urllib.error
import json
import time
import os
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

token_url = (
    "http://keycloak:8080/realms/LivingVoices/"
    "protocol/openid-connect/token"
)

data = urllib.parse.urlencode({
    "grant_type": "password",
    "client_id": "living-voices-test",
    "username": "transcriber1",
    "password": os.environ["LV_LOAD_PASSWORD"]
}).encode()

with urllib.request.urlopen(token_url, data=data, timeout=10) as response:
    token = json.load(response)["access_token"]

url = "http://transcription-service/work"

def request():
    req = urllib.request.Request(
        url,
        headers={"Authorization": f"Bearer {token}"}
    )

    try:
        with urllib.request.urlopen(req, timeout=5) as response:
            response.read()
            return str(response.status)
    except urllib.error.HTTPError as error:
        return str(error.code)
    except Exception:
        return "CONNECTION_ERROR"

status = request()

if status != "200":
    raise SystemExit(f"Preflight failed: {status}")

print("Preflight: 200 OK", flush=True)
print("START: 60-second load test", flush=True)

start = time.monotonic()
deadline = start + 60

def worker():
    results = Counter()

    while time.monotonic() < deadline:
        results[request()] += 1
        time.sleep(0.2)

    return results

results = Counter()

with ThreadPoolExecutor(max_workers=8) as pool:
    for result in pool.map(lambda _: worker(), range(8)):
        results.update(result)

total = sum(results.values())
successful = results["200"]
failed = total - successful

print("Duration:", round(time.monotonic() - start, 2))
print("Status codes:", dict(results))
print("Total requests:", total)
print("Successful requests:", successful)
print("Failed requests:", failed)
print("Success rate:", round(successful / total * 100, 2), "%")
