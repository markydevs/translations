#!/bin/sh
# Starter for people using the GitHub source ZIP. Standalone apps already include Python.
set -eu
here=$(CDPATH='' cd "$(dirname "$0")" && pwd)
case "$(uname -s)-$(uname -m)" in
    Darwin-arm64)
        target=aarch64-apple-darwin
        digest=fd5de59c5e2bb987ee79ecfc4176973a0ad0befa8a8833e2dbf09a17678a6c21
        data="$HOME/Library/Application Support/Parallel"
        if [ "$(sw_vers -productVersion | cut -d. -f1)" -lt 15 ]; then
            echo "This version needs macOS 15 or newer."; exit 1
        fi
        ;;
    Linux-x86_64)
        target=x86_64-unknown-linux-gnu
        digest=0bfe1e1319fcf977189b2cae1e39de6525f9412714a580b5c6d209d03e7dceab
        data="${XDG_DATA_HOME:-$HOME/.local/share}/Parallel"
        ;;
    *)
        echo "Use an Apple silicon Mac or x86-64 Linux. Windows users can open Start.cmd."
        exit 1
        ;;
esac
cd "$here"
mkdir -p "$data"
venv="$data/runtime-1"
python="$venv/bin/python"
if [ ! -x "$python" ] || ! cmp -s requirements.txt "$venv/installed.txt"; then
    printf '%s\n' "Setting up Parallel for this user. This downloads Python and app libraries once."
    tmp=$(mktemp -d)
    trap 'rm -f "$tmp/uv.tar.gz" "$tmp/uv-$target/uv"; rmdir "$tmp/uv-$target" "$tmp" 2>/dev/null || true' EXIT
    curl --fail --location --retry 2 --proto '=https' --proto-redir '=https' \
        "https://github.com/astral-sh/uv/releases/download/0.13.15/uv-$target.tar.gz" -o "$tmp/uv.tar.gz"
    if command -v sha256sum >/dev/null; then
        actual=$(sha256sum "$tmp/uv.tar.gz" | cut -d ' ' -f 1)
    else
        actual=$(shasum -a 256 "$tmp/uv.tar.gz" | cut -d ' ' -f 1)
    fi
    if [ "$digest" != "$actual" ]; then echo "Setup download failed verification."; exit 1; fi
    tar -xzf "$tmp/uv.tar.gz" -C "$tmp" "uv-$target/uv"
    uv="$tmp/uv-$target/uv"
    export UV_PYTHON_INSTALL_DIR="$data/python"
    if [ ! -x "$python" ]; then
        "$uv" venv --managed-python --python 3.12 "$venv"
    fi
    "$uv" pip install --python "$python" --only-binary :all: -r requirements.txt
    cp requirements.txt "$venv/installed.txt"
fi
"$python" -EsB "$here/app.py" "$@"
