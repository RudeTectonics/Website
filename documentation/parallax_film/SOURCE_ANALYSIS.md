# PARALLAX opening film: source analysis

The three Runway films are the source footage for one edited opening. The originals are never modified: analysis
reads them and writes only to separate working folders.

| Source | Status |
|---|---|
| Video 1 (10 s) | analysed below (uploaded copy, kept outside the repository) |
| Video 2 (15 s, opening) | **not yet accessible**: on the owner's computer, too large to attach |
| Video 3 (15 s, continuation) | **not yet accessible**: on the owner's computer |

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
