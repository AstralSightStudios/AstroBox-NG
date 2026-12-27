#!/usr/bin/env bash
# 独立构建受保护逻辑 WASM 组件并经 abvwasm 审计 + 虚拟化混淆 + 封装签名为 ABLG3。
#
# 用法：
#   1) 离线多设备共享密文模板（推荐，供服务端按设备公钥 rewrap）：
#      AB_PROTECTED_LOGIC_MODE=pack-shared ./scripts/build-protected-logic.sh [out-dir]
#   2) 单设备 HPKE 签名包：
#      AB_PROTECTED_LOGIC_MODE=hpke AB_DEVICE_HPKE_PUBKEY=<130-hex> \
#      AB_PROTECTED_LOGIC_SIGNING_KEY=<64-hex> ./scripts/build-protected-logic.sh [out-file]
#   3) 离线签名仅完整性引导包（供构建期静态注入，需显式声明 integrity-only）：
#      AB_PROTECTED_LOGIC_MODE=integrity-only AB_PROTECTED_LOGIC_SIGNING_KEY=<64-hex> \
#      ./scripts/build-protected-logic.sh [out-file]
set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
SRC_TAURI="$PROJECT_ROOT/src-tauri"
OUT="${1:-$PROJECT_ROOT/dist-logic/protected-logic.ablg3}"
CHANNEL="${AB_PROTECTED_LOGIC_CHANNEL:-official-stable}"
BUILD_NUMBER="${AB_PROTECTED_LOGIC_BUILD_NUMBER:-1}"
MODE="${AB_PROTECTED_LOGIC_MODE:-pack-shared}"

cd "$SRC_TAURI"
rustup target list --installed | grep -q '^wasm32-wasip2$' || rustup target add wasm32-wasip2

TARGET_DIR="$SRC_TAURI/target-protected-logic"
CARGO_PROFILE_RELEASE_OPT_LEVEL=s \
CARGO_PROFILE_RELEASE_LTO=true \
CARGO_PROFILE_RELEASE_CODEGEN_UNITS=1 \
CARGO_PROFILE_RELEASE_PANIC=abort \
CARGO_PROFILE_RELEASE_STRIP=true \
CARGO_PROFILE_RELEASE_DEBUG=false \
CARGO_TARGET_WASM32_WASIP2_RUSTFLAGS="--remap-path-prefix=$SRC_TAURI=/astrobox" \
cargo rustc -p protected-logic --lib --release \
    --target wasm32-wasip2 --crate-type cdylib --target-dir "$TARGET_DIR"

WASM="$TARGET_DIR/wasm32-wasip2/release/protected_logic.wasm"
EXTRA_ARGS=()
if [ -n "${AB_PROTECTED_LOGIC_SEED:-}" ]; then
    EXTRA_ARGS+=(--seed "$AB_PROTECTED_LOGIC_SEED")
fi

if [ "$MODE" = "pack-shared" ]; then
    OUT_DIR="${1:-$PROJECT_ROOT/dist-logic/protected-shared}"
    mkdir -p "$OUT_DIR"
    cargo run --release -p astrobox-logic-security-wasmtime --features tooling --bin abvwasm -- \
        pack-shared \
        --wasm "$WASM" \
        --out-template "$OUT_DIR/template.json" \
        --out-key "$OUT_DIR/data.key.hex" \
        --package-id "astrobox.protected.core" \
        --channel "$CHANNEL" \
        --build-number "$BUILD_NUMBER" \
        "${EXTRA_ARGS[@]}"
    exit 0
fi

if [ -z "${AB_PROTECTED_LOGIC_SIGNING_KEY:-}" ]; then
    echo "error: set AB_PROTECTED_LOGIC_SIGNING_KEY (64 hex chars; generate with abvwasm keygen)" >&2
    exit 1
fi

if [ "$MODE" = "hpke" ]; then
    if [ -z "${AB_DEVICE_HPKE_PUBKEY:-}" ]; then
        echo "error: --mode hpke requires AB_DEVICE_HPKE_PUBKEY" >&2
        exit 1
    fi
    EXTRA_ARGS+=(--device-pubkey "$AB_DEVICE_HPKE_PUBKEY")
fi

cargo run --release -p astrobox-logic-security-wasmtime --features tooling --bin abvwasm -- \
    pack \
    --wasm "$WASM" \
    --out "$OUT" \
    --package-id "astrobox.protected.core" \
    --channel "$CHANNEL" \
    --build-number "$BUILD_NUMBER" \
    --signing-key "$AB_PROTECTED_LOGIC_SIGNING_KEY" \
    --mode "$MODE" \
    "${EXTRA_ARGS[@]}"
