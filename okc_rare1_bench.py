#!/usr/bin/env python3
import argparse
import csv
import math
import os
import subprocess
from dataclasses import dataclass
from array import array
from typing import Dict, Iterator, List, Optional, Tuple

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


def streams_equal_tokens(a_path: str, b_path: str) -> bool:
    ia = iter_ascii_ints(a_path)
    ib = iter_ascii_ints(b_path)
    while True:
        try:
            a = next(ia)
        except StopIteration:
            a = None
        try:
            b = next(ib)
        except StopIteration:
            b = None
        if a is None and b is None:
            return True
        if a is None or b is None:
            return False
        if a != b:
            return False


def file_size(path: str) -> int:
    return os.path.getsize(path)


def _run_pipe_size(cmd: List[str]) -> int:
    # Measure size of stdout without writing temp files.
    # For these OKC sizes (<= tens of MB), capturing stdout is fine.
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
    if p.returncode != 0:
        raise RuntimeError(f"cmd failed: {' '.join(cmd)}\n{p.stderr.decode('utf-8', 'replace')}")
    return len(p.stdout)


def gzip9_size(path: str) -> int:
    return _run_pipe_size(["gzip", "-n", "-9", "-c", path])


def xz9e_size(path: str) -> int:
    return _run_pipe_size(["xz", "-9e", "-c", path])


@dataclass
class StreamStats:
    tokens: int
    vocab: int
    used: int
    entropy_bits_per_token: float


def read_dict_len(dict_path: str) -> int:
    n = 0
    with open(dict_path, "rb") as f:
        for _ in f:
            n += 1
    return n


def stream_entropy(dict_path: str, ids_path: str) -> StreamStats:
    vocab = read_dict_len(dict_path)
    counts = array("I", [0]) * vocab
    tokens = 0
    oob = 0

    for tid in iter_ascii_ints(ids_path):
        tokens += 1
        if tid < 0 or tid >= vocab:
            oob += 1
            continue
        counts[tid] += 1

    if oob:
        raise RuntimeError(f"OOB token ids: {oob} (dict vocab={vocab})")

    used = 0
    H = 0.0
    inv_tokens = 1.0 / tokens if tokens else 0.0
    for c in counts:
        if c:
            used += 1
            p = c * inv_tokens
            H -= p * math.log2(p)

    return StreamStats(tokens=tokens, vocab=vocab, used=used, entropy_bits_per_token=H)


@dataclass
class SizeRow:
    raw: int
    gzip9: int
    xz9e: int


def sizes_for(path: str) -> SizeRow:
    return SizeRow(raw=file_size(path), gzip9=gzip9_size(path), xz9e=xz9e_size(path))


def fmt_bytes(n: int) -> str:
    sign = "-" if n < 0 else ""
    n = abs(n)
    kib = n / 1024.0
    if n < 1024:
        return f"{sign}{n}B"
    return f"{sign}{kib:.1f}KiB ({sign}{n}B)"



def parse_lane(s: str) -> Tuple[str, str, str]:
    # name=dict,ids
    if "=" not in s:
        raise ValueError(f"bad --lane '{s}' (expected name=dict,ids)")
    name, rest = s.split("=", 1)
    parts = rest.split(",")
    if len(parts) != 2:
        raise ValueError(f"bad --lane '{s}' (expected name=dict,ids)")
    return name.strip(), parts[0].strip(), parts[1].strip()


def parse_extra(s: str) -> Tuple[str, str]:
    # name=path
    if "=" not in s:
        raise ValueError(f"bad --extra '{s}' (expected name=path)")
    name, path = s.split("=", 1)
    return name.strip(), path.strip()


def ensure_rare1_applied(in_dict: str, in_ids: str, out_dir: str, thresh: int) -> None:
    # If already exists with expected files, reuse.
    need = ["dict.txt", "output.txt", "rare.ones", "rares.dict", "rare1_stats.json"]
    if os.path.isdir(out_dir) and all(os.path.exists(os.path.join(out_dir, n)) for n in need):
        return

    os.makedirs(out_dir, exist_ok=True)
    cmd = [
        "python3", "./okc_rare1_apply_v0b.py",
        "--in-dict", in_dict,
        "--in-ids", in_ids,
        "--out-dir", out_dir,
        "--thresh", str(thresh),
        "--rare-ones-mode", "ids",
    ]
    subprocess.run(cmd, check=True)


def run_decode_verify(orig_dict: str, orig_ids: str, rared_dir: str) -> bool:
    decoded = os.path.join(rared_dir, "decoded_orig_ids.txt")
    cmd = [
        "python3", "./okc_rare1_decode_v0b.py",
        "--rared-dict", os.path.join(rared_dir, "dict.txt"),
        "--rared-ids",  os.path.join(rared_dir, "output.txt"),
        "--rare-ones",  os.path.join(rared_dir, "rare.ones"),
        "--rare-ones-mode", "ids",
        "--orig-dict", orig_dict,
        "--out-ids", decoded,
    ]
    subprocess.run(cmd, check=True)
    return streams_equal_tokens(orig_ids, decoded)


def md_table(rows: List[Dict[str, str]], cols: List[str]) -> str:
    # markdown table
    head = "| " + " | ".join(cols) + " |"
    sep = "| " + " | ".join(["---"] * len(cols)) + " |"
    body = "\n".join("| " + " | ".join(r.get(c, "") for c in cols) + " |" for r in rows)
    return head + "\n" + sep + "\n" + body + "\n"


