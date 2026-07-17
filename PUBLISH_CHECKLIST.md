# Publish Checklist

Manual steps to take this repo public on GitHub. Everything below is **human-in-the-loop by design** — nothing here was automated. Work top to bottom.

## 1. Consolidate branches onto master

The history is a straight line: `master` → `feat/weeks-3-4-reliability` → `feat/week-5-eval-substrate` → `chore/publish-prep` (each is an ancestor of the next, verified with `git merge-base --is-ancestor`). So consolidation is a pair of fast-forwards, no merge commits needed:

```bash
git checkout master
git merge --ff-only feat/week-5-eval-substrate   # brings weeks 3-4 + week 5 work
git merge --ff-only chore/publish-prep           # brings README, docs, LICENSE, this file
```

Then run `pytest` once on master to confirm (expected: 249 passed, 3 skipped, 21 deselected).

## 2. Decide on the 5 leftover untracked files

These exist in the working tree but were never committed. They were deliberately **left uncommitted** (see DECISIONS). Before publishing, either commit or delete each:

| File | What it is | Suggested call |
|---|---|---|
| `YTAgent_Prompt_Final.md` | The original build-spec prompt for the project | Your call — it's honest provenance for a build-along video, but reads as an AI prompt. Maybe keep it out of the public repo. |
| `wan2gp_api_and_gradio_docs.md` | Scraped Wan2GP API research notes | Probably don't publish (someone else's docs, scraped) |
| `scripts/_run_flask_only.py` | Ad-hoc Phase 8 launcher for the approval UI | Commit if you want it, harmless |
| `scripts/seed_approval_test.py` | Seeds fake data for manual UI testing | Commit if you want it, harmless |
| `.planning/phases/08-wan2gp-video-clip-integration/08-VERIFICATION.md` + `RESUME.md` | Phase 8 verification/resume notes | Commit — rest of `.planning/` is already tracked |

## 3. Clean up the 16 leftover worktree-agent branches (do NOT push them)

These are throwaway branches from parallel planning agents (Phases 1–6). Their commits are all ancestors of master's history or superseded doc edits — nothing unique worth keeping. Each has a worktree under `.claude/worktrees/` (now gitignored).

Remove worktrees first, then branches:

```bash
git worktree list                      # sanity check
git worktree remove .claude/worktrees/agent-a010d022   # repeat per worktree, or:
# for d in .claude/worktrees/agent-*; do git worktree remove "$d" --force; done

git branch -D worktree-agent-a010d022 worktree-agent-a064bfb4 worktree-agent-a21f1171 \
  worktree-agent-a240abdd worktree-agent-a2ec702e worktree-agent-a72ed205 \
  worktree-agent-a7c91078 worktree-agent-a82a4e21 worktree-agent-a98c3bfa \
  worktree-agent-aac18c74 worktree-agent-ab03dc55 worktree-agent-ab3a5bad \
  worktree-agent-abfe3cd2 worktree-agent-adecfb7b worktree-agent-aeb94608 \
  worktree-agent-af46e625
```

Also decide whether to delete the now-merged `feat/weeks-3-4-reliability`, `feat/week-5-eval-substrate`, and `chore/publish-prep` after step 1.

## 4. Final pre-push sanity check

```bash
git ls-files | grep -iE "\.env|secret|key|token|credential|\.pem"   # expect ONLY .env.example
pytest                                                               # expect green
```

(Already verified on 2026-07-16: only `.env.example` matches; filename + content history scans over all 208 commits found nothing secret-shaped; suite green.)

## 5. Create the GitHub repo and push

```bash
gh repo create ytagent --public --source . --push        # or create empty repo in UI, then:
# git remote add origin https://github.com/<you>/ytagent.git
# git push -u origin master
```

Push **only master** (don't `--all`).

- **Description:** `Autonomous local-LLM pipeline that researches, writes, produces, and packages YouTube Shorts — human approval gate before anything ships.`
- **Topics:** `python` `llm` `agents` `youtube` `automation` `local-llm` `lm-studio` `moviepy` `whisper` `text-to-speech` `sqlite` `video-generation`
- Set the repo public (if not created public), confirm README renders, confirm LICENSE is detected as MIT.

## 6. After publishing

- [ ] Record the demo GIF and replace the TODO in README's `## Demo` section.
- [ ] Pin the repo on your GitHub profile.

---

## DECISIONS

Conservative/ambiguous calls made during publish-prep (2026-07-16), logged so nothing is silent:

1. **Left the 5 untracked files uncommitted** (table in step 2). They predate this prep, weren't mine to commit, and two of them (`YTAgent_Prompt_Final.md`, `wan2gp_api_and_gradio_docs.md`) are questionable for a public repo. Human decides.
2. **Kept `data/bench/bench-20260513T044734Z.json` tracked** even though `data/` is gitignored. It's the Week 1 performance baseline that `scripts/bench.py` documents as the comparison anchor; it contains only timings/token counts, no secrets. Untracking it would change what the eval story references.
3. **Added `.claude/` to `.gitignore`.** It holds local editor settings and the 16 agent worktrees — machine-local state, not project content. `settings.local.json` was never tracked, so nothing was untracked by this.
4. **Branched `chore/publish-prep` from `feat/week-5-eval-substrate`** (the latest code), not master — the docs describe the week-5 codebase (eval substrate, judge, etc.), which master doesn't have yet. Step 1's fast-forwards resolve this.
5. **Left `docs/superpowers/` plans/specs tracked and public.** They're genuine design documents (Phase 9, Weeks 1/3-4/5) and support the "defensible out loud" goal.
6. **Did not delete any branches or worktrees** — hard constraint; documented them in step 3 instead.
7. **Ran tests with system Python 3.10** (`AppData/Local/Programs/Python/Python310`), which has all project deps installed; no in-repo venv exists. Result: 249 passed, 3 skipped (GPU/wan2gp integration), 21 deselected (eval marker), exit 0.
8. **`.env` exists locally but is gitignored and has never been committed** — verified by tracked-file grep and a history scan of all 208 commits (filenames + content patterns for common key formats).
9. **README states "not built yet" items plainly** (YouTube upload/OAuth, scheduler, analytics) per `.planning/PROJECT.md` Active requirements — a resume repo must not overclaim.
10. **Did not create a remote or push anything** — hard constraint; steps 5 are for the human.
