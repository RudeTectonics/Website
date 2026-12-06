# Phase 2 — reference analysis (principles only)

The directive came with eleven inspiration images. They are private reference material. None of them is
committed to this public repository (on any branch), and none of the buildings in them is reproduced. This page
records only the *principles* taken from each image, and how far the current Blender scene does (or does not yet)
achieve them. The images are referred to by their position in the directive (R1–R11).

| # | What the image shows (in general terms) | Principles taken | Where they appear in the scene | Honest gap today |
|---|---|---|---|---|
| R1 | Two white, flowing towers rising from splayed, root-like bases, with tiny figures for scale | A tower can *grow* from the ground; the structure and envelope are one gesture; scale is told by people at the base | `t_ribbon_twins`, `t_braid`, `t_flare` in `tools/city2/towers.py`; people in `vegetation.py` | Our towers are lofted extrusions with flat curtain walls; none yet has a sculpted, load-carrying base. This is the biggest gap. |
| R2 | A low, flowing ribbon complex on a waterfront, with terraced green roofs | Horizontal, curved ribbons; landscape climbing onto the roof; the waterfront edge is soft and curved, not a quay | The museum wings (lofted shell), the waterfront park at the downtown edge | Downtown podiums are rectangular; no ribbon podium yet. |
| R3 | A house built down a sea cliff in stacked, cantilevered boxes with warm interiors | The house belongs to the rock: levels step down the face, project beyond it and are anchored back into it; warm light against cold stone | `cliff_house` and `cliff_profile` in `residences.py`: each level's back is set into the rock, and its glazed front projects 2.5–4.5 m past the measured face | Our cliff houses are simpler (stacked trays, one core); no balconies, stairs or landing dock yet. |
| R4 | A physical model of a sculptural, faceted tower in a studio | A tower read as an object: base, shaft and crown are designed, not just extruded | `crown_fins` and the shard/flare crowns | Crowns are simple; no designed bases. |
| R5 | A single slender twisting tower rising out of a waterfront skyline | One landmark dominates; the rest of the skyline is quieter; a slender tower needs a tapering, rotating profile | `t_twist` (350 m) as the landmark, with 60% restrained towers around it | The twist is mild (95°) and its glazing is uniform. |
| R6 | An aerial of a fantastical city knot of white curved towers and roads | Infrastructure and buildings woven together; the city seen from above as a composition | The plan (`plan_diagram.py`) and the aerial views | We kept a legible street grid on purpose (a real city); the woven idea is not attempted. |
| R7 | A supertall on an island in a mountain lake | Extreme slenderness reads best against mountains; reflections double the height | `t_pencil` (330 m) and the bay reflection in the skyline view | Our mountains are lower (Santa Monica proportions). |
| R8 | A crystalline, faceted tower over a low folded base on the water | Faceted volumes catch light differently on each face; a folded base can meet the ground like a landform | `t_shard` | No folded base. |
| R9 | A minimal, monolithic box cantilevered over still water among rock | Minimalism for residences: one volume, one gesture, mirror-still water; restraint | The hillside "concrete" and "cantilever" houses; the reflecting pool on the arrival axis | The houses are small in the views; their detail is not legible yet. |
| R10 | A dark, multi-level glass house among cliffs and mist, with planting on its terraces | Deep overhangs, dark frames, interior light as the main material at dusk; planting on every level | Cliff houses, terraced hillside houses, lit glazing (`cw_house`) | No terrace planting on the houses yet. |
| R11 | A low house of curved, layered horizontal bands under a stormy sky | Horizontal curved bands (not boxes) for a residence; the roof as a continuous ribbon | The hillside "villa" type (lofted shell) | Most hillside houses are still rectilinear. |

## What the references say as a whole

1. **Fantasy in the form, realism in the material.** Every reference has an unlikely form rendered with believable
   glass, metal and stone. The scene follows this with physically based glass (Fresnel reflection, neutral tint and
   lit interiors behind it, not "blue plastic") and textured rock, but its forms are still more conventional than the
   references.
2. **A hierarchy.** One or two landmarks, many quiet buildings. The downtown has 11 sculptural towers among 34
   (about a third), with 205 supporting buildings.
3. **Architecture anchored in landscape.** The cliff and hillside houses are now built into their sites (pads,
   retaining walls and plinths into the slope; levels set into the rock face), so they neither float nor slice
   through the rock.
4. **Light as material.** Warm interior light against cool exterior light at dusk; the sun low on the axis.

## Next design steps suggested by this analysis (not yet done)

- Sculpted, load-carrying tower bases (R1, R8) for the three main landmarks.
- A ribbon podium or waterfront pavilion with planted roofs (R2).
- Curved-band residences (R11) and planted terraces (R10) among the hillside houses.
- Richer cliff houses: balconies, external stair and a landing at the water (R3).
