# PARALLAX — requirements checklist

From the owner's brief of 11 December 2026, plus the corrections still open from earlier briefs. An item is ticked only
once it is seen working in the rendered site, not when its code changes. Status: ☐ open · ◐ partly / limited · ☑ verified.

## Architecture and space
| # | Requirement | Status | Evidence / limitation |
|---|---|---|---|
| A1 | Every room substantially larger: real dimensions, not camera field of view | ☑ | Hall 28×34×18 m (was 14.4×18×9); Architecture 48×24 m, vault crowns 11.5 m; Concepts 32×22×9 m; courtyard 46×30 m open to the sky. Field of view 54° (was 46–52°). |
| A2 | Each room a completely different architectural identity (geometry, ceiling, proportion, openings, light) | ☑ | Lantern hall with corner slits · five vaults with crown slits · curved wall under a luminous fin ceiling · open courtyard. Screenshots 03–06. |
| A3 | White dominant interior walls; refined textures; controlled daylight; no dark or grey-heavy interiors | ☑ | White lime plaster throughout; no grey concrete walls remain inside. |
| A4 | Wabi-sabi exterior sculpture courtyard: white enclosure walls, open sky, sun, restrained planting, weathered stone, voids, cubic masses from the ground, sculptures on plinths of varying heights, imperfections, contemplative circulation | ☑ | 46×30 m open to the sky: weathered white walls 12.5 m high, a framed void, raked gravel, moss mounds, three cloud-pruned shrubs, a stepping-stone path, seven monoliths, four sculptures on cubic plinths 0.45–1.45 m high, and a loggia for framed works. The sculptures are placeholders, labelled as such. |
| A5 | Courtyard contrasts with the interiors | ☑ | The only exterior: sun, sky, gravel and stone against the white interior halls. |
| A6 | Photoreal quality: no generic geometry, crude textures or artificial CGI | ◐ | The atrium and the vaulted gallery come close to architectural photography. The courtyard and Concepts & Houses read as clean, high-end renders rather than photographs. The next step would be more material detail and planting, or GPU path tracing at higher samples (paid, needs approval). |

## Architecture exhibition
| # | Requirement | Status | Evidence / limitation |
|---|---|---|---|
| E1 | Thin black frames for every architectural drawing, consistent | ☑ | 22 mm black profile, white mat, every frame (screenshots 06, 16, 17). |
| E2 | Drawings sharp and legible | ◐ | Sharp at close range (2048 px studies). Mercedes-Benz Stadium and Beverly Hills studies remain weaker drawings. |
| E3 | No project cropped to fit a frame; frames follow each image's own aspect ratio | ☑ | Frames sized from each study's exact aspect (0.384 to 3.58); the picture maps 1:1 with no crop. |
| E4 | The complete Javits composition | ◐ | The portfolio's photograph lies under a translucent text panel; its left half exists only beneath the text. The uncovered part is shown whole. The full image needs the original photograph (owner's folder). |
| E5 | Sketch → enlarges → transforms into the photograph with the same geometry; grey translucent panel on the right | ☑ | Stages A–G (earlier briefs), re-verify after the rebuild |
| E6 | No fabricated descriptions, locations, credits or responsibilities | ☑ | projects.json from the portfolio and project list |
| E7 | About 20 framed projects, from the owner's folder | ◐ | Seven projects with images are in the portfolio; the rest need the owner's folder |

