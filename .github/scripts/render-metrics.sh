#!/usr/bin/env bash
# Render github-metrics.svg with lowlighter/metrics through its documented Docker interface.
# The image is pinned by digest (v3.34) so scheduled runs never change the renderer silently.
set -euo pipefail

: "${INPUT_TOKEN:?Set INPUT_TOKEN}"
image=ghcr.io/lowlighter/metrics@sha256:b8013996b12be3ea049fad2e18db6b31083575a197e43ed63a690a094b9164fb

for attempt in 1 2 3; do
  docker pull "$image" && break
  if (( attempt == 3 )); then echo "Image pull failed" >&2; exit 1; fi
  sleep "$((attempt * 5))"
done

out=$(mktemp -d "${RUNNER_TEMP:-/tmp}/metrics.XXXXXX")
trap 'rm -rf -- "$out"' EXIT

# Pass variable names only, so the token never appears on a command line.
env_args=()
while IFS= read -r name; do env_args+=(--env "$name"); done < <(compgen -e INPUT_)

docker run --init --rm --volume "$out:/renders" "${env_args[@]}" \
  --env INPUT_OUTPUT_ACTION=none --env INPUT_FILENAME=github-metrics.svg "$image"
test -s "$out/github-metrics.svg"
cp "$out/github-metrics.svg" "${1:-github-metrics.svg}"
