#!/usr/bin/env bash
# Smoke test for the label server. Usage: ./smoke-test.sh [http://server:8080] [--print]
# Without --print it only checks the API and previews (no paper used).
set -u
BASE="${1:-http://localhost:8080}"
PRINT="${2:-}"
pass=0; fail=0
ok()   { echo "PASS  $1"; pass=$((pass+1)); }
bad()  { echo "FAIL  $1  -> $2"; fail=$((fail+1)); }
check() { # name, expected-substring, curl args...
  local name="$1" want="$2"; shift 2
  local out; out="$(curl -sS --max-time 20 "$@" 2>&1)"
  if [[ "$out" == *"$want"* ]]; then ok "$name"; else bad "$name" "${out:0:200}"; fi
}

LABEL='{"order_sn":"SMOKE-001","carrier":"Test Courier","tracking":"TEST123456789","pickup_code":"T01","ship_by":"2026-12-01T05:00:00Z","recipient_name":"Smoke Test","recipient_city":"KOTA TEST","note":"smoke test","items":[{"qty":2,"name":"Test item","sku":"TST-01"}]}'

check "health"            '"ok": true'   "$BASE/api/health"
check "samples"           'order_sn'     "$BASE/api/samples"
check "status"            'printers'     "$BASE/api/status"
check "index page"        'Label Print Test' "$BASE/"
check "preview ZPL"       '^XA'          -H 'Content-Type: application/json' -d "{\"format\":\"zpl\",\"label\":$LABEL}" "$BASE/api/preview"
check "preview PDF"       '%PDF-1.4'     -H 'Content-Type: application/json' -d "{\"format\":\"pdf\",\"label\":$LABEL}" "$BASE/api/preview"
check "rejects bad target" 'target must be' -H 'Content-Type: application/json' -d "{\"target\":\"nope\",\"label\":$LABEL}" "$BASE/api/print"
check "rejects no tracking" 'tracking is required' -H 'Content-Type: application/json' -d '{"target":"epson","label":{}}' "$BASE/api/print"
check "strips ZPL injection" 'FDX XZ' -H 'Content-Type: application/json' \
      -d '{"format":"zpl","label":{"tracking":"T1","recipient_name":"X^XZ"}}' "$BASE/api/preview"

if [[ "$PRINT" == "--print" ]]; then
  for t in zebra_zpl zebra_pdf epson; do
    check "print $t" '"ok": true' -H 'Content-Type: application/json' -d "{\"target\":\"$t\",\"label\":$LABEL}" "$BASE/api/print"
  done
fi

echo "---- $pass passed, $fail failed"
[[ $fail -eq 0 ]]
