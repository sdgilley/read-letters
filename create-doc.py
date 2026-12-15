"""
Create Markdown and PDF documents from scanned letters and their transcriptions.

Run read-letters.py first, then edit the matching .txt files as needed.
Image names can be yy-mm-dd-who-p-where.jpg (or .png), or the scanner
format yy-mm-dd-who-where_0001.png.

Install the PDF dependency with: python -m pip install "reportlab>=4"
"""

import os
from pathlib import Path
import re
from urllib.parse import quote
from xml.sax.saxutils import escape

import reportlab
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table

##### USER INPUT #####
img_path = Path(__file__).resolve().parent / "letters"
title = "Letters from Mom & Dad"
century = "19"
docname = "letters.md"
# Optional additional TrueType fonts, tried before the bundled/system fonts.
pdf_font_paths: list[Path] = []
######################


def letter_heading(image: Path, century: str) -> str:
    parts = image.stem.split("-", 4)
    if len(parts) != 5:
        raise ValueError(f"Invalid letter image name: {image.name}")
    yr, mo, da, who, remainder = parts
    page, separator, where = remainder.partition("-")
    if not (separator and page.isdigit()):
        where, separator, page = remainder.rpartition("_")
        if not separator:
            raise ValueError(f"Invalid letter image name: {image.name}")
    if not page.isdigit() or not where:
        raise ValueError(f"Invalid letter image name: {image.name}")
    return (
        f"From {who.capitalize()}, Postmarked {mo}/{da}/{century}{yr} "
        f"{where.capitalize()}, p {int(page)}"
    )


def markdown_text(text: str) -> str:
    return re.sub(r"([\\`*_\[\]<>#|&.!()+{}=~\-])", r"\\\1", text)


def image_link(image: Path, output_folder: Path) -> str:
    try:
        relative = os.path.relpath(image, output_folder)
    except ValueError:
        # Windows cannot construct relative paths across drive letters.
        return image.resolve().as_uri()
    return quote(Path(relative).as_posix(), safe="/")


def load_pdf_fonts() -> list[TTFont]:
    candidates = [
        *pdf_font_paths,
        Path(reportlab.__file__).parent / "fonts" / "Vera.ttf",
    ]
    system_fonts = [
        Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts" / "simsun.ttc",
        Path("/System/Library/Fonts/Supplemental/Arial Unicode.ttf"),
        Path("/Library/Fonts/Arial Unicode.ttf"),
        Path("/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf"),
    ]
    candidates.extend(path for path in system_fonts if path.is_file())
    fonts = []
    for index, path in enumerate(candidates):
        font = TTFont(f"LettersFont{index}", str(path))
        pdfmetrics.registerFont(font)
        fonts.append(font)
    return fonts


def pdf_text(text: str, fonts: list[TTFont]) -> str:
    runs = []
    current_font = ""
    characters: list[str] = []
    for character in text:
        font = next(
            (font for font in fonts
             if character.isspace() or font.face.charToGlyph.get(ord(character))),
            None,
        )
        if font is None:
            raise ValueError(
                f"No PDF font covers U+{ord(character):04X}. "
                "Add a TrueType font covering this character to pdf_font_paths."
            )
        if current_font and current_font != font.fontName:
            runs.append(
                f'<font name="{current_font}">'
                f'{escape("".join(characters)).replace(chr(10), "<br/>")}</font>'
            )
            characters = []
        current_font = font.fontName
        characters.append(character)
    if characters:
        runs.append(
            f'<font name="{current_font}">'
            f'{escape("".join(characters)).replace(chr(10), "<br/>")}</font>'
        )
    return "".join(runs)


def create_documents(
    folder: Path, output: Path, title: str, century: str
) -> int:
    folder = folder.resolve()
    output = output.resolve()
    if not folder.is_dir():
        raise NotADirectoryError(f"Letter image folder not found: {folder}")
    images = sorted(
        (image for image in folder.rglob("*")
         if image.is_file() and image.suffix.lower() in {".jpg", ".jpeg", ".png"}),
        key=lambda image: image.relative_to(folder).as_posix(),
    )
    if not images:
        raise ValueError(f"No letter images found in {folder}")

    pdf = SimpleDocTemplate(
        str(output.with_suffix(".pdf")),
        pagesize=letter,
        leftMargin=0.75 * inch,
        rightMargin=0.75 * inch,
        topMargin=0.75 * inch,
        bottomMargin=0.75 * inch,
        title=title,
    )
    styles = getSampleStyleSheet()
    fonts = load_pdf_fonts()
    for name in ("Title", "Heading2", "BodyText"):
        styles[name].fontName = fonts[0].fontName
    story = [Paragraph(pdf_text(title, fonts), styles["Title"])]
    markdown = [f"# {markdown_text(title)}\n\n"]
    column_width = pdf.width / 2
    for image_path in images:
        heading = letter_heading(image_path, century)
        text = image_path.with_suffix(".txt").read_text(encoding="utf-8-sig")
        link = image_link(image_path, output.parent)
        markdown.append(
            f"## {markdown_text(heading)}\n\n"
            f"![{markdown_text(heading)}]({link})\n\n"
            f"{markdown_text(text).replace(chr(10), '  ' + chr(10))}\n\n"
        )

        image = Image(str(image_path))
        scale = min(
            (column_width - 12) / image.imageWidth,
            (pdf.height - 72) / image.imageHeight,
        )
        image.drawWidth = image.imageWidth * scale
        image.drawHeight = image.imageHeight * scale
        transcript = Paragraph(
            pdf_text(text, fonts), styles["BodyText"]
        )
        story.extend([
            Paragraph(pdf_text(heading, fonts), styles["Heading2"]),
            Table(
                [[image, transcript]],
                colWidths=[column_width, column_width],
                style=[("VALIGN", (0, 0), (-1, -1), "TOP")],
                splitByRow=1,
                splitInRow=1,
            ),
            Spacer(1, 12),
        ])

    pdf.build(story)
    output.write_text("".join(markdown), encoding="utf-8")
    return len(images)


if __name__ == "__main__":
    pnum = create_documents(img_path, Path(docname), title, century)
    print(f"Created {docname} & {Path(docname).with_suffix('.pdf')} "
          f"with {pnum} letter pages.")
