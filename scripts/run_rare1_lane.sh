#!/usr/bin/env bash
set -euo pipefail

DICT="$(realpath "${1:?dict path required}")"
IDS="$(realpath "${2:?ids path required}")"
NAME="${3:?run name required}"
MODE="${4:-ids}"
THRESH="${5:-1}"

OUTDIR="out/${NAME}_${MODE}_t${THRESH}"
RESULT="results/${NAME}_${MODE}_t${THRESH}.txt"
SHA="results/${NAME}_${MODE}_t${THRESH}.sha256"

mkdir -p out results
rm -rf "$OUTDIR"
mkdir -p "$OUTDIR"

START=$(date +%s%N)

python3 okc_rare1_apply_v0b.py \
  --in-dict "$DICT" \
  --in-ids "$IDS" \
  --out-dir "$OUTDIR" \
  --thresh "$THRESH" \
  --rare-ones-mode "$MODE"

MID=$(date +%s%N)

python3 okc_rare1_decode_v0b.py \
  --rared-dict "$OUTDIR/dict.txt" \
  --rared-ids "$OUTDIR/output.txt" \
  --rare-ones "$OUTDIR/rare.ones" \
  --rare-ones-mode "$MODE" \
  --orig-dict "$DICT" \
  --out-ids "$OUTDIR/decoded_orig_ids.txt"

END=$(date +%s%N)

TOKENS=$(python3 - "$IDS" "$OUTDIR/decoded_orig_ids.txt" <<'PY'
import sys

def ints(path):
    with open(path, "rb") as f:
        for tok in f.read().split():
            yield int(tok)

a = ints(sys.argv[1])
b = ints(sys.argv[2])
n = 0

while True:
    try:
        x = next(a)
    except StopIteration:
        x = None
    try:
        y = next(b)
    except StopIteration:
        y = None

    if x is None and y is None:
        break
    if x != y:
        raise SystemExit(f"token mismatch at {n}: {x} != {y}")
    n += 1

print(n)
PY
)

APPLY_MS=$(( (MID - START) / 1000000 ))
DECODE_MS=$(( (END - MID) / 1000000 ))

DICT_BYTES=$(wc -c < "$DICT")
IDS_BYTES=$(wc -c < "$IDS")
BASE_BYTES=$((DICT_BYTES + IDS_BYTES))

R_DICT_BYTES=$(wc -c < "$OUTDIR/dict.txt")
R_IDS_BYTES=$(wc -c < "$OUTDIR/output.txt")
R_ONES_BYTES=$(wc -c < "$OUTDIR/rare.ones")
R_RDICT_BYTES=$(wc -c < "$OUTDIR/rares.dict")
R_META_BYTES=$(wc -c < "$OUTDIR/rare1_stats.json")
RARE_BUNDLE_BYTES=$((R_DICT_BYTES + R_IDS_BYTES + R_ONES_BYTES + R_RDICT_BYTES + R_META_BYTES))

DDIR=$(dirname "$DICT")
DBASE=$(basename "$DICT")
IDIR=$(dirname "$IDS")
IBASE=$(basename "$IDS")

BASE_GZIP_BYTES=$(tar \
  --sort=name \
  --mtime='UTC 1970-01-01' \
  --owner=0 \
  --group=0 \
  --numeric-owner \
  -cf - \
  -C "$DDIR" "$DBASE" \
  -C "$IDIR" "$IBASE" \
  | gzip -n -9 -c \
  | wc -c)

RARE_GZIP_BYTES=$(tar -C "$OUTDIR" \
  --sort=name \
  --mtime='UTC 1970-01-01' \
  --owner=0 \
  --group=0 \
  --numeric-owner \
  -cf - dict.txt output.txt rare.ones rares.dict rare1_stats.json \
  | gzip -n -9 -c \
  | wc -c)

BASE_XZ_BYTES=$(tar \
  --sort=name \
  --mtime='UTC 1970-01-01' \
  --owner=0 \
  --group=0 \
  --numeric-owner \
  -cf - \
  -C "$DDIR" "$DBASE" \
  -C "$IDIR" "$IBASE" \
  | xz -9e -c \
  | wc -c)

