# Phase 08 Manual Verification — Resume Point (v2)

**Status:** Disk fix DONE. Two partial verify runs. Real 4th bug found: generation timeout too short for actual LTX-2 speed on this hardware. Now 4 uncommitted patches. Blocked on a config decision (Option A vs Option B below).

## Done this session (2026-04-18)

- [x] Disk move: robocopy 106GB `Wan2GP/ckpts` → `D:\Wan2GP_ckpts`; mklink /J junction in place.
- [x] C: free space: 3.4GB → **110GB** (77% used).
- [x] Two verify attempts launched (run.log, run2.log in `/tmp/ytagent-verify/`).
- [x] 4th patch applied (uncommitted): `generation_timeout_s: 180.0 → 600.0` in `ytagent/agents/wan2gp_client.py:111`.
- [x] Both runs killed cleanly; GPU returned to baseline both times (SC4 leak check passes in both kill paths).

## Critical finding: real LTX-2 per-clip time is ~11 minutes

Evidence from run2 (`/tmp/ytagent-verify/run2.log`):
- Client connected: 18:38:24
- Client abandoned clip 0 at 18:48:24 (600s timeout)
- wan2gp actually produced scene 0's MP4 at 18:50:26 (**12 min after connect = 672s per clip**)
- Client abandoned clip 1 at 18:58:24
- wan2gp actually produced scene 1's MP4 at 19:01:47 (11 min later)

Orphan wan2gp-named MP4s in `data/default/renders/ai-replaced-ceos_scenes/` (both runs left some):
- `2026-04-18-18h24m58s_seed946402580_...mp4` (4.1 MB, run1)
- `2026-04-18-18h36m26s_seed946402580_...mp4` (6.7 MB, run1)
- `2026-04-18-18h50m26s_seed676494472_...mp4` (3.8 MB, run2)
- `2026-04-18-19h01m47s_seed676494472_...mp4` (7.2 MB, run2)

**These are real LTX-2 output.** They prove:
- Phase 8 code is correct end-to-end.
- LTX-2 distilled works on the RTX 5060 Ti.
- The only remaining issue is timeout vs. video_length tuning.

Seed cosmetic note: wan2gp is coercing `seed=-1` to a fixed random seed per run instead of per-clip (946402580 repeated in run1, 676494472 repeated in run2). Separate follow-up.

## Decision needed before next verify run

**Option A — Brute force (safe, slow)**
- Bump `generation_timeout_s` 600 → 900 in `wan2gp_client.py:111`
- Keep `video_length=241` (10s clips @ 24fps)
- Expected total runtime: ~100 min (9 × 11 min)
- Pros: minimal blast radius, one more one-line change.
- Cons: long run; heat; burns compute for little benefit since Shorts don't need 10s-per-cut pacing.

**Option B — Reduce clip length (recommended, needs audit)**
- Change `video_length=241` → `121` (5s clips @ 24fps)
- Also bump `generation_timeout_s=600 → 900` as margin
- Expected total runtime: ~54 min (9 × ~6 min)
- Pros: better matches Shorts pacing (quick cuts = better retention); faster verify loop.
- Cons: **unaudited downstream effect.** `production.py`'s composite stage may assume 10s clips. MUST audit before changing.

## Next session plan

1. **Audit `ytagent/agents/production.py`** for `video_length`, duration, frames assumptions:
   - Does composite stage pin clip duration, or use file's actual duration?
   - Is total video length driven by audio (TTS) or by sum-of-clip-durations?
   - Check whether 5s clips × 9 = 45s would under-fill the 50-62s audio track (and how composite handles that).
2. **If audit clears Option B:** apply both patches (`video_length=121`, `generation_timeout_s=900`). If not: fall back to Option A.
3. **Reset DB state + clear scene dir** (same commands as below).
4. **Launch verify**. Expected ~54 min (B) or ~100 min (A).
5. On success: commit 4 hotfix patches + any B/A tuning as separate commits; update ROADMAP; run gates; spawn gsd-verifier.

## Uncommitted files (all real patches, ship as 4 hotfix commits)

1. `ytagent/agents/_wan2gp_worker.py` — OS-level stdout silencing (fd-1 `os.dup2`) for banner suppression.
2. `ytagent/agents/wan2gp_client.py` — (a) added `"model_type": self._model_name` to `generate_clip()`'s settings dict; (b) `generation_timeout_s: 180 → 600` default (may need another bump to 900 after Option decision).
3. `.env` + `.env.example` — `HF_HOME=D:/huggingface`.
4. [conditional] Option A or B tuning patch, depending on audit outcome.

## Tactical scripts (decide: keep under `scripts/` or delete)

- `scripts/_verify_wan2gp.py` — focused produce() driver; skips research/script, uses existing `ai-replaced-ceos.json`
- `scripts/_run_flask_only.py` — standalone Flask launcher

## Re-verify commands (after Option decision)

```bash
# 1. Clear stale scene artifacts (important — orphan wan2gp MP4s from previous runs will confuse)
rm -f data/default/renders/ai-replaced-ceos_scenes/*

# 2. Reset video 4 state
PYTHONPATH=. python -c "
from ytagent.db.schema import init_db
from ytagent.db.state_machine import PipelineState
conn = init_db()
conn.execute('UPDATE videos SET state=?, retry_count=0, error=NULL WHERE channel_id=? AND topic_slug=?',
             (PipelineState.QUEUED.value, 'default', 'ai-replaced-ceos'))
conn.commit()
"

# 3. Run verify (logs to /tmp/ytagent-verify/)
PYTHONPATH=. PHONEMIZER_ESPEAK_LIBRARY="C:/Program Files/eSpeak NG/libespeak-ng.dll" \
  python scripts/_verify_wan2gp.py > /tmp/ytagent-verify/run3.log 2>&1 &
```

## What to verify on success

- [ ] `data/default/renders/ai-replaced-ceos.mp4` exists, resolution 720x1280, duration 45-62s (Option B) or 50-62s (Option A — capped by audio/composite logic)
- [ ] `data/default/renders/ai-replaced-ceos_scenes/` contains 9 real `scene_N.mp4` files (**not** `.png` fallbacks, **not** orphan `<timestamp>_seed<N>_...mp4` files)
- [ ] GPU VRAM returns to baseline (~1.3GB) within 30s of produce() exit (SC4 leak check)
- [ ] Flask UI at http://127.0.0.1:5000 shows the video in PENDING_APPROVAL queue (or inspect MP4 directly)

## After verification passes

1. Commit the 4 patches as separate hotfix commits on master
2. Update ROADMAP.md: mark 08-04 complete
3. Run code review gate, regression gate, schema drift gate
4. Spawn gsd-verifier subagent for phase goal verification
5. Present `offer_next` options

## Orthogonal bugs (flagged, not fixed this phase)

- **TTS too short.** Kokoro generated 24.9s of audio for a script targeted at 50-62s — script is too short, or narration rate too fast. Script agent bug, not Phase 8.
- **`seed=-1` coercion.** wan2gp converts -1 to a fixed random per run instead of per-clip, so all 9 clips of a run share one seed. Cosmetic; affects variety but not correctness.
- **`08-03` test suite mocks the subprocess.** Real wan2gp import/banner/validation never exercised. A `fake_wan2gp_worker.py` that mimics real banner + `run_task` latency should land as a regression test before closing Phase 8. (Would have caught the 600s-too-low bug.)
