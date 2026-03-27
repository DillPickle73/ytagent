# Phase 4: Audio & Video Production - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md -- this log preserves the alternatives considered.

**Date:** 2026-03-26
**Phase:** 04-audio-video-production
**Areas discussed:** Voice & TTS Configuration, Caption Styling, Visual Template System, Intro/Outro Branding

---

## Voice & TTS Configuration

### Q1: Voice character

| Option | Description | Selected |
|--------|-------------|----------|
| Deep authoritative male | Coffeezilla/Cold Fusion narrator tone. Commanding, serious. | ✓ |
| Calm analytical male | Measured, NPR-documentary feel. Less dramatic, more trust-building. | |
| Female narrator | Distinctive in finance/tech space. Stands out from the crowd. | |
| You decide | Claude picks best-fitting Kokoro voice | |

**User's choice:** Deep authoritative male
**Notes:** None

### Q2: Voice consistency

| Option | Description | Selected |
|--------|-------------|----------|
| One voice always | Builds brand recognition. Single signature voice. | ✓ |
| 2-3 voices rotating | Adds variety but risks inconsistency for new channel. | |
| You decide | | |

**User's choice:** One voice always
**Notes:** None

### Q3: Speaking pace

| Option | Description | Selected |
|--------|-------------|----------|
| Slightly fast, punchy | ~160-170 WPM. High energy, matches Shorts pacing. | ✓ |
| Measured, deliberate | ~140-150 WPM. More gravitas, lets words land. | |
| You decide | | |

**User's choice:** Slightly fast, punchy (~160-170 WPM)
**Notes:** None

---

## Caption Styling

### Q1: Caption animation style

| Option | Description | Selected |
|--------|-------------|----------|
| Word-by-word karaoke highlight | Each word lights up as spoken. TikTok/Shorts native feel. | ✓ |
| Phrase-at-a-time | Show 3-5 words at a time, swap. Cleaner, easier. | |
| Full sentence display | Entire sentence, no animation. Traditional subtitles. | |
| You decide | | |

**User's choice:** Word-by-word karaoke highlight
**Notes:** Requires Whisper's word-level timestamps

### Q2: Caption visual treatment

| Option | Description | Selected |
|--------|-------------|----------|
| Bold white with black stroke/shadow | Maximum readability on any background. Most common on successful Shorts. | ✓ |
| Colored highlight boxes | MrBeast-style colored background boxes per word. | |
| Yellow/accent color with drop shadow | Stands out more, adds brand color. | |
| You decide | | |

**User's choice:** Bold white with black stroke/shadow
**Notes:** None

### Q3: Keyword emphasis

| Option | Description | Selected |
|--------|-------------|----------|
| No emphasis -- uniform style | Every word looks the same. Simple to implement. | |
| Key words in accent color | Numbers, names, emotional words highlighted. | |
| You decide | Claude's discretion on whether to add keyword emphasis. | ✓ |

**User's choice:** You decide (Claude's discretion)
**Notes:** Can start simple and add emphasis if straightforward

### Q4: Caption positioning

| Option | Description | Selected |
|--------|-------------|----------|
| Center-bottom, above Shorts UI | ~60-70% down frame. Avoids like/comment/share buttons. | ✓ |
| True bottom third | ~80% down. Risks overlap with Shorts UI controls. | |
| You decide | | |

**User's choice:** Center-bottom, above Shorts UI
**Notes:** Avoids platform chrome overlay

---

## Visual Template System

### Q1: B-roll to template mapping

| Option | Description | Selected |
|--------|-------------|----------|
| Keyword matching | Parse B-roll text for keywords. Deterministic, debuggable, no API cost. | ✓ |
| Claude classification | Send B-roll to Claude per line. Smarter but adds cost/latency. | |
| Section-based defaults | Map by script section. Ignores B-roll text. | |
| You decide | | |

**User's choice:** Keyword matching
**Notes:** None

### Q2: Template count

