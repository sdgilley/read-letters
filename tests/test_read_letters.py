import importlib.util
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, Mock, patch

from ollama import ChatResponse, ResponseError


spec = importlib.util.spec_from_file_location(
    "read_letters", Path(__file__).resolve().parents[1] / "read-letters.py"
)
read_letters = importlib.util.module_from_spec(spec)
spec.loader.exec_module(read_letters)


def response(text, reason="stop"):
    return SimpleNamespace(message=SimpleNamespace(content=text), done_reason=reason)


class TranscriptionTests(unittest.TestCase):
    def test_recursive_images_write_utf8_and_skip_existing_text(self):
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            nested = folder / "nested"
            nested.mkdir()
            image = nested / "letter.page.JPG"
            image.touch()
            (folder / "other.jpeg").touch()
            (folder / "edited.png").touch()
            edited = folder / "edited.txt"
            edited.write_bytes(b"Manual corrections\r\n")
            (folder / "notes.txt").write_text("Not an image", encoding="utf-8")
            client = Mock()
            client.chat.return_value = response("  Caf\u00e9\nSecond line  ")

            count = read_letters.transcribe_folder(folder, client, "qwen3-vl:8b")

            self.assertEqual(count, 2)
            self.assertEqual(image.with_suffix(".txt").read_text(encoding="utf-8"), "Caf\u00e9\nSecond line\n")
            self.assertEqual(edited.read_bytes(), b"Manual corrections\r\n")
            self.assertEqual(client.chat.call_count, 2)
            image_paths = [
                call.kwargs["messages"][0]["images"][0]
                for call in client.chat.call_args_list
            ]
            self.assertCountEqual(image_paths, [str(image), str(folder / "other.jpeg")])
            self.assertEqual(
                client.chat.call_args.kwargs["options"], {"temperature": 0, "num_ctx": 8192}
            )
            self.assertIs(client.chat.call_args.kwargs["think"], False)

    def test_overwrite_replaces_existing_transcription(self):
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            (folder / "letter.png").touch()
            output = folder / "letter.txt"
            output.write_text("Old text", encoding="utf-8")
            client = Mock()
            client.chat.return_value = response("New text")

            read_letters.transcribe_folder(folder, client, "qwen3-vl:4b", overwrite=True)

            self.assertEqual(output.read_text(encoding="utf-8"), "New text\n")
            self.assertEqual(client.chat.call_args.kwargs["model"], "qwen3-vl:4b")

    def test_cli_defaults_to_instruct_model(self):
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            (folder / "letter.png").touch()
            with (
                patch("sys.argv", ["read-letters.py", directory]),
                patch.object(read_letters, "Client") as client,
            ):
                client.return_value.chat.return_value = response("Transcribed text")
                self.assertEqual(read_letters.main(), 0)
                self.assertEqual(
                    client.return_value.chat.call_args.kwargs["model"], "qwen3-vl:4b-instruct"
                )
            self.assertEqual(
                (folder / "letter.txt").read_text(encoding="utf-8"), "Transcribed text\n"
            )

    def test_failed_or_invalid_inference_does_not_modify_outputs(self):
        for existing in (False, True):
            for result in (response(" "), response("Partial", "length"), ResponseError("Failed", 500)):
                with self.subTest(existing=existing, result=result), TemporaryDirectory() as directory:
                    folder = Path(directory)
                    (folder / "letter.png").touch()
                    output = folder / "letter.txt"
                    if existing:
                        output.write_bytes(b"Keep corrections")
                    client = Mock()
                    if isinstance(result, ResponseError):
                        client.chat.side_effect = result
                    else:
                        client.chat.return_value = result

                    with self.assertRaises((ValueError, ResponseError)):
                        read_letters.transcribe_folder(folder, client, "qwen3-vl:8b", overwrite=True)

                    if existing:
                        self.assertEqual(output.read_bytes(), b"Keep corrections")
                    else:
                        self.assertFalse(output.exists())

    def test_missing_folder_is_an_error(self):
        with TemporaryDirectory() as directory:
            client = Mock()
            with self.assertRaises(NotADirectoryError):
                read_letters.transcribe_folder(Path(directory) / "missing", client, "qwen3-vl:8b")
            client.chat.assert_not_called()

    def test_debug_stream_assembles_text_and_reports_metrics(self):
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            (folder / "letter.png").touch()
            client = Mock()
            client.chat.return_value = iter([
                ChatResponse(message={"role": "assistant", "content": " Caf\u00e9\n"}, done=False),
                ChatResponse(
                    message={"role": "assistant", "thinking": "Private reasoning"}, done=False
                ),
                ChatResponse(message={"role": "assistant", "content": "Second line "}, done=False),
                ChatResponse(
                    message={"role": "assistant", "content": ""}, done=True, done_reason="stop",
                    prompt_eval_count=100, eval_count=20, eval_duration=2_000_000_000,
                    total_duration=3_000_000_000,
                ),
            ])
            with (
                patch("sys.stderr", new_callable=StringIO) as stderr,
                patch("sys.argv", [
                    "read-letters.py", directory, "--model", "qwen3-vl:4b-instruct",
                    "--context-size", "16384", "--debug",
                ]),
                patch.object(read_letters, "Client", return_value=client),
            ):
                self.assertEqual(read_letters.main(), 0)
            self.assertEqual(
                (folder / "letter.txt").read_text(encoding="utf-8"), "Caf\u00e9\nSecond line\n"
            )
            self.assertTrue(client.chat.call_args.kwargs["stream"])
            self.assertEqual(client.chat.call_args.kwargs["model"], "qwen3-vl:4b-instruct")
            self.assertIs(client.chat.call_args.kwargs["think"], False)
            self.assertEqual(client.chat.call_args.kwargs["options"]["num_ctx"], 16384)
            diagnostics = stderr.getvalue()
            self.assertIn("waiting for Ollama", diagnostics)
            self.assertIn("generated_tokens=20", diagnostics)
            self.assertIn("total_duration=3.00s", diagnostics)
            self.assertIn("generation_rate=10.00 tokens/s", diagnostics)
            self.assertIn(r"Caf\xe9\nSecond line", diagnostics)
            self.assertIn("thinking_characters=17", diagnostics)
            self.assertNotIn("Private reasoning", diagnostics)

    def test_debug_invalid_stream_preserves_corrections(self):
        for ending in ("length", "incomplete", "error"):
            with self.subTest(ending=ending), TemporaryDirectory() as directory:
                folder = Path(directory)
                (folder / "letter.png").touch()
                output = folder / "letter.txt"
                output.write_bytes(b"Manual corrections")
                client = Mock()

                def stream():
                    yield ChatResponse(
                        message={"role": "assistant", "content": "\n\n  "}, done=False
                    )
                    if ending == "error":
                        raise ConnectionError("Stream interrupted")
                    if ending == "length":
                        yield ChatResponse(
                            message={"role": "assistant", "content": ""},
                            done=True, done_reason="length", eval_count=6000,
                        )

                client.chat.return_value = stream()
                with patch("sys.stderr", new_callable=StringIO) as stderr:
                    with self.assertRaises((ValueError, ConnectionError)) as error:
                        read_letters.transcribe_folder(
                            folder, client, "qwen3-vl:4b", overwrite=True, debug=True
                        )
                self.assertIn("non_whitespace=0", stderr.getvalue())
                self.assertIn(r"\n\n  ", stderr.getvalue())
                if ending == "length":
                    self.assertIn("token limit", str(error.exception))
                    self.assertIn("generated_tokens=6000", stderr.getvalue())
                self.assertEqual(output.read_bytes(), b"Manual corrections")
                self.assertEqual(
                    {path.name for path in folder.iterdir()}, {"letter.png", "letter.txt"}
                )

    def test_empty_truncated_response_reports_token_limit_and_preserves_output(self):
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            (folder / "letter.png").touch()
            output = folder / "letter.txt"
            output.write_bytes(b"Manual corrections")
            with (
                patch("sys.argv", [
                    "read-letters.py", directory, "--overwrite", "--context-size", "16384",
                ]),
                patch.object(read_letters, "Client") as client,
                patch("sys.stderr") as stderr,
            ):
                client.return_value.chat.return_value = response("", "length")
                self.assertEqual(read_letters.main(), 1)
                self.assertEqual(
                    client.return_value.chat.call_args.kwargs["options"]["num_ctx"], 16384
                )
                errors = str(stderr.write.call_args_list)
                self.assertIn("token limit", errors)
                self.assertIn("--context-size 32768", errors)
                self.assertNotIn("No transcription returned", errors)
                self.assertNotIn("ollama pull", errors)
                self.assertEqual(output.read_bytes(), b"Manual corrections")

    def test_nonpositive_context_size_is_rejected_before_connecting(self):
        for size in ("0", "-1"):
            with (
                self.subTest(size=size),
                patch("sys.argv", ["read-letters.py", "--context-size", size]),
                patch.object(read_letters, "Client") as client,
                patch("sys.stderr"),
            ):
                with self.assertRaises(SystemExit) as error:
                    read_letters.main()
                self.assertEqual(error.exception.code, 2)
                client.assert_not_called()

    def test_write_and_close_failures_leave_outputs_unchanged(self):
        create_temporary = read_letters.NamedTemporaryFile
        for existing in (False, True):
            for failure in ("write", "close"):
                with self.subTest(existing=existing, failure=failure), TemporaryDirectory() as directory:
                    folder = Path(directory)
                    image = folder / "letter.png"
                    image.touch()
                    output = image.with_suffix(".txt")
                    if existing:
                        output.write_bytes(b"Manual corrections")
                    client = Mock()
                    client.chat.return_value = response("New transcription")

                    def failing_temporary(*args, **kwargs):
                        file = create_temporary(*args, **kwargs)
                        wrapped = Mock(wraps=file)
                        wrapped.name = file.name

                        def fail_write(text):
                            file.write(text[:3])
                            raise OSError("Disk full")

                        def close(*exc):
                            file.__exit__(*exc)
                            if failure == "close":
                                raise OSError("Close failed")

                        if failure == "write":
                            wrapped.write.side_effect = fail_write
                        context = MagicMock()
                        context.__enter__.return_value = wrapped
                        context.__exit__.side_effect = close
                        return context

                    with patch.object(read_letters, "NamedTemporaryFile", side_effect=failing_temporary):
                        with self.assertRaises(OSError):
                            read_letters.transcribe_folder(
                                folder, client, "qwen3-vl:8b", overwrite=existing
                            )

                    if existing:
                        self.assertEqual(output.read_bytes(), b"Manual corrections")
                    else:
                        self.assertFalse(output.exists())
                    self.assertEqual(set(folder.iterdir()), {image, output} if existing else {image})

    def test_concurrent_output_is_not_overwritten(self):
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            image = folder / "letter.png"
            image.touch()
            output = image.with_suffix(".txt")
            client = Mock()

            def concurrent_transcription(**kwargs):
                output.write_bytes(b"Concurrent corrections")
                return response("Model transcription")

            client.chat.side_effect = concurrent_transcription
            with self.assertRaises(FileExistsError):
                read_letters.transcribe_folder(folder, client, "qwen3-vl:8b")

            self.assertEqual(output.read_bytes(), b"Concurrent corrections")
            self.assertEqual(set(folder.iterdir()), {image, output})

    def test_publication_failure_cleans_up_and_preserves_corrections(self):
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            image = folder / "letter.png"
            image.touch()
            output = image.with_suffix(".txt")
            output.write_bytes(b"Manual corrections")
            client = Mock()
            client.chat.return_value = response("New transcription")
            with patch.object(read_letters.os, "replace", side_effect=OSError("Permission denied")):
                with self.assertRaises(OSError):
                    read_letters.transcribe_folder(folder, client, "qwen3-vl:8b", overwrite=True)

            self.assertEqual(output.read_bytes(), b"Manual corrections")
            self.assertEqual(set(folder.iterdir()), {image, output})

    def test_connection_failure_returns_nonzero_with_setup_guidance(self):
        with TemporaryDirectory() as directory:
            (Path(directory) / "letter.png").touch()
            with (
                patch("sys.argv", ["read-letters.py", directory]),
                patch.object(read_letters, "Client") as client,
                patch("sys.stderr") as stderr,
            ):
                client.return_value.chat.side_effect = ConnectionError("Ollama is not running")
                self.assertEqual(read_letters.main(), 1)
                self.assertIn("Check that Ollama is running", str(stderr.write.call_args_list))
                client.assert_called_once_with(
                    host="http://127.0.0.1:11434", trust_env=False, timeout=600
                )


if __name__ == "__main__":
    unittest.main()
