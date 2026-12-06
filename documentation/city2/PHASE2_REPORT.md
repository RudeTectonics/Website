# Phase 2 — preliminary stages: report

Branch `claude/gracious-bell-8w3rmi`. Nothing was merged, deployed or published. The live site, `main`, `CNAME`,
DNS and GitHub Pages settings are untouched. No money was spent.

These are **preliminary studies**, not final renders. They show the new architecture, landscape and light at a
quality that can be judged and redirected. They do not yet meet the directive's standard of photographic realism,
and this report says where they fall short.

## 1. Environment audit

| Item | Found | Consequence |
|---|---|---|
| Machine | Cloud container, 4 vCPU (Intel Xeon 2.3 GHz), 15 GB RAM, **no GPU** | All rendering on the CPU: 1280×720 at 48 samples takes 1–2.5 min per view |
| Blender | `bpy` 5.3.0 (Blender as a Python module, installed with pip into a private virtual environment) | Full Cycles, Geometry Nodes and the glTF exporter. Multilayer EXR passes (Position, Z) are not written by this build, so a separate 4-sample world-position pass (about 10 s) feeds the aerial perspective instead |
| Denoiser | OpenImageDenoise | Clean frames at 48 samples |
| Browser | Chromium with Playwright; WebGL through SwiftShader (software) | three.js screenshots are exact, but frame times say nothing about a GPU |
| three.js | 0.187.0 (already a dependency) | Same version as the site |
| Optimiser | `@gltf-transform/cli` 4.5.1 via `npx` (MIT) | Meshopt compression of the comparison GLB |
| Assets | Poly Haven (CC0 1.0), listed in `ASSET_REGISTER.md` §2.5 | None committed except one 1k HDRI for the lab page |
| Your machine | AMD Radeon 880M (integrated), 32 GB | Not tested; no dedicated GPU assumed |

## 2. The required visuals (directive §24)

All are actual renders of the scene built by `tools/city2/`. They are in `documentation/screenshots/city2/` at
1280×720 unless noted. "Study" means a preliminary design study; nothing here is a final render.

| # | Visual | File(s) | Status |
|---|---|---|---|
| 1 | Top-down master plan | `master_plan.png` (diagram), `master_plan_downtown.png`, `plan_top.jpg` (orthographic render) | Study |
| 2 | Aerial | `aerial.jpg`, `aerial_far.jpg` | Study |
| 3 | Hero: museum, skyline, sunset | `hero.jpg` (A, eye level), `hero_high.jpg` (B, from the raised terrace, 9.5 m), `hero_wide.jpg` (C, 18 mm) | Study, three compositions offered |
| 4 | Downtown skyline | `skyline.jpg` (from the bay) | Study |
| 5 | Pedestrian view between towers | `street.jpg` | Study |
| 6 | Skyscraper designs | `lineup.jpg` (elevation, 15 typologies), `lineup_persp.jpg` | Study |
| 7 | Mountain residential | `hills_up.jpg`, `hills_road.jpg`, `hills_down.jpg` | Study |
| 8 | Cliffside residences | `cliff.jpg`, `cliff_coast.jpg` | Study |
| 9 | Ocean and coastline | `coast.jpg`, `cliff_coast.jpg` | Study |
| 10 | Museum exterior | `museum_ext.jpg` | Study |
| 11 | Museum interior gallery | `museum_gal.jpg`, `museum_atr.jpg` (atrium) | Study |
| 12 | Sunset and atmosphere studies | `sky_study.jpg` (four skies on the final scene) | Study |
| 13 | Material studies | `materials_glass.jpg`, `materials_solid.jpg` | Study |
| 14 | Blender vs three.js | `compare_hero.jpg`; see `BLENDER_VS_THREEJS.md` | Measured |

## 3. Quality assessment (directive §25)

Every image was inspected at full size. **None of them is hyperrealistic, and none should be presented as final.**
The strongest are convincing as architectural visualisation at a distance; up close, every view shows that it is
computer-generated.

| View | What works | What does not (yet) |
|---|---|---|
| Hero A/B/C | The composition: the axis, the pool, the atrium framing the low sun, which glows through the glass between the towers; the meridian wall; the sky is not orange or over-bloomed | The paving reads as a reddish deck; the plaza is empty and over-scaled for its few people; the project sites are grey placeholders by design; the towers behind the museum are mostly straight extrusions |
| Skyline | The best image of the set: varied silhouettes, believable glass reflecting the sky, reflections in the bay | Façade detail is repetitive at this distance; no lights, signage or rooftop plant |
| Street | Scale, street trees, lit retail bases, tower glass | Cars are crude rounded blocks (one is in the foreground); no street furniture or signage; empty sidewalks |
| Cliff, cliff coast | The house reads as built into the rock; warm interiors against cool stone; a single glitter path on the water | The cliff faces are planar and uniform; the house is a simple stack of trays; one house in view only |
| Hills up, road, down | Continuous chaparral; houses on terraced pads with roads; the downtown seen across the hills | Houses are small white boxes at this distance; upper-slope road cuts read like quarry benches; the shrub texture repeats |
| Coast | A natural shoreline, the headland, the sun on the water | The shallows are too turquoise for this coast at dusk; the beach reads as a flat grey slab |
| Aerial, aerial far | The plan reads clearly: bay, headland, downtown, museum, hills | The haze is too warm and brown, and the mountains read as dunes; buildings from above are white boxes without roof detail |
| Plan top | Clear, legible, true to the plan | A diagram rather than a photograph (as intended) |
| Museum exterior | The Hadid–Calatrava idea reads: ribbed shells, the glass atrium, the gallery glazing with artworks visible inside | The shell is perfectly smooth; no joints, weathering or base detail |
| Museum atrium, gallery | Clean volumes, the atrium's glass and ribs, the double height | The gallery is a bare white corridor; the light strips are over-exposed; the artworks are small placeholders |
| Lineup | Fifteen distinct typologies at their real heights | Several differ more in plan than in silhouette; crowns and bases are underdeveloped |
| Material boards | Glass reads as glass (reflections, mullions, lit interiors), not "blue plastic"; masonry window rhythm | The five curtain walls are too alike; the masonry is clean CG without weathering |
| Real-time | Geometry and framing transfer exactly | Without baking it is a white massing model (see `BLENDER_VS_THREEJS.md`) |

