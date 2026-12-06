# Museum artwork system

The museum's galleries are filled from one registry file, `tools/city2/museum_artworks.json`. Adding an artwork means
adding an entry and rebuilding; the geometry (frame size, position, lighting) follows from the entry.

**Every artwork in the scene today is a placeholder**: a generated colour field labelled "ARTWORK PLACEHOLDER NN".
None represents a real work, and none should be read as one. The real artworks, their titles and their facts must
come from the architect.

## Entry fields

| Field | Meaning |
|---|---|
| `id` | Unique string |
| `placeholder` | `true` until the real artwork is supplied; placeholders are labelled in the image itself |
| `image` | Path to the image, relative to the build directory (or absolute) |
| `title`, `date`, `medium` | As the architect supplies them; empty for placeholders |
| `dimensions_cm` | `[width, height]` in centimetres; sets the frame size in the model |
| `description` | Short text for a label |
| `narrative` | Longer text for a gallery panel or the narration |
| `details` | List of detail images (for close-ups in a later stage) |
| `placement` | `{ "wall": <wall id>, "slot": <index along that wall> }` |

## Walls

| Wall | Level | Slots |
|---|---|---|
| `WL1`, `WR1` | Ground gallery (left and right walls) | 6 each |
| `WL2`, `WR2` | Mezzanine gallery | 5 each |

The installation space in the atrium (a low plinth placed off the sunset sight line) is kept empty and named
`installation_plinth_RESERVED` in the scene, for a future installation.

## Adding a real artwork

1. Put the image in the build's `art/` folder (or give an absolute path). Images are inputs to renders. Commit them
   only after the architect approves their publication.
2. Replace a placeholder entry, or add one: set `placeholder` to `false` and fill in the facts exactly as supplied.
3. Rebuild the scene (`city.py … --parts …,museum`) and render `museum_gal`.

Nothing in the registry may be invented: no titles, dates, media or descriptions that the architect has not given.
