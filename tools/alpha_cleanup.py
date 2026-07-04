#!/usr/bin/env python3
"""Alpha cleanup gate — deterministic, stdlib-only chroma/edge cleanup for AI renders.

The FIX half to lint_sprite's DETECT: generated images arrive on a chroma-key
background (or with soft AA edges), and importing them raw turns halo/fringe into
real pixels — the live import treats any alpha>0 as fully opaque. This is the
mandatory pre-import gate of the base-and-fix flow (skills/pixel-generate §3;
`docs/research/pixel-art-studio-gap-analysis.md` Group B #1 — a stdlib
reimplementation of the studio's empirically-converged Alpha Cleanup Gate).

Four passes, in order:
  1. background : flood-fill from the image border, removing only EDGE-CONNECTED
                  near-key pixels — interior key-coloured detail survives.
  2. speck      : remaining near-key blobs smaller than --speck-max px (enclosed
                  holes, stray chroma dots) go transparent; larger ones are kept
                  for human review.
  3. alpha_snap : binary alpha — a >= --alpha-threshold becomes 255, else 0
                  (kills semi-transparent AA halo before it can import).
  4. despill    : opaque pixels touching transparency whose colour still leans
                  toward the key are recoloured to their most common clean
                  neighbour (or dropped if no clean neighbour exists).

Usage:
    python tools/alpha_cleanup.py in.png -o out.png [--key '#ff00ff']
        [--tolerance 32] [--despill-tolerance 80] [--speck-max 64]
        [--alpha-threshold 128]
    python tools/alpha_cleanup.py --selftest

Exit code 0 on success; always prints a JSON report (per-pass pixel counts).
"""
import argparse
import json
import os
import sys
from collections import deque

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pixelpng import read_png, write_png  # noqa: E402


def _hex_rgb(h):
    h = h.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def _near(px, key, tol):
    return (
        px[3] > 0
        and abs(px[0] - key[0]) <= tol
        and abs(px[1] - key[1]) <= tol
        and abs(px[2] - key[2]) <= tol
    )


def _neighbors4(i, w, h):
    x, y = i % w, i // w
    if x > 0:
        yield i - 1
    if x < w - 1:
        yield i + 1
    if y > 0:
        yield i - w
    if y < h - 1:
        yield i + w


def _neighbors8(i, w, h):
    x, y = i % w, i // w
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            if dx == 0 and dy == 0:
                continue
            nx, ny = x + dx, y + dy
            if 0 <= nx < w and 0 <= ny < h:
                yield ny * w + nx


CLEAR = (0, 0, 0, 0)


def _flood_background(px, w, h, key, tol):
    """Pass 1: clear near-key pixels 4-connected to the border. Returns count."""
    seen = [False] * (w * h)
    q = deque()
    for x in range(w):
        for i in (x, (h - 1) * w + x):
            if not seen[i] and _near(px[i], key, tol):
                seen[i] = True
                q.append(i)
    for y in range(h):
        for i in (y * w, y * w + w - 1):
            if not seen[i] and _near(px[i], key, tol):
                seen[i] = True
                q.append(i)
    n = 0
    while q:
        i = q.popleft()
        px[i] = CLEAR
        n += 1
        for j in _neighbors4(i, w, h):
            if not seen[j] and _near(px[j], key, tol):
                seen[j] = True
                q.append(j)
    return n


def _remove_specks(px, w, h, key, tol, speck_max):
    """Pass 2: clear remaining near-key components smaller than speck_max px."""
    seen = [False] * (w * h)
    n = 0
    for start in range(w * h):
        if seen[start] or not _near(px[start], key, tol):
            continue
        comp, q = [start], deque([start])
        seen[start] = True
        while q:
            i = q.popleft()
            for j in _neighbors4(i, w, h):
                if not seen[j] and _near(px[j], key, tol):
                    seen[j] = True
                    comp.append(j)
                    q.append(j)
        if len(comp) <= speck_max:
            for i in comp:
                px[i] = CLEAR
            n += len(comp)
    return n


def _snap_alpha(px, threshold):
    """Pass 3: binary alpha. Returns count of pixels whose alpha changed."""
    n = 0
    for i, (r, g, b, a) in enumerate(px):
        if a == 0:
            continue
        if a < threshold:
            px[i] = CLEAR
            n += 1
        elif a != 255:
            px[i] = (r, g, b, 255)
            n += 1
    return n


