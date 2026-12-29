#!/bin/sh
set -e

if ! command -v uv >/dev/null 2>&1; then
  echo "Installing uv..."
  curl -fsSL https://astral.sh/uv/install.sh | sh
  PATH="$HOME/.local/bin:$PATH"
  export PATH
fi

install() {
  SKIP_CYTHON=1 "$@" tool install --upgrade --python ">=3.15.2" cconnect
}

if cconnect --version >/dev/null 2>&1; then
  cconnect update
else
  install uv || install uv tool run uv@latest
  uv tool update-shell >/dev/null 2>&1 || true
fi

echo
echo "CConnect installed. Serve it with:  cconnect"
echo "Everything it can do:               cconnect --help"
