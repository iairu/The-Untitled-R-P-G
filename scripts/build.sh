#!/usr/bin/env bash
# Builds the browser game into dist/.
#   scripts/build.sh          the game
#   scripts/build.sh trial    the trial of a more detailed look on WebGPU, into dist-trial/, out
#                             of a finished dist/ and the pictures scripts/sculpt/ has made
set -euo pipefail
cd "$(dirname "$0")/.."

if [ "${1:-}" = trial ]; then
  [ -f dist/game_bg.wasm ] || { echo "Build dist/ first."; exit 1; }
  cargo build -p rpg-app --target wasm32-unknown-unknown --profile web --locked \
    --no-default-features --features rich --target-dir target/rich
  rm -rf dist-trial && cp -r dist dist-trial
  cp -r web/trial dist-trial/ && cp "${SCULPTED:?the folder scripts/sculpt/make.py wrote to}"/* dist-trial/trial/
  wasm-bindgen --target web --no-typescript --remove-name-section --out-name new --out-dir dist-trial \
    target/rich/wasm32-unknown-unknown/web/rpg_app.wasm
  # The page picks one of the two games, and brings what belongs to the trial.
  python3 scripts/sculpt/page.py dist-trial
  exit
fi

cargo build -p rpg-app --target wasm32-unknown-unknown --profile web --locked
rm -rf dist && mkdir dist
cp -r web/. dist/ && rm -r dist/trial
wasm-bindgen --target web --no-typescript --remove-name-section --out-name game --out-dir dist \
  target/wasm32-unknown-unknown/web/rpg_app.wasm

drawings=$(cd dist && find ui -type f ! -name "*.txt" ! -path "ui/land/*" ! -path "ui/places/*" | sort | sed 's/.*/"&",/' | tr '\n' ' ')

# The loading bar compares what has arrived with the full size.
sed -i "s/__GAME_SIZE__/$(wc -c < dist/game_bg.wasm)/; s|__DRAWINGS__|$drawings|" dist/main.js

# The offline copy is replaced exactly when a file has changed.
version=$(cd dist && find . -type f ! -name sw.js -print0 | sort -z | xargs -0 sha256sum | sha256sum | cut -c1-12)
places=$(cd dist && cat ui/land/* ui/places/* music/* | sha256sum | cut -c1-12)
sed "s/__VERSION__/$version/; s/__PLACES__/$places/; s|__DRAWINGS__|$drawings|" web/sw.js > dist/sw.js
echo "dist/ ready, version $version, $(gzip -c dist/game_bg.wasm | wc -c | awk '{printf "%.1f MB", $1 / 1e6}') to download"
