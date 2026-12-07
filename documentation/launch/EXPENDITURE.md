# Expenditure record

Authorised: one cloud GPU test of up to **$5** (directive of 7 December 2026). The further $35 of the $40 ceiling is
**not** authorised and nothing was spent from it.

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
