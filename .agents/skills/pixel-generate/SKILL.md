---
name: pixel-generate
description: OPT-IN escape-hatch to make pixel art from a GENERATED or supplied image / sprite sheet — generate (or take a reference), then discipline it into palette-locked pixels. Use ONLY for organic-from-scratch subjects (a creature, a detailed character/scene) or when turning an AI image / sheet into game-ready pixels. For simple / geometric sprites, edits, or animating an existing rig, use $pixel-new / $pixel-animate instead.
---

# pixel-generate — image/sheet → disciplined pixel art (opt-in)

The model is weak at inventing organic shapes from text; generation fixes that — but it
is an **escape-hatch, not the default**. First decide you probably DON'T need it; if you
do, use the cheapest available generator, then do the real value-add: **discipline the
result into palette-locked pixels**. No backend is built — we orchestrate + discipline.

## 0. Decision gate (usually: draw directly)
Draw directly (`$pixel-new` + the perception loop, generate nothing) when the subject is
simple / geometric / iconic, an **edit / recolour**, an **animation of an existing rig**,
or the user wants **hand-drawn** control. Only generate when ALL hold: **organic + complex**,
**from scratch**, **high-fidelity**, and not asked hand-drawn. State the choice so the user can override.

## 1. Preflight + palette
`live_preflight` → `ready:true` (else `$pixel-doctor`). Lock a palette first (`$pixel-palette`)
so the import can snap on-model.

## 2. Source ladder — cheapest available first
1. **Agent-native image tool** — on **Codex, use `$imagegen`** to make the organic base or
   sheet (cost = your plan). *(Claude Code has no native generation → skip to 2/3/4.)*
2. **User-supplied reference** — an existing concept image / photo / AI render / short clip (free, often best).
3. **Opt-in generator MCP** — PixelLab / fal / Replicate / local ComfyUI. **Cost gate:** confirm
   opt-in + a rough $/image note before any paid call.
Pixel-native generators (PixelLab, Retro Diffusion) emit on-grid limited-palette output (less
cleanup); general ones (gpt-image, Imagen, FLUX) emit AA raster (needs the full §3 cleanup).

## 3. Import + discipline — **base-and-fix** (the value-add — always do it)
The downscaled import is your **editable BASE, not a locked reference to trace over** — every
shipped generate→downscale asset came from an automated base + targeted fixes (~25–35% of pixels,
mostly palette/edge cleanup); none from a from-scratch redraw.
- **Clean alpha first** (AI renders / chroma output): `python tools/alpha_cleanup.py <png> -o <clean.png>`
  (aseprite-mcp repo) — chroma removal, despill, binary alpha; else halo pixels import as real pixels.
- **Single sprite** → `live_import_reference filename=<clean.png> layer="Base" snap:true`
  (add `regrid:true` if it's scaled / "fake" pixel art; set `width`/`height` to your sprite
  grid; `auto_colors:N` if you have no palette yet).
- **Sprite sheet / animation** → `live_import_animation` (sheet `{cols,rows}` or `frames[]`,
  one shared `palette` / `auto_colors`, `fps`, `tag`) — slices the sheet into frames + a tag.
- **Verify** (`live_save_preview` + lint), then **fix details ON the base** with `live_draw_pixels`:
  orphans, role-critical highlights (eyes/weapon/accent), collapsed silhouette; `$pixel-shade` ramps.
- **Pick the method with `dry_run:true` first** — the import then writes one candidate per method
  (dominant/average/nearest) + a side-by-side `board.png` to `<source>_candidates/`, drawing
  nothing; judge silhouette/role-colour/thin-detail on the board, then re-invoke with the winner.
  Rule of thumb: flat-colour AI renders → `average` (colour fidelity) or `nearest` (thin detail);
  `dominant` suits pixel-native sources.
- **Escalate:** review < 4 → different method / palette size (re-run dry_run). Source badly broken →
  **REGENERATE with a stricter prompt** (a stronger generated source beats a weaker manual redraw);
  don't hand-trace a bad source.

**Generation prompt contract** (source quality is the #1 lever): 4–6 flat colours, features ≥8 px
thick, flat `#ff00ff`/transparent bg, integer ratio (128→32), same scale + shared foot baseline
per frame, right-facing 3/4.

## 4. Cost & licensing gate (paid tier only)
Never make a paid call without explicit user opt-in + a one-line budget note. **Licensing follows
the source:** gpt-image — you own the output, commercial OK, no watermark; Imagen — commercial OK
but **SynthID watermark**; PixelLab/others — per their ToS. Record it; don't relabel a
watermarked/owned output as CC0.

## 5. Rig / animate / review
`$pixel-animate` if rigging further, then `$pixel-review` (fix must-fails) — the missing middle
step that turns a generic generated base into art native to your sheet.

## Done
Either the gate routed to **direct drawing** (no generation), OR an organic base was
generated/supplied, imported, disciplined to the palette, and passes `$pixel-review`. Never
force generation when the task is better drawn; never a paid call without opt-in.
