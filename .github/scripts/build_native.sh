#!/usr/bin/env bash
# Build the compiled module of the pipeline (v2/native, Rust + PyO3, import name fo_native) and install it into the
# Python that runs this script (2.69.1).  The pipeline works without it (Preprocess/table_io.write_table falls back to
# pandas); the workflows that must exercise the compiled route (unit tests, dependency canary, app build) call this.
#   bash .github/scripts/build_native.sh
# --locked: build exactly the crate versions of v2/native/Cargo.lock.  The wheel is abi3 (CPython >= 3.11).
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
out="$here/native_wheels"
rm -rf "$out"
python -m pip install "maturin>=1.5,<2"
cargo --version
# the Rust unit tests link libpython (no extension-module feature); run them where that is plain (Linux runners)
if [ "$(uname -s)" = "Linux" ]; then (cd "$here/v2/native" && cargo test --release --locked); fi
maturin build --release --locked --manifest-path "$here/v2/native/Cargo.toml" -o "$out"
python -m pip install --force-reinstall --no-deps "$out"/fo_native-*.whl
python -c "import fo_native; print('fo_native', fo_native.__version__, fo_native.__file__)"
