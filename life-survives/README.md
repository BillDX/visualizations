# life-survives

A Three.js tribute after teamLab and Sisyu's *Life Survives by the Power of
Life* (2011). The original is a generative digital calligraphy piece — the
character 生 written as spatial brushstrokes, flowers blooming and scattering
on a year-long cycle, all against a tiled gold-leaf background.

This version is an independent interpretation built from scratch in WebGL. It
is not a reconstruction of teamLab's assets or code — it arrives at visually
similar territory by exploring the same subject matter (spatial calligraphy,
seasonal flora, gold-leaf panels) with original shaders and generative logic.

## Open it

No build step. Serve the repo root with any static file server and visit
`/life-survives/`:

```
python3 -m http.server 8001
# → http://localhost:8001/life-survives/
```

It uses Three.js r160 via CDN (importmap).

## Hotkeys

- **I** — toggle gallery installation mode (black background, dimmed lights)
- **U** — toggle "ultrasubjective space" — an orthographic, picture-plane
  rendering with scroll mount frames, where strokes flatten to 2D ribbons
  and the camera pans across regions of the piece rather than orbiting it

## What's happening inside

- The character 生 is written as five spatial calligraphy strokes — each a
  tapered 3D tube along a Catmull-Rom curve, with per-stroke pressure wobble
  in its profile function and a grainy ink shader for the surface.
- Branches grow out of the strokes in three tiers (primary, secondary,
  tertiary) with staggered lifecycle phases — they visibly extend from base
  to tip, hold, retreat, and respawn. Each branch has its own `uGrowth` /
  `uDeath` uniforms driven from the animation loop.
- Flowers are 3D per-petal `InstancedMesh` meshes across ~14 species — ume,
  cosmos, daisy, peony, lotus, lily, chrysanthemum, camellia, maple leaves,
  aster, moss, cypress, etc. Each instance runs its own sprout → bud → open
  → bloom → wither → fade → respawn cycle on a personal clock, with per-
  species seasonal bloom windows so the palette drifts through the year.
- A procedural canvas texture provides the tiled gold-leaf (kinpaku) panel
  background, with a time-varying shimmer per panel.
- Post-processing: `UnrealBloomPass` for soft painterly highlights,
  `AfterimagePass` for subtle motion trails.
- Ultrasubjective mode swaps the rendering stack: perspective camera →
  orthographic camera with world-Z flattening in vertex shaders, tube
  geometry swapped for flat ribbon geometry, 9:16 scroll-strip canvas with
  hanging-mount bands, and a slow camera pan across regions of the plane
  instead of orbital movement.

## Reference-analysis pipeline

`tools/analyze_reference.py` is a local-only tool used during development to
study reference videos of the original piece. It wraps `yt-dlp` and `ffmpeg`
to download a video, sample frames at a chosen interval, and report per-frame
colour, brightness, and hue-histogram statistics plus frame stills at notable
moments. The script writes its outputs to `life-survives/ref-analysis/` which
is gitignored — downloaded videos and derived data never leave the dev's
machine.

## Credits

- After teamLab and Sisyu's *Life Survives by the Power of Life* (2011)
- teamLab's description of *Ultrasubjective Space* informed the `U`-toggle
  rendering mode
- Three.js r160 (MIT licence)
