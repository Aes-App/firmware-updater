#!/usr/bin/env bash
# Authenticode-sign the Windows executables from this Mac: Azure Artifact Signing
# through jsign, with Microsoft's RFC 3161 timestamp, then each file checked.
#
#   SIGN_ENDPOINT=<region>.codesigning.azure.net SIGN_ALIAS=<account>/<profile> \
#     ./sign_windows.sh dist/AesApp-Radio-Updater-win-amd64.exe dist/AesApp-Radio-Updater-win-win32.exe
#
# SIGN_SUBJECT, when set, is the signer every file must name, e.g. "CN=AesApp Inc.".
#
# Needs jsign and osslsigncode (brew install jsign osslsigncode) and the Azure CLI,
# signed in (az login) to the subscription that holds the signing account. The access
# token comes from that sign-in and reaches jsign through the environment, never its
# command line. Each signature counts against the account's monthly quota.
#
# A onefile build keeps its archive after the PE image; the signature goes after
# that, and the bootloader still finds the archive. Check a signed build with
# tools/check_frozen_modules.py, and run it once on Windows, before shipping it.
set -euo pipefail

: "${SIGN_ENDPOINT:?set SIGN_ENDPOINT to the endpoint of the signing account, <region>.codesigning.azure.net}"
: "${SIGN_ALIAS:?set SIGN_ALIAS to <signing account>/<certificate profile>}"
TSA="http://timestamp.acs.microsoft.com"

die() { echo "sign_windows.sh: $*" >&2; exit 1; }

[ "$#" -gt 0 ] || die "usage: SIGN_ENDPOINT=... SIGN_ALIAS=... $0 <file.exe>..."
for f in "$@"; do
    [ -f "$f" ] || die "no such file: $f"
done
command -v jsign >/dev/null || die "no jsign (brew install jsign)"
command -v osslsigncode >/dev/null || die "no osslsigncode (brew install osslsigncode)"
command -v az >/dev/null || die "no Azure CLI (brew install azure-cli)"

AZ_SIGN_TOKEN=$(az account get-access-token --resource https://codesigning.azure.net \
    --query accessToken -o tsv 2>/dev/null) || die "no Azure sign-in for the signing account: az login"
export AZ_SIGN_TOKEN
log=$(mktemp)
trap 'rm -f "$log"' EXIT
if ! jsign --storetype TRUSTEDSIGNING --keystore "$SIGN_ENDPOINT" --storepass env:AZ_SIGN_TOKEN \
        --alias "$SIGN_ALIAS" --tsaurl "$TSA" --tsmode RFC3161 --replace "$@" >"$log" 2>&1; then
    sed -E 's/eyJ[A-Za-z0-9._-]+/<token>/g' "$log" >&2
    die "jsign failed"
fi
unset AZ_SIGN_TOKEN

# This Mac has no Microsoft roots to verify the chain against, so check what can be
# checked here: the signature covers the file, it is timestamped, and who signed it.
for f in "$@"; do
    out=$(osslsigncode verify -in "$f" 2>&1 || true)
    cur=$(printf '%s\n' "$out" | sed -n 's/^Current message digest *: *//p' | head -1)
    calc=$(printf '%s\n' "$out" | sed -n 's/^Calculated message digest *: *//p' | head -1)
    [ -n "$cur" ] && [ "$cur" = "$calc" ] || die "$f: its signature does not cover it"
    printf '%s\n' "$out" | grep -q 'Timestamp time:' || die "$f: no timestamp"
    signer=$(printf '%s\n' "$out" | sed -n "/^Signer's certificate:/,\$ s/^[[:space:]]*Subject: *//p" | head -1)
    if [ -n "${SIGN_SUBJECT:-}" ]; then
        case "$signer" in
            "$SIGN_SUBJECT"*) ;;
            *) die "$f: signed by \"$signer\", not \"$SIGN_SUBJECT\"" ;;
        esac
    fi
    echo "signed: $f ($signer)"
done
