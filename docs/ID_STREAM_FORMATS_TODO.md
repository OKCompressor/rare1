# OKC ID Stream Formats TODO

OKC currently uses ASCII integer streams as the canonical research/debug format.

This is portable and easy to diff, but not size-optimal.

## Formats

- ASCII IDs: canonical proof/debug format
- u32 little-endian: stable packed binary format
- u16 little-endian: compact packed format when vocab_size <= 65535
- NumPy .npy/.npz: Python bench and ML format
- Rust Vec<u32>/mmap: future high-speed path

## Required converters

- ascii -> u32le
- u32le -> ascii
- ascii -> u16le with vocab bound check
- u16le -> ascii
- ascii -> npy
- npy -> ascii
- u32le -> npy
- npy -> u32le

## Rules

ASCII remains the proof convention.

Binary formats are optimization layers.

Every converter must have roundtrip verification.

Every binary file must record endian, width, and token count.

Python and Rust outputs do not need byte-identical formatting, but must restore identical token sequences.

## Converter priority

First implementation should be Python because it is enough for Rare1 and Rengrams proof work.

Rust converter comes later when the format is frozen.

Priority order:

1. Python ascii ID canonicalizer
2. Python ascii -> u32le / u32le -> ascii
3. Python ascii -> npy / npy -> ascii
4. Rust okc-idpack after semantics freeze

Rust is not the next bottleneck. Format discipline is.
