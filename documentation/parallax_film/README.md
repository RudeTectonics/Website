# PARALLAX: the opening film and the arrival (production of 8 December 2026)

Three generated source films (a 10 s sequence and two 15 s films; the file names say Seedance 2.5, the brief calls them
Runway) were edited, graded, expanded and scored into one 40-second opening, and the website now passes from the film's
last frame into a real-time reconstruction of the same place.

## Deliverables

| | Where |
|---|---|
| Browser preview (private, owner only) | the claude.ai link given in the session; nothing on parallaxla.com has changed |
| Web film (in the site) | `site/public/film/`: `intro_1080.webm` (VP9 + Opus, 15 MB), `intro_1080.mp4` (H.264 + AAC, 29 MB), `intro_720.mp4` (phones, 9 MB), `handoff.jpg` (the last frame), `garden_loop.ogg/.mp3` |
| Cinematic master | `PARALLAX_opening_master_ProRes422HQ.mov` (ProRes 422 HQ 10-bit, 24-bit 48 kHz PCM, with titles, 872 MB) and `PARALLAX_opening_master_H264.mp4` (120 MB), in the session's working folder (too large for the repository) |
| Editorial breakdown | `EDITORIAL_BREAKDOWN.md` (from `edl.json`) |
| Source analysis | `SOURCE_ANALYSIS.md` |
| Visual reference library | `VISUAL_REFERENCE.md`, frames in `reference/` |
| Sound | `SOUND_NOTES.md`; scripts in `tools/film/sound/` |
| Film → world handoff | `HANDOFF.md`; code in `site/src/gateway.ts`, `site/src/handoff.ts` |
| Screenshots of the running site | `documentation/screenshots/parallax/` |

The original source files are untouched (copies used for analysis are outside the repository, with checksums).

## Rebuilding

    python3 tools/film/parallax_edit.py --src <folder with the three films> --work <work folder>
    tools/film/encode.sh <work folder> <soundscape.wav> <out folder>   # masters, web versions, handoff.jpg

The sound is rebuilt with `tools/film/sound/` (prep → build → mix → verify); see `SOUND_NOTES.md`.

## What was made here (not in the source films)

- **The edit**: 26 shots from all three films in five acts, repetition removed (the duplicate luminous spire, the
  second establishing room), the architect kept as one person (video 1's bearded close-up is reframed to his hands).
- **The look**: black and white until the watercolour; colour is born with the first wash; one grain, vignette and tone
  curve across all sources; motion-interpolated slow motion on the opening, the eyes, the aerial and the arrival.
- **The Meridian in light** (S19): a flight around the website's own tower, drawn from its real sketch strokes
  (`site/public/launch/sketch3d.json`), blooming to white, which becomes the paper.
- **The watercolour transition** (S21): the painted city blooms open, with a pigment rim, into the photographic city.
- **The soundscape**: 48 kHz, continuous, tuned to the opening film's Eb drone, with the films' own pencil Foley.
- **The Gateway and the handoff** into the live world, and the threshold page (sound or silence).

## Next steps (not done)

1. The live world at sunset (the film's light) instead of blue hour: a new far-field panorama and light-map bake.
   About 30–45 GPU minutes; needs your approval (cost ~$0.50–0.80 of the remaining GPU budget).
2. The film's sail supertall and dome in the real-time city.
3. Denser planting in the Gateway's foreground, as in the film.
4. A real-device check (GPU, Safari, phones): all tests here used software WebGL.
