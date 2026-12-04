#!/usr/bin/env bash
set +x
set -Eeuo pipefail
shopt -s inherit_errexit
export LC_ALL=C

usage() {
    cat <<'HELP'
Usage: bash sample-queries.sh [--base-url URL]

Requires Bash 4.4+, curl 7.76+, and jq; start the API separately.
Defaults to http://127.0.0.1:3000 and prompts for the API key without echo.
Uses the bundled outdoor catalog (boots, tents, water bottles).
All three operations are exercised. Requests are read-only.
No stock is reserved or changed. No files are written.
HELP
}

die() { printf 'Error: %s\n' "$*" >&2; exit 1; }
base_url='http://127.0.0.1:3000'
while (($#)); do
    case "$1" in
        --help|-h) usage; exit 0 ;;
        --base-url)
            (($# >= 2)) && [[ -n "$2" && "$2" != --* ]] || die 'Missing --base-url value.'
            base_url=${2%/}; shift 2 ;;
        *) die "Unknown option: $1 (see --help)" ;;
    esac
done
[[ "$base_url" =~ ^https?://[^[:space:]]+$ && "$base_url" != *'?'* && "$base_url" != *'#'* ]] || die 'Use an http(s) API base URL without a query or fragment.'
for tool in curl jq; do command -v "$tool" >/dev/null || die "Required command not found: $tool"; done
unset api_key
trap 'unset api_key' EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
IFS= read -r -s -p 'API key: ' api_key || die 'Unable to read API key.'
printf '\n' >&2
(( ${#api_key} >= 16 && ${#api_key} <= 256 )) && [[ "$api_key" =~ ^[[:graph:]]+$ ]] || die 'API key must be 16-256 printable ASCII characters without spaces.'

# Read headers from stdin so the shared key never appears in curl process arguments.
api_curl() {
    local response status
    if response=$(printf 'X-API-Key: %s\n' "$api_key" |
        curl --disable --fail-with-body --silent --show-error --connect-timeout 10 --max-time 30 --header @- "$@"); then
        printf '%s\n' "$response"
    else
        status=$?
        printf '%s\n' "$response" >&2
        return "$status"
    fi
}
show() { printf '%s\n' "$1" | jq .; }
heading() { printf '\n=== %s ===\n' "$1"; }

heading 'GET /openapi.json - discover the three operations (no authentication)'
curl --disable --fail-with-body --silent --show-error --connect-timeout 10 --max-time 30 "$base_url/openapi.json" |
    jq '{openapi, title: .info.title, operations: [.paths[] | .[] | .operationId]}'

heading 'GET /products - list and paginate'
page=$(api_curl --get "$base_url/products" --data-urlencode 'limit=3')
show "$page"
cursor=$(printf '%s\n' "$page" | jq -r '.nextCursor // empty')
if [[ -n "$cursor" ]]; then
    api_curl --get "$base_url/products" --data-urlencode 'limit=3' --data-urlencode "cursor=$cursor" | jq .
fi

heading 'GET /products - SummitPeak waterproof hiking boots, size 9, under $130'
api_curl --get "$base_url/products" \
    --data-urlencode 'query=waterproof hiking boot' \
    --data-urlencode 'brand=SummitPeak' \
    --data-urlencode 'attributes={"size":"9"}' \
    --data-urlencode 'maxPrice=130.00' --data-urlencode 'currency=USD' \
    --data-urlencode 'inStock=true' | jq .

heading 'GET /products/{sku} - boot details and current availability'
api_curl "$base_url/products/BOOT-SUMMIT-BRN-09" | jq .

heading 'GET /products - approved overstock markdowns on two-person tents'
api_curl --get "$base_url/products" --data-urlencode 'category=tents' \
    --data-urlencode 'attributes={"capacity":"2"}' --data-urlencode 'overstockMarkdown=true' \
    --data-urlencode 'inStock=true' | jq .
api_curl "$base_url/products/TENT-TREK2" | jq .

heading 'GET /products - find an insulated 750ml bottle and inspect the last-unit SKU'
api_curl --get "$base_url/products" --data-urlencode 'query=insulated 750ml' \
    --data-urlencode 'brand=ClearCreek' | jq .
api_curl "$base_url/products/BOTTLE-STEEL750" | jq .

printf '\nDemo complete. All requests were read-only; no stock was reserved or changed.\n'
