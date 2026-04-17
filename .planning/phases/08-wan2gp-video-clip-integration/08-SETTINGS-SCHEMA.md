# Phase 08 — wan2gp settings schema (VERIFIED)

Source: `C:\Users\antps\OneDrive\Desktop\Wan2GP\defaults\ltx2_distilled.json`
Verified on: 2026-04-16
WAN2GP_ROOT: `C:\Users\antps\OneDrive\Desktop\Wan2GP`

## Verbatim file contents

```json
{
    "model": {
        "name": "LTX-2 2.0 Distilled 19B",
        "architecture": "ltx2_19B",
        "description": "LTX-2 distilled checkpoint with faster generation.",
        "URLs": [
            "https://huggingface.co/DeepBeepMeep/LTX-2/resolve/main/ltx-2-19b-distilled_diffusion_model.safetensors",
            "https://huggingface.co/DeepBeepMeep/LTX-2/resolve/main/ltx-2-19b-distilled-fp8_diffusion_model.safetensors"
        ],
        "preload_URLs": "ltx2_19B",
        "ltx2_pipeline": "distilled"
    },
    "prompt": "A warm sunny backyard. The camera starts in a tight cinematic close-up of a woman and a man in their 30s, facing each other with serious expressions. The woman, emotional and dramatic, says softly, \"That's it... Dad's lost it. And we've lost Dad.\"The man exhales, slightly annoyed: \"Stop being so dramatic, Jess.\"A beat. He glances aside, then mutters defensively, \"He's just having fun.\"The camera slowly pans right, revealing the grandfather in the garden wearing enormous butterfly wings, waving his arms in the air like he's trying to take off.He shouts, \"Wheeeew!\" as he flaps his wings with full commitment.The woman covers her face, on the verge of tears. The tone is deadpan, absurd, and quietly tragic.",
    "num_inference_steps": 8,
    "video_length": 241
}
```

## Key-name mapping (ASSUMED → ACTUAL)

| ASSUMED (RESEARCH.md) | ACTUAL (defaults file) | Match? | Notes |
|-----------------------|------------------------|--------|-------|
| model                 | model (object)         | PARTIAL | Present as an object with `name`, `architecture`, `URLs`, `preload_URLs`, `ltx2_pipeline`. RESEARCH assumed a string literal `"ltx2_distilled"`. wan2gp likely resolves the architecture internally from `model.architecture` or `model.preload_URLs`. Passing a string "ltx2_distilled" to `submit_task()` is untested — defaults file semantics imply the full object is expected. |
| prompt                | prompt                 | YES    | Exact match. |
| resolution            | — (absent)             | N/A    | Not in defaults file. Likely handled by wan2gp internal default OR merged from UI/input resolution. `submit_task(settings)` may still accept it as an override — untested. |
| video_length          | video_length           | YES    | Exact match. Default is 241 frames. |
| num_inference_steps   | num_inference_steps    | YES    | Exact match. Default is 8 (distilled). |
| guidance_scale        | — (absent)             | N/A    | Not in defaults file. Uses wan2gp internal default. Overridable via `submit_task` — untested. |
| seed                  | — (absent)             | N/A    | Not in defaults file. Uses wan2gp internal default (random). Overridable via `submit_task` — untested. |
| negative_prompt       | — (absent)             | N/A    | Not in defaults file. Uses wan2gp internal default (empty). Overridable via `submit_task` — untested. |

## Finding

The defaults file is a **partial** preset — it only specifies non-default values. Keys absent from the file (`resolution`, `guidance_scale`, `seed`, `negative_prompt`) are merged with wan2gp's internal defaults at `submit_task` time. These keys are overridable by the caller but not required.

The one notable deviation from RESEARCH assumptions is `model`: it is an **object**, not a string literal. Any Wan2gpClient code that constructs a settings dict must either:
- (a) pass the full model object (copy from defaults), or
- (b) pass a loader hint like `"ltx2_distilled"` and let wan2gp's preset resolver expand it — behaviour unverified.

This correction should land in the revised 08-03 plan after the venv-compat decision (see `08-VENV-COMPAT.md`).

## Verdict for Wave 1

- [ ] All keys match — 08-03 can proceed with RESEARCH.md signature unchanged
- [x] N keys differ — see corrections table above; 08-03 Task 1 action MUST use the ACTUAL names and treat `model` as an object
- [ ] File missing — escalate for architectural decision

## Consequences for 08-03 (pending the venv-compat outcome)

Assuming the phase un-halts and 08-03 proceeds (in either in-process or subprocess form):
- `Wan2gpClient.generate_clip()` must build `settings["model"]` as the full object literal from this file (or accept the current in-memory preset name and rely on wan2gp's resolver)
- `resolution`, `guidance_scale`, `seed`, `negative_prompt` become **optional** `submit_task` overrides — client can expose them as constructor kwargs but omit them from the dict if None
