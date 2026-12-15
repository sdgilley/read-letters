import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image


spec = importlib.util.spec_from_file_location(
    "create_doc", Path(__file__).resolve().parents[1] / "create-doc.py"
)
create_doc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(create_doc)


class CreateDocumentsTests(unittest.TestCase):
    def test_both_filename_formats(self):
        for filename, expected in [
            ("54-01-11-dad-1-richmond.jpg",
             "From Dad, Postmarked 01/11/1954 Richmond, p 1"),
            ("53-12-15-mom-richmond_0002.png",
             "From Mom, Postmarked 12/15/1953 Richmond, p 2"),
            ("54-01-11-dad-1-new_york.jpg",
             "From Dad, Postmarked 01/11/1954 New_york, p 1"),
            ("54-01-11-dad-new_york_0002.png",
             "From Dad, Postmarked 01/11/1954 New_york, p 2"),
        ]:
            with self.subTest(filename=filename):
                self.assertEqual(
                    create_doc.letter_heading(Path(filename), "19"), expected
                )
        with self.assertRaisesRegex(ValueError, "Invalid letter image name"):
            create_doc.letter_heading(Path("invalid.png"), "19")

    def test_markdown_and_pdf_with_nested_images_and_long_text(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            folder = root / "scans & letters"
            nested = folder / "nested"
            nested.mkdir(parents=True)
            names = [
                folder / "54-01-11-dad-1-richmond.JPG",
                nested / "54-01-12-mom-richmond_0002.png",
            ]
            for image in names:
                Image.new("RGB", (200, 600), "white").save(image)
                image.with_suffix(".txt").write_text(
                    "Dear *family* & <friends>,\n\n" + "A long letter.\n" * 250,
                    encoding="utf-8",
                )
            (folder / "unrelated.file.txt").write_text("Not a scan.")
            output = root / "collection.md"

            count = create_doc.create_documents(
                folder, output, "Letters & memories", "19"
            )

            self.assertEqual(count, 2)
            markdown = output.read_text(encoding="utf-8")
            self.assertTrue(markdown.startswith("# Letters \\& memories\n"))
            self.assertIn(
                "(scans%20%26%20letters/54-01-11-dad-1-richmond.JPG)",
                markdown,
            )
            self.assertIn(r"Dear \*family\* \& \<friends\>,", markdown)
            self.assertLess(markdown.index("From Dad"), markdown.index("From Mom"))
            pdf = output.with_suffix(".pdf").read_bytes()
            self.assertTrue(pdf.startswith(b"%PDF-"))
            self.assertTrue(pdf.rstrip().endswith(b"%%EOF"))

    def test_literal_markdown_punctuation(self):
        text = "- item\n+ item\n1. item\n2) item\n---\n===\n~~~\n&copy;\n![x](y)"
        self.assertEqual(
            create_doc.markdown_text(text),
            "\\- item\n\\+ item\n1\\. item\n2\\) item\n"
            "\\-\\-\\-\n\\=\\=\\=\n\\~\\~\\~\n\\&copy;\n\\!\\[x\\]\\(y\\)",
        )

    def test_cross_drive_links_still_generate_both_documents(self):
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            image = folder / "54-01-11-dad-1-new_york.png"
            Image.new("RGB", (100, 100), "white").save(image)
            image.with_suffix(".txt").write_text("Text", encoding="utf-8")
            output = folder / "collection.md"
            with patch.object(create_doc.os.path, "relpath", side_effect=ValueError):
                create_doc.create_documents(folder, output, "Letters", "19")
            self.assertIn(
                f"]({image.resolve().as_uri()})",
                output.read_text(encoding="utf-8"),
            )
            self.assertTrue(output.with_suffix(".pdf").exists())

    def test_unicode_fonts_and_unsupported_characters(self):
        fonts = create_doc.load_pdf_fonts()
        markup = create_doc.pdf_text("Letters \u0142 & <family>", fonts)
        self.assertIn("\u0142 &amp; &lt;family&gt;", markup)
        self.assertIn(f'font name="{fonts[0].fontName}"', markup)
        with self.assertRaisesRegex(ValueError, "pdf_font_paths"):
            create_doc.pdf_text("\U0010ffff", fonts)

    def test_cjk_font_fallback(self):
        fonts = create_doc.load_pdf_fonts()
        if not any(font.face.charToGlyph.get(0x4E2D) for font in fonts):
            self.skipTest("No installed Chinese TrueType font")
        text = "\u0142\u4e2d\u6587"
        markup = create_doc.pdf_text(text, fonts)
        self.assertIn("\u4e2d\u6587", markup)
        self.assertGreater(markup.count("<font "), 1)
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            image = folder / "54-01-11-dad-1-richmond.png"
            Image.new("RGB", (100, 100), "white").save(image)
            image.with_suffix(".txt").write_text(text, encoding="utf-8")
            create_doc.create_documents(folder, folder / "letters.md", text, "19")
            self.assertIn(b"/FontFile2", (folder / "letters.pdf").read_bytes())

    def test_missing_transcript_and_empty_folder_fail_explicitly(self):
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            output = folder / "collection.md"
            with self.assertRaisesRegex(ValueError, "No letter images"):
                create_doc.create_documents(folder, output, "Letters", "19")
            image = folder / "54-01-11-dad-1-richmond.png"
            Image.new("RGB", (100, 100), "white").save(image)
            with self.assertRaises(FileNotFoundError):
                create_doc.create_documents(folder, output, "Letters", "19")
            self.assertFalse(output.exists())


if __name__ == "__main__":
    unittest.main()
