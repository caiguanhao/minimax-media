# MiniMax Media Skill

Generate and edit images and generate videos with the [MiniMax H3 API](https://platform.minimaxi.com/), saving results locally. The repository works as a **Claude Code Agent Skill** and as a **standalone Python CLI** that any other AI agent or automation can call.

## Features

- Text-to-image with `MiniMax-H3-Image` and `MiniMax-H3-Image-Highspeed`
- Image editing with 1–16 reference images
- Text-to-video, first/last-frame image-to-video, and multimodal reference-to-video (image/video/audio)
- Asynchronous video tasks with polling, timeout recovery, and automatic download
- Local output naming, collision avoidance, and partial-failure reporting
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

## Use with other AI agents

The skill is self-contained. No MCP server, plugin runtime, or network service is required.

- Point the agent at `SKILL.md` for full instructions and constraints.
- Point it at `AGENTS.md` for a short entry point.
- Or call the CLI directly from any language or automation:

```bash
python3 -I scripts/minimax_media.py image --prompt "a red apple on a white background"
```

Run these commands from the repository root, or use an absolute path to `scripts/minimax_media.py`.

The CLI prints saved absolute paths to **stdout**; progress, warnings, and partial failures go to **stderr**. This makes it easy to capture results programmatically.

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

## Examples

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
python3 -I scripts/minimax_media.py video --prompt "..." --no-wait --json
python3 -I scripts/minimax_media.py status <task_id> --wait --download --out-dir "$PWD"
```

`status --wait` prints progress to stderr and the saved path to stdout. If a polling call times out, run the same command again; tasks are retained for 7 days.

### Validation without spending

```bash
python3 -I scripts/minimax_media.py image --prompt "..." --dry-run
python3 -I scripts/minimax_media.py video --prompt "..." --reference-video input.mov --dry-run
```

`--dry-run` validates parameters, converts local inputs, and prints the request payload with base64 data redacted. It never calls the API.

### JSON output

Add `--json` to generation, status, and config commands. Saved file paths, request IDs, errors, and usage are returned in a structured object.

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
