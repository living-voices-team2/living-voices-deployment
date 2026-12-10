#!/usr/bin/env bash
set -euo pipefail

app=$1
deployment=$(cd "$(dirname "$0")/.." && pwd)
repo="$deployment/../$app"
(cd "$repo" && bash gradlew --max-workers=2 bootJar)

context=$(mktemp -d)
trap 'rm -f "$context/app.jar"; rmdir "$context"' EXIT
shopt -s nullglob extglob
jars=("$repo"/build/libs/!(*-plain).jar)
if [[ ${#jars[@]} != 1 ]]; then
    echo "Expected one executable JAR in $repo/build/libs" >&2
    exit 1
fi
cp "${jars[0]}" "$context/app.jar"
ref="$app:dev-$(date +%s)-$$"
docker build -f "$deployment/docker/App.Dockerfile" -t "$ref" "$context"
minikube -p living-voices image load "$ref"
mkdir -p "$deployment/.tilt"
printf '%s\n' "$ref" > "$deployment/.tilt/$app.ref"
