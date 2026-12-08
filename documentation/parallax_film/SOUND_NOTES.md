# PARALLAX soundscape: sound notes

One continuous 40.000 s, 48 kHz / 24-bit stereo score for the locked edit (`../edit/edl.json`), plus a seamless 24 s garden loop that continues it.
Everything that carries the sound (bed, air, room, ocean, wind, water, leaves) is synthesised at 48 kHz. The source films are used only as pencil Foley, as one-off textures at the seconds where their picture is on screen, and as smeared (paulstretched) tonal colour. Nothing from them is cut in a way that could make music restart.

## Measurements (ffmpeg ebur128, peak=true)
| file | integrated | LRA | true peak |
|---|---|---|---|
| parallax_soundscape_48k.wav (1 920 000 samples = 40.000 s) | -20.0 LUFS | 9.2 LU | -2.9 dBTP |
| soundscape.m4a (AAC-LC 192 kb/s, 48 kHz) | -20.1 LUFS | 9.2 LU | -3.1 dBTP |
| garden_loop_48k.wav (1 152 000 samples = 24.000 s) | -24.3 LUFS | 2.5 LU | -11.1 dBTP |
| garden_loop.ogg (Vorbis q6) / garden_loop.mp3 (192 kb/s) | -24.4 / -24.5 LUFS | | -11.0 / -11.4 dBTP |

The loop is deliberately quieter than the film's average. It has exactly the film's gain, so it continues the final seconds (short-term about -25 LUFS) at the same level. No limiter was needed: the master is a single static gain (+0.09 dB) after a 22 Hz high-pass.

Short-term loudness (3 s windows, sampled every 0.5 s): darkness -37 to -30; Act I -28 to -26; Act II -26 rising to -21; Act III -21 to -17; release after the bloom -22; Act IV -18 to -17; Act V settling to -25.

## Tuning
The opening film's drone (0-5.4 s) measures as Eb2 77.8 Hz with G 196/392/784 Hz, Bb 116.5/233 Hz and a little C, so it is Eb major with a C-minor shadow. The continuation's music bed is also Eb-centred. The synthesised bed is therefore built on Eb (A = 440). Every partial sits on a 1/24 Hz grid and every LFO has a period that divides 24 s, so once the bed settles (36.5 s) it is exactly 24 s periodic. That property is what makes the loop seamless.

## Layer plan (timeline seconds)
- **0-1.5 darkness**: the sound arrives first. A sub Eb1/Eb2, the filtered saw drone, the hall room tone and the smeared opening drone fade up from silence. Short-term loudness reaches -30 LUFS by 1.5 s.
- **Act I 1.5-7.08**: a deep concrete-hall room tone (brown noise with room modes at 41/58/87/123 Hz, 3.2 s hall reverb). Over it, the Eb–Bb drone (detuned saws with slow beating, low-pass around 170-260 Hz), a faint C4 minor shadow, distant city air through glass (160-1600 Hz) and very faint 48 kHz air.
- **Act II 7.08-15.96**: pencil Foley synced to picture (below), lightly in the hall reverb. The drone filter opens slowly (260 → 650 Hz). A high Bb4/F5 tension tone creeps in from 8.5 s. In the held beat S09 (14.79), the Foley stops, the city air swells (the city in his glasses) and a single soft G6/D7 glint rings out. S10 (15.63) is the last stroke.
- **Act III 15.96-28.79**:
  - Ignition at 15.96: the opening film's own flare and shimmer, a synthesised air flare and a paper crackle (2.5-16 kHz impulses). From 16.6 s a descending low air carries the paper falling into darkness.
  - Through the lines (18.88-23.2): the continuation's own whoosh transients at their synced seconds, softly compressed, plus synthesised fly-by air whooshes on every cut, alternating left and right.
  - Shimmer: Eb-major high partials G5-Eb7 twinkle in; D4/F4/D5 (maj7/9) rise in; 48 kHz air builds with a slow autopan.
  - Bloom (S19 → 25.375): a reverse swell of the Eb-major chord plus air peaks at the cut to white paper, then releases over about 0.3 s into a 5.5 s reverb tail. This is the release point.
  - The white paper is a soft high Bb5/Eb6 light that dissolves by 29 s. A wet-brush watercolour wash runs 26-28.9.
- **Act IV 28.79-35.67**:
  - The reveal: one soft low swell (Eb1 + Bb1 + sub rumble, peak at about 29.7 s).
  - Ocean wash (body plus surf hiss, 7.3 s wave cycle), wind (moving band-passed gusts), and the bed opening up: filter to 1.9 kHz, added C5/G4/F5/Eb4 (Eb6/9), wide stereo.
  - The continuation's Eb music bed, smeared so it has no rhythm, as a warm wash.
  - Tower-fin whistle at 33.13. Very soft air moves on the cuts at 33.13, 33.71, 34.54 and 35.67. Palm rustle from 34.5.
