# PARALLAX — requirements checklist (brief "Architectural Refinement and Cinematic Integration", 11 Dec 2026)

An item is ticked only once it is seen working in the rendered site. ☐ open · ◐ partly / limited · ☑ verified.
The previous checklist (monumental revision) is `CHECKLIST_monumental_2026-12-11.md`.

## 01 Rendering, resources, backup
| # | Requirement | Status | Evidence / limitation |
|---|---|---|---|
| R1 | Recoverable backup of the existing site | ☑ | Branch commit 39dc0b2 (tag `checkpoint-before-refinement-20261211`, local); museum3.py kept; old film in `archive/film2/`. |
| R2 | Hybrid approach: pre-rendered environments, baked light, high-resolution textures | ☑ | Cycles path-traced stations (all light baked into the renders), 1536 px faces, depth meshes. |
| R3 | Paid rendering only after confirming charges | ☑ | Owner approved up to $6. One RTX 5090 pod at $1.39/h; spend recorded in the report. |

## 02 Design language
| R4 | Minimalist, monumental, tranquil language kept | ☑ | Atrium kept; vaulted long hall, board-formed garden gallery, drum with oculus, curved white Concepts room. |
| R5 | One consistent floor: very light polished concrete with soft real reflections, no floor changes | ☑ | One `light_polished_concrete` floor under every room (`floor_all`). |

## 03 Architecture hall
| H1 | Substantially enlarged and elongated | ☑ | 16 × 64 m, 11 m at the crown (was 48 × 24 m wide and shallow). |
| H2 | About 20+ projects and room for additions | ☑ | 21 slots (20 side, 1 end); 7 projects with studies, 13 title cards, 1 free; slots are data (`exhibits.json`). |
| H3 | Exhibition walls on both sides | ☑ | 10 frames per long wall. |
| H4 | Black frames kept; drawings much larger | ☑ | Pictures 4.6×1.95 m and 1.75×3.9 m (were about 2.5 m wide); Javits 2.7×7.0 m. |
| H5 | Contrast, resolution, legibility of the linework | ◐ | Studies redrawn with heavier hierarchy, up to 3072 px. Beverly Hills remains the weakest drawing (low-resolution aerial source). |
| H6 | Javits prominent and featured | ☑ | Alone on the end wall at the axis; the first project of the walk's goal. |
| H7 | Selection: focus, enlarge, sketch→photograph, editorial text, more images, return | ☑ | `focusFrame` then stages B–G; tested on Javits and Longgang (desktop and phone). |
| H8 | Larger project images, better typography | ☑ | Image fills the screen beside a 36%-wide panel; titles 30–46 px serif, body 15.5/1.7. |
| H9 | Sculptural tables with white models, correlated, not blocking | ☑ | Five tables on the axis between stations, 6 m aisles either side; models are interpretive abstractions. |

## 04 Japanese garden = Art
| G1 | Reference 1: linear courtyard, pools, concrete, full-height glass, rectangular roof openings | ☑ | Garden gallery and linear garden (see README). |
| G2 | Reference 2: circular oculus, monumental rock, moss, tree, soft daylight | ☑ | Drum Ø16 m, oculus Ø5.4 m, 4.2 m grey rock in moss, tree, ferns. |
| G3 | Believable vegetation; no repetitive or oversaturated assets | ◐ | Scanned CC0 trees, ferns, grasses, rocks, varied in size and turn; moss is procedural. Not botanically specific species. |
| G4 | Exterior landscaping beyond the glass, never empty | ☑ | Planted landscape and hills north of the garden; ground beyond every slit. |
| G5 | Daylight on floor, glass and water | ☑ | Sun through the canopy openings and the light slot; reflections on floor, glazing and pools. |
| G6 | ~10 large framed artworks, curated, selectable, enlargeable, replaceable | ☑ | Ten Met CC0 drawings, labelled placeholders with credits; `art/art.json` + `exhibits.json`. |
| G7 | Recreated in the 3D museum, not shown as background images | ☑ | Modelled and rendered in museum4.py; the reference images are not used in the site. |

## 05 Concepts
| C1 | Character kept, spacious, larger frames, walls to look around | ☑ | 36×26 m curved room, 3.0×1.9 m frames on three walls, look-around. |
| C2 | 12 placeholder residential projects of the listed kinds, selectable, replaceable | ☑ | `concepts.json`; original renders made for this site, labelled "Placeholder concept". |
| C3 | Public label CONCEPTS | ☑ | Compass, sign, panel kicker, hash `#concepts`. |

## 06 Navigation
| N1 | Bottom control wheel ARCHITECTURE / ART / CONCEPTS; Art leads to the garden | ☑ | |
| N2 | Scroll navigation kept | ☑ | Scroll / swipe / ↑↓ between stations. |
| N3 | Look-around in halls, left/right/front walls selectable, mouse, trackpad, touch, not game-like | ☑ | Drag one-to-one with easing, trackpad sideways swipe, ←/→ quarter turns, pitch ±38°, no free walking. |

## 07 Performance
| P1 | Real cause of lag / white environments found | ☑ | Uncovered directions during moves and late texture upload (README, phase 1). |
| P2 | Underlying architecture fixed; no loading screen as cover | ☑ | Full-coverage stations, preload + GPU upload before moves, LRU cache. |
| P3 | Never start a transition until the target is ready | ☑ | `walk()` awaits `ensure()` for every station on the route; the line sequence awaits the atrium. |
| P4 | Rapid, repeated, reverse scrolling and selection tested | ☑ | Stress run: 284 samples, no blank pixels, no errors. Real-device GPU timing not measured here (software renderer). |

## 08 Branding
| B1 | Header shows only PARALLAX | ☑ | Name removed from header and threshold. |
| B2 | Readability, scale and hierarchy like a museum publication | ☑ | Larger serif mark, panel typography enlarged. |

## 09 Film and opening
| F1 | Film analysed (duration, frames, cuts, end, timestamps) and preserved | ☑ | README; streams copied, video byte-identical. |
| F2 | Opening background is the film's actual first frame, no jump | ☑ | The paused film itself is the background. |
| F3 | Title emerges, then disintegrates into very fine smooth particles (site-generated) | ☑ | `dust.ts`: one point per inked pixel, about 1 px grains, no glow. |
| F4 | ENTER THE FILM, waits for the click, film from frame 0 with its soundtrack, quiet audio control | ☑ | |
| F5 | Seamless transition into the museum | ☑ | See section 10. |

## 10 Transition
| T1 | Continues the film's final line: position, perspective, direction; the camera never stops | ☑ | Axis on the film's line (measured), camera at the film's horizon, moving forward from the first frame. |
| T2 | Lines develop in the brief's order and are the actual museum | ☑ | Orders 0–8 from museum4.py geometry. |
| T3 | Drawing → graphite shading → restrained watercolour → photoreal → interactive | ☑ | |
| T4 | No wireframe/neon/hologram, no abrupt crossfade, no loading screen | ◐ | The film frame dissolves into paper over 3.4 s under the drawing (blurred, brightening): a slow dissolve, not a cut. |

## 11–12 Content and QA
| Q1 | Modular data for projects, artwork, houses, positions, capacity | ◐ | `exhibits.json`, `art.json`, `concepts.json`, `projects.json`. More slots than 21 need a re-render of the hall (positions come from museum4.py). |
| Q2 | Whole journey tested at several sizes with screenshots | ☑ | 1440×810, 1280×720, iPhone 13; `documentation/screenshots/museum/v4/`. |
| Q3 | Limitations documented | ☑ | README, Known limits (fourth design). |
