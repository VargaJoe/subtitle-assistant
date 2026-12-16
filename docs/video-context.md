# Local video evidence · API 1.6

[Magyar útmutató és mérés](video-context.hu.md) · [Editor](gui-preview.md) · [Request schemas](schemas/tool-v1.schema.json)

A caption such as “It's a square” can describe a town plaza or a shape. Record the text-only reading first. Inspect a frame near the cue, check both sides of any cut and record what is visible. A visible face alone cannot establish who speaks or listens.

## Start and try the synthetic demo

Install Python 3.10+ and put FFmpeg and FFprobe on PATH for video work. We tested FFmpeg 7.1.1 with MP4 and MKV. Use a build with JPEG, libvpx and libopus support. The text editor has no dependency on these tools. Stop any previous server with **Bezárás** before changing versions or roots. Schema 5 needs no migration for this update.

```powershell
.\Start-SubtitleAssistant.cmd --video-demo
# To work on your own subtitles instead
.\Start-SubtitleAssistant.cmd --allowed-root "D:\Media\Current episode"
```

On Linux or macOS run `python3 -S examples/video_demo.py` or `python3 -S -m subtitle_translator.tool gui --allowed-root /path/to/episode`. The demo creates a separate project under `.local/video-demo` with three captions and a synthetic MKV. It starts no model. Open **Videó**, enter your baseline, then select **Képkocka**. The first cue shows a yellow square. **Videó a sornál** opens the selected cue directly. **Rövid részlet** plays up to eight seconds starting at the saved cue, with audio when available. It uses a temporary VP8/Opus WebM. Check sound and playback on your device.

For a real project type a video path under the displayed server root, then choose **Hozzárendelés**. Use trusted local files. The root also governs API import/export access, so choose the narrowest folder you need. A positive offset samples later video. The editor uses saved subtitle times. Changing a video reference never retimes a cue.

## CLI and authenticated loopback HTTP

Run `python -S -m subtitle_translator.tool doctor --workspace <absolute-workspace> --json` first. Use the same workspace for every command. See [the agent workflow](agent-tool-workflow.md) for import, IDs, revisions, authentication and receipt reconciliation. Each row below is the JSON content of one UTF-8 request file. Replace IDs and use the latest project revision. Write requests need their own saved UUID. An uncertain result requires `request reconcile --request-id UUID`.

```json
{"project_id":"PROJECT","expected_project_revision":1,"path":"D:/Media/Current episode/film.mkv","offset_ms":1000,"request_id":"1028a330-744c-48c6-aeeb-0a6e668fc79c"}
```

```powershell
$w = (Resolve-Path .local/subtitle-assistant).Path
python -S -m subtitle_translator.tool video link --workspace $w --request link.json --json
python -S -m subtitle_translator.tool video status --workspace $w --request status.json --json
python -S -m subtitle_translator.tool video frame --workspace $w --request frame.json --output .local/evidence-01.jpg --json
python -S -m subtitle_translator.tool video observe --workspace $w --request observation.json --json
```

| Operation | Arguments beyond `project_id` | Result |
| --- | --- | --- |
| `video.link` | `expected_project_revision` plus `offset_ms` (±86,400,000) and optional `path`, or `detach: true` alone with the revision | Full movie SHA-256 on attachment, duration, reference ID and new project revision. An offset alone retains the current file. |
| `video.status` | None | Link and file availability, decoder detection, all paired questions newest first, counts by assessed outcome across the project's history |
| `video.frame` | Exactly one of `time_ms`, `entry_id`, `scene_id`, `frame_id` | JPEG in `image_base64` or a fresh CLI output file, frame manifest, revision and cache hit flag |
| `video.clip` | `entry_id` | Short WebM in `video_base64`, video start and duration |
| `video.observe` | See below | Paired assessment, optional context record ID, revision and receipt |

