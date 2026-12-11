---
name: minimax-media
description: "Generate and edit images and generate new videos with the MiniMax H3 API through a bundled Python CLI, saving results into the current working directory. Use when the user asks to generate, draw, or create an image; edit or restyle an existing image; animate a picture; make a text-to-video, image-to-video (first/last frame), or reference-to-video clip from image/video/audio; or mentions MiniMax, MiniMax-H3, MiniMax-H3-Image, MiniMax-H3-Highspeed, MiniMax-H3-Lite, MiniMax-H3-Max, or Hailuo/海螺. Also use when the user gives a prompt and expects a local image or video file from MiniMax. This skill generates new media only: do not use it to remove or replace the background of an existing video, perform matting or segmentation, or edit videos frame by frame. Do not use for other providers unless the user asks for MiniMax."
allowed-tools: Read, Bash(python3 -I ${CLAUDE_SKILL_DIR}/scripts/minimax_media.py *), Bash(python3 -I scripts/minimax_media.py *)
---

# MiniMax Media (H3)

Generate images and videos with MiniMax H3 and save them locally. The bundled
CLI uses only the Python standard library; run it with `python3 -I`.

Resolve the skill directory in every Bash call. Claude Code provides
`CLAUDE_SKILL_DIR`; other agents should use the directory containing this
`SKILL.md`:

```bash
MM="python3 -I ${CLAUDE_SKILL_DIR}/scripts/minimax_media.py"
```

**Each Bash call runs in a fresh shell**, so define `MM` at the start of the
same command. Do not assume `$MM` survives between separate Bash calls. If
`CLAUDE_SKILL_DIR` is unavailable, substitute the absolute path to
`scripts/minimax_media.py` in this repository.

Results are written to the **current working directory** by default; `--out-dir`
overrides this. On success, stdout contains one absolute file path per line (or
JSON with `--json`); progress, warnings, and a `[summary]` statistics block go
to stderr.

## Scope and hard rules

This skill only calls the MiniMax H3 media-generation API. It **generates new
media**; it does not edit an existing video frame by frame.

Do **not** use this skill for:

- removing or replacing the background of an existing video (matting,
  segmentation, green screen, transparent edges);
- compositing, trimming, transcoding, or any frame-level video editing;
- face swap, object removal, or other post-processing of an existing video.

If the user asks for one of those, stop and explain that MiniMax H3 can only
generate new media; it cannot output an exact matte or preserve the original
video's pixels. Do **not** install Python packages, download models, or build a
local video-processing pipeline to work around this. Offer either:

1. A clearly-approximate `video --reference-video` generation using the source
   video as a reference (identity, motion, framing, and background are **not**
   guaranteed) — confirm the cost before calling.
2. A dedicated matting/editing tool outside this skill, if the user wants to set
   one up.

For images, the `edit` command does support generative edits (including
background changes), but the result is a newly generated image, not a pixel-
perfect cutout.

## Input integrity

Pass the user's original media to the API. Do not "prepare" it for the model by
editing its content. The only allowed local transformation is the container/
codec conversion described under **Video input compatibility**.

Never pre-process source images or videos with operations such as:

- background removal, matting, segmentation, or alpha cutouts;
- cropping, resizing, rotating, stabilizing, denoising, sharpening, color
  grading, filters, frame extraction/interpolation, or fps changes;
- trimming, stitching, concatenation, speed changes, or subtitle/watermark
  burn-in;
- object/face removal, face swap, inpainting/outpainting, or any other AI edit.

If the user asks for one of these, stop and explain that MiniMax generates new
media; it does not edit the source pixel by pixel. Offer a reference-to-video
approximation with clear caveats, or a dedicated tool outside this skill. Do not
install packages, download models, or build a local editing pipeline to work
around it.

For images, pass the original file to `edit`; use the API's generative editing
instead of cropping or background-removing locally. For videos, pass the
original file (or the compatibility-converted MP4) as `reference_video`.

Examples:

- "去除这个视频的背景" → not supported as an exact edit; offer a reference-to-video
  approximation or a local matting tool.
- "把这个图裁成 1:1" → use `--aspect-ratio 1:1` on generation/edit; do not crop
  the source.
- "给这个视频加字幕/水印" → not supported; do not pre-burn it into the source.
- "把这个视频剪成 5 秒" → not supported; ask the user to trim it first.
- "把这张图去背景" → `edit` can generatively change the background; pass the
  original image. Exact alpha cutout is not supported.

## First-time key setup

Check the config before generating anything:

```bash
$MM config --json
```

`config --json` exits with code 3 when no key is configured; that is expected.
If `has_key` is false, **do not ask the user to paste the key into the chat and
do not read the `.env` file**. Ask them to run this once in their own terminal:

```bash
$MM set-key
```

It accepts hidden input, writes `~/.claude/minimax/.env` with mode 600, and
never echoes the key. Alternatively the user can export `MINIMAX_API_KEY`.

### If Claude Code is using MiniMax's Anthropic endpoint

