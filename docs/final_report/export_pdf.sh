#!/bin/bash
# Export FINAL_REPORT.md to FINAL_REPORT.pdf with the measured pipeline (PR #27):
# pandoc -> standalone HTML (print.css: A4, 2.5 cm margins, Times 11 pt, no TOC)
# -> headless Google Chrome PDF without header/footer.
set -euo pipefail

cd "$(dirname "$0")"

if ! command -v pandoc >/dev/null 2>&1; then
  echo "ERROR: pandoc not found. Install it (e.g. 'brew install pandoc') and re-run." >&2
  exit 1
fi

CHROME=""
for c in \
  "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" \
  "$HOME/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"; do
  if [ -x "$c" ]; then CHROME="$c"; break; fi
done
if [ -z "$CHROME" ]; then
  for c in google-chrome google-chrome-stable chromium chromium-browser; do
    if command -v "$c" >/dev/null 2>&1; then CHROME="$(command -v "$c")"; break; fi
  done
fi
if [ -z "$CHROME" ]; then
  echo "ERROR: Google Chrome not found (looked in /Applications/Google Chrome.app and on PATH)." >&2
  exit 1
fi

pandoc FINAL_REPORT.md -s --embed-resources --css print.css -o report.html

PROFILE="$(mktemp -d)"
trap 'rm -rf "$PROFILE"' EXIT
rm -f FINAL_REPORT.pdf
"$CHROME" --headless --no-pdf-header-footer --user-data-dir="$PROFILE" \
  --print-to-pdf="$PWD/FINAL_REPORT.pdf" "$PWD/report.html" >/dev/null 2>&1

if [ ! -s FINAL_REPORT.pdf ]; then
  echo "ERROR: Chrome did not write FINAL_REPORT.pdf." >&2
  exit 1
fi
echo "Wrote $PWD/FINAL_REPORT.pdf"

PAGES=""
if command -v python3 >/dev/null 2>&1 && python3 -c "import pypdf" >/dev/null 2>&1; then
  PAGES="$(python3 -c "import pypdf; print(len(pypdf.PdfReader('FINAL_REPORT.pdf').pages))")"
elif command -v mdls >/dev/null 2>&1; then
  for _ in 1 2 3 4 5; do
    v="$(mdls -raw -name kMDItemNumberOfPages FINAL_REPORT.pdf 2>/dev/null || true)"
    if [ -n "$v" ] && [ "$v" != "(null)" ]; then PAGES="$v"; break; fi
    sleep 1
  done
fi

if [ -n "$PAGES" ]; then
  echo "Pages: $PAGES (expected 40)"
else
  echo "Page count not available: count pages manually (expected 40)."
fi