| Option | Description | Selected |
|--------|-------------|----------|
| 3 core templates | Gradient text, Ken Burns, data viz. Minimum viable. | |
| 5-6 templates | Add kinetic typography and split-screen. More variety. | |
| You decide | Claude's discretion on count. | ✓ |

**User's choice:** You decide (Claude's discretion)
**Notes:** Must satisfy VIDP-06 (visual variety between consecutive videos)

### Q3: FLUX.1 still generation

| Option | Description | Selected |
|--------|-------------|----------|
| Auto-generate prompts from B-roll | Convert B-roll text to FLUX.1 prompts automatically. | ✓ |
| One hero image per video | Single still per video, Ken Burns across crops. | |
| Skip FLUX.1 in v1 | Pillow-only, true $0. | |
| You decide | | |

**User's choice:** Auto-generate prompts from B-roll directions
**Notes:** Leverages existing B-roll text from script JSON

### Q4: FLUX.1 fallback

| Option | Description | Selected |
|--------|-------------|----------|
| Pillow-generated abstract visuals | Gradient backgrounds with shapes and text. Follows auto-mock pattern. | ✓ |
| Skip Ken Burns scenes entirely | Fall back to gradient text template. Simpler but less variety. | |
| You decide | | |

**User's choice:** Pillow-generated abstract visuals
**Notes:** Maintains $0 dev mode, follows Phase 1 D-07 auto-mock pattern

---

## Intro/Outro Branding

### Q1: Intro style

| Option | Description | Selected |
|--------|-------------|----------|
| Channel name text animation | Fade/slide on dark/gradient background. Clean, minimal. | |
| Logo reveal | Animated logo. Requires pre-made logo asset. | |
| No visual intro -- audio-only | Signature sound, narration starts immediately. Maximizes content time. | ✓ |
| You decide | | |

**User's choice:** No visual intro -- audio-only brand cue
**Notes:** Maximizes content time in 60s window

### Q2: Outro style

| Option | Description | Selected |
|--------|-------------|----------|
| Text overlay CTA on final scene | CTA text over last visual. Uses script JSON cta_text. | ✓ |
| Dedicated outro card | Separate 3s screen with branding. Takes "dead" screen time. | |
| Hybrid overlay + branded card | 2s CTA on content + 1s end card. | |
| You decide | | |

**User's choice:** Text overlay CTA on final scene
**Notes:** Leverages existing cta_text field from script JSON

### Q3: Intro time reallocation

| Option | Description | Selected |
|--------|-------------|----------|
| Give 2s back to content | 57s content + 3s outro overlay. More hook runway. | ✓ |
| Keep 2s reserved | Maintain gap for audio cue over dark screen. | |
| You decide | | |

**User's choice:** Give 2s back to content
**Notes:** VIDP-03 still satisfied via audio brand cue

### Q4: Audio brand cue

| Option | Description | Selected |
|--------|-------------|----------|
| Signature sound effect | Short ~0.5s whoosh/chime/bass hit before narration. | ✓ |
| No audio cue | Narration starts immediately. Zero overhead. | |
| You decide | | |

**User's choice:** Signature sound effect (~0.5s)
**Notes:** Builds brand recognition subconsciously

### Q5: SFX source

| Option | Description | Selected |
|--------|-------------|----------|
| Ship default royalty-free SFX | Bundle .wav in ytagent/assets/. User-replaceable. | ✓ |
| Generate programmatically | Python-synthesized tone. Zero external deps but limited quality. | |
| Config path | User provides path in config.yaml. Skip if not set. | |
| You decide | | |

**User's choice:** Ship default royalty-free SFX
**Notes:** Works out of the box, user can swap with own file

---

## Claude's Discretion

- Exact Kokoro voice preset selection (within "deep authoritative male" constraint)
- Whether to implement keyword emphasis for captions (D-06)
- Number and variety of visual templates (must satisfy VIDP-06)
- Keyword-to-template mapping rule specifics
- FLUX.1 prompt generation approach
- Pillow fallback visual design details
- Audio/video validation thresholds

## Deferred Ideas

None -- discussion stayed within phase scope.