RARE_XZ_BYTES=$(tar -C "$OUTDIR" \
  --sort=name \
  --mtime='UTC 1970-01-01' \
  --owner=0 \
  --group=0 \
  --numeric-owner \
  -cf - dict.txt output.txt rare.ones rares.dict rare1_stats.json \
  | xz -9e -c \
  | wc -c)

SHA_INPUT_IDS=$(sha256sum "$IDS" | awk '{print $1}')
SHA_DECODED_IDS=$(sha256sum "$OUTDIR/decoded_orig_ids.txt" | awk '{print $1}')

SEQ_HASHES=$(python3 - "$IDS" "$OUTDIR/decoded_orig_ids.txt" <<'PYSEQ'
import hashlib
import sys

def seq_hash(path):
    h = hashlib.sha256()
    first = True
    with open(path, "rb") as f:
        for tok in f.read().split():
            if not first:
                h.update(b" ")
            first = False
            h.update(str(int(tok)).encode("ascii"))
    h.update(b"\n")
    return h.hexdigest()

print(seq_hash(sys.argv[1]))
print(seq_hash(sys.argv[2]))
PYSEQ
)

SHA_INPUT_IDS_SEQ=$(echo "$SEQ_HASHES" | sed -n '1p')
SHA_DECODED_IDS_SEQ=$(echo "$SEQ_HASHES" | sed -n '2p')

{
  sha256sum "$DICT"
  sha256sum "$IDS"
  sha256sum "$OUTDIR/dict.txt"
  sha256sum "$OUTDIR/output.txt"
  sha256sum "$OUTDIR/rare.ones"
  sha256sum "$OUTDIR/rares.dict"
  sha256sum "$OUTDIR/rare1_stats.json"
  sha256sum "$OUTDIR/decoded_orig_ids.txt"
} > "$SHA"

{
  echo "RARE1_ROUNDTRIP_OK"
  echo "dict: $DICT"
  echo "ids: $IDS"
  echo "output: $OUTDIR"
  echo "mode: $MODE"
  echo "threshold: $THRESH"
  echo
  echo "metric,value"
  echo "tokens,$TOKENS"
  echo "apply_ms,$APPLY_MS"
  echo "decode_ms,$DECODE_MS"
  echo "base_dict_bytes,$DICT_BYTES"
  echo "base_ids_bytes,$IDS_BYTES"
  echo "base_bundle_bytes,$BASE_BYTES"
  echo "rare_dict_bytes,$R_DICT_BYTES"
  echo "rare_output_ids_bytes,$R_IDS_BYTES"
  echo "rare_ones_bytes,$R_ONES_BYTES"
  echo "rares_dict_bytes,$R_RDICT_BYTES"
  echo "rare_meta_bytes,$R_META_BYTES"
  echo "rare_bundle_bytes,$RARE_BUNDLE_BYTES"
  echo "base_gzip_bundle_bytes,$BASE_GZIP_BYTES"
  echo "rare_gzip_bundle_bytes,$RARE_GZIP_BYTES"
  echo "delta_gzip_bytes,$((RARE_GZIP_BYTES - BASE_GZIP_BYTES))"
  echo "base_xz_bundle_bytes,$BASE_XZ_BYTES"
  echo "rare_xz_bundle_bytes,$RARE_XZ_BYTES"
  echo "delta_xz_bytes,$((RARE_XZ_BYTES - BASE_XZ_BYTES))"
  echo "sha256_input_ids_file,$SHA_INPUT_IDS"
  echo "sha256_decoded_ids_file,$SHA_DECODED_IDS"
  echo "sha256_input_ids_sequence,$SHA_INPUT_IDS_SEQ"
  echo "sha256_decoded_ids_sequence,$SHA_DECODED_IDS_SEQ"
  echo "sha_file,$SHA"
  echo
  echo "rare1_stats:"
  cat "$OUTDIR/rare1_stats.json"
} | tee "$RESULT"
