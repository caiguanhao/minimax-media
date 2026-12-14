# MiniMax Media Skill

Generate and edit images and generate videos with the [MiniMax H3 API](https://platform.minimaxi.com/), saving results locally. The repository works as a **Claude Code Agent Skill** and as a **standalone Python CLI** that any other AI agent or automation can call.

## Features

- Text-to-image with `MiniMax-H3-Image` and `MiniMax-H3-Image-Highspeed`
- Image editing with 1–16 reference images
- Text-to-video, first/last-frame image-to-video, and multimodal reference-to-video (image/video/audio)
- Asynchronous video tasks with polling, timeout recovery, and automatic download
- Local output naming, collision avoidance, and partial-failure reporting
- Per-task summary with token usage, media metadata, file sizes, elapsed time, and an estimated cost
- Automatic video container conversion to MP4 (ffmpeg; stream copy when possible)
- No third-party Python packages; standard library only
- API key from an environment variable or a 600-permission config file
- Optional, explicit-consent reuse of `ANTHROPIC_AUTH_TOKEN` when Claude Code is already using MiniMax's Anthropic endpoint

## Requirements

- Python 3.9+ (3.10+ recommended)
- A MiniMax API key (China or international platform)
- Optional: `ffmpeg` and `ffprobe` for non-MP4 video inputs
- macOS or Linux (Windows may work but is untested)

## Repository layout

```text
minimax-media/
├── SKILL.md                 # Claude Code skill instructions and hard rules
├── AGENTS.md                # Short entry point for other AI agents
├── README.md                # This file
├── references/
│   └── api.md               # Condensed MiniMax H3 API reference
└── scripts/
    └── minimax_media.py     # Standalone CLI, Python standard library only
```

## Install as a Claude Code skill

### User-level (available in all projects)

```bash
mkdir -p ~/.claude/skills
cp -R /path/to/minimax-media ~/.claude/skills/minimax-media
```

Or symlink it:

```bash
ln -s /path/to/minimax-media ~/.claude/skills/minimax-media
```

Start a new Claude Code session. The skill can be invoked naturally (for example, "generate an image of a red apple") or explicitly with `/minimax-media`.

### Project-level (available in one repository)

```bash
mkdir -p .claude/skills
cp -R /path/to/minimax-media .claude/skills/minimax-media
```

Claude Code resolves `${CLAUDE_SKILL_DIR}` to the installed skill directory. The bundled `allowed-tools` rule scopes Bash to the CLI without granting broad shell access.

## Prompt examples for Claude Code

After installing the skill, you can talk to Claude Code naturally or start with `/minimax-media`. Prompts may be in English or Chinese. You do not need to memorize CLI flags: state the model, count, aspect ratio, resolution, duration, reference files, and output preferences, and Claude maps them to the CLI. After each task, Claude reports the `[summary]` block: token usage, image/video metadata, file size, elapsed time, and an estimated cost.

The commands below use the repository-root form for readability. Inside Claude Code, the skill substitutes its own directory via `${CLAUDE_SKILL_DIR}`.

MiniMax's prompt formula is **Subject + Action + Environment + Camera + Lighting/Style + Constraints**. For camera movement, name the move, amplitude, and speed (for example, "slow push in", "static wide shot", "truck left + pan right"). One main camera move per short clip is easier to control. For reference inputs, state each asset's job: identity, motion, camera path, style, or soundtrack.

### 1. Text-to-image: batch, 16:9, 2K (official example)

**Say in Claude Code:**

> Use MiniMax to generate 4 images of an orange cat lying on a windowsill basking in the sun, warm afternoon light, film texture. Use 16:9 at 2K and save PNGs to the current directory.

**Claude runs:**

```bash
python3 -I scripts/minimax_media.py image \
  --prompt "An orange cat lying on a windowsill basking in the sun, warm afternoon light, film texture" \
  --n 4 --aspect-ratio 16:9 --area 2K --output-format png
```

For an exact pixel size, say "1536x1024". For exact poster text, say "disable prompt enhancement" (then provide a size or fixed aspect ratio).

### 2. Image editing with multiple references (official example)

**Say in Claude Code:**

> Edit `@cat.jpg` and `@shiba.jpg`: replace the cat in image 1 with the Shiba Inu in image 2, keep the background unchanged.

**Claude runs:**

```bash
python3 -I scripts/minimax_media.py edit \
  --prompt "Replace the cat in image 1 with the Shiba Inu in image 2, keep the background unchanged" \
  --image cat.jpg --image shiba.jpg
```

Local images are base64-encoded automatically. Up to 16 reference images are supported; public URLs and `mm_file://` references also work.

### 3. Text-to-video (official example)

**Say in Claude Code:**

> Generate a 5-second 768P 16:9 video with MiniMax-H3: a TikTok dancer dancing on a drone, doing flips and tricks, dynamic tracking shot, energetic lighting. Keep the audio.

**Claude runs:**

```bash
python3 -I scripts/minimax_media.py video \
  --prompt "A TikTok dancer is dancing on a drone, doing flips and tricks, dynamic tracking shot, energetic lighting" \
  --model MiniMax-H3 --resolution 768P --duration 5 --ratio 16:9
```

Say "silent" or "no audio" to add `--no-audio`. Say "add an AIGC watermark" to add `--watermark`.

### 4. First-frame image-to-video (official example)

**Say in Claude Code:**

> Animate [`@dancers.jpg`](https://github.com/user-attachments/assets/c173acb5-4ac3-495f-9c80-2697ab56360c) into a 6-second video: contemporary dance, the people in the picture are performing contemporary dance, the camera slowly pushes in.

**Claude runs:**

```bash
python3 -I scripts/minimax_media.py video \
  --prompt "Contemporary dance, the people in the picture are performing contemporary dance, the camera slowly pushes in" \
  --first-frame dancers.jpg --duration 6
```

First-frame mode follows the input image's aspect ratio; the CLI sends `ratio=adaptive`.

### 5. First and last frame: a girl grows up (official example)

**Say in Claude Code:**

> Morph [`@child.jpg`](https://github.com/user-attachments/assets/3ec07874-dab7-4cc4-942d-5e2a4bec117a) into [`@adult.jpg`](https://github.com/user-attachments/assets/46b26453-8483-4d89-9d33-f7d73ab3f2cd) over 8 seconds: a little girl grows up, locked-off camera, soft natural light.

**Claude runs:**

```bash
python3 -I scripts/minimax_media.py video \
  --prompt "A little girl grows up, locked-off camera, soft natural light" \
  --first-frame child.jpg --last-frame adult.jpg --duration 8
```

### 6. Reference-to-video: street dance (official example)

**Say in Claude Code:**

> Use [`@person1.png`](https://github.com/user-attachments/assets/9be4cb7b-ec62-44ae-a2bb-161631dbc22c) and [`@person2.png`](https://github.com/user-attachments/assets/cee35198-6f38-4fcc-8245-2df8f4dcb991) as the character references and [`@dance.mp4`](https://github.com/user-attachments/assets/6a46c819-02b3-41c0-b3f2-f004a69d27e4) as the motion reference. Generate an 8-second 2K 16:9 video: the character performs street dance, following the motion in reference video 1.

**Claude runs:**

```bash
python3 -I scripts/minimax_media.py video \
  --prompt "The character performs street dance, following the motion in reference video 1; character appearance follows reference images 1 and 2" \
  --reference-image person1.png --reference-image person2.png \
  --reference-video dance.mp4 \
  --model MiniMax-H3 --resolution 2K --ratio 16:9 --duration 8
```

Reference roles cannot be mixed with first/last-frame roles.

### 7. Product reference + camera move + soundtrack

**Say in Claude Code:**

> Image 1 is the product, video 1 provides the camera move, audio 1 is the soundtrack. Generate a 6-second 768P clip; preserve the product's shape, material, and logo.

**Claude runs:**

```bash
python3 -I scripts/minimax_media.py video \
  --prompt "Image 1 is the product; preserve its shape, material, and logo. Use video 1 only for the camera path and pacing. Audio 1 is the soundtrack." \
  --reference-image product.png --reference-video camera.mp4 --reference-audio track.mp3 \
  --resolution 768P --duration 6
```

### 8. Best-quality video with MiniMax-H3-Max

**Say in Claude Code:**

> Use MiniMax-H3-Max with quality prompt expansion to generate an 8-second 768P video of a paper boat drifting across a pond, slow tracking shot, misty morning.

**Claude runs:**

```bash
python3 -I scripts/minimax_media.py video \
  --prompt "A paper boat drifting across a pond, slow tracking shot, misty morning" \
  --model MiniMax-H3-Max --prompt-expansion quality \
  --resolution 768P --duration 8
```

`--prompt-expansion` is available only on MiniMax-H3-Max. H3-Max durations are 5–15 seconds.

### 9. Cheap drafts before the final render

**Say in Claude Code:**

> Give me a cheap draft first: one MiniMax-H3-Image-Highspeed image at 1K, then a final MiniMax-H3-Image at 2K once I approve. For video, use MiniMax-H3-Lite at 480P for a 4-second draft.

**Claude runs:**

```bash
python3 -I scripts/minimax_media.py image \
  --model MiniMax-H3-Image-Highspeed --area 1K \
  --prompt "a red apple on a white background"

python3 -I scripts/minimax_media.py image \
  --model MiniMax-H3-Image --area 2K \
  --prompt "a red apple on a white background"

python3 -I scripts/minimax_media.py video \
  --model MiniMax-H3-Lite --resolution 480P --duration 4 --ratio 16:9 \
  --prompt "a corgi surfing at sunrise"
```

### 10. Long video task: start now, download later

**Say in Claude Code:**

> Start the video task now, give me the task ID, and download it when it finishes.

**Claude runs:**

```bash
python3 -I scripts/minimax_media.py video \
  --prompt "a corgi surfing at sunrise" --no-wait --json
python3 -I scripts/minimax_media.py status <task_id> --wait --download --out-dir "$PWD"
```

Tasks are retained for 7 days. If a polling command times out, run `status` again.

### 11. Dry-run before spending credits

**Say in Claude Code:**

> Dry-run this reference-to-video request first and show me the payload; do not call the API.

**Claude runs:**

```bash
python3 -I scripts/minimax_media.py video \
  --prompt "the character performs street dance, following the motion in reference video 1" \
  --reference-video input.mp4 --dry-run
```

Base64 data is redacted in the dry-run output. Local `.mov` and other common video containers are converted to MP4 for API compatibility before the request is printed.

### What the skill will not do

- "Remove the background from this video" → Claude explains that MiniMax H3 generates new media and cannot produce an exact matte; it offers a reference-to-video approximation or a dedicated local matting tool.
- "Crop this image to 1:1 before generating" → Claude uses `--aspect-ratio 1:1` and passes the original image; it does not crop the source.
- "Trim this video to 5 seconds" or "add subtitles" → Claude asks you to prepare the source first; it does not edit video content.

These examples are adapted from MiniMax's official H3 documentation and prompt guidance:

- <https://platform.minimaxi.com/docs/guides/image-generation>
- <https://platform.minimaxi.com/docs/guides/video-generation>
- <https://platform.minimaxi.com/docs/guides/video-prompt>

## Use with other AI agents

The skill is self-contained. No MCP server, plugin runtime, or network service is required. Any agent that can run a shell command can use the CLI, and any agent that reads instruction files can be pointed at `SKILL.md` or `AGENTS.md`.

| File | What it is |
|---|---|
| `SKILL.md` | Full workflow, constraints, model matrix, and invocation rules. Provider-neutral; only the frontmatter is Claude Code-specific. |
| `AGENTS.md` | Short entry point with the non-negotiable rules and quick commands. |
| `scripts/minimax_media.py` | The standalone CLI. Standard library only; run with `python3 -I`. |

Run the CLI from the repository root, or use an absolute path to `scripts/minimax_media.py`.

### Tool-specific setup

Keep the repository (clone, copy, or symlink) somewhere permanent, then wire it up:

| Tool | Instruction file it reads | Setup |
|---|---|---|
| Claude Code | `SKILL.md` | Install as a skill (see above), or keep the repository in the project and point the agent at `SKILL.md`. |
| Codex CLI | `AGENTS.md` | Open the repository as the working directory; a root `AGENTS.md` is picked up automatically. For every project, copy it to `~/.codex/AGENTS.md`. |
| Cursor | `AGENTS.md` | Keep `AGENTS.md` at the project root; nested copies apply to their subtrees. Alternatively add a `.cursor/rules/*.mdc` rule that points to `SKILL.md`. |
| Windsurf | `AGENTS.md` | Keep `AGENTS.md` at the workspace root; root-level files are always active. |
| Gemini CLI | `GEMINI.md` | Add `@./AGENTS.md` to `GEMINI.md`, or add `AGENTS.md` to `context.fileName` in `.gemini/settings.json`. |
| GitHub Copilot | `.github/copilot-instructions.md` | Add a pointer line: "For MiniMax image/video generation, read `AGENTS.md` and `SKILL.md`." |
| Cline | `.clinerules` | Add the same pointer line. |
| Any other agent | System prompt, tool description, or rules file | Include `SKILL.md` (more context) or `AGENTS.md` (shorter) and expose the CLI as a shell command. |

For a one-line pointer, this is enough:

```text
For MiniMax image/video generation, read AGENTS.md and SKILL.md in /path/to/minimax-media,
then run python3 -I /path/to/minimax-media/scripts/minimax_media.py.
```

### Register the CLI as a tool

Frameworks that register shell tools do not need to read the Markdown files; give them one allowlisted command:

```text
python3 -I /absolute/path/to/minimax-media/scripts/minimax_media.py <image|edit|video|status|config|set-key> [options]
```

Points to respect when wrapping it:

- **Allowlist only this command.** Do not give the agent an unrestricted shell.
- **Output contract.** stdout contains one saved absolute path per line, or a JSON object with `--json`. Progress, warnings, partial failures, and the `[summary]` statistics block go to stderr.
- **Exit code 3 from `config`** means no API key is configured; `--dry-run` needs no key and makes no billed call.
- **Timeouts.** Allow up to 600 seconds for `image` and `edit`. `video` returns quickly; for long jobs use `--no-wait`, then poll with `status <task_id> --wait --download`.

Minimal Python integration:

```python
import json
import subprocess

CLI = "/absolute/path/to/minimax-media/scripts/minimax_media.py"
completed = subprocess.run(
    ["python3", "-I", CLI, "image",
     "--prompt", "a red apple on a white background", "--json"],
    capture_output=True, text=True, timeout=600, check=True,
)
result = json.loads(completed.stdout)
paths = [entry["path"] for entry in result["saved"]]
print(paths)
print(completed.stderr, end="")  # progress and [summary]
```

### API key

The key is shared by every agent. Configure it once with `set-key` or `MINIMAX_API_KEY`; the config file lives at `~/.claude/minimax/.env` (mode 600) even when the caller is not Claude Code. See [Configure the API key](#configure-the-api-key).

## Configure the API key

### Interactive setup

```bash
python3 -I scripts/minimax_media.py set-key
```

This prompts with hidden input and writes `~/.claude/minimax/.env` with mode `600`. The key is never echoed.

### Environment variables

```bash
export MINIMAX_API_KEY="your-api-key"
export MINIMAX_BASE_URL="https://api.minimax.io"   # optional; default is China
```

Key precedence: `MINIMAX_API_KEY` environment variable > key in the config file.

### Custom config file

Pass `--config-file /path/to/.env` to every command.

### Regions

- China (default): `https://api.minimax.cn`
- International: `https://api.minimax.io`

Use `--base-url io` or `--base-url cn` for a single call, or persist the choice:

```bash
python3 -I scripts/minimax_media.py set-key --base-url io
```

### Claude Code already using MiniMax's Anthropic endpoint

If `ANTHROPIC_BASE_URL` points to a MiniMax host (for example `https://api.minimax.cn/anthropic`) and `ANTHROPIC_AUTH_TOKEN` is set, `config --json` reports `anthropic_is_minimax` and `anthropic_token_available`.

After the user explicitly agrees, copy the token value into the MiniMax config:

```bash
python3 -I scripts/minimax_media.py set-key --use-anthropic-token
```

This writes `ANTHROPIC_AUTH_TOKEN` as `MINIMAX_API_KEY` in `~/.claude/minimax/.env` (mode 600) and derives the API base URL from `ANTHROPIC_BASE_URL` (or `--base-url`). The token is read directly and never printed. After setup, the CLI no longer needs `ANTHROPIC_AUTH_TOKEN` at runtime.

Remove a copied key:

```bash
python3 -I scripts/minimax_media.py set-key --remove-anthropic-token
```

The removal command only deletes the configured key if it still matches the current `ANTHROPIC_AUTH_TOKEN`; otherwise it refuses rather than deleting a different key.

## CLI overview

| Command | Purpose |
|---|---|
| `image` | Text-to-image generation |
| `edit` | Generative image editing with reference images |
| `video` | Text-to-video, first/last-frame, or reference-to-video |
| `status TASK_ID` | Query or resume a video task; optionally download |
| `set-key` | Save a key, copy `ANTHROPIC_AUTH_TOKEN`, or remove a copied key |
| `config` | Show redacted configuration and capability detection |

Common options: `--base-url`, `--config-file`, `--json`, `--dry-run` (generation commands).

## Direct CLI examples

Use these commands when calling the CLI from a script or another agent. Claude Code users can use the natural-language examples above.

### Images

```bash
# Defaults: MiniMax-H3-Image, n=1, area=2K, jpeg, current directory
python3 -I scripts/minimax_media.py image --prompt "an orange cat sunbathing on a windowsill, film grain"

# Batch, aspect ratio, area, and format
python3 -I scripts/minimax_media.py image \
  --prompt "a red panda astronaut, studio lighting" \
  --n 4 --aspect-ratio 16:9 --area 2K --output-format png

# Explicit pixel size with prompt enhancement disabled
python3 -I scripts/minimax_media.py image \
  --prompt "exact poster text: SALE 50%" \
  --size 1536x1024 --no-prompt-enhance
```

### Image editing

```bash
python3 -I scripts/minimax_media.py edit \
  --prompt "replace the cat with a Shiba Inu; keep the background and lighting unchanged" \
  --image cat.jpg --image dog.png
```

Local image paths are base64-encoded automatically. Public URLs, `mm_file://` references, and `data:` URIs pass through unchanged. Up to 16 reference images are supported.

### Videos

```bash
# Text-to-video: MiniMax-H3, 768P, 5 s, 16:9, audio on
python3 -I scripts/minimax_media.py video \
  --prompt "a boy playing basketball by the sea, slow camera push-in, golden dusk light"

# First frame
python3 -I scripts/minimax_media.py video \
  --prompt "the camera slowly pushes in" \
  --first-frame first.png --duration 5

# First and last frames
python3 -I scripts/minimax_media.py video \
  --prompt "morph from day to night" \
  --first-frame day.png --last-frame night.png --duration 8

# Multimodal reference-to-video
python3 -I scripts/minimax_media.py video \
  --prompt "image 1 is the character, video 1 provides the camera move, audio 1 is the soundtrack" \
  --reference-image person.jpg --reference-image product.png \
  --reference-video motion.mp4 --reference-audio track.mp3 \
  --model MiniMax-H3 --resolution 2K --ratio 16:9 --duration 8
```

### Long-running video tasks

Video creation is fast, but polling can take minutes. The reliable pattern is:

```bash
python3 -I scripts/minimax_media.py video \
  --prompt "a corgi surfing at sunrise" --no-wait --json
python3 -I scripts/minimax_media.py status <task_id> --wait --download --out-dir "$PWD"
```

`status --wait` prints progress to stderr and the saved path to stdout. If a polling call times out, run the same command again; tasks are retained for 7 days.

### Validation without spending

```bash
python3 -I scripts/minimax_media.py image \
  --prompt "a red apple on a white background" --dry-run
python3 -I scripts/minimax_media.py video \
  --prompt "the character performs street dance, following the motion in reference video 1" \
  --reference-video input.mov --dry-run
```

`--dry-run` validates parameters, converts local inputs, and prints the request payload with base64 data redacted. It never calls the API.

### JSON output

Add `--json` to generation, status, and config commands. Saved file paths, request IDs, errors, usage, and a normalized `summary` object are returned in a structured response. The `summary` is also printed to stderr in human-readable form.

## Task statistics

Every completed image or video task reports:

- model, request ID or task ID, and status
- image count and pixel dimensions, or video resolution/aspect ratio/requested duration/actual file duration/fps/codecs
- usage: token counts, input/output seconds, and input image count
- saved file paths, bytes, human-readable size, and elapsed time
- estimated cost and currency when pricing is available

Example:

```text
[summary] video model=MiniMax-H3 task=... status=succeeded files=1 total=509.8 KB elapsed=136.2s
[summary] resolution=768P ratio=1:1 requested=4s actual=768x768 24fps 4.458s h264 audio=none
[summary] usage total_tokens=260392 total_seconds=8 input_seconds=4 output_seconds=4 ...
[summary] file=/path/video.mp4 (509.8 KB, 768x768, 4.458s)
[summary] cost=≈¥4.00 (estimated list price; verify in MiniMax console)
```

The `--json` response contains the same data under `summary`:

```json
{
  "summary": {
    "kind": "video",
    "model": "MiniMax-H3",
    "task_id": "...",
    "status": "succeeded",
    "elapsed_seconds": 136.2,
    "file_count": 1,
    "total_bytes": 522057,
    "total_human_size": "509.8 KB",
    "files": [
      {
        "path": "/path/video.mp4",
        "bytes": 522057,
        "human_size": "509.8 KB",
        "media": {
          "width": 768,
          "height": 768,
          "duration_seconds": 4.458,
          "fps": 24,
          "video_codec": "h264",
          "audio_codec": null
        }
      }
    ],
    "usage": {
      "total_tokens": 260392,
      "total_seconds": 8,
      "input_seconds": 4,
      "output_seconds": 4
    },
    "cost": {
      "estimated": true,
      "amount": 4.0,
      "currency": "CNY",
      "pricing_date": "2026-12",
      "note": "Estimate only; actual billing may differ. Verify in the MiniMax console."
    }
  }
}
```

### About the cost estimate

The MiniMax generation API does not return billing amounts. The CLI computes an estimate from official list prices effective **2026-12**:

- China (`api.minimax.cn`): CNY
- International (`api.minimax.io`): USD
- Images: token rates for text input, image input, and image output; the limited-time 4K promotion is applied when the delivered image is at least 16.6 million pixels
- Videos: per-second output and input-video rates, plus input-image charges after the free allowance (5 images for H3/Highspeed/Lite, 2 for H3-Max)

Estimates are for convenience only; actual charges may differ. Verify charges in the MiniMax console.

Official pricing pages:

- <https://platform.minimaxi.com/docs/pricing/overview>
- <https://platform.minimax.io/docs/pricing/overview>

If the base URL is a custom proxy or the model/resolution is not in the pricing table, `summary.cost.estimated` is `false` and `amount` is `null`.

## Models

### Images

| Model | Use when |
|---|---|
| `MiniMax-H3-Image` | Default; best quality |
| `MiniMax-H3-Image-Highspeed` | Drafts, iterations, batches; same parameters |

### Videos

| Model | Resolution | Duration | Use when |
|---|---|---|---|
| `MiniMax-H3` | 768P / 2K | 4–15 s | Default; only model with 2K |
| `MiniMax-H3-Highspeed` | 480P / 768P | 4–15 s | Fast drafts |
| `MiniMax-H3-Lite` | 480P / 768P | 4–15 s | Cheapest; reference mode needs a concrete ratio |
| `MiniMax-H3-Max` | 480P / 768P | 5–15 s | Best quality; supports `--prompt-expansion` |

On the China endpoint `MiniMax-H3` does not accept 480P; the international endpoint does. First/last-frame roles cannot be mixed with reference roles.

## Video input compatibility

Local **MP4** is the reliable input format. The CLI accepts MP4 with H.264/H.265 video and AAC/MP3 audio unchanged.

It also converts these common containers to MP4 automatically using the system `ffmpeg`:

`.mov`, `.m4v`, `.avi`, `.mkv`, `.webm`, `.wmv`, `.asf`, `.flv`, `.ts`, `.mts`, `.m2ts`, `.3gp`, `.mpg`, `.mpeg`, `.ogv`, `.gif`, `.rmvb`, `.rm`, `.vob`

Conversion strategy:

1. Stream copy (`-c copy`) when the codecs are already MP4-compatible. No re-encode.
2. Otherwise transcode to H.264/AAC. The CLI prints an explicit "re-encodes the video" warning to stderr.

Files in other containers must be converted to MP4 by the user first; the CLI refuses and prints that instruction. If `ffmpeg`/`ffprobe` are unavailable, non-MP4 inputs are rejected.

This container/codec conversion is the **only** local transformation the skill performs.

## Scope and input integrity

This skill generates new media through MiniMax H3. It does **not** edit an existing video frame by frame, remove or replace a video background, perform matting/segmentation, or produce exact alpha cutouts.

Pass the user's original media to the API. Do not "prepare" it by editing content. Forbidden preprocessing includes:

- background removal, matting, segmentation, or alpha cutouts;
- cropping, resizing, rotating, stabilizing, denoising, sharpening, color grading, filters, frame extraction/interpolation, or fps changes;
- trimming, stitching, concatenation, speed changes, or subtitle/watermark burn-in;
- object/face removal, face swap, inpainting/outpainting, or any other AI edit.

If a request needs one of these, explain that MiniMax generates new media and offer either:

1. A clearly approximate `video --reference-video` generation with cost confirmation and caveats about identity, framing, and background.
2. A dedicated matting/editing tool outside this skill.

Do not install packages, download models, or build a local editing pipeline to work around the limitation.

Examples:

- "Remove the background from this video" → not supported as an exact edit.
- "Crop this image to 1:1" → use `--aspect-ratio 1:1` on generation/edit; do not crop the source.
- "Add subtitles/watermark to this video" → not supported; do not pre-burn it.
- "Trim this video to 5 seconds" → not supported; ask the user to trim it first.
- "Remove the background from this image" → `edit` can generatively change the background; exact alpha cutout is not supported.

## Troubleshooting

| Symptom | Action |
|---|---|
| `401` | Key and region likely do not match. Try `--base-url io` or `--base-url cn`. |
| `402` | Insufficient balance or quota. |
| `422` | Input or output rejected, often by content safety. |
| `429` | Rate limited; retry later. |
| `.mov` rejected by the API | The CLI now converts to MP4 automatically; ensure `ffmpeg` is installed. |
| Video polling timed out | Run `status <task_id> --wait --download` again. Tasks are retained for 7 days. |
| Image request timed out | Do not blindly retry; the API is non-idempotent and the first request may already be billed. |
| `config` exits with code 3 | No key is configured. Run `set-key` or set `MINIMAX_API_KEY`. |

## Development

- The CLI is a single standard-library Python file. Run it with `python3 -I` to avoid site-package and cwd imports.
- `python3 -I scripts/minimax_media.py --help` lists all commands.
- `--dry-run` exercises validation and payload construction without network calls or billing.
- For Claude Code skill validation, the optional `quick_validate.py` from the official `skill-creator` plugin accepts this directory.

## Security notes

- Config files are written atomically with mode `600`; the parent directory is set to `700`.
- The key is never printed, logged, or included in request errors.
- `ANTHROPIC_AUTH_TOKEN` is copied only after explicit user consent, and only when `ANTHROPIC_BASE_URL` is a MiniMax host.
- `set-key --remove-anthropic-token` refuses to delete a key that no longer matches the current environment token.
- API calls are billed by MiniMax. Use `--dry-run` before expensive multimodal or batch requests.