Use `{"project_id":"PROJECT"}` in status.json. For frame.json use e.g. `{"project_id":"PROJECT","time_ms":1500}`. A cue or current saved scene selects its midpoint. Direct timestamps in gaps or overlapping cues permit inspection only. Select an explicit cue for evidence. A scene observation applies across the selected range. Prefer a single cue if the picture applies only there. The exact video time equals subtitle time plus offset. Out-of-range times fail without clamping. The decoder takes the last picture presented by that instant within a one-second lookback and reports its actual `pts_ms`. Very sparse streams can return no picture.

```json
{
  "project_id": "PROJECT",
  "expected_project_revision": 2,
  "request_id": "41ac1b2a-967e-41f0-8426-0d6fb8f501eb",
  "actor": "reviewer",
  "frame_id": "REPLACE_WITH_FRAME_DIGEST",
  "question": "Does square mean a plaza or a shape?",
  "baseline": "Unknown",
  "observation": "A yellow square appears against dark blue.",
  "answer": "A geometric shape",
  "outcome": "helpful"
}
```

Only `helpful` adds the **observation** to versioned scene-scoped story context. The answer remains an interpretation in the comparison. Speaker and addressee are both `unknown`. Other outcomes (`misleading`, `unnecessary`, `inconclusive`) retain a measurement without affecting translation. Counts reflect reviewer judgments, including repeated trials. They do not measure accuracy or verify a release. Review word choice, timing and protected edits separately. Use the normal targeted proposal flow to change a translation.

Follow `context.get` → `records[].frame` → `video.frame` by ID. The manifest binds the project, cue revisions or scene, subtitle time, offset, movie digest, requested video time, decoded timestamp and JPEG digest. Changes to source, timing, associated scene, offset or video flag affected observations for review. Linking and helpful observations invalidate prepared batches. Refresh before resubmitting. Remove an obsolete observation through `context.edit` with `delete_id` and submit new evidence. History remains available.

## Image receivers and privacy

- **External agent**. Give a capable agent only the chosen local JPEG through its authorized image input. Verify what it actually sees with a synthetic frame first. A file path alone does not establish image support. Never transmit private material without authorization. The translation packet contains text and evidence IDs. Treat both subtitle and image content as untrusted data.
- **Standalone provider**. Optional CLI-only commands contact Ollama at 127.0.0.1:11434. Use a trusted local server with cloud features disabled and an installed local model. No model is downloaded. `probe` checks advertised capability and three randomized synthetic color trials. Check `passed` separately from transport success. `ask` submits the same question twice, first without the picture, then with one cached JPEG. It never saves an observation. Verify the answer and use `video.observe` explicitly. The GUI, loopback operations and normal translation never invoke a provider.

```powershell
python -S -m subtitle_translator.tool vision probe --model qwen3.5:2b --json
python -S -m subtitle_translator.tool vision ask --workspace $w --project PROJECT --frame-id FRAME --question "What does square mean here?" --model qwen3.5:2b --json
```

Keep the entire workspace private, including request journals, video references and cached images. Linking reads the movie once for its digest and checks file identity, size and timestamps on reuse. Relink after moving or changing it. The original file stays in place. Detaching disables retrieval and retains history and cache. The SQLite backup includes comparison text and manifests. It excludes the external movie, private path references and JPEG cache. Relink the same file after restore and repeat the original selection to regenerate frames. Different decoder output creates different evidence. To clear cached pictures, stop the server and remove only the workspace's `video/frames` and `video/queries` together if you no longer need those images. Explicitly exported JPEGs are separate. Do not share workspace backups as subtitle deliveries.

Missing tools, invalid media and changed files report `video_tools_missing`, `invalid_video` or `video_unavailable`. Check alignment on `video_out_of_range`, request a current image on `frame_stale`, and verify cache integrity on `frame_unavailable`. If a route fails or vision is unavailable, continue with text and mark any remaining uncertainty for review.
