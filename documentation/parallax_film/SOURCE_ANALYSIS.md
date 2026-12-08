# PARALLAX opening film: source analysis

The three Runway films are the source footage for one edited opening. The originals are never modified: analysis
reads them and writes only to separate working folders.

| Source | Status |
|---|---|
| Video 1 (10 s) | analysed below (uploaded copy, kept outside the repository) |
| Video 2 (15 s, opening) | analysed below (received 8 Dec as MP4, `Seedance_2_5_-_Create_a_15-second_ultra-photorealistic_cinematic_opening_sequence…`) |
| Video 3 (15 s, continuation) | analysed below (received 8 Dec as MP4, `…cinematic_continuation_of_the_previous_architectural_film…`) |

A third upload, `…10-second_ultra-photorealistic_cinematic_sequence…` (MP4, H.264 8-bit), is the same film as video 1
(frame difference 2/255, encoding only); the edit uses the MOV, which is the better master (10-bit 4:4:4).

## Video 1

**Technical.** 10.04 s, 241 frames, 1920 × 1080, 24 fps, HEVC Range Extensions, 4:4:4 10-bit (yuv444p10le), BT.709,
14.1 Mb/s. Audio: PCM 16-bit stereo at 32 kHz. This is a high-quality master: edits should be rendered from it in
10-bit, never from a web encode.

**Shots** (cuts measured from frame differences at 2.542 s, 4.542 s and 6.625 s; the light-line change is an in-shot
transformation, not a cut):

| # | Time | Frames | Shot | Camera | Look (mean luma, saturation, R/B) |
|---|---|---|---|---|---|
| 1A | 0.00–2.54 | 0–60 | Wide, symmetrical. The architect from behind at a round dark table, centred in a floor-to-ceiling glass room; the skyline above a sea of fog through the mullions; a faceted supertall spire on the axis | very slow push-in | bright, hazy, cool daylight (0.51, 0.11, 1.08) |
| 1B | 2.54–4.54 | 61–108 | Over-the-shoulder close-up: beard, glasses, wrist bracelets, pencil on an old notebook with a skyline sketch, handwritten notes and plan diagrams | slight drift | darker, warmer (0.31, 0.25, 1.23) |
| 1C | 4.54–6.63 | 109–158 | Macro: pencil tip and fingers drawing perspective construction lines; raking light with a long pencil shadow | handheld-like micro-motion | warm paper (0.43, 0.34, 1.46) |
| 1D | 6.63–10.04 | 159–240 | Top-down notebook page: the finished graphite skyline with radiating perspective lines. From about 7.5 s the paper darkens to black and the graphite turns into luminous white construction lines (complete by 9.3 s) | slow push-in | paper → near black (0.45 → 0.09) |

**Audio.** −35.8 LUFS integrated (very quiet), loudness range 6.8 LU. A continuous low drone under everything; pencil
strokes as Foley transients from 2.6 s to 6.6 s, synchronised to shots 1B–1C; from about 7 s a soft high shimmer under
the light-line transformation. No music. The 32 kHz sample rate cuts everything above 16 kHz, so the final soundscape
should be rebuilt at 48 kHz with these tracks as layers, not used alone.

**Editorial value.**
- 1A is the Act I establishing shot (architect overlooking the metropolis, slow approach). Usable in full.
- 1B and 1C are Act II material (notebook, bracelets, macro graphite). Both have natural hand motion.
- 1D is the Act III bridge (building → graphite → luminous lines). Its final frames (black ground, white lines) are the
  natural match-cut point into whatever opens the luminous journey in videos 2 or 3.

**Observations for the edit.**
- Video 1 is in **colour** (muted, cool, hazy). The brief asks to preserve a black-and-white opening with colour
  emerging gradually; if video 2 opens in black and white, shot 1A either follows it as the first colour or is graded
  towards monochrome to fit. To be decided once video 2 is visible.
- The central supertall in shot 1A reads strongly like an existing London tower (a faceted glass spire). The design
  bible says never to reproduce a known building. It is the owner's footage and approved direction, so it is kept,
  but the real-time city should not copy it: the interactive supertall (the 720 m Filament) stays an original form.
- The black end frame of 1D and the luminous lines give a clean handoff for a match cut.

## Video 2: the opening (15 s)

**Technical.** 15.04 s, 361 frames, 1920 × 1080, 24 fps, H.264 Main 8-bit 4:2:0, 5.1 Mb/s; AAC 32 kHz stereo,
−31.1 LUFS. Black and white throughout (saturation 0.01).

| Time | Shot |
|---|---|
| 0.00–3.71 | Wide, symmetrical: the architect from behind at a trestle table in a board-marked concrete hall, a full-width opening onto an island city with one dominant spire, raking light on the floor |
| 3.71–5.46 | The desk from above: open notebook with a sail-tower sketch, coffee, set squares, scale rule |
| 5.46–6.50 | Over the shoulder: the first pencil line on a blank page |
| 6.50–7.79 | Macro: graphite shading, grain of the paper |
| 7.79–8.83 | The hand against the bright window, a sweeping curve |
| 8.83–10.21 | The sail towers growing under the pencil |
| 10.21–10.71 | Close-up of his face; it pushes in to his round glasses, which reflect the city |
| 10.71–11.08 | Pencil insert |
| 11.08–15.04 | Top-down notebook page (notes, section, arc study, skyline); the graphite ignites into white light and the page falls away to black, the luminous spire with construction lines |

Audio: an Eb-centred tonal drone 0–5.5 s, pencil strokes 5.5–11 s, a shimmer from 11.5 s.

## Video 3: the continuation (15 s)

**Technical.** As video 2; AAC −22.0 LUFS (a louder music bed with whooshes at the cuts).

| Time | Shot |
|---|---|
| 0.00–2.46 | The luminous spire in darkness, lines flying past (continues video 2's last frames almost exactly) |
| 2.46–4.96 | Five quick shots through luminous construction lines; luminous towers rise |
| 4.96–7.75 | Paper: the spire in graphite with handwritten notes; a blue watercolour wash blooms; the spire turns to polished metal |
| 7.75–10.71 | Aerial, golden light: ocean left, mountains right, the sail supertall, a dome, terraced cliff houses |
| 10.71–11.38 | Tower fins and a ribbed facade in the sun |
| 11.38–12.00 | Cantilevered hillside houses with pools |
| 12.00–12.83 | Palms against the sun on the ocean |
| 12.83–15.04 | Arrival: the concrete canopy, limestone walls, uplights, pool, garden and a low glass pavilion beyond (slow push) |

## How the three were combined

See `EDITORIAL_BREAKDOWN.md` (shot by shot) and `README.md`. In short: video 2 carries Acts I–III, video 3 Acts III–V,
video 1 gives hands, a macro and its luminous skyline. The repetitions removed are video 1's wide shot (a second,
different room and table), the first 1.1 s of video 3 (it repeats the end of video 2), and video 1's bearded face (the
opening film's architect is clean-shaven).
