# The architect and the café: production method evaluation

Status: **evaluation only. Nothing has been bought, generated, filmed or downloaded for these shots.** Choosing a
method needs your decision. Every paid option needs your explicit approval first.

Shots concerned: 01 (world beyond the glass), 02 (the architect), 03 (the table), 04 (hand macro), 06 (rhythm
inserts). Shots 05 and 07–12 are made in Blender from the master scene and do not depend on this choice.

## 1. What must stay true whatever the method

- **The page is always ours.** The drawing on the sketchbook is `tools/master/drawing.py`'s output from the master
  scene. Any footage of a hand drawing has its page replaced (planar tracking + compositing) so that Shot 05 is
  geometrically the entrance view. No generated or stock drawing may stand in for it.
- **The city beyond the glass is ours** (Cycles render of the master scene), so Shot 01 shows the real city.
- **The café light is nearly monochrome by lighting** (dark wood, stone, overcast-like interior key; warm sunset only
  outside). Not a black-and-white filter.
- **No real person's likeness without a signed release.** No invented credentials or identity for the architect.

## 2. Options

Prices were researched in December 2026 from the providers' pages where available, otherwise third-party summaries
(marked). They move often; re-check before any purchase.

### A. Generated video (Veo 3.1, Runway Gen-4.5 or similar)

- **Cost:** Veo 3.1 about $0.40/s (Standard, 1080p) or $0.10–0.12/s (Fast) through the Gemini API (third-party
  summaries of Google's price list); Runway about 12 credits/s for Gen-4.5 on plans from about $15/month for 625
  credits (third-party summaries). Shots 02, 04, 06 are about 15 s of screen time; at roughly 6 takes per usable
  shot, about 90–120 s generated → **about $10–50**.
- **Strengths:** cheapest way to test the look; fast iteration; no location or actor.
- **Weaknesses:** keeping the *same* elderly man, the same café and the same light across five shots is the
  hardest problem these models have; hands holding a pencil at macro distance are still a frequent failure; the
  drawing will be wrong and must be replaced. The output is a generated person: the site must not present him as a
  real architect.
- **Licence:** commercial use of output is governed by each provider's terms (Google's Gemini API terms and
  prohibited-use policy; Runway's terms of use) — **not yet read in full for this project; must be checked before
  use.** Veo output carries an invisible SynthID watermark.

### B. Licensed stock footage (Artgrid, Storyblocks; per-clip Shutterstock / Adobe Stock / Getty)

- **Cost:** subscriptions about $20–30/month (Artgrid 4K, Storyblocks unlimited, third-party summaries); single 4K
  clips about $199 (Shutterstock, Adobe Stock) to $499 (Getty). Realistic total **$30–600**.
- **Strengths:** real people, real light, licensed releases.
- **Weaknesses:** finding one shoot that contains an elderly architect sketching in a minimalist concrete café with
  frameless glazing, with enough coverage (profile, table, hand macro, inserts) is unlikely; mixing clips from
  different shoots breaks continuity. The page still has to be replaced.
- **Licence:** usually allows use in a website video but **forbids redistributing the source file** — so the clips
  must never be committed to the public repository (only the final edited film).

### C. A small filmed shoot (an actor, a real café or a dressed corner)

- **Cost:** not researched as a quote. A rough planning range for one half-day with one actor, a camera operator
  and a location fee is **$1,500–6,000** (assumption, to be replaced by real quotes).
- **Strengths:** the most convincing hand and face; full continuity; you direct it; the café can be shot to match the
  storyboard; model release signed.
- **Weaknesses:** cost, scheduling, a location that matches the design (or a set). The window view still has to be
  replaced with the Cycles city (shoot against a plain bright window, or track a screen).

### D. Digital human (MetaHuman, or a Blender character)

- **Cost:** MetaHuman is included in the Unreal Engine licence (free under $1M annual revenue); the official licence
  page now says MetaHumans may be used with any engine or creative software (the exact wording of the current Unreal
  EULA for rendering outside Unreal must be checked). GPU render time on a rented card: tens of dollars. The real
  cost is **skilled animation time** for a sketching hand and a believable elderly face in close-up.
- **Strengths:** perfect integration with the master scene (same renderer, same light, same café geometry), full
  control, no likeness issues.
- **Weaknesses:** the hand macro (Shot 04) and the face (Shot 02) are where digital humans most often fail; doing
  them well is weeks of specialist work, not something to promise from this environment. This environment has no
  GPU and no Unreal Engine.

## 3. Recommendation

1. **Build the café as a Cycles set** in the master scene (Shots 01, 03 and the rhythm inserts without the person):
   no cost beyond GPU time, fully consistent with the city.
2. **For the person: test generated video first, at small cost (≤ $15, with your approval)**, because it is the
   cheapest way to see whether the look and the continuity can hold. Composite our page and our window view into it.
3. If the test fails on continuity or hands, **choose between a small filmed shoot (C) and stock (B)** — C is the
   honest best result; B only if a matching shoot is found.
4. Keep the person mostly in silhouette and profile against the bright glass, the hand close and the face never
   in a long close-up: this is good cinematography for the concept and it reduces every method's risk.

## 4. What I need from you

- Which methods you are willing to consider (A, B, C, D).
- Approval (or not) of a capped generated-video test (≤ $15) and which provider account it would use. I cannot
  create accounts or spend money.
- Whether a real person (an actor, or someone you know) could be filmed, and whether you have a café in mind.

## Sources

- Veo 3.1 pricing: https://www.layer3labs.io/guides/veo-3-pricing ; https://magichour.ai/blog/veo-3-pricing ;
  https://dev.to/skilaai/google-just-made-ai-video-50-cheaper-openai-killed-sora-heres-the-new-pricing-math-1ag4
- Runway pricing: https://eesel.ai/blog/runway-ai-pricing ; https://magichour.ai/blog/runway-gen-45-pricing
- Stock footage: https://photutorial.com/artgrid-vs-storyblocks/ ; https://www.storyblocks.com/pricing ;
  https://www.documentarytube.com/blog/how-much-do-stock-video-sites-cost-for-content-creators-pricing-compared/
- MetaHuman licence: https://www.metahuman.com/license ; Unreal EULA change log: https://www.unrealengine.com/eula-change-log/unreal
