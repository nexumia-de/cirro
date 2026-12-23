#!/usr/bin/env bash
# The test and lint steps of this app's CI, in one command: run it before
# every push. The jobs test and lint of .github/workflows/tests.yml call
# it, so both run the same.
#
# Usage: scripts/check.sh [test [PYTEST-ARGUMENT...] | lint]
#
#   test     metadata and the tests; pytest arguments narrow the run, e.g.
#            scripts/check.sh test tests/test_places.py -k restore
#   lint     Ruff and the type check, at the versions requirements-dev.txt
#            pins
#   (none)   both
#
# Installs missing apt packages and checks out phosh-toolkit at the commit
# the submodule toolkit/ pins. After phosh-toolkit's examples/check.sh.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

packages=(
  python3-pytest python3-h5py python3-numpy python3-pyproj
  python3-gi gir1.2-gtk-4.0 gir1.2-adw-1 gir1.2-shumate-1.0
  gir1.2-soup-3.0 gir1.2-xdp-1.0 gir1.2-xdpgtk4-1.0 librsvg2-common
  xvfb xauth dbus appstream desktop-file-utils
)

# A Git hook inherits GIT_DIR, which would redirect the submodule commands.
# shellcheck disable=SC2046  # a list of names
unset $(git rev-parse --local-env-vars)

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

run_tests() {
  # Only when needed, so that two runs side by side do not meet at Git's lock.
  [[ $(git submodule status toolkit) == " "* ]] ||
    git submodule update --init toolkit
  toolkit/scripts/apt-install.sh "${packages[@]}"
  # PyGObject and pytest come from apt and belong to the distribution's
  # Python; the cloud hosts point python3 at another one.
  local python
  python=/usr/bin/$(sed -n 's/^default-version = //p' /usr/share/python3/debian_defaults)

  toolkit/scripts/precheck.sh
  # pyproject.toml puts toolkit/lib on the path.
  PHOSH_TOOLKIT_TEST_KEYRING=memory \
    toolkit/scripts/test-session.sh "$python" -m pytest -v "$@"
}

run_lint() {
  python3 -m venv "$work/lint"
  "$work/lint/bin/pip" install -q --no-cache-dir -r requirements-dev.txt
  # As annotations on the pull request in CI.
  "$work/lint/bin/ruff" check ${GITHUB_ACTIONS:+--output-format github} .
  "$work/lint/bin/ruff" format --check .
  PATH=$work/lint/bin:$PATH python3 build-aux/mypy_ratchet.py
}

case ${1:-} in
  test) run_tests "${@:2}" ;;
  lint) run_lint ;;
  '')
    run_lint
    run_tests
    ;;
  *)
    echo "usage: scripts/check.sh [test [PYTEST-ARGUMENT...] | lint]" >&2
    exit 2
    ;;
esac
echo "check: passed."
