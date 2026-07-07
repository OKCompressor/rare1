#!/usr/bin/env python3
import argparse
import json
import os
from array import array
from typing import Iterator, TextIO, List

CHUNK = 1 << 20  # 1MB


def iter_ascii_ints(path: str) -> Iterator[int]:
    """Stream ASCII ints from whitespace-separated file (handles single giant line)."""
    with open(path, "rb") as f:
        n = 0
        in_num = False
        while True:
            chunk = f.read(CHUNK)
            if not chunk:
                break
            for b in chunk:
                if 48 <= b <= 57:
                    n = n * 10 + (b - 48)
                    in_num = True
                else:
                    if in_num:
                        yield n
                        n = 0
                        in_num = False
        if in_num:
            yield n


class OneLineIntWriter:
    """Writes ints as one space-separated line."""
    def __init__(self, f: TextIO, bufsize: int = 20000):
        self.f = f
        self.buf: List[str] = []
        self.bufsize = bufsize
        self.started = False

    def write_int(self, x: int) -> None:
        self.buf.append(str(x))
        if len(self.buf) >= self.bufsize:
            self.flush()

    def flush(self) -> None:
        if not self.buf:
            return
        s = " ".join(self.buf)
        if not self.started:
            self.f.write(s)
            self.started = True
        else:
            self.f.write(" " + s)
        self.buf.clear()

    def close(self) -> None:
        self.flush()
        self.f.write("\n")


def read_dict_lines(dict_path: str) -> List[str]:
    out: List[str] = []
    with open(dict_path, "r", encoding="utf-8", errors="replace") as f:
        for line in f:
            out.append(line.rstrip("\n"))
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description="Rare1 v0b: replace rare tokens with sentinel + sideband, emit dict_no_rares.")
    ap.add_argument("--in-dict", required=True, help="Input dict.txt (one token per line; implicit ids).")
    ap.add_argument("--in-ids", required=True, help="Input ids stream (ASCII ints; space-separated).")
    ap.add_argument("--out-dir", required=True, help="Output directory.")
    ap.add_argument("--thresh", type=int, default=1, help="Rare threshold: 1..thresh are rare (default 1).")
    ap.add_argument("--sentinel-token", default="<RARE1>", help="Token string appended to output dict as sentinel.")
    ap.add_argument("--rare-ones-mode", choices=["ids", "words"], default="words",
                    help="Sideband payload: 'ids' (old ids) or 'words' (verbatim tokens). Default ids.")
    ap.add_argument("--debug-write-maps", action="store_true",
                    help="Write debug mapping files (old2new etc). Off by default.")
    args = ap.parse_args()

    os.makedirs(args.out_dir, exist_ok=True)

    vocab = read_dict_lines(args.in_dict)
    vocab_size = len(vocab)
    thresh = int(args.thresh)
    if thresh < 1:
        raise ValueError("--thresh must be >= 1")

    # PASS 1: counts
    counts = array("I", [0]) * vocab_size
    total_tokens = 0
    for tid in iter_ascii_ints(args.in_ids):
        total_tokens += 1
        if tid < 0 or tid >= vocab_size:
            raise ValueError(f"token id out of range: {tid} (vocab_size={vocab_size})")
        counts[tid] += 1

    # rare mask: only types that actually occur, with 1..thresh
    is_rare = array("b", [0]) * vocab_size
    rare_types = 0
    rare_occ = 0
    for i, c in enumerate(counts):
        if 1 <= c <= thresh:
            is_rare[i] = 1
            rare_types += 1
            rare_occ += c

    # Build old->new for NON-rare types, preserving original order (stable compaction).
    old2new = array("i", [-1]) * vocab_size
    dict_no_rares: List[str] = []
    rares_dict: List[str] = []

    new_id = 0
    for old_id, w in enumerate(vocab):
        if is_rare[old_id]:
            rares_dict.append(w)
        else:
            old2new[old_id] = new_id
            dict_no_rares.append(w)
            new_id += 1

    sentinel_id = len(dict_no_rares)

    # Write output dict.txt (no-rares + sentinel)
    out_dict_path = os.path.join(args.out_dir, "dict.txt")
    with open(out_dict_path, "w", encoding="utf-8") as f:
        for w in dict_no_rares:
            f.write(w + "\n")
        f.write(args.sentinel_token + "\n")

    # Write rares.dict (types)
    out_rares_dict_path = os.path.join(args.out_dir, "rares.dict")
    with open(out_rares_dict_path, "w", encoding="utf-8") as f:
        for w in rares_dict:
            f.write(w + "\n")

    # PASS 2: write rared stream + rare.ones sideband
    out_ids_path = os.path.join(args.out_dir, "output.txt")
    out_ones_path = os.path.join(args.out_dir, "rare.ones")

    freq_occ = total_tokens - rare_occ
    rare_ones_count = 0

    with open(out_ids_path, "w", encoding="utf-8") as fo:
        w_out = OneLineIntWriter(fo)

        if args.rare_ones_mode == "ids":
            with open(out_ones_path, "w", encoding="utf-8") as fr:
                w_ones = OneLineIntWriter(fr)
                for old_id in iter_ascii_ints(args.in_ids):
                    if is_rare[old_id]:
                        w_out.write_int(sentinel_id)
                        w_ones.write_int(old_id)
                        rare_ones_count += 1
                    else:
                        nid = old2new[old_id]
                        if nid < 0:
                            raise RuntimeError(f"internal: unmapped old_id {old_id}")
                        w_out.write_int(nid)
                w_out.close()
                w_ones.close()
        else:
            # words mode: one token per line (safer than space-separated)
            with open(out_ones_path, "w", encoding="utf-8") as fr:
                for old_id in iter_ascii_ints(args.in_ids):
                    if is_rare[old_id]:
                        w_out.write_int(sentinel_id)
                        fr.write(vocab[old_id] + "\n")
                        rare_ones_count += 1
                    else:
                        nid = old2new[old_id]
                        if nid < 0:
                            raise RuntimeError(f"internal: unmapped old_id {old_id}")
                        w_out.write_int(nid)
                w_out.close()

    if args.debug_write_maps:
        with open(os.path.join(args.out_dir, "DEBUG_old2new.txt"), "w", encoding="utf-8") as f:
            for v in old2new:
                f.write(str(int(v)) + "\n")

    stats = {
        "module": "rare1_v0b",
        "thresh": thresh,
        "vocab_size_in": vocab_size,
        "vocab_size_out_no_rares": len(dict_no_rares),
        "sentinel_id": sentinel_id,
        "sentinel_token": args.sentinel_token,
        "total_tokens": total_tokens,
        "rare_types": rare_types,
        "rare_occ": int(rare_occ),
        "freq_occ": int(freq_occ),
        "rare_ones_mode": args.rare_ones_mode,
        "rare_ones_count": rare_ones_count,
        "paths": {
            "dict": out_dict_path,
            "output": out_ids_path,
            "rare_ones": out_ones_path,
            "rares_dict": out_rares_dict_path,
        },
    }
    with open(os.path.join(args.out_dir, "rare1_stats.json"), "w", encoding="utf-8") as f:
        json.dump(stats, f, indent=2, sort_keys=True)
        f.write("\n")


if __name__ == "__main__":
    main()