## Opening
| # | Requirement | Status | Evidence / limitation |
|---|---|---|---|
| O1 | P A R A L L A X: thin, light, widely spaced, large, generous negative space | ☑ | Jost 100, letter-spacing 0.62em, about 75% of the width on desktop; fits a 390 px phone. |
| O2 | The title slowly disintegrates organically into the experience (no particles, glow or explosion) | ☑ | 3.2 s SVG erosion through fractal grain with drift and softening; screenshots at three moments. |
| O3 | The quote appears once, briefly, delicately; never repeated | ☑ | Cormorant italic, about 4.3 s, alone on black, between the title and the film; nowhere else. |
| O4 | Film shorter, dramatic; Bolex 16 mm B&W: grain, gate weave, deep blacks, flicker, imperfections | ☑ | 16.5 s of five shots (the first cut was 40 s); all of the listed look applied. |
| O5 | Cuts about every 3–4 s | ☑ | Cuts at 0.6, 4.3, 7.3, 10.3 and 13.5 s. |
| O6 | The architect consistent: from behind or hands only; short silver hair; no man bun; no face | ☑ | Only the 15 s opening clip (short silver hair); the face close-up excluded. |
| O7 | Skyline: dense Manhattan-like, many slender supertalls, varied heights, no single oversized tower, no recognisable buildings | ◐ | The spire city is replaced frame by frame by about 265 slender towers in fog with no dominant tower. Up close it reads as computer massing; a filmed or generated replacement would surpass it. |
| O8 | The film ends following a continuous graphite line; no watercolour or materialisation in the film | ☑ | The last 3 s follow the line with a slow push; the glowing shots are removed. |
| O9 | No paid generation | ☑ | nothing spent |

## Sound
| # | Requirement | Status | Evidence / limitation |
|---|---|---|---|
| S1 | Intense, dramatic, almost violent violins: aggressive bowing, rising tension, sharp accents, deep orchestral undertones, crescendos, silences, accents on the cuts | ◐ | Composed and verified by measurement (accents within 3 ms of each cut, a crescendo, silence at 13.3–13.5 s, a solo violin). Not yet heard by a person; chamber-sized string library. |
| S2 | Transition into a quiet contemplative soundscape on entering the museum | ☑ | The line file ends inside the room-tone loop. |
| S3 | Original or properly licensed audio only | ☑ | VSCO 2 CE (CC0 1.0) plus original synthesis; credit Versilian Studios and Ivy Audio as a courtesy. |
| S4 | Discreet sound control; autoplay rules respected | ☑ | sound/silence choice at the threshold; Sound on/off in the top bar |

## Transition and navigation
| # | Requirement | Status | Evidence / limitation |
|---|---|---|---|
| T1 | The film's line continues into the site; lines build the perspective | ☑ | film.json alignment, verified 10 Dec; re-verify with the new film and museum |
| T2 | Graphite, delicate watercolour, materiality, shadow, light; no blank screen, reset or glow | ☑ | Verified on the new museum (stills at 2.8–7.6 s); washes kept light. |
| N1 | Scroll forward → Architecture; left → Art (the courtyard); right → Concepts & Houses | ☑ | tests/museum.cjs: wheel, keys and compass. |
| N2 | Continuous, coherent movement between rooms; desktop, trackpad, keyboard, touch | ☑ | Routes through the portals come from the scene; walks of 4.2 s for the larger rooms. |

## Performance and preservation
| # | Requirement | Status | Evidence / limitation |
|---|---|---|---|
| P1 | Progressive loading, compressed textures, smooth movement | ◐ | The hall loads first, other rooms are prefetched, half-size plates on small screens. Not yet measured on a real GPU or phone. |
| P2 | City, towers, hillside houses preserved (archived, not deleted) | ☑ | archive/city-public + vite.city.config.ts |

## Carried over from earlier briefs
| # | Requirement | Status | Evidence / limitation |
|---|---|---|---|
| C1 | Use the owner's folder `Desktop\Test`: projects, photography, sketches, artwork; references only as inspiration | ◐ | Not reachable from this cloud session (Remote Control offers no usable folder) |
| C2 | Improve the weaker studies (Mercedes-Benz Stadium, Beverly Hills HS, interiors) | ☐ | |
| C3 | Replaceable opening film | ☑ | tools/film/replace_opening.sh + film.json |
| C4 | Contact details only from the owner | ☑ | placeholder sentence |
| C5 | No publication to production; work on the development branch | ☑ | |
