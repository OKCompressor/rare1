#!/usr/bin/env python3
import argparse
import os
from array import array
from typing import Iterator, Dict, List, Optional, TextIO

CHUNK = 1 << 20  # 1MB


def iter_ascii_ints(path: str) -> Iterator[int]:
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


class OneLineTokenWriter:
    def __init__(self, f: TextIO, bufsize: int = 20000):
        self.f = f
        self.buf: List[str] = []
        self.bufsize = bufsize
        self.started = False

    def write_tok(self, t: str) -> None:
        self.buf.append(t)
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


def read_lines(path: str) -> List[str]:
    out: List[str] = []
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        for line in f:
            out.append(line.rstrip("\n"))
    return out


def build_word2old_subset(orig_dict_path: str, needed_words: set) -> Dict[str, int]:
    """Map only needed words -> old id; errors on duplicates among needed words."""
    m: Dict[str, int] = {}
    with open(orig_dict_path, "r", encoding="utf-8", errors="replace") as f:
        for old_id, line in enumerate(f):
            w = line.rstrip("\n")
            if w in needed_words:
                if w in m and m[w] != old_id:
                    raise RuntimeError(f"orig dict has duplicate word '{w}' at ids {m[w]} and {old_id}; need debug maps.")
                m[w] = old_id
    missing = [w for w in needed_words if w not in m]
    if missing:
        raise RuntimeError(f"missing {len(missing)} words from orig dict (unexpected). First few: {missing[:5]}")
    return m


def load_id2word(orig_dict_path: str) -> List[str]:
    return read_lines(orig_dict_path)


def iter_rare_words(path: str) -> Iterator[str]:
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        for line in f:
            yield line.rstrip("\n")


def main() -> None:
    ap = argparse.ArgumentParser(description="Rare1 v0b decoder.")
    ap.add_argument("--rared-dict", required=True, help="Rare1 output dict.txt (no-rares + sentinel).")
    ap.add_argument("--rared-ids", required=True, help="Rare1 output stream (output.txt).")
    ap.add_argument("--rare-ones", required=True, help="Rare1 sideband (rare.ones).")
    ap.add_argument("--rare-ones-mode", choices=["ids", "words"], required=True, help="Sideband payload mode.")
    ap.add_argument("--orig-dict", default=None, help="Original dict.txt (needed for out-ids, or for out-words if rare.ones=ids).")
    ap.add_argument("--out-words", default=None, help="Write reconstructed WORD stream (space-separated, one-line).")
    ap.add_argument("--out-ids", default=None, help="Write reconstructed OLD-ID stream (space-separated, one-line).")
    args = ap.parse_args()

    if not args.out_words and not args.out_ids:
        raise ValueError("need --out-words and/or --out-ids")

    rared_vocab = read_lines(args.rared_dict)
    if not rared_vocab:
        raise RuntimeError("rared dict is empty")
    sentinel_id = len(rared_vocab) - 1
    # sentinel_token = rared_vocab[-1]  # unused, but can sanity-check if desired

    # Prepare rare side iter
    if args.rare_ones_mode == "ids":
        rare_ids_iter = iter_ascii_ints(args.rare_ones)
        rare_words_iter = None
    else:
        rare_ids_iter = None
        rare_words_iter = iter_rare_words(args.rare_ones)

    # If we need words for rare ids, load id->word
    id2word: Optional[List[str]] = None
    if args.out_words and args.rare_ones_mode == "ids":
        if not args.orig_dict:
            raise ValueError("--orig-dict required for --out-words when --rare-ones-mode=ids")
        id2word = load_id2word(args.orig_dict)

    # If we need ids output, build mapping
    word2old: Optional[Dict[str, int]] = None
    if args.out_ids:
        if not args.orig_dict:
            raise ValueError("--orig-dict required for --out-ids")
        if args.rare_ones_mode == "ids":
            # only need frequent words -> old ids
            needed = set(rared_vocab[:-1])
            word2old = build_word2old_subset(args.orig_dict, needed)
        else:
            # rare ones are words too; simplest is full dict (can be heavier).
            # If this becomes too heavy, switch rare.ones to ids mode.
            # Build subset by first reading all rare.ones words into a set would defeat streaming.
            # So: full map.
            m: Dict[str, int] = {}
            with open(args.orig_dict, "r", encoding="utf-8", errors="replace") as f:
                for old_id, line in enumerate(f):
                    w = line.rstrip("\n")
                    if w in m and m[w] != old_id:
                        # ambiguous, but only matters if used; we can't know easily, so hard error.
                        raise RuntimeError(f"orig dict has duplicate word '{w}'; need debug maps or rare.ones=ids.")
                    m[w] = old_id
            word2old = m

    # Outputs
    if args.out_words:
        os.makedirs(os.path.dirname(args.out_words) or ".", exist_ok=True)
        fw = open(args.out_words, "w", encoding="utf-8")
        w_words = OneLineTokenWriter(fw)
    else:
        fw = None
        w_words = None

    if args.out_ids:
        os.makedirs(os.path.dirname(args.out_ids) or ".", exist_ok=True)
        fi = open(args.out_ids, "w", encoding="utf-8")
        w_ids = OneLineTokenWriter(fi)  # write ints as tokens
    else:
        fi = None
        w_ids = None

    # Decode stream
    rare_used = 0
    for tid in iter_ascii_ints(args.rared_ids):
        if tid == sentinel_id:
            # rare occurrence
            if args.rare_ones_mode == "ids":
                assert rare_ids_iter is not None
                try:
                    old_id = next(rare_ids_iter)
                except StopIteration:
                    raise RuntimeError("rare.ones ended early (not enough entries for sentinels)")
                rare_used += 1

                if w_words is not None:
                    assert id2word is not None
                    if old_id < 0 or old_id >= len(id2word):
                        raise RuntimeError(f"old_id out of range in rare.ones: {old_id}")
                    w_words.write_tok(id2word[old_id])

                if w_ids is not None:
                    w_ids.write_tok(str(old_id))
            else:
                assert rare_words_iter is not None
                try:
                    rw = next(rare_words_iter)
                except StopIteration:
                    raise RuntimeError("rare.ones ended early (not enough entries for sentinels)")
                rare_used += 1

                if w_words is not None:
                    w_words.write_tok(rw)

                if w_ids is not None:
                    assert word2old is not None
                    if rw not in word2old:
                        raise RuntimeError(f"rare word '{rw}' not found in orig dict")
                    w_ids.write_tok(str(word2old[rw]))
        else:
            # frequent token
            if tid < 0 or tid >= sentinel_id:
                raise RuntimeError(f"rared id out of range: {tid} (sentinel_id={sentinel_id})")
            w = rared_vocab[tid]
            if w_words is not None:
                w_words.write_tok(w)
            if w_ids is not None:
                assert word2old is not None
                if w not in word2old:
                    raise RuntimeError(f"word '{w}' not found in orig dict")
                w_ids.write_tok(str(word2old[w]))

    # Ensure no extra rare.ones entries
    if args.rare_ones_mode == "ids":
        assert rare_ids_iter is not None
        try:
            extra = next(rare_ids_iter)
            raise RuntimeError(f"rare.ones has extra entries beyond sentinels; first extra={extra}")
        except StopIteration:
            pass
    else:
        assert rare_words_iter is not None
        try:
            extra = next(rare_words_iter)
            raise RuntimeError(f"rare.ones has extra entries beyond sentinels; first extra='{extra}'")
        except StopIteration:
            pass

    if w_words is not None:
        w_words.close()
        fw.close()
    if w_ids is not None:
        w_ids.close()
        fi.close()


if __name__ == "__main__":
    main()
