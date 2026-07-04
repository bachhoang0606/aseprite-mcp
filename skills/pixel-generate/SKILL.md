---
name: pixel-generate
description: OPT-IN escape-hatch for organic shapes the model can't free-hand (a creature, a detailed character). It first checks whether you even need generation — most pixel art is better DRAWN DIRECTLY — and only if warranted, routes to the cheapest already-available generator (the agent's own image tool, a user reference, an opt-in generator MCP, or local), then runs the pixel-discipline pipeline over the result. We never build/host a model; we orchestrate + discipline. Use ONLY for from-scratch organic subjects; for simple/geometric sprites, icons, edits, animation, or hand-drawn requests, use /pixel-new instead.
argument-hint: "[subject] [--online] [--mcp <server>]"
---

# /pixel-generate — optional hybrid generation (Path 3), discipline-first

The model is weak at **inventing organic shapes from text** (research Path 3/4, the #1 hard case).
Generation fixes that — but it is an **escape-hatch, not the default**. This skill's first job is to
decide you probably **don't** need it; if you do, it uses whatever generator is **already available**
(cheapest first) and then does the part that's actually ours: **disciplining the result into
palette-locked pixel art**. We build no backend and call no API from the server — see SPEC-013.

## 0. Decision gate — do you even need to generate? (usually: NO)
**Draw DIRECTLY (hand off to `/pixel-new` + the perception loop, generate nothing) when the subject is:**
- simple / geometric / iconic — an item, icon, UI element, tile, weapon, potion;
- an **edit / recolour / cleanup** of art that already exists;
- an **animation** of an existing rig (bob / walk / attack / timing);
- a **rule-based tilemap** (autotile / dedupe — use `/pixel-tileset`);
- anything where the user wants **hand-drawn / full pixel control**.

**Only generate when ALL of these hold:**
- the subject is **organic + complex** (a creature, a detailed character/scene), AND
- it must be built **from scratch** (no existing art/rig to edit or animate), AND
- the user wants **high fidelity** and did **not** ask for hand-drawn.

If in doubt, prefer direct drawing — it's the supported default and never costs a paid call. State the
choice ("this is geometric → drawing directly, no generation") so the user can override.

## 1. Preflight
`live_preflight` → require `ready:true` (you import into the LIVE sprite). If it won't connect, run
`/pixel-doctor`. Lock a palette first (`/pixel-palette`) so the import can snap on-model.

## 2. Source ladder — cheapest already-available first
Pick the FIRST available; do not introduce a paid dependency you don't need.
1. **Agent-native image tool** — if your current toolset already has image generation (e.g. Codex
   CLI `$imagegen`, Cursor's image agent), use it to make the organic base. Cost is the user's
   existing plan. *(Note: Claude Code has NO native generation — on this host, skip to 2/3/4.)*
2. **User-supplied reference / video** — if the user already has a concept image, photo, AI render,
   or short clip, use that (free, zero setup). This is often the best path.
3. **Opt-in generator MCP** — only when the user has enabled one and set a key
   (`--mcp <server>`, e.g. a PixelLab / fal / Replicate / local-ComfyUI MCP). **Cost gate here**
   (§4) — confirm opt-in + budget before any paid call.
4. **Local generator** — ComfyUI + a pixel LoRA (e.g. Pixel Art XL), offline / zero marginal cost,
   if the user has it installed.

Pixel-native generators (PixelLab, Retro Diffusion) emit on-grid limited-palette output (less
cleanup); general ones (gpt-image, Gemini/Imagen, FLUX) emit AA raster (needs the full pipeline §3).

**Generation prompt contract (the #1 quality lever).** ~6.9k downscale experiments
(`docs/research/pixel-art-studio-gap-analysis.md`) converged on: *source clarity beats any
downscale algorithm*. When YOU control the prompt, demand downscale-survivable art:
- **4–6 flat colours** total, 8–14 large colour clusters — no gradients, no AA, no noise;
- every readable feature **≥ 8 source px thick** (no tiny trim/jewelry/facial detail);
- flat **`#ff00ff` chroma-key** (or transparent) background — nothing else in frame;
- **integer ratio** source→target (e.g. 128px cell → 32px sprite, 4:1); generate LARGE, never
  at target size with a general model;
- one consistent scale + **shared foot baseline** across frames; right-facing 3/4 (mirror in-engine).

## 3. Discipline the result — **base-and-fix** (this is the value-add — always do it)
The downscaled import is your **editable BASE, not a locked reference to trace over**. The
empirical record is one-sided: every shipped generate→downscale asset came from an automated
base plus *targeted fixes on that base* — none from a from-scratch redraw (see
`docs/research/pixel-art-studio-gap-analysis.md`; typical fix ≈ 25–35% of pixels, mostly
palette/edge cleanup, far cheaper than redrawing 100%).
1. **Clean alpha first** (mandatory for AI renders / chroma-key output):
   `python tools/alpha_cleanup.py <png> -o <clean.png>` — edge-connected chroma removal,
   speck removal, edge despill, binary alpha. Soft halo pixels otherwise import as real pixels.
2. **Import onto an editable `Base` layer**:
   - still image → `live_import_reference filename="<clean.png>" layer="Base" snap:true`
     (add `regrid:true` if it's scaled / "fake" pixel art — recovers the native grid; set
     `width`/`height` to your sprite grid; `auto_colors:N` if you have no palette yet).
   - animation (sheet / frame list) → `live_import_animation` (sheet `{cols,rows}` or `frames[]`,
     one shared palette via `palette`/`auto_colors`, `fps`, `tag`).
3. **Verify before editing:** `live_save_preview` (gutter) + `tools/lint_sprite.py` — read what
   the downscale actually produced; note orphans, lost role-colours, silhouette damage.
4. **Fix details ON the base** with `live_draw_pixels`: remove orphan/noisy pixels, restore
   role-critical highlights (eyes, weapon edge, class accent), re-thicken a collapsed silhouette,
   then `/pixel-shade` for ramps/light. Keep the palette locked.
5. **Rig / animate** if needed (`/pixel-new` rig, `/pixel-animate`).
6. **Self-review:** `/pixel-review` (rules/06 + rules/07) — fix must-fail items before done.

**Pick the method with `dry_run` (no global winner exists):**
- Before committing, call the import with **`dry_run:true`** — it writes one candidate per
  method (`dominant` / `average` / `nearest`) plus a side-by-side `board.png` to
  `<source>_candidates/`, drawing nothing. Read the board, judge silhouette / role-colour /
  thin-detail survival, then re-invoke without `dry_run` using the winner.
- Rule of thumb (real-data benchmarked, gap-analysis §6): flat-colour AI renders →
  `average` (best colour fidelity) or `nearest` (best thin-detail/mask); `dominant` suits
  already-pixel-native sources. Escalate palette size only if role colours are lost.

**Fall back:** source badly broken (wrong pose/direction, missing frames, painterly mush) →
**REGENERATE with a stricter §2 contract prompt** — do *not* hand-trace a bad source; a
stronger generated source beats a weaker manual redraw.

## 4. Cost & licensing gate (paid tier only — §2.3 / paid §2.1)
- **Opt-in + key + budget.** Never make a paid call without an explicit user opt-in (`--online` /
  a configured MCP) and a one-line budget note (rough $/image). Mirrors SPEC-011 network gating.
- **Licensing follows the source:** OpenAI gpt-image — you own the output, commercial OK, no
  watermark; Google Gemini/Imagen — commercial OK but **SynthID watermark**; PixelLab / others —
  per their ToS. Record it; don't relabel a watermarked/owned output as CC0.
- Native (§2.1) and user/local (§2.2/2.4) tiers have no extra paid call — no gate needed there.

## Definition of done
Either: (a) the gate routed to direct drawing and you produced the sprite with `/pixel-new` + the
perception loop (no generation); OR (b) an organic base was generated from the cheapest available
source, imported, disciplined to the active palette, and passes `/pixel-review`. Never force a
generation/reference when the task is better drawn directly, and never make a paid call without opt-in.

## Eval prompts
- "Draw a 16×16 health-potion icon" → gate: geometric → **no generation**, hand to `/pixel-new`.
- "Animate this existing goblin walking" → gate: editing existing art → **no generation**, `/pixel-animate`.
- "I need a from-scratch forest-troll I can't draw" → generate (native tool / user-ref / opt-in MCP /
  local) → `live_import_reference regrid:true snap:true` → `/pixel-shade` → `/pixel-review`.
- "Bring this AI walk GIF in as an animation" → no gen needed; `live_import_animation` + `/pixel-review`.
