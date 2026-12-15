# read-letters

Transcribe scanned, handwritten family letters with a downloaded vision model,
then create Markdown and PDF documents with the images and transcriptions.

Transcription runs on your computer through [Ollama](https://ollama.com/).
No Azure endpoint, subscription key, or cloud model is needed. Internet access
is needed for initial software and model downloads; transcription can then run
offline.

## Set up a computer

1. Install Python 3.10 or later and Ollama:
   [Windows](https://ollama.com/download/windows) or
   [Mac](https://ollama.com/download/mac).
   Use a current Ollama release (Qwen3-VL requires at least 0.12.7).
1. Clone or copy this repository. Open PowerShell (Windows) or Terminal (Mac)
   in its folder.
1. Create a virtual environment and install the Python dependencies:

   **Windows (PowerShell):**

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   ```

   **Mac (Terminal):**

   ```bash
   python3 -m venv .venv
   ./.venv/bin/python -m pip install -r requirements.txt
   ```

   These commands use the virtual environment directly; activation is not needed.
   The Python `ollama` package is a client, not the Ollama application or model.
   The other dependencies support document creation.

1. Start the Ollama application, then download the **default 4B Instruct model**
   (the same command works on Windows and Mac):

   ```powershell
   ollama pull qwen3-vl:4b-instruct
   ```

   This is approximately a **3.3 GB** download. Include `-instruct` in the name:
   the bare `qwen3-vl:4b` tag selects a different, Thinking model. You only need
   the Instruct model for the default workflow.

   `ollama pull` downloads a model for Ollama; it does not transcribe any images.
   Run `ollama list` to see which models are downloaded.

   If PowerShell doesn't recognize `ollama` after installation, restart VS Code
   (or your terminal application) so it picks up the updated PATH. To download
   the default model without restarting, use the usual Windows install path:

   ```powershell
   & "$env:LOCALAPPDATA\Programs\Ollama\ollama.exe" pull qwen3-vl:4b-instruct
   ```

Document creation uses ReportLab to generate PDFs directly. Microsoft Word,
Office, and external PDF converters are not required.

On another computer, repeat these steps, including the model download.
Do not copy the virtual environment. Copy your images and edited text files
separately if they are not in Git; the `new` folder is ignored by Git.

## Choose a model

All supported models run locally through Ollama. The `8b` and `4b` labels refer to
approximately 8 billion and 4 billion model parameters, not download sizes.

| Model | Approximate download | Trade-off | How to select it |
| --- | --- | --- | --- |
| `qwen3-vl:4b-instruct` | 3.3 GB | Recommended direct-answer variant for transcription. Avoids the separate Thinking variant's long reasoning phase. | Default; no `--model` argument needed. |
| `qwen3-vl:8b` | 6.2 GB | Larger Thinking model; may handle difficult handwriting better, but needs more resources and can exhaust its context without returning text. | Optional; download separately and add `--model qwen3-vl:8b`. |
| `qwen3-vl:4b` | 3.3 GB | Thinking variant, not the default Instruct model. It can exhaust its context without returning text. | Optional; download separately and add `--model qwen3-vl:4b`. |

Download your chosen model before using it. If you previously downloaded only
`qwen3-vl:4b` or `qwen3-vl:8b`, download `qwen3-vl:4b-instruct` too before
running without a `--model` argument. Allow additional disk space and memory beyond
the download size for runtime overhead. Review sample transcriptions from
each model; none guarantees accurate handwriting recognition.
See the [model information](https://ollama.com/library/qwen3-vl).

Transcription requests explicitly set Ollama's `think=False` option in both
normal and debug mode. However, the installed `qwen3-vl:4b` thinking variant
continued emitting separate thinking output during a local test despite this
setting. Do not assume the option disables reasoning for every model/backend.
It is not a GPU setting.

A compatible GPU improves speed, but Ollama may run entirely on the CPU,
which can be slow, especially with the 8B model. While transcription is running,
run `ollama ps` in another terminal to check the `PROCESSOR` column.
`100% CPU` means the model is not using GPU acceleration.

GPU selection is managed by Ollama, not by a Python command-line flag.
See [Ollama hardware support](https://docs.ollama.com/gpu) for supported GPUs
and driver requirements. The context-size setting and error handling work on
both Windows and Mac; GPU setup differs by platform.

### Windows GPU setup

The Radeon 780M is not on the Windows ROCm support
list; Vulkan is an alternative backend for additional GPUs. Current Ollama
documentation says Vulkan is enabled by default when its backend is installed.
If Ollama still reports CPU-only processing, check the installed GPU driver,
backend availability, and Ollama logs rather than assuming a GPU can be forced.
GPU acceleration and speed improvements depend on hardware and available memory.

If Ollama's log explicitly says `dropping integrated GPU; to enable, set
OLLAMA_IGPU_ENABLE=1` (observed with a Radeon 780M), you can opt in on Windows:

```powershell
[Environment]::SetEnvironmentVariable("OLLAMA_IGPU_ENABLE", "1", "User")
```

Quit Ollama from its system-tray menu, then reopen it from the Start menu so
the server reads the setting. If the llama-head icon isn't visible, click the
up arrow (`^`) on the taskbar to show hidden icons, then right-click Ollama
and choose **Quit Ollama**. Stop any active transcription first. Run a
transcription and check `ollama ps` in another terminal to confirm GPU use.
This opts in to integrated GPU support; it does not guarantee acceleration or
better performance. To undo it, remove the setting and restart Ollama again:

```powershell
[Environment]::SetEnvironmentVariable("OLLAMA_IGPU_ENABLE", $null, "User")
```

### Mac GPU setup

On Apple Silicon Macs (M-series chips), Ollama normally uses the GPU
automatically through Apple's Metal framework. The Windows
`OLLAMA_IGPU_ENABLE` setting above is not needed.
Intel Macs don't have the same automatic Apple Silicon GPU path; acceleration
depends on supported hardware and the Ollama release, and CPU-only processing
may be necessary.

On either platform, run `ollama ps` in another terminal while transcription is
running to check actual GPU use. Increasing `--context-size` provides more
room for the image and response but does not enable GPU acceleration.

## Extract text from images

Run commands from the repository folder. In the examples below, **choose one
transcription command**, not all of them. The Windows and Mac commands are
alternatives for their respective operating systems.

### Default scan folder and 4B Instruct model

Create a folder named `new` beside `read-letters.py` and place your scans there.
For example, if the repository is `C:\git\read-letters`, the scan folder is
`C:\git\read-letters\new`. Run:

**Windows (PowerShell):**

```powershell
.\.venv\Scripts\python.exe .\read-letters.py
```

**Mac (Terminal):**

```bash
./.venv/bin/python ./read-letters.py
```

These commands use the default 4B Instruct model and look in `new` beside the script,
including its subfolders. The `.venv` Python executable comes from the
environment-creation step above; it must exist before you run these commands.

### Use another model (optional)

The default workflow needs no `--model` argument. To deliberately try a
different supported model, download it first with `ollama pull` and select it
explicitly. For example, after `ollama pull qwen3-vl:8b`, these alternatives use
the larger Thinking model. They still read scans from `new`.

**Windows (PowerShell):**

```powershell
.\.venv\Scripts\python.exe .\read-letters.py --model qwen3-vl:8b
```

**Mac (Terminal):**

```bash
./.venv/bin/python ./read-letters.py --model qwen3-vl:8b
```

### Use a different scan folder

An optional folder argument **replaces** `new` as the input folder. The paths
below are examples: replace them with your actual scan folder. These commands
use the default 4B Instruct model.

**Windows (PowerShell):**

```powershell
.\.venv\Scripts\python.exe .\read-letters.py "C:\Scans\Letters"
```

**Mac (Terminal):**

```bash
./.venv/bin/python ./read-letters.py "$HOME/Scans/Letters"
```

You can combine a custom folder with `--model` to select another supported model
for that folder; otherwise the default 4B Instruct model is used.

### Output files and reruns

The script searches subfolders for JPG, JPEG, and PNG images, and writes a UTF-8
text file beside each image with the same base name. For example,
`new\54-01-11-dad-1-richmond.jpg` produces
`new\54-01-11-dad-1-richmond.txt`. **Images are not moved or changed.**

The script connects only to
`http://127.0.0.1:11434` and offers the local model tags above, not cloud tags.
Keep Ollama running; if its application is not running, start it or run
`ollama serve` in another terminal. No Azure environment variables are used.

**Existing text files are skipped**, protecting manual corrections. To explicitly
replace them (including your edits) in the default `new` folder with the
4B Instruct model:

**Windows (PowerShell):**

```powershell
.\.venv\Scripts\python.exe .\read-letters.py --overwrite
```

**Mac (Terminal):**

```bash
./.venv/bin/python ./read-letters.py --overwrite
```

To switch models during a run, press **Ctrl+C** in the transcription terminal,
then rerun with the other model selected. Completed text files are skipped even
when you change models; the interrupted image is retried if no text file was
saved. To compare models on the same images, use separate copies in another
folder, or back up your text files before using `--overwrite`.

### Context limits

The script requests an **8,192-token context window** for the image, instructions,
and response together, rather than relying on Ollama's default. This is not a
speed setting: more context uses more memory and can take longer. If a response
hits a token limit, the script reports it even when the returned text is empty
and saves no transcription. To retry with more room, for example on Windows:

```powershell
.\.venv\Scripts\python.exe .\read-letters.py --context-size 16384
```

This still uses `new` as the scan folder. Increase context only as needed; it
does not guarantee a useful response. Splitting a scan into smaller, legible
sections is another option. The client timeout remains 10 minutes per request;
very slow CPU runs can time out before the model finishes.

### Debug slow or empty responses

Add `--debug` to stream diagnostics to the terminal while Ollama generates.
For example, to diagnose the default 4B Instruct model using the default scan
folder and context:

**Windows (PowerShell):**

```powershell
.\.venv\Scripts\python.exe .\read-letters.py --debug
```

**Mac (Terminal):**

```bash
./.venv/bin/python ./read-letters.py --debug
```

Debug mode reports the model, context allowance, image file size, elapsed time,
and character counts. It prints a preview of the last 120 output characters on
the first response, roughly every five seconds when chunks arrive, and on
completion. Escaped output such as `\n` makes repeated whitespace visible.
If character counts rise but `non_whitespace` stays at zero, the model is
generating only whitespace, not a transcription. Repeated preview text can
also reveal a generation loop; a larger context alone will not solve that.
`thinking_characters` counts any separate thinking output without displaying
its text. If that rises while `characters` stays zero, generation is going into
that separate field rather than the transcription.

The final diagnostics include the completion reason and any token counts,
load/prompt/generation timings, and generation rate provided by Ollama, even
when the response is rejected as truncated. There can be a quiet period before
the first chunk while the model loads and processes the image; this is not a
background heartbeat. Debug mode does not change model settings or save partial
transcriptions. An interrupted or incomplete stream is never published.
Previews can contain letter text: review diagnostics before sharing them.

The script stops with an error on connection, inference, or file failures.
Empty or token-limit-truncated responses are not saved. Previously completed
files remain available; rerun without `--overwrite` to resume.
Transcriptions are written and closed in a sibling temporary file before being
published. A write or close failure leaves no partial transcription and preserves
any existing corrections. Without `--overwrite`, publication uses a hard link
to avoid replacing files created concurrently; the destination filesystem must
support hard links (such as NTFS or APFS). Publication failures are reported
instead of falling back to an unsafe write.

Test a few representative pages first. Cursive handwriting is difficult, and a
vision model can invent plausible words. The prompt requests literal transcription
and `[guess]` for unreadable words, but this is not a guarantee. Review and
correct the output before creating a document. Save edited files as UTF-8.
Use distinct base names if multiple images are in the same folder.

## Create a document

After reviewing the transcriptions, manually move or copy each image and matching
text file into `letters` beside the scripts. The transcription script does not
move them there automatically.
Edit the settings at the top of `create-doc.py` if you want a different input
folder, document title, century, or output name. The default input path is
relative to the script, so the repository can move to another computer.
Set `docname` to a `.md` filename; the PDF uses the same base name.

**Windows (PowerShell):**

```powershell
.\.venv\Scripts\python.exe .\create-doc.py
```

**Mac (Terminal):**

```bash
./.venv/bin/python ./create-doc.py
```

This creates `letters.md` and `letters.pdf` in the current working directory.
The Markdown contains a heading, image, and transcription for each letter page.
Image links are relative to the Markdown file, so keep the images with it when
sharing. The PDF places each image and its transcription side by side, with long
transcriptions continuing onto additional pages.

If scans and output are on different Windows drives, Markdown uses absolute
`file:` image links instead; those links work only where that scan path exists.

PDF text uses embedded TrueType fonts, with per-character fallback. ReportLab's
bundled Bitstream Vera covers Latin text (including characters such as `ł`).
The script also checks for Windows SimSun, macOS Arial Unicode, and Linux Noto
Sans in standard font locations. For other scripts, add paths to suitable
TrueType `.ttf` files (or TrueType-outline `.ttc` collections) in
`pdf_font_paths` in the **USER INPUT** section. These fonts are tried first.
Use fonts whose licenses permit PDF embedding. If no configured font covers
a character, generation fails with its Unicode code point and font setup
guidance instead of silently printing a missing-glyph box.

Every image needs a matching UTF-8 `.txt` file in the same folder. Missing files
and invalid image names raise errors rather than silently skipping letters.
The script accepts `.jpg`, `.jpeg`, and `.png` images (case-insensitive) and
processes subfolders recursively in relative-path order.

For document headings and sorting, name images:

```text
yy-mm-dd-who-p-where.jpg
```

For example: `54-01-11-dad-1-richmond.jpg`, where `p` is the page number.
The date format is year, month, day. The scanner format
`yy-mm-dd-who-where_0001.png`, such as `53-12-15-mom-richmond_0001.png`,
is also supported.
If you change the naming scheme, update the heading logic in `create-doc.py`.

## Run tests

Tests cover transcription and Markdown/PDF creation with mocked inference and
temporary images; they do not need a downloaded model and do not send scans
anywhere.

**Windows (PowerShell):**

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests
```

**Mac (Terminal):**

```bash
./.venv/bin/python -m unittest discover -s tests
```
