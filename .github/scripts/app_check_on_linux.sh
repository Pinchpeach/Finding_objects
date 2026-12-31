#!/usr/bin/env bash
# Run a frozen Linux build of the desktop app on other distributions than the one it was built on (2.73.1).
#   bash .github/scripts/app_check_on_linux.sh dist/FindingObjects ubuntu:22.04 debian:12 ...      (apt-based images)
# In a fresh container of each image, with only what a desktop system has anyway (an X server, OpenGL, fonts): the pipeline on the committed NGC 4522
# catalogues, then --window-check on X11 (v2/app/window_check.py), then the command for other programs (v2/find.py).  The smoke test runs where the app was built, so it cannot see a library that is
# only there: the build of 2.73.0 passed it and opened no window on Ubuntu 24.04.  DOCKER_ARGS: more arguments of `docker run` (a proxy, for example).
set -euo pipefail
app="$(cd "$1" && pwd)"; shift
raw="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../v2/rawdata" && pwd)"
failed=0
for image in "$@"; do
  echo "== $image"
  # shellcheck disable=SC2086
  if docker run --rm ${DOCKER_ARGS:-} -v "$app:/app:ro" -v "$raw:/raw:ro" "$image" bash -euo pipefail -c '
    export DEBIAN_FRONTEND=noninteractive
    { apt-get -q update && apt-get -q -y install --no-install-recommends xvfb xauth libgl1 libegl1 fontconfig fonts-dejavu-core; } > /tmp/apt.log 2>&1 || { tail -5 /tmp/apt.log; exit 1; }
    ldd --version | sed -n 1p    # not head: it closes the pipe early, and with pipefail that ended about 1 check in 20 before the app started
    /app/FindingObjects --pipeline --raw-dir /raw --work /tmp/run | tail -1
    QT_QPA_PLATFORM=xcb xvfb-run -a /app/FindingObjects --window-check /tmp/run/classified_objects.csv /tmp/window
    grep -q "\"platform\": \"xcb\"" /tmp/window/window_check.json
    /app/find-objects GALAXY --results /tmp/run --quiet > /tmp/answer.json 2> /tmp/answer.txt
    grep "\"n_found\": [1-9]" /tmp/answer.json'; then echo "OK: $image"; else echo "FAILED: $image"; failed=1; fi
done
exit $failed