def _despill(px, w, h, key, tol):
    """Pass 4: recolour key-leaning opaque pixels that touch transparency to their
    most common clean (opaque, non-near-key) neighbour; drop if none. One sweep,
    decided against a snapshot so the pass is order-independent."""
    snapshot = list(px)
    changes = {}
    for i, p in enumerate(snapshot):
        if p[3] == 0 or not _near(p, key, tol):
            continue
        if not any(snapshot[j][3] == 0 for j in _neighbors4(i, w, h)):
            continue
        votes = {}
        for j in _neighbors8(i, w, h):
            q = snapshot[j]
            if q[3] > 0 and not _near(q, key, tol):
                votes[q] = votes.get(q, 0) + 1
        changes[i] = max(votes, key=votes.get) if votes else CLEAR
    for i, val in changes.items():
        px[i] = val
    return len(changes)


def clean(px, w, h, key=(255, 0, 255), tolerance=32, despill_tolerance=80,
          speck_max=64, alpha_threshold=128):
    """Run the four passes in place on `px` (list of (r,g,b,a)); return counts."""
    return {
        "background_px": _flood_background(px, w, h, key, tolerance),
        "speck_px": _remove_specks(px, w, h, key, tolerance, speck_max),
        "alpha_snapped_px": _snap_alpha(px, alpha_threshold),
        "despilled_px": _despill(px, w, h, key, despill_tolerance),
    }


def _selftest():
    key = (255, 0, 255)
    blue, w, h = (40, 60, 220, 255), 16, 16
    px = [(255, 0, 255, 255)] * (w * h)                      # chroma background
    for y in range(4, 12):
        for x in range(4, 12):
            px[y * w + x] = blue                             # 8x8 character
    px[6 * w + 6] = px[6 * w + 7] = (255, 0, 255, 255)       # enclosed 2px speck
    px[5 * w + 4] = (235, 60, 235, 255)                      # key-leaning fringe on the border column
    px[11 * w + 11] = (40, 60, 220, 60)                      # sub-threshold halo
    px[10 * w + 10] = (40, 60, 220, 200)                     # non-255 solid pixel

    counts = clean(px, w, h)
    # 256 - 64 char px + 2 speck px re-cleared later: background = everything outside the square.
    assert counts["background_px"] == 256 - 64, counts
    assert counts["speck_px"] == 2, counts                    # enclosed speck culled...
    assert px[6 * w + 6] == CLEAR and px[6 * w + 7] == CLEAR
    assert counts["alpha_snapped_px"] == 2, counts            # halo dropped + 200->255
    assert px[11 * w + 11] == CLEAR
    assert px[10 * w + 10][3] == 255
    assert counts["despilled_px"] == 1, counts                # fringe recoloured to blue
    assert px[5 * w + 4] == blue, px[5 * w + 4]

    # A LARGE interior key region (> speck_max) must survive for human review.
    px2 = [(255, 0, 255, 255)] * (w * h)
    for y in range(2, 14):
        for x in range(2, 14):
            px2[y * w + x] = blue
    # fully-enclosed 8x3=24px interior magenta block, speck_max=16 -> survives
    for y in range(5, 8):
        for x in range(4, 12):
            px2[y * w + x] = (255, 0, 255, 255)
    counts2 = clean(px2, w, h, speck_max=16)
    assert counts2["speck_px"] == 0, counts2
    assert px2[6 * w + 6] != CLEAR
    print(json.dumps({"selftest": "ok"}))


def main(argv=None):
    ap = argparse.ArgumentParser(description="Chroma/edge alpha cleanup for AI renders (pre-import gate).")
    ap.add_argument("image", nargs="?")
    ap.add_argument("-o", "--output", default=None)
    ap.add_argument("--key", default="#ff00ff")
    ap.add_argument("--tolerance", type=int, default=32)
    ap.add_argument("--despill-tolerance", type=int, default=80)
    ap.add_argument("--speck-max", type=int, default=64)
    ap.add_argument("--alpha-threshold", type=int, default=128)
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args(argv)

    if args.selftest:
        _selftest()
        return 0
    if not args.image or not args.output:
        ap.error("give an input image and -o OUTPUT (or --selftest)")

    w, h, px = read_png(args.image)
    px = list(px)
    counts = clean(px, w, h, _hex_rgb(args.key), args.tolerance,
                   args.despill_tolerance, args.speck_max, args.alpha_threshold)
    write_png(args.output, w, h, px)
    print(json.dumps({"input": args.image, "output": args.output,
                      "size": [w, h], "counts": counts, "ok": True}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
