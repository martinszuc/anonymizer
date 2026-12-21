#!/bin/bash
# Prepare MetaCentrum for training: folders, uv, and the checkout's train environment.
# Run on a frontend after cloning, and again after every `git pull`.
# LLM=1 adds llama.cpp for the language model checker, compiled for CUDA.
set -euo pipefail
source "$(dirname "$0")/env.sh"

# The uv this repository is developed with, from its official release, checked
# against the release's published SHA-256 before it is unpacked.
UV_VERSION=0.12.17
UV_ARCHIVE=uv-x86_64-unknown-linux-gnu.tar.gz
UV_SHA256=fa82fd8dde8e8eefdecada6aa0889666556cfceb690d06e0c3bca49eb3070a63

mkdir -p "$ROOT/data" "$ROOT/models" "$RESULTS" "$LOGS" "$STORE/tools/bin"
chmod 700 "$STORE"
if [ "$(uv --version 2>/dev/null | cut -d' ' -f2)" != "$UV_VERSION" ]; then
    archive=$STORE/tools/$UV_ARCHIVE
    curl -LsSf -o "$archive" \
        "https://github.com/astral-sh/uv/releases/download/$UV_VERSION/$UV_ARCHIVE"
    echo "$UV_SHA256  $archive" | sha256sum --check --quiet
    tar -xzf "$archive" -C "$STORE/tools/bin" --strip-components=1
    rm "$archive"
fi

cd "$REPO"
groups=(--group train)
if [ -n "${LLM:-}" ]; then
    groups+=(--group llm)
    # Compiled here, run on other nodes: no instructions of this CPU
    # (GGML_NATIVE), and the CUDA libraries found where the module keeps them.
    # Code for sm_80 is translated by the driver on newer cards than sm_89.
    set +u
    source /etc/profile
    module load cuda/13.3.0
    set -u
    source "$REPO/scripts/metacentrum/env.sh"  # /etc/profile resets PATH and umask
    export CMAKE_ARGS="-DGGML_CUDA=ON -DGGML_NATIVE=OFF -DGGML_AVX2=ON -DGGML_FMA=ON -DGGML_F16C=ON -DCMAKE_CUDA_ARCHITECTURES=80;89 -DCMAKE_INSTALL_RPATH_USE_LINK_PATH=ON"
    export CMAKE_BUILD_PARALLEL_LEVEL=8
fi
uv sync --locked "${groups[@]}"
uv run --no-sync python -c \
    "import torch; print('torch', torch.__version__, 'built for CUDA', torch.version.cuda)"
if [ -n "${LLM:-}" ]; then
    # A frontend has no GPU: this checks how it was built, not that it computes.
    # libcuda belongs to the driver, which only GPU nodes have.
    library=$(find .venv -name 'libggml-cuda.so' | head -1)
    if [ -z "$library" ] || ldd "$library" | grep "not found" | grep -v 'libcuda\.so'; then
        echo "llama.cpp was built without CUDA, or cannot find its libraries" >&2
        exit 1
    fi
    echo "llama.cpp with CUDA: $library"
fi
