#!/usr/bin/env bash
# Rebuild every showcase artifact from a clean clone.
#
# Tool requirements:
#   - uv            (Python env; Python 3.11+ is fetched by uv if missing)
#   - vhs >= 0.10   https://github.com/charmbracelet/vhs  (needs ttyd + ffmpeg + a Chromium)
#   - ttyd          https://github.com/tsl0922/ttyd
#   - ffmpeg / ffprobe
#   - optional, live bench only: NVIDIA_NIM_API_KEY (free tier) and LIVE=1
#
# Fixed seeds: the bench uses seeds 0,1,2 (pairs shuffle + provider seed); the
# demo steps through a trace file, so the GIF/MP4/poster are deterministic.
#
#   bash showcase/make_showcase.sh          # replay assets (GIF, MP4, poster)
#   LIVE=1 bash showcase/make_showcase.sh   # also re-measure the bench live (<= 1,560 LLM calls, ~1.5 h)
set -euo pipefail
cd "$(dirname "$0")/.."

TRACE="${DEMO_TRACE:-fixtures/demo/01-transit-copilot.json}"
MODEL="${CONDORIUM_MODEL:-nvidia_nim/nvidia/nemotron-3.5-lightning-30b-a3b}"

for tool in uv vhs ttyd ffmpeg ffprobe; do
  command -v "$tool" >/dev/null || { echo "missing tool: $tool" >&2; exit 1; }
done

[ -x .venv/bin/python ] || uv venv -q -p 3.11 .venv
uv pip install -q --python .venv/bin/python -e ".[dev,showcase]"
export PATH="$PWD/.venv/bin:$PATH"

pytest -q
panel demo >/dev/null   # both bundled examples run offline

if [ "${LIVE:-0}" = "1" ]; then
  : "${NVIDIA_NIM_API_KEY:?LIVE=1 needs NVIDIA_NIM_API_KEY}"
  # paced under the NIM free-tier rate limit; hard stop at 1,560 calls
  CONDORIUM_MODEL="$MODEL" CONDORIUM_MAX_CALLS=1560 CONDORIUM_RPM=24 \
    panel bench --versus --n 3 --tone 1 --seeds 0,1,2 --resume \
    --out showcase/results/versus_results.json
fi

# The poster prints the benchmark headline from the per-decision results, which
# are not in the repository: without them the committed poster is kept.
if [ -f benchmarks/results/test.json ]; then
  python showcase/poster.py "$TRACE" benchmarks/results/test.json showcase/poster.png
fi
DEMO_TRACE="$TRACE" vhs showcase/demo.tape

# acceptance checks for the portfolio site
python - <<'PY'
import json, os, subprocess
from PIL import Image
assert Image.open("showcase/poster.png").size == (1280, 720)
gif = Image.open("showcase/demo.gif")
assert gif.size[0] <= 1280, gif.size
assert os.path.getsize("showcase/demo.gif") < 10_000_000
gif_duration = 0
for i in range(gif.n_frames):
    gif.seek(i)
    gif_duration += gif.info["duration"] / 1000
assert gif_duration <= 40, gif_duration
probe = lambda f, e: subprocess.check_output(["ffprobe", "-v", "error", *e, f], text=True).strip()
dur = float(probe("showcase/demo.mp4", ["-show_entries", "format=duration", "-of", "csv=p=0"]))
codec = probe("showcase/demo.mp4", ["-select_streams", "v:0", "-show_entries",
                                    "stream=codec_name", "-of", "csv=p=0"])
assert dur <= 40 and codec == "h264", (dur, codec)
manifest = json.load(open("showcase/showcase.json"))
assert manifest["demo"]["kind"] == "illustrative"
print(f"showcase ok: MP4 {dur:.1f}s h264; GIF {gif_duration:.1f}s {gif.width}x{gif.height}, "
      f"{os.path.getsize('showcase/demo.gif'):,} bytes; poster 1280x720")
PY
