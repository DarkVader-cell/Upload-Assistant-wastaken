#!/usr/bin/env bash
set -euo pipefail
# Compatibility entrypoint: keep the local rollout logic in one place.
exec bash "$(dirname -- "$0")/ua-update" local
