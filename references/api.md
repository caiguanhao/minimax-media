# MiniMax H3 API Reference (condensed)

## Base URLs and auth

| Region | Base URL |
|---|---|
| China | `https://api.minimax.cn` |
| International | `https://api.minimax.io` |

All requests use:

```http
Authorization: Bearer <API_KEY>
Content-Type: application/json
```

No `GroupId` is required for these endpoints.

## Image generation

`POST {base}/v1/images/generations` — synchronous, server may wait up to ~600 s.

Request fields:

| Field | Type | Notes |
|---|---|---|
| `model` | string | `MiniMax-H3-Image`, `MiniMax-H3-Image-Highspeed` |
| `prompt` | string | required, up to 32,000 chars |
| `n` | integer | 1–10, default 1 |
| `size` | string | `auto` or `WxH`; area 655,360–20,000,000 px, ratio 1:3–3:1; cannot combine with `aspect_ratio`/`area` |
| `aspect_ratio` | string | `auto` or `X:Y` (1–300 each side, ratio 1:3–3:1); only when `size` absent/auto |
| `area` | string | `1K`, `2K`, `4K`; default `4K`; only when `size` absent/auto |
| `output_format` | string | `jpeg` (default), `jpg`, `png`, `webp` |
| `output_compression` | integer | 0–100, default 95; jpeg/webp only |
| `response_format` | string | `url` (default, 24 h) or `b64_json` |
| `disable_prompt_enhanced` | boolean | default false; when true, supply `size` or a fixed `aspect_ratio` |
| `aigc_watermark` | boolean | default false |

Response:

```json
{
  "created": 1792308678,
  "data": [
    {"url": "https://...", "size": "2720x1536", "revised_prompt": "..."},
    {"error": {"code": "1027", "message": "output image failed content safety check"}}
  ],
  "output_format": "jpeg",
  "usage": {"generated_images": 1, "total_tokens": 7254},
  "request_id": "..."
}
```

Partial failures still return HTTP 200; only successful images are billed. All-fail returns 422 (safety), 402 (balance), or 500. Image requests are **not idempotent** — do not retry automatically.

## Image editing

`POST {base}/v1/images/edits` — same auth.

Fields: `model`, `prompt`, `images` (1–16 `{"image_url": "..."}`), `n`, `size`/`aspect_ratio`/`area`, `response_format`, `output_format`, `stream`.

Each `image_url` may be a public URL, `mm_file://{file_id}`, or a base64 data URI (`data:image/<format>;base64,...`). Body ≤ 64 MiB; each image 128–8192 px, long:short ≤ 4:1.

## Video generation

### Create task

`POST {base}/v2/video_generation`

```json
{
  "model": "MiniMax-H3",
  "content": [
    {"type": "text", "text": "A corgi surfing at sunrise"}
  ],
  "resolution": "768P",
  "duration": 5,
  "ratio": "16:9",
  "generate_audio": true,
  "aigc_watermark": false
}
```

Response:

```json
{"task_id": "424010985738629"}
```

Fields:

| Field | Notes |
|---|---|
| `model` | `MiniMax-H3`, `MiniMax-H3-Highspeed`, `MiniMax-H3-Lite`, `MiniMax-H3-Max` |
| `content` | required; at least one non-empty `text` item (≤7,000 chars) |
| `resolution` | required: `480P`, `768P`, `2K` |
| `duration` | required integer 4–15; Max 5–15 |
| `ratio` | `adaptive`, `21:9`, `16:9`, `4:3`, `1:1`, `3:4`, `9:16` |
| `generate_audio` | default true; false = silent |
| `extra` | Max only: `{"prompt_expansion_mode": "disabled"\|"balanced"\|"quality"}` |
| `aigc_watermark` | default false |
| `callback_url` | optional; CLI does not use |
| `response_format` | `task` (default) or `flat` |

Content item roles:

| Role | Item type |
|---|---|
| `first_frame` | `image_url` |
| `last_frame` | `image_url` |
| `reference_image` | `image_url` |
| `reference_video` | `video_url` |
| `reference_audio` | `audio_url` |

First/last-frame roles cannot be mixed with reference roles. `content` URLs may be public URLs, `mm_file://{file_id}`, or base64 data URIs.

Ratio rules:

- Text-to-video: concrete ratio required (not `adaptive`).
- First/last-frame image-to-video: always `adaptive` (other values ignored).
- Reference-to-video: defaults to `adaptive`; `MiniMax-H3-Lite` requires a concrete ratio.

Model matrix (China; international `MiniMax-H3` additionally supports `480P`):

| Model | Resolution | Duration |
|---|---|---|
| `MiniMax-H3` | `768P`, `2K` | 4–15 s |
| `MiniMax-H3-Highspeed` | `480P`, `768P` | 4–15 s |
| `MiniMax-H3-Lite` | `480P`, `768P` | 4–15 s |
| `MiniMax-H3-Max` | `480P`, `768P` | 5–15 s |

Input limits: request ≤64 MB; images ≤30 MB each (1 first + 1 last + up to 9 reference); videos MP4/MOV ≤50 MB each, up to 3, total ≤15 s; audio WAV/MP3 ≤15 MB each, up to 3, total ≤15 s.

### Query task

`GET {base}/v2/query/video_generation/{task_id}`

```json
{
  "task": {
    "id": "424010985738629",
    "model": "MiniMax-H3",
    "status": "succeeded",
    "content": {"url": "https://cdn.example.com/output.mp4"},
    "resolution": "768P",
    "duration": 5,
    "ratio": "16:9",
    "usage": {"total_seconds": 5, "total_tokens": 273890},
    "task_type": "generation",
    "modality": "video"
  }
}
```

Status values: `queued`, `running`, `succeeded`, `failed`, `cancelled`. Failed tasks include `error: {"code", "message"}`. Output URLs are time-limited; tasks are queryable for 7 days.

## Error shape

```json
{
  "type": "error",
  "error": {"type": "bad_request_error", "message": "...", "http_code": "400"},
  "request_id": "..."
}
```

| HTTP | Meaning |
|---|---|
| 400 | invalid parameters |
| 401 | authentication failure (often wrong region/key pair) |
| 402 | insufficient balance/quota |
| 422 | input/output rejected (content safety) |
| 429 | rate limited |
| 500 | server error |

Common per-image error codes: `1000` generation failure, `1001` timeout, `1008` insufficient balance, `1026` enhanced prompt rejected, `1027` image rejected by content safety.