`config --json` also reports `anthropic_base_url`, `anthropic_is_minimax`,
`anthropic_token_available`, and `suggested_base_url`. If `has_key` is false
**and** both `anthropic_is_minimax` and `anthropic_token_available` are true,
ask the user (for example with AskUserQuestion) whether to save the existing
`ANTHROPIC_AUTH_TOKEN` as the MiniMax API key. A suitable question is:

> 检测到你正在使用 MiniMax 的 Anthropic 端点（`<anthropic_base_url>`）。是否把现有的 `ANTHROPIC_AUTH_TOKEN` 写入 MiniMax 配置文件，作为图片/视频 API 的 Key？写入后的文件权限为 600，Token 不会显示在输出中。

If the user agrees, run:

```bash
$MM set-key --use-anthropic-token
```

This copies the **value** of `ANTHROPIC_AUTH_TOKEN` into `MINIMAX_API_KEY` in
`~/.claude/minimax/.env` (mode 600) and persists the API base derived from
`ANTHROPIC_BASE_URL` (or `--base-url` if given), so the token and region stay
matched. After that the token is a normal config key and `ANTHROPIC_AUTH_TOKEN`
is no longer needed at runtime. The script reads the token directly and never
prints it.

Then run `config --json` again and confirm `has_key` is true and `key_source` is
`file`. If the user declines, use the normal `set-key` flow. Never print, echo,
or ask the user to paste `ANTHROPIC_AUTH_TOKEN` into the chat.

To remove the copied key later:

```bash
$MM set-key --remove-anthropic-token
```

It only removes the key if it still matches the current `ANTHROPIC_AUTH_TOKEN`;
otherwise it refuses rather than deleting a different key.

- Default endpoint: `https://api.minimax.cn` (China).
- International keys: persist with `set-key --base-url io`, or pass
  `--base-url io` per call.
- Key precedence: `MINIMAX_API_KEY` env > key in the config file (including a
  copied `ANTHROPIC_AUTH_TOKEN`).
- Base URL precedence: `--base-url` > `MINIMAX_BASE_URL` env > config file >
  origin derived from a MiniMax `ANTHROPIC_BASE_URL` > China default.

## Choose a model

Images (`--model`):

| Model | Use when |
|---|---|
| `MiniMax-H3-Image` | Default; best quality |
| `MiniMax-H3-Image-Highspeed` | Drafts, iterations, batches; same parameters |

Videos (`--model`):

| Model | Resolution | Duration | Use when |
|---|---|---|---|
| `MiniMax-H3` | 768P / 2K | 4–15 s | Default; only model with 2K |
| `MiniMax-H3-Highspeed` | 480P / 768P | 4–15 s | Fast drafts |
| `MiniMax-H3-Lite` | 480P / 768P | 4–15 s | Cheapest; reference mode needs a concrete ratio |
| `MiniMax-H3-Max` | 480P / 768P | 5–15 s | Best quality; supports `--prompt-expansion` |

On the China endpoint `MiniMax-H3` does not accept 480P; the international
endpoint does.

## Generate

Text-to-image (defaults: `MiniMax-H3-Image`, n=1, area=2K, jpeg, to cwd):

```bash
$MM image --prompt "一只橘猫趴在窗台晒太阳，午后暖光，胶片质感"
```

More image options:

```bash
$MM image --prompt "a red panda astronaut, studio lighting" \
  --n 4 --aspect-ratio 16:9 --area 2K --output-format png
$MM image --prompt "exact poster text: SALE 50%" --size 1536x1024 --no-prompt-enhance
```

`--size`, `--aspect-ratio`, and `--area` follow the API's mutual-exclusion
rules; do not force all three. Use `--dry-run` to validate before spending.

Edit an image (1–16 reference images; local files are base64-encoded
automatically; URLs pass through):

```bash
$MM edit --prompt "把猫换成柴犬，保持背景和光线不变" \
  --image cat.jpg --image dog.png
```

Text-to-video (defaults: `MiniMax-H3`, 768P, 5 s, 16:9, audio on):

```bash
$MM video --prompt "海边少年打篮球，镜头缓慢推进，傍晚金色光线"
```

First frame / first + last frame:

```bash
$MM video --prompt "the camera slowly pushes in" \
  --first-frame first.png --duration 5
$MM video --prompt "morph from day to night" \
  --first-frame day.png --last-frame night.png --duration 8
```

Reference-to-video (mix reference images, videos, and audio; cannot be combined
with first/last frames):

```bash
$MM video --prompt "图1是人物，视频1提供运镜，音频1是配乐" \
  --reference-image person.jpg --reference-image product.png \
  --reference-video motion.mp4 --reference-audio track.mp3 \
  --model MiniMax-H3 --resolution 2K --ratio 16:9 --duration 8
```

Reference-to-video is **generative, not an edit**: it creates a new clip and
does not guarantee the source video's identity, framing, or background. Do not
use it for background removal or exact compositing.

### Video input compatibility