def main() -> None:
    ap = argparse.ArgumentParser(description="Rare1 bench: baseline vs rare1 (sizes + unigram entropy) with totals.")
    ap.add_argument("--out-dir", required=True, help="Output bench directory (tables + per-lane rare1 dirs).")
    ap.add_argument("--thresh", type=int, default=1, help="Rare threshold (default 1).")
    ap.add_argument("--lane", action="append", default=[], help="Lane spec: name=dict,ids (repeatable).")
    ap.add_argument("--extra", action="append", default=[],
                    help="Extra file to include in totals for a lane: name=path (repeatable). "
                         "Use for case.q4.xz etc (counted in BOTH baseline+rare1 totals).")
    ap.add_argument("--verify-decode", action="store_true", help="Run decode and token-equality verification.")
    args = ap.parse_args()

    if not args.lane:
        raise SystemExit("need at least one --lane name=dict,ids")

    os.makedirs(args.out_dir, exist_ok=True)

    lanes: List[Tuple[str, str, str]] = [parse_lane(s) for s in args.lane]
    extras: Dict[str, List[str]] = {}
    for s in args.extra:
        name, path = parse_extra(s)
        extras.setdefault(name, []).append(path)

    out_rows_csv: List[Dict[str, object]] = []
    out_rows_md: List[Dict[str, str]] = []

    for name, dict_path, ids_path in lanes:
        lane_extras = extras.get(name, [])
        rared_dir = os.path.join(args.out_dir, f"rare1_{name}_t{args.thresh}")

        # Baseline stats
        base_stats = stream_entropy(dict_path, ids_path)
        base_dict_sz = sizes_for(dict_path)
        base_ids_sz = sizes_for(ids_path)

        base_extra_xz = 0
        base_extra_raw = 0
        for p in lane_extras:
            if os.path.exists(p):
                base_extra_raw += file_size(p)
                # If extra is already compressed (like .xz), still treat "xz9e" as raw bytes of that file.
                base_extra_xz += file_size(p)

        base_total_xz = base_dict_sz.xz9e + base_ids_sz.xz9e + base_extra_xz

        # Apply rare1 (reuse if present)
        ensure_rare1_applied(dict_path, ids_path, rared_dir, args.thresh)

        # Rare1 stats
        r_dict = os.path.join(rared_dir, "dict.txt")
        r_ids = os.path.join(rared_dir, "output.txt")
        r_ones = os.path.join(rared_dir, "rare.ones")
        r_rdict = os.path.join(rared_dir, "rares.dict")
        r_meta = os.path.join(rared_dir, "rare1_stats.json")

        rare_stats = stream_entropy(r_dict, r_ids)
        r_dict_sz = sizes_for(r_dict)
        r_ids_sz = sizes_for(r_ids)
        r_ones_sz = sizes_for(r_ones)
        r_rdict_sz = sizes_for(r_rdict)
        r_meta_sz = sizes_for(r_meta)

        rare_total_xz = (
            r_dict_sz.xz9e + r_ids_sz.xz9e + r_ones_sz.xz9e + r_rdict_sz.xz9e + r_meta_sz.xz9e + base_extra_xz
        )
        delta_xz = rare_total_xz - base_total_xz

        verify = ""
        if args.verify_decode:
            ok = run_decode_verify(dict_path, ids_path, rared_dir)
            verify = "PASS" if ok else "FAIL"

        # CSV row (numeric)
        out_rows_csv.append({
            "lane": name,
            "thresh": args.thresh,
            "verify": verify,
            "base_tokens": base_stats.tokens,
            "base_vocab": base_stats.vocab,
            "base_used": base_stats.used,
            "base_H_bits_per_tok": base_stats.entropy_bits_per_token,
            "base_dict_xz9e": base_dict_sz.xz9e,
            "base_ids_xz9e": base_ids_sz.xz9e,
            "base_total_xz9e": base_total_xz,

            "rare_tokens": rare_stats.tokens,
            "rare_vocab": rare_stats.vocab,
            "rare_used": rare_stats.used,
            "rare_H_bits_per_tok": rare_stats.entropy_bits_per_token,
            "rare_dict_xz9e": r_dict_sz.xz9e,
            "rare_ids_xz9e": r_ids_sz.xz9e,
            "rare_ones_xz9e": r_ones_sz.xz9e,
            "rares_dict_xz9e": r_rdict_sz.xz9e,
            "rare_meta_xz9e": r_meta_sz.xz9e,
            "rare_total_xz9e": rare_total_xz,
            "delta_total_xz9e": delta_xz,
        })

        out_rows_md.append({
            "lane": name,
            "verify": verify,
            "base_H": f"{base_stats.entropy_bits_per_token:.6f}",
            "rare_H": f"{rare_stats.entropy_bits_per_token:.6f}",
            "base_xz_total": fmt_bytes(base_total_xz),
            "rare_xz_total": fmt_bytes(rare_total_xz),
            "Δ_xz_total": fmt_bytes(rare_total_xz - base_total_xz),
            "base_tokens": str(base_stats.tokens),
            "rare_tokens": str(rare_stats.tokens),
        })


    # Write CSV
    csv_path = os.path.join(args.out_dir, "rare1_bench.csv")
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(out_rows_csv[0].keys()))
        w.writeheader()
        for r in out_rows_csv:
            w.writerow(r)

    # Write MD
    md_path = os.path.join(args.out_dir, "rare1_bench.md")
    cols = ["lane", "verify", "base_H", "rare_H", "base_xz_total", "rare_xz_total", "Δ_xz_total", "base_tokens", "rare_tokens"]
    md = md_table(out_rows_md, cols)
    with open(md_path, "w", encoding="utf-8") as f:
        f.write(md)

    print(md.rstrip())


if __name__ == "__main__":
    main()
