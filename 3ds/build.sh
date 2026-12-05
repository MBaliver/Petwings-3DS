#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export DEVKITPRO="${DEVKITPRO:-$HOME/.local/share/devkitpro/opt/devkitpro}"
export DEVKITARM="${DEVKITARM:-$DEVKITPRO/devkitARM}"
export PATH="$DEVKITPRO/tools/bin:$DEVKITARM/bin:$PATH"

cd "$SCRIPT_DIR"

echo "============================================================"
echo "  Building PetWings for Nintendo 3DS (.3dsx and .cia)"
echo "============================================================"

make -j$(nproc) cia

ls -lh PetWings-3DS.3dsx PetWings-3DS.cia

echo "============================================================"
echo "  Build completed successfully!"
echo "============================================================"