The API is reliable for local **MP4** inputs (H.264/H.265 video + AAC/MP3
audio). Local files in common formats (`.mov`, `.m4v`, `.avi`, `.mkv`, `.webm`,
`.wmv`, `.flv`, `.ts`, `.mts`, `.m2ts`, `.3gp`, `.mpg`, `.mpeg`, `.ogv`,
`.gif`, `.rmvb`, `.rm`, `.vob`) are converted to MP4 automatically with the
system `ffmpeg`:

- stream copy is used when the codecs are already compatible (no re-encode);
- otherwise the CLI transcodes to H.264/AAC and says so in stderr — this is the
  only input transformation the skill performs.

Files in other containers must be converted to MP4 by the user first; the CLI
refuses and prints that instruction. If `ffmpeg`/`ffprobe` are unavailable,
non-MP4 inputs are rejected.

Max prompt expansion:

```bash
$MM video --model MiniMax-H3-Max --prompt "..." \
  --prompt-expansion quality --duration 8
```

Always run `--dry-run` first for complex multimodal requests that mix local
image/video/audio files.

## Long-running calls

The Bash tool defaults to a 120-second timeout. Image generation can take up to
about 600 seconds; set the Bash call's `timeout` to `600000` when calling
`image` or `edit`.

Video creation is fast but polling is not. The reliable pattern is:

```bash
$MM video --prompt "..." --no-wait --json
$MM status <task_id> --wait --download --out-dir "$PWD"
```

`status --wait` prints progress to stderr and the saved path to stdout. If a
`status` Bash call times out, run the same command again — the task is retained
for 7 days. Do **not** automatically retry a timed-out `image`/`edit` call or a
video-create call: image generation is non-idempotent and may already be billed.

## Task statistics and cost estimates

The CLI prints a `[summary]` block to stderr after every completed image or
video task and includes the same object under `summary` in `--json`. Add
`--json` whenever you need to report precise stats, then summarize:

- model, `request_id` or `task_id`, and status;
- image count and pixel sizes, or video resolution/ratio/requested duration/
  actual file duration/fps/codecs;
- usage: token counts, input/output seconds, input image count;
- saved file paths and sizes (bytes + human-readable), plus elapsed time;
- estimated cost and currency when available.

Example:

```text
[summary] video model=MiniMax-H3 task=... status=succeeded files=1 total=509.8 KB elapsed=136.2s
[summary] resolution=768P ratio=1:1 requested=4s actual=768x768 24fps 4.458s h264 audio=none
[summary] usage total_tokens=260392 total_seconds=8 input_seconds=4 output_seconds=4 ...
[summary] file=/path/video.mp4 (509.8 KB, 768x768, 4.458s)
[summary] cost=≈¥4.00 (estimated list price; verify in MiniMax console)
```

Cost is an **estimate** computed from MiniMax's official list prices; the pricing
date is in `summary.cost.pricing_date`. The API itself does not return billing
amounts. Always tell the user the cost is an estimate and point them to the
MiniMax console for the actual charge. If `summary.cost.estimated` is false or
`amount` is null, say pricing is unavailable instead of inventing a number.

## After generation

- Call the **Read tool on every absolute image path** returned, so the user sees
  the image and you can verify it looks right.
- For videos, report the absolute path, file size, and the summary stats. Do not
  paste base64 or data URIs into the conversation.
- Ask before running `open <path>`.

## Prompt tips

- Images: subject, composition, style, lighting, color, and detail level.
- Edits: name exactly what changes and what must stay unchanged; describe each
  input image's role.
- Videos: describe motion and camera movement explicitly; prefer one continuous
  shot per request. Mention sound only when audio is enabled.
- Reference-to-video: refer to inputs by index and role, e.g. "image 1 is the
  character, video 1 supplies the camera move".
- Cost scales with `n`, area/resolution, and duration. Use `--area 1K` and
  `--model MiniMax-H3-Image-Highspeed` for drafts.

## Constraints and troubleshooting

- First/last-frame roles cannot be mixed with reference roles.
- Reference limits: images ≤9, videos ≤3, audio ≤3. First/last frame: one each.
- `MiniMax-H3-Lite` requires a concrete `--ratio` in reference mode.
- `--prompt-expansion` works only with `MiniMax-H3-Max`.
- Image requests: `n` 1–10; explicit `size` area 655,360–20,000,000 px and
  ratio 1:3–3:1.
- 401 usually means the key and region do not match. Try `--base-url io` (or
  `cn`).
- If the configured key was copied from `ANTHROPIC_AUTH_TOKEN` and requests
  return 401, that token may not be valid for the media API; ask the user to run
  `set-key` with a dedicated MiniMax key.
- 402 = insufficient balance/quota; 422 = content safety rejection; 429 = rate
  limited.
- Image URLs expire after 24 hours and video output URLs are time-limited; the
  CLI downloads immediately.
- Config is never printed. `config` only reports whether a key exists, its
  source, the base URL, and the config path.

See `references/api.md` for the full request/response schema, model matrix, and
error codes.
