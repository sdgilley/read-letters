"""Transcribe scanned letters with a downloaded model running in local Ollama."""

import argparse
import os
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile

import httpx
from ollama import Client, ResponseError


PROMPT = (
    "Transcribe the handwritten letter in this image. Return only the literal "
    "transcription, preserving line breaks, spelling, and punctuation. "
    "Do not summarize, correct, or add commentary. Mark unreadable words as "
    "[guess] to indicate guessing."
)
LOCAL_MODELS = ("qwen3-vl:8b", "qwen3-vl:4b")


def transcribe_folder(folder: Path, client: Client, model: str, overwrite: bool = False) -> int:
    if not folder.is_dir():
        raise NotADirectoryError(f"Image folder does not exist: {folder}")

    processed = 0
    skipped = 0
    for image in sorted(folder.rglob("*")):
        if not image.is_file() or image.suffix.lower() not in {".jpg", ".jpeg", ".png"}:
            continue
        output = image.with_suffix(".txt")
        if output.exists() and not overwrite:
            print(f"Skipping {image}: {output.name} already exists")
            skipped += 1
            continue

        print(f"Transcribing {image}", flush=True)
        response = client.chat(
            model=model,
            messages=[{"role": "user", "content": PROMPT, "images": [str(image)]}],
            options={"temperature": 0},
            stream=False,
        )
        text = response.message.content.strip()
        if not text:
            raise ValueError(f"No transcription returned for {image}; no text file written.")
        if response.done_reason == "length":
            raise ValueError(f"Transcription was truncated for {image}; no text file written.")

        temporary = None
        try:
            with NamedTemporaryFile(
                mode="w", encoding="utf-8", dir=output.parent,
                prefix=f".{output.name}.", suffix=".tmp", delete=False,
            ) as file:
                temporary = Path(file.name)
                file.write(text + "\n")
                file.flush()
                os.fsync(file.fileno())
            if overwrite:
                os.replace(temporary, output)
            else:
                # A hard link publishes the complete file without replacing a racing writer.
                os.link(temporary, output)
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
        processed += 1

    print(f"Finished processing {processed} images; skipped {skipped} existing text files.")
    return processed


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "folder",
        nargs="?",
        type=Path,
        default=Path(__file__).resolve().parent / "new",
        help="Image folder, searched recursively (default: new beside this script).",
    )
    parser.add_argument("--model", choices=LOCAL_MODELS, default=LOCAL_MODELS[0])
    parser.add_argument(
        "--overwrite", action="store_true", help="Replace existing text files, including manual edits."
    )
    args = parser.parse_args()

    # Explicit loopback host and no proxy prevent environment settings routing images elsewhere.
    client = Client(host="http://127.0.0.1:11434", trust_env=False, timeout=600)
    try:
        transcribe_folder(args.folder, client, args.model, args.overwrite)
    except (ConnectionError, httpx.HTTPError, ResponseError, OSError, ValueError) as error:
        print(f"Error: {error}", file=sys.stderr)
        print(
            f"Check the image folder, start Ollama, and run: ollama pull {args.model}",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
