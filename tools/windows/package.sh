#!/usr/bin/env bash
# Builds the launch site and packages a Windows "double-click to preview" ZIP.
#
#   bash tools/windows/package.sh OUT_DIR
#
# Produces OUT_DIR/RudeTectonics-preview/ and OUT_DIR/RudeTectonics-preview.zip:
#   RudeTectonics-preview/START_RUDETECTONICS.bat
#   RudeTectonics-preview/README.txt
#   RudeTectonics-preview/tools/serve.ps1
#   RudeTectonics-preview/site/...            (copy of dist-site/)
set -euo pipefail

if [ $# -lt 1 ] || [ -z "$1" ]; then
  echo "usage: $0 OUT_DIR" >&2
  exit 2
fi

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$HERE/../.." && pwd)"
mkdir -p "$1"
OUT_DIR="$(cd "$1" && pwd)"
NAME="RudeTectonics-preview"
STAGE="$OUT_DIR/$NAME"
ZIP="$OUT_DIR/$NAME.zip"

command -v zip >/dev/null || { echo "zip is not installed" >&2; exit 1; }

echo "Building site (npm run site:build) ..."
(cd "$REPO" && npm run site:build)
[ -f "$REPO/dist-site/index.html" ] || { echo "dist-site/index.html missing after build" >&2; exit 1; }

rm -rf "$STAGE" "$ZIP"
mkdir -p "$STAGE/tools"
cp -R "$REPO/dist-site" "$STAGE/site"

# Windows text files get CRLF line endings regardless of how git checked them out.
crlf() { sed -e 's/\r*$/\r/' "$1" > "$2"; }
crlf "$HERE/START_RUDETECTONICS.bat" "$STAGE/START_RUDETECTONICS.bat"
crlf "$HERE/README.txt" "$STAGE/README.txt"
crlf "$HERE/serve.ps1" "$STAGE/tools/serve.ps1"

(cd "$OUT_DIR" && zip -qr "$NAME.zip" "$NAME")

SIZE_BYTES=$(stat -c %s "$ZIP" 2>/dev/null || stat -f %z "$ZIP")
echo "Created $ZIP ($(du -h "$ZIP" | cut -f1), $SIZE_BYTES bytes)"
