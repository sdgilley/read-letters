"""Transcribe scanned letters with a downloaded model running in local Ollama."""

import argparse
import os
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile
from time import perf_counter

import httpx
from ollama import ChatResponse, Client, ResponseError


PROMPT = (
    "Transcribe the handwritten letter in this image. Return only the literal "
    "transcription, preserving line breaks, spelling, and punctuation. "
    "Do not summarize, correct, or add commentary. Mark unreadable words as "
    "[guess] to indicate guessing."
)
LOCAL_MODELS = ("qwen3-vl:4b-instruct", "qwen3-vl:8b", "qwen3-vl:4b")


def debug_transcription(
    client: Client, model: str, image: Path, context_size: int,
) -> ChatResponse:
    started = perf_counter()

    def report(message: str) -> None:
        print(f"[debug {perf_counter() - started:.1f}s] {message}", file=sys.stderr, flush=True)

    report(
        f"model={model} context={context_size} think=False image_bytes={image.stat().st_size}; "
        "waiting for Ollama's first streamed response"
    )
    parts: list[str] = []
    characters = 0
    non_whitespace = 0
    thinking_characters = 0
    chunks = 0
    tail = ""
    last_report = started
    final = None
    for chunk in client.chat(
        model=model,
        messages=[{"role": "user", "content": PROMPT, "images": [str(image)]}],
        options={"temperature": 0, "num_ctx": context_size},
        think=False,
        stream=True,
    ):
        content = chunk.message.content or ""
        parts.append(content)
        characters += len(content)
        non_whitespace += sum(not character.isspace() for character in content)
        thinking_characters += len(chunk.message.thinking or "")
        tail = (tail + content)[-120:]
        chunks += 1
        now = perf_counter()
        if chunks == 1 or now - last_report >= 5 or chunk.done:
            report(
                f"chunks={chunks} characters={characters} non_whitespace={non_whitespace} "
                f"thinking_characters={thinking_characters} "
                f"output_tail={ascii(tail)}"
            )
            last_report = now
        if chunk.done:
            final = chunk

    if final is None:
        raise ValueError(
            f"Ollama's stream ended without a completion response for {image}; "
            "no text file written."
        )
    report(
        f"done_reason={final.done_reason!r} prompt_tokens={final.prompt_eval_count} "
        f"generated_tokens={final.eval_count}"
    )
    for field in ("total_duration", "load_duration", "prompt_eval_duration", "eval_duration"):
        duration = getattr(final, field)
        if duration is not None:
            report(f"{field}={duration / 1_000_000_000:.2f}s")
    if final.eval_count is not None and final.eval_duration:
        report(f"generation_rate={final.eval_count / (final.eval_duration / 1_000_000_000):.2f} tokens/s")
    final.message.content = "".join(parts)
    return final


def transcribe_folder(
    folder: Path, client: Client, model: str, overwrite: bool = False,
    context_size: int = 8192, debug: bool = False,
) -> int:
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
        if debug:
            response = debug_transcription(client, model, image, context_size)
        else:
            response = client.chat(
                model=model,
                messages=[{"role": "user", "content": PROMPT, "images": [str(image)]}],
                options={"temperature": 0, "num_ctx": context_size},
                think=False,
                stream=False,
            )
        if response.done_reason == "length":
            raise ValueError(
                f"Transcription hit a token limit for {image} "
                f"(context allowance: {context_size} tokens); no text file written. "
                f"Try --context-size {context_size * 2}, or split the scan into smaller sections. "
                "A larger context uses more memory and may take longer."
            )
        text = response.message.content.strip()
        if not text:
            raise ValueError(
                f"No transcription returned for {image}; no text file written. "
                "Try another model or a cropped, legible scan."
            )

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
    parser.add_argument(
        "--model", choices=LOCAL_MODELS, default=LOCAL_MODELS[0],
        help=f"Local model to use (default: {LOCAL_MODELS[0]}).",
    )
    parser.add_argument(
        "--debug", action="store_true",
        help="Stream diagnostic progress, output previews, and final token/timing details to stderr.",
    )
    parser.add_argument(
        "--context-size", type=int, default=8192,
        help="Context allowance in tokens for the image, prompt, and response (default: 8192).",
    )
    parser.add_argument(
        "--overwrite", action="store_true", help="Replace existing text files, including manual edits."
    )
    args = parser.parse_args()
    if args.context_size <= 0:
        parser.error("--context-size must be a positive integer")

    # Explicit loopback host and no proxy prevent environment settings routing images elsewhere.
    client = Client(host="http://127.0.0.1:11434", trust_env=False, timeout=600)
    try:
        transcribe_folder(
            args.folder, client, args.model, args.overwrite,
            context_size=args.context_size, debug=args.debug,
        )
    except (ConnectionError, httpx.HTTPError, ResponseError, OSError, ValueError) as error:
        print(f"Error: {error}", file=sys.stderr)
        if isinstance(error, (ConnectionError, httpx.HTTPError)):
            print("Check that Ollama is running and reachable locally.", file=sys.stderr)
        elif isinstance(error, ResponseError) and error.status_code == 404:
            print(f"Download the model with: ollama pull {args.model}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
