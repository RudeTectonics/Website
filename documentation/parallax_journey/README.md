# PARALLAX: the journey (production of 9 December 2026)

After the film and the live arrival, PARALLAX continues as a **journey through images**: the city, the works and the
museum, walked by scrolling, swiping or the arrow keys. Following the owner's direction, it is a hybrid, image-driven
experience rather than a fully modelled city: photographs, renders and the film's frames are given depth and movement,
and architectural drawing is its signature.

## The visitor's path

1. **Threshold → film → the live arrival** (unchanged: `documentation/parallax_film/`).
2. **Scroll forward at the arrival** (or choose *The city*, *Works* or *The museum*): the journey opens on the film's
   last frame, so the walk continues from the same picture.
3. **I · The city**: the film's golden city, its cliff houses and glass towers, then the PARALLAX precinct at dusk,
   blue hour and the Meridian. The light goes down as the visitor walks: sunset → dusk → blue hour → night.
4. **II · Works**: an index of all twenty projects in the portfolio; the seven that the portfolio illustrates are
   doorways. Each is a plate on a dark exhibition wall (its image with watercolour-bled edges, a slow dolly with depth,
   regulating lines, notes in the architect's hand, signage: name, location, programme, size, status, description),
   then a second page with its other images, a drawing constructing itself, the responsibilities stated in the
   portfolio and the project team from public sources.
5. **III · The museum**: the museum at blue hour, **the Cube** (a new render of the installation in the design bible),
   and the gallery, from which the visitor can **walk into the live 3D gallery**, or return to the arrival.
6. **The atlas** (top right) jumps anywhere; a thin line at the bottom shows the visitor's place in the three chapters.

## How it works (`site/src/journey.ts`)

- **One WebGL pass per scene** over an image and its depth map. Moving forward dollies the camera into the image with
  depth-weighted magnification (near things move more), reconstructed by an inverse mapping, and the pointer sways
  the view slightly. No 3D model is needed.
- **Sketch → photograph**: every scene first appears as luminous construction lines drawn from the image's own edges
  and depth discontinuities (with a trace of graphite hatching), and resolves into the photograph as the visitor
  arrives. Leaving, the next scene blooms in through a watercolour wash with a darker pigment rim.
- **Drawings that construct themselves**: the portfolio's real plans, sections, elevations and diagrams, converted to
  line masks, are revealed along their length by a ragged front. Regulating lines (frame, golden sections, diagonals,
  horizon, overshooting their corners) are drawn in order around each plate. Notes use Architects Daughter.
- **Loading**: only the current scene and its neighbours are loaded; textures far behind are released. The live 3D
  world pauses while the journey is open.
- **Fallbacks**: reduced motion removes the dolly and sway; a missing image leaves the wall and the words; phones get
  a single-column layout.

## Sources and licences

| Material | Source | Licence / status | In git? |
|---|---|---|---|
| Plates and drawings of the seven works | the owner's portfolio PDF (pages 2–15; page 1, with contact details, is never used) | the owner's material; the renderings and photographs are by the project teams. **Release needs the owner's approval** | **No**: `site/public/journey/private/` is git-ignored; it reaches only the private preview |
| Facts, responsibilities, team credits | `app/src/content/portfolio.json` (with its cited sources) | the owner's records and public sources | yes |
| City scenes 1–3 | frames of the opening film (the owner's generated footage, as edited) | as the film | yes |
| City scenes 4–6, museum, gallery | the project's own Cycles renders (`documentation/screenshots/prod`) | made here | yes |
| The Cube | `tools/journey/cube.py` (new render) | made here | yes |
| Depth maps | MiDaS v2.1 small (isl-org/MiDaS, **MIT**), run locally (`tools/journey/depth.py`) | derived | yes (public scenes) / no (private) |
| Handwriting | Architects Daughter, Kimberly Geswein, **SIL OFL 1.1** (`site/public/journey/fonts`) | bundled with its licence | yes |

**Not used:** no Google Images, no third-party photographs. Online photo research (Wikimedia Commons) was blocked by
this environment's network policy; the hosts would have to be allowed (an environment setting the owner approves).

## Honest limitations

- The portfolio's images are about 75 dpi in the PDF (a full-page photo is ~612 × 792 px). They are therefore shown as
  prints at a size they can carry, not full-screen; they remain soft on large screens.
- Thirteen projects have no images in the portfolio; they are listed in the index (name, location) but not visitable.
- The owner's role on each project is shown only as the portfolio states it (responsibilities); the role category in
  `publication.json` stays "unconfirmed" until the owner sets it, and every project is still "pending" approval.
- Depth maps are estimated (MiDaS small), so the 2.5D movement is kept gentle; large moves would reveal it.
- Verified in headless Chromium with software WebGL; not yet on a real GPU or phone.
