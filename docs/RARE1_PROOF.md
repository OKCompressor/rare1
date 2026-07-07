# OKCv4 Rare1 Proof

Rare1 is a reversible rare-token sideband transform for ASCII integer token streams.

It takes:

- original dictionary
- original ASCII integer ID stream

It emits:

- compacted dictionary without rare types
- output ID stream with rare occurrences replaced by a sentinel
- rare.ones sideband
- rares.dict rare-type list
- rare1_stats.json

## Threshold

This proof focuses on threshold 1.

A rare type is a token ID whose corpus frequency is exactly 1.

## Modes

ids mode stores old token IDs in rare.ones.

words mode stores verbatim rare token strings in rare.ones.

ids mode is the canonical proof mode because it avoids duplicate-token ambiguity and supports exact token-ID restore.

words mode is measured as an experimental semantic/debug payload variant.

## Results

| Dataset | Mode | Tokens | gzip delta | xz delta | Apply | Decode | Roundtrip |
|---|---|---:|---:|---:|---:|---:|---|
| enwik7 | ids | 4,169,298 | +25,063 | -65,136 | 1.865s | 1.189s | OK |
| enwik7 | words | 4,169,298 | +151,758 | -88,096 | 1.820s | 1.260s | OK |
| enwik8 | ids | 40,770,722 | +35,238 | -372,784 | 17.129s | 11.304s | OK |
| enwik8 | words | 40,770,722 | +723,657 | -514,176 | 16.659s | 12.105s | OK |

## Interpretation

Rare1 threshold 1 does not improve gzip bundle size in these runs.

Rare1 threshold 1 consistently improves xz bundle size.

The main technical value is structural: Rare1 separates single-occurrence types into a sideband and collapses the active dictionary.

On enwik8, Rare1 reduces active vocabulary from 424,268 types to 190,773 nonrare types, while preserving token-exact restore.

## Restore semantics

The proof verifies token-exact restore.

File SHA256 can differ because decoded ASCII ID formatting may normalize whitespace. Therefore the canonical restore receipt is token-sequence equality and sequence SHA256, not raw file SHA256.

## Artifact accounting

Current conservative bundle accounting includes dict.txt, output.txt, rare.ones, rares.dict, and rare1_stats.json.

R2 should separate minimal ID-restore bundle from full dictionary/word-restore bundle.

In current v0b, rares.dict is an audit/type-list artifact for decode verification. The current decoder does not consume rares.dict.

## Boundary

Rare1 v0b is a Python reference proof.

It is not the private modulo_freqs_r1 pipeline, not Redumb3, not Rengrams, not graph routing, and not final entropy coding.
