# PARALLAX — requirements checklist

From the owner's brief of 11 December 2026, plus the corrections still open from earlier briefs. An item is ticked only
once it is seen working in the rendered site, not when its code changes. Status: ☐ open · ◐ partly / limited · ☑ verified.

## Architecture and space
| # | Requirement | Status | Evidence / limitation |
|---|---|---|---|
| A1 | Every room substantially larger: real dimensions, not camera field of view | ☐ | |
| A2 | Each room a completely different architectural identity (geometry, ceiling, proportion, openings, light) | ☐ | |
| A3 | White dominant interior walls; refined textures; controlled daylight; no dark or grey-heavy interiors | ☐ | |
| A4 | Wabi-sabi exterior sculpture courtyard: white enclosure walls, open sky, sun, restrained planting, weathered stone, voids, cubic masses from the ground, sculptures on plinths of varying heights, imperfections, contemplative circulation | ☐ | |
| A5 | Courtyard contrasts with the interiors | ☐ | |
| A6 | Photoreal quality: no generic geometry, crude textures or artificial CGI | ☐ | |

## Architecture exhibition
| # | Requirement | Status | Evidence / limitation |
|---|---|---|---|
| E1 | Thin black frames for every architectural drawing, consistent | ☐ | |
| E2 | Drawings sharp and legible | ☐ | |
| E3 | No project cropped to fit a frame; frames follow each image's own aspect ratio | ☐ | |
| E4 | The complete Javits composition | ◐ | The portfolio's photograph lies under a translucent text panel; its left half exists only beneath the text. The uncovered part is shown whole. The full image needs the original photograph (owner's folder). |
| E5 | Sketch → enlarges → transforms into the photograph with the same geometry; grey translucent panel on the right | ☑ | Stages A–G (earlier briefs), re-verify after the rebuild |
| E6 | No fabricated descriptions, locations, credits or responsibilities | ☑ | projects.json from the portfolio and project list |
| E7 | About 20 framed projects, from the owner's folder | ◐ | Seven projects with images are in the portfolio; the rest need the owner's folder |

## Opening
| # | Requirement | Status | Evidence / limitation |
|---|---|---|---|
| O1 | P A R A L L A X: thin, light, widely spaced, large, generous negative space | ☐ | |
| O2 | The title slowly disintegrates organically into the experience (no particles, glow or explosion) | ☐ | |
| O3 | The quote appears once, briefly, delicately; never repeated | ☐ | |
| O4 | Film shorter, dramatic; Bolex 16 mm B&W: grain, gate weave, deep blacks, flicker, imperfections | ☐ | |
| O5 | Cuts about every 3–4 s | ☐ | |
| O6 | The architect consistent: from behind or hands only; short silver hair; no man bun; no face | ☐ | |
| O7 | Skyline: dense Manhattan-like, many slender supertalls, varied heights, no single oversized tower, no recognisable buildings | ☐ | |
| O8 | The film ends following a continuous graphite line; no watercolour or materialisation in the film | ☐ | |
| O9 | No paid generation | ☑ | nothing spent |

## Sound
| # | Requirement | Status | Evidence / limitation |
|---|---|---|---|
| S1 | Intense, dramatic, almost violent violins: aggressive bowing, rising tension, sharp accents, deep orchestral undertones, crescendos, silences, accents on the cuts | ☐ | |
| S2 | Transition into a quiet contemplative soundscape on entering the museum | ☐ | |
| S3 | Original or properly licensed audio only | ☐ | |
| S4 | Discreet sound control; autoplay rules respected | ☑ | sound/silence choice at the threshold; Sound on/off in the top bar |

## Transition and navigation
| # | Requirement | Status | Evidence / limitation |
|---|---|---|---|
| T1 | The film's line continues into the site; lines build the perspective | ☑ | film.json alignment, verified 10 Dec; re-verify with the new film and museum |
| T2 | Graphite, delicate watercolour, materiality, shadow, light; no blank screen, reset or glow | ☐ | re-verify on the new museum |
| N1 | Scroll forward → Architecture; left → Art (the courtyard); right → Concepts & Houses | ☐ | |
| N2 | Continuous, coherent movement between rooms; desktop, trackpad, keyboard, touch | ☐ | |

## Performance and preservation
| # | Requirement | Status | Evidence / limitation |
|---|---|---|---|
| P1 | Progressive loading, compressed textures, smooth movement | ☐ | |
| P2 | City, towers, hillside houses preserved (archived, not deleted) | ☑ | archive/city-public + vite.city.config.ts |

## Carried over from earlier briefs
| # | Requirement | Status | Evidence / limitation |
|---|---|---|---|
| C1 | Use the owner's folder `Desktop\Test`: projects, photography, sketches, artwork; references only as inspiration | ◐ | Not reachable from this cloud session (Remote Control offers no usable folder) |
| C2 | Improve the weaker studies (Mercedes-Benz Stadium, Beverly Hills HS, interiors) | ☐ | |
| C3 | Replaceable opening film | ☑ | tools/film/replace_opening.sh + film.json |
| C4 | Contact details only from the owner | ☑ | placeholder sentence |
| C5 | No publication to production; work on the development branch | ☑ | |
