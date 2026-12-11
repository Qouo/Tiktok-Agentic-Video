# Money Tips on your PC

The first goal for @moneytips182 is 10,000 followers. This Windows edition makes original vertical money explainers on the production PC. Rendering and narration use no metered APIs. Normal electricity and existing internet costs still apply.

## First run

Open **Start_Money_Tips.cmd**. Keep the window open for the initial downloads. It uses Python 3.10, FFmpeg and FFprobe. The installer creates an isolated Python environment, checks the Kokoro model files against the published release hashes, downloads the English Whisper model and measures the first local speech inference. Windows DirectML uses the graphics driver. The probe requires an observed GPU kernel event. A driver or runtime failure stops the GPU render and prints the error.

The pilot asks whether to make a special trip for cheaper gas. A successful export contains the MP4, its caption and an audio review report under `out/gas_detour/gpu`. Every export has its own content identifier. To render it again after setup, use the first command below. The second renders a different story from the included editorial queue.

~~~powershell
.\.venv\Scripts\python.exe studio.py render
.\.venv\Scripts\python.exe studio.py render --episode parking_pass.json
~~~

The explicit `--windows-preview` option creates a private engineering preview with the built in desktop voice. Preview files are marked in the filename, output directory and report. The GPU render uses Kokoro's George voice at 1.10 speed.

For a smaller offline voice, use SVOX Pico in British English. On a fresh PC, run `python setup_pico.py` once from an x64 Visual Studio Native Tools Command Prompt with Git installed. This compiles the pinned Apache licensed engine into the project and installs its two English voice files. An existing source checkout can be supplied with `--source-dir`. With the same FFmpeg and local Whisper installation, render with `python studio.py render --pico --episode parking_pass.json`. This mode runs narration on the CPU and writes reviewed videos to `out/<episode>/pico`.

FFmpeg tests NVIDIA hardware video encoding at full resolution. It uses NVENC when the test succeeds and the software H.264 encoder on machines without that capability. The audio report records the video encoder and speech engine separately.

## Research and scripts

The initial research in `research.json` records actual @moneytips182 posts, the measurement date and two creator examples. To see the research, run `py -3.10 editor.py research`. Add `--refresh` to read the two creators' public YouTube feeds. That command ranks recent videos within each feed by the available lifetime views. It labels the platform and preserves the observation dates. The historical TikTok case studies and first party TikTok metrics remain separately attributed. A failed feed prints a warning and leaves the saved research usable.

The optional writer uses Qwen3 4B through Ollama on this PC. The model download is about 2.5 GB. Once Ollama is running, use the following commands. The draft is a new file, so repeated runs should specify a fresh filename. Opening a draft alongside its numeric brief lets the editor check its arithmetic before rendering.

~~~powershell
ollama pull qwen3:4b
py -3.10 editor.py draft --refresh --brief parking_pass.json --output out/parking_draft.json
.\.venv\Scripts\python.exe studio.py render --episode out/parking_draft.json
~~~

For another story, copy the parking brief. Give it a unique ID, write the checked figures and comparison labels, and set each bar's share on a common scale. The writer changes the spoken text while preserving the brief's numbers and graphics. The gas episode also illustrates how to list numeric phrases the audio checker must hear. A single comparison bar uses a share between zero and one. Use two rows per comparison.

## Audio review and posting

The editor aligns the captions to the recorded speech. After encoding, the reviewer transcribes the final MP4 with local Whisper, checks each scene against the script, verifies required phrases when supplied, measures each stereo channel and checks the start and end of speech. Each passing review includes the MP4 hash. Listen to the opening, the numeric reveal and the follow request before publishing. Automatic speech recognition cannot judge whether a voice sounds natural.

Use the verified GPU MP4 and its caption with @moneytips182 in TikTok Studio or the connected Metricool planner. Enable the AI content label. Check playback after upload. Rendering creates a private local bundle. A public post exists only after the platform returns a post ID.

For the first growth test, compare the gas detour and parking pass questions. Record views, new followers attributed to the post when available, completion and average watch time after 24 and 72 hours. Calculate followers per 1,000 views only when both inputs are available. Low counts are directional. Use what viewers watch and follow to decide the next topic.

## GitHub

Open **Fork_Money_Tips.cmd** to create the fork under the signed in GitHub account and push this edition to `moneytips/local`. The launcher clones the real fork, verifies its parent, copies a fixed list of source files, and verifies the remote commit. The project in the parent folder and local exports stay outside the fork. In the fork, the entry point is `python -m workflows.moneytips render` using the installed project environment.

[Upstream project](https://github.com/Vanszs/Tiktok-Agentic-Video) · [Kokoro models and digests](https://github.com/thewh1teagle/kokoro-onnx/releases/tag/model-files-v1.1) · [Kokoro model card](https://huggingface.co/hexgrad/Kokoro-82M) · [TikTok AI labels](https://support.tiktok.com/en/using-tiktok/creating-videos/ai-generated-content)
