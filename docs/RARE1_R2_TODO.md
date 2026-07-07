# Rare1 R2 TODO

## Problem

Rare1 v0b proves reversible rare-token sidebanding, but artifact accounting needs refinement.

Current measured bundle includes:

- dict.txt
- output.txt
- rare.ones
- rares.dict
- rare1_stats.json

This is conservative but not minimal.

## Current decoder behavior

The current decoder uses:

- rared dict.txt
- rared output.txt
- rare.ones
- original dict.txt

It does not consume rares.dict.

Therefore, for current external-original-dict verification, rares.dict is an audit/debug/type-list artifact.

## R2 self-contained restore targets

Rare1 R2 should define two restore targets.

### A. Token-ID sequence restore

Goal:

Restore the original integer ID stream token-for-token.

Candidate minimal bundle for ids mode:

- output.txt
- rare.ones containing old IDs
- dict.txt
- meta.json

In ids mode, rare.ones contains old IDs. The set of rare old IDs allows reconstruction of the nonrare new_id -> old_id mapping because dict.txt preserves nonrare order.

rares.dict is not required for ID sequence restore.

### B. Dictionary / word restore

Goal:

Restore original token strings or original dictionary semantics.

Bundle:

- output.txt
- rare.ones
- dict.txt
- rares.dict
- meta.json

rares.dict is required when token strings for rare IDs must be restored without the original dictionary.

## Words mode

words mode stores verbatim rare tokens in rare.ones.

It is useful for human inspection and word-stream restoration, but it is not the canonical ID-restore mode because duplicate dictionary tokens can make old ID reconstruction ambiguous.

## Optimization tasks

- Add self-contained ids-mode decoder that does not require original dict.
- Add minimal-bundle measurement excluding rares.dict where valid.
- Add full-bundle measurement including rares.dict.
- Add dictionary delta coding.
- Add rare old-id set compression.
- Add packed integer rare.ones format.
- Add u16/u32 ID stream converters.
- Add optional binary sideband format.
- Add /usr/bin/time -v memory receipts.
- Add enwik8 timed rerun.
- Add enwik9 only after R2 accounting is stable.

## Public claim boundary

Rare1 v0b is a Python reference proof.

It is not final rare1, not modulo_freqs_r1, not Redumb3, not Rengrams, and not graph routing.

## rare.ones vs rares.dict clarification

rare.ones is occurrence-order recovery data.

In ids mode, rare.ones stores old token IDs for each sentinel occurrence.

In words mode, rare.ones stores rare token strings for each sentinel occurrence.

rares.dict is a rare-type dictionary. It stores rare token strings as a type list, not occurrence positions.

For threshold 1, each rare type occurs once. This creates an optimization opportunity: occurrence-order and type-level rare data overlap more strongly than for threshold > 1.

However, Rare1 R2 must not assume threshold 1 forever.

For threshold > 1, rare.ones remains necessary because it records the occurrence-order sequence of rare IDs/tokens at sentinel positions.

For ids-mode self-contained restore:

- output.txt gives sentinel positions.
- rare.ones gives old rare IDs per sentinel occurrence.
- dict.txt gives nonrare tokens in compacted order.
- meta must record vocab_size_in, sentinel_id, threshold, mode, and format.
- rares.dict is needed only if rare token strings or original dictionary reconstruction are required.

For full dictionary reconstruction, Rare1 R2 needs either:

- rare old IDs plus rare token strings, or
- an explicit old_id -> token recovery map, or
- a dictionary delta format.

R2 should measure separate bundles:

1. verify bundle using external original dict;
2. minimal ID-restore bundle;
3. full word/dictionary-restore bundle.
