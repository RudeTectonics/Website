# Expenditure record

Authorised: up to **$10 in total** for GPU rendering (master production directive of 8 December 2026, including
the earlier test). Spent so far: **$1.70**. Additional paid services and subscriptions are not authorised; none was
used.

## Session 3: the PARALLAX opening film (8 December 2026)

No GPU and no paid service: the edit, grade, sound and website work ran on this environment's CPU. No Runway or other
generation credits were used. **Total to date unchanged: $1.70 of $10.**

## Session 2: master production pass (8 December 2026)

| Item | Detail | Cost |
|---|---|---|
| 1 GPU pod, `nur7ojmp3zvve0` | NVIDIA RTX 4090 (24 GB), Secure Cloud, $0.89/h (Community capacity was unavailable), 30 GB container disk, no volume | 85 min alive (upper bound $1.27) |
| Charged, from the balance difference ($9.53 → $8.30) | | **$1.24** |
| Work done | upload 952 MB; set-up; refinements and two sky looks; 17 previews; eight 4K finals (111–147 s each); two 8K far-field panoramas (141 s each); 144 café frames at 1920 × 1080 (1,251 s) | |
| Clean-up | pod deleted; `GET /v2/pods` returns an empty list; balance $8.30 | |

Earlier sessions: the $0.43 test of 7 December, and a further $0.03 settled afterwards. **Total to date: $1.70 of $10.**

## Session 1: the GPU test (7 December 2026)

## Account

- Provider: RunPod, prepaid. The owner deposited $10 themselves; nothing was charged from here.
- The API key is held by this environment's network proxy. It is not in the repository or any file in it.
- Balance before: $10.00. Balance after termination: **$9.57** ($9.5655, read from `GET /v2/billing/balance`).

## Itemised

| Item | Detail | Cost |
|---|---|---|
| 1 GPU pod, `cc139h85v5jgx5` | NVIDIA RTX PRO 4500 Blackwell (32 GB), Secure Cloud, $0.72/h, 20 GB container disk, no network volume | 38.7 min alive (upper bound $0.465) |
| Charged, from the balance difference | | **$0.43** |
| Software, assets, subscriptions | none bought. All assets are CC0 (see `ASSET_REGISTER.md`) | $0.00 |
| **Total** | | **$0.43 of the $5 authorised** |

## Clean-up (verified 7 December 2026)

- Pod deleted with `DELETE /v2/pods/{id}`. `GET /v2/pods` afterwards returns an empty list.
- No network volume or other paid storage was created: the pod used only its container disk, which is deleted with it.
  The API key does not have permission to list volumes (`volumes:read` is refused). **Please glance at Storage in
  the RunPod console once to confirm it is empty.**
- The pod had its own safety timer: it would have removed itself after 90 minutes whatever happened here.
- `*.proxy.runpod.net` was allowlisted in this environment's network settings for the test. It can be removed.

## What the GPU time bought

| Job | Renders | GPU time |
|---|---|---|
| Test A: benchmark | the arrival still at the CPU's exact settings (1600 × 900, 64 samples): 16.7 s render, 33 s total, against **211 s on the CPU** (4 vCPU). About 12.7 times faster | 0.5 min |
| Previews | 10 candidate cameras, 960 × 540, 128 samples, about 28 s each | 5 min |
| Look development | 2 skies (cloudy dusk and blue hour), 4 cameras each, 960 × 540 | 4 min |
| 4K finals | 6 frames at 3840 × 2160, 256 samples, adaptive sampling and OpenImageDenoise: 97–204 s each | 15 min |
| Upload, setup and idle between jobs | 735 MB scene upload, Blender install, sky pass | the rest |

At the same rate, one more 4K still costs about **$0.02–0.04** and the whole session about $0.43. A future 8K
panorama with the city, which the site needs (`LAUNCH_CHECKLIST.md`, issue 1), would be about 10–20 GPU minutes,
roughly **$0.15–0.30**. That is within the remaining $4.57 of the authorised test, but I have **not** started it
without your go-ahead.
