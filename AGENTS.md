# MiniMax Media — Agent Instructions

This repository is an AI-agent skill and standalone CLI for MiniMax H3 image and video generation.

## Start here

1. Read `SKILL.md` for the complete workflow, constraints, model matrix, and invocation rules.
2. Use `scripts/minimax_media.py`; it is standard-library Python and runs with `python3 -I`.
3. Configure a key with `python3 -I scripts/minimax_media.py set-key`, or set `MINIMAX_API_KEY`.

## Non-negotiable rules

- This tool **generates new media**. It does not edit an existing video frame by frame, remove a video background, or perform matting/segmentation.
- Do not pre-process source images or videos (crop, resize, denoise, color grade, extract frames, remove background, add subtitles/watermarks, etc.). The only allowed transformation is container/codec conversion to MP4 for API compatibility.
- Do not install packages or download models to work around these limits. Explain the limitation and offer a reference-to-video approximation or an external tool.
- Never print or echo API keys or `ANTHROPIC_AUTH_TOKEN`.
- After each completed task, report the `[summary]` statistics: token usage, media metadata, file sizes, elapsed time, and estimated cost. Cost is an estimate from MiniMax list prices; the API does not return billing amounts.

## Quick commands

```bash
python3 -I scripts/minimax_media.py config --json
python3 -I scripts/minimax_media.py image --prompt "a red apple on a white background"
python3 -I scripts/minimax_media.py edit --prompt "make it snowy" --image input.jpg
python3 -I scripts/minimax_media.py video --prompt "a corgi surfing at sunrise"
python3 -I scripts/minimax_media.py video --prompt "..." --no-wait --json
python3 -I scripts/minimax_media.py status <task_id> --wait --download
```

Saved files are printed as absolute paths on stdout; progress and warnings go to stderr. Default output directory is the current working directory.