- **Act V 35.67-40 and on**: the bed settles (the filter closes to 430 Hz, a G4/Bb3 trace stays). The ocean recedes to a faint distant wash and the wind drops to a little garden wind. A water trickle (synthesised bubbles, stream hiss and pool lapping) and leaves come in with a 1.3 s canopy reverb. From 36.5 s every control is constant, so the end of the film is already the garden ambience. Nothing ends.

## Source material used (all read-only; 32 kHz audio decoded to 48 kHz)
"Residual" means the HPSS non-tonal part, with the source drone and music removed. Times are source seconds → timeline position.
- Pencil Foley: residual, high-pass 260 Hz, low-pass 15 kHz, a soft expander, and bandwidth extension above 16 kHz. Each clip has about 20 ms pre-roll, a 60 ms tail, and 15 ms / 50 ms fades.
  - S03 video_1 2.605-3.977 → 8.69
  - S04 opening 5.48-6.518 → 9.98
  - S05 video_1 4.605-5.602 → 10.94
  - S06 opening 6.563-7.602 → 11.86
  - S07 opening 7.813-8.685 → 12.81
  - S08 opening 8.855-10.102 → 13.61
  - S10 opening 10.688-11.102 → 15.61
  - Not used on S02 (desk) or S09 (slowed eyes): there is no stroke there, and stretched pencil would sound wrong.
- Ignition: opening 11.063-14.40, full signal (high-pass 180 Hz) → 15.94, with a 0.8 s fade-out.
- Through the lines: continuation residual (whooshes and impacts only, music removed), soft-compressed, about -9 dB:
  - S12 1.063-2.467 → 18.86
  - S13 2.438-3.008 → 20.19
  - S15 2.98-3.383 → 21.40
  - S16 3.355-3.883 → 21.73
  - S17 3.855-4.342 → 22.19
  - S18 4.313-4.967 → 22.61
- S14: video_1 9.272-10.0 (its graphite-to-light shimmer), high-pass 500 Hz → 20.69.
- Smeared textures (paulstretch, 0.5 s windows), low level:
  - opening harmonic part 0-5.4 s ×2.6 → 0.0-14.5
  - opening 11.5-15.0 ×3 → 16.3-26.8
  - continuation harmonic part 7.8-10.6 ×3.2 → 27.9-36.9
  - The continuation music is never used as music.

## Synthesised
Additive drone and shimmer, sub, room tone, city air, 48 kHz air, ocean, wind, fins, water (bubble model), leaves (granular), flare, crackle, falling air, whooshes, bloom swell, paper light, watercolour wash, reveal swell. Three synthetic stereo reverbs: hall 3.2 s, long 5.5 s, canopy 1.3 s.

## Verification
- Clicks: second-difference outliers against a 50 ms local median. All 25 EDL cuts are within ±15 ms of the noise (max 2.0x local median). The only outliers are the intended ignition crackle at 16.1-17.0 s (up to 13x).
- RMS per 0.5 s: no dropouts after the fade from darkness (minimum -29 dBFS after 1.5 s). The largest jump is +3 dB, at the ignition.
- Band-limiting: the PSD at 16.5-19 kHz is within about 1-7 dB of 12-15 kHz in every act, so there is no 16 kHz wall.
- Loop wrap and film end → loop start:
  - The sample step at the seam (2.8e-3) is below the median sample-to-sample difference (6.8e-3).
  - The second difference at the seam is below the 99th percentile around it.
  - The spectral distance across the seam is 2.4 dB.
  - The loop's first 2 s equal the continued generation to within 1e-7.
  - The bed part is periodic to a relative error of 2.5e-8. The noise layers use a 3 s equal-power crossfade into the film's own 37-40 s material.
  - Looped twice, the RMS per 0.5 s shows no dip or bump at the wrap.

## Delivery notes
- For a gapless loop on the web, decode `garden_loop.ogg` (or the WAV) into a Web Audio `AudioBuffer` and play it with `loop = true`. MP3 carries encoder padding: the file is 24.024 s, so an `<audio loop>` element will leave a tiny gap. Start the loop at the film's last sample, at the same gain.
- Stems (`stems/`, master gain applied, sum = the film): bed, pencil Foley, fx, ambience, garden, reverb returns.
- Rebuild with `src/prep.py` (HPSS of the decoded sources in `work/`), then `src/build.py` → `src/mix.py` → `src/verify.py`. `prep.py` must be rerun first, because the large intermediates were deleted. Decode the sources to `work/*.wav` with ffmpeg at 48 kHz float first.