## 4. Fixed during this stage

- **Cliff houses** were set back from the rim and read as boxes on a plateau. Now `cliff_profile` measures the
  rock face along the house's outward direction at its centre line and both flanks. Each level is a concrete tray
  whose back runs into the rock and whose glazed front projects 2.5–4.5 m beyond the measured face, with side walls
  into the rock and a stair-and-lift core cast against the face. Sites where the face is not sheer are skipped.
- **Double sun reflection.** The sun disc was a mesh 30 km from the origin. From a camera 500 m away it showed 1° of
  parallax, so the water reflected the lamp and the disc as two columns. The disc is now drawn in the world shader
  (infinitely far), and the sky photograph's sun is found as the centroid of its clipped plateau, not its first
  brightest pixel.
- **Ocean waves** now run in four directions (they shared one diagonal), so the glitter path is continuous.
- **Hillside cover**: up to three plants per 4.5 m cell where the cover map is dense, and a stronger olive tint on
  the ground beneath, so the slopes read as continuous chaparral rather than shrubs dotted on gravel.
- **Cameras**: `hills_up` was inside a building, and the first cliff view saw only rock. Both were replaced after
  test renders, and `hills_road`, `cliff` and `cliff_coast` were added.

## 5. Limitations and their best alternatives

| Limitation | Effect | Best alternative |
|---|---|---|
| Towers are lofted extrusions with uniform curtain walls | Sculptural in silhouette, not in detail; no designed bases or structure (see `REFERENCE_ANALYSIS.md`, R1 and R8) | Hand-modelled hero towers (three landmarks) in Blender, or the architect's own models |
| Glass variants look alike at a distance | The material board shows five curtain walls that differ mainly up close | Stronger spandrel and mullion contrast per tower; baked reflections of the real skyline |
| Terrain mesh at 4.5 m; cliffs are sheer, planar faces with strata texture | The headland cliffs are convincing from a distance, flat up close | Displacement from a rock-face scan (Poly Haven `rock_face` models are downloaded) on the cliff band only |
| Terraced contour roads on the upper slopes read like quarry benches from afar | Hill views (`hills_up`) show pale horizontal cuts | Fewer, curving roads on the upper slopes, and planting on the cut and fill banks |
| People and cars are simple stand-ins | Scale only, no realism | Licensed CC0 or purchased scanned people (needs approval), or filmed elements at the café stage |
| Sky choice is a compromise | The sky study (`sky_study.jpg`, composition B, the same scene under four Poly Haven skies) shows the trade-off. Belfast Sunset (sun at 2.1°) puts the sun in the atrium but under a grey-lilac overcast. Qwantani Sunset (sun at 6.1°) gives the warmest light on the plaza under a clearer sky, but its sun is too high to be seen through the atrium. Kloppenheim 06 and Industrial Sunset are clear and cool, with the sun higher and the plaza flatter | A custom HDRI shot at the site at sunset, or Blender's physical sky (Nishita) for the sun plus a photographed cloud layer |
| No GPU in this container | Each preliminary frame costs 1–2.5 min; animation is impractical here | A cloud GPU test (estimate below), only after approval |
| Real-time version has no baked materials or planting | The three.js frame reads as a white massing model | Texture and light baking, instanced planting, a height-fog shader (`BLENDER_VS_THREEJS.md`) |

## 6. Costs and approvals (directive §26)

Spent so far: **nothing**. Everything ran in this container on free and open-source software with CC0 assets.

| Next step that would cost money | Estimate | Status |
|---|---|---|
| GPU test render of the hero and a 10 s fly-through (cloud GPU, e.g. one RTX 4090; list prices of roughly USD 0.4–0.8 per hour, to be confirmed at booking; a 2–4 hour session) | about USD 2–5 | **Needs your approval** |
| Generated or filmed human footage for the café sequence | Not estimated | **Not started**; by the directive it waits until the revised environment and storyboard are approved |
| Paid scanned people or architectural assets | Depends on choice | **Needs your approval** |
| Testing the real-time page on your own machine | Free | Ready (`npm run lab:city2`) |

The café and architect sequence, the narration and the quotation are preserved unchanged from the earlier
storyboard. The café sequence will be redrawn to the new perspective at the cinematic stage (H), after you approve
the environment. The quotation is not used in any of these renders.

## 7. What to review

1. Which hero composition (A, B or C), or a fourth.
2. The tower typologies: which to develop further, and which to drop.
3. The museum form and the sun through the atrium.
4. The cliff and hillside houses: their character relative to the references.
5. The sky: the grey-lilac Belfast sky with a visible sun, or a clearer sky without one (see the sky study).
6. Whether to approve the GPU test.
