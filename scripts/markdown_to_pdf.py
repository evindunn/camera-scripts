#!/usr/bin/env python3

"""Render Markdown photo reports as printable PDFs with embedded local images.

Supports headings, paragraphs, emphasis, links, lists, code, and standalone local
images. Each second-level heading starts a page. The source Markdown and its
linked images are retained; rendering creates no intermediate files.
"""

import argparse
import html
import io
import pathlib
import sys
import urllib.parse

import markdown_it
import PIL.Image
import reportlab
import reportlab.lib.colors
import reportlab.lib.pagesizes
import reportlab.lib.styles
import reportlab.pdfbase.pdfmetrics
import reportlab.pdfbase.ttfonts
import reportlab.platypus


def register_fonts() -> None:
    """Register ReportLab's bundled fonts for portable Unicode typography."""
    directory = pathlib.Path(reportlab.__file__).parent / "fonts"
    for name, filename in (
        ("Review", "Vera.ttf"), ("Review-Bold", "VeraBd.ttf"),
        ("Review-Italic", "VeraIt.ttf"), ("Review-BoldItalic", "VeraBI.ttf"),
    ):
        reportlab.pdfbase.pdfmetrics.registerFont(
            reportlab.pdfbase.ttfonts.TTFont(name, str(directory / filename))
        )
    reportlab.pdfbase.pdfmetrics.registerFontFamily(
        "Review", normal="Review", bold="Review-Bold", italic="Review-Italic", boldItalic="Review-BoldItalic"
    )


def inline_markup(tokens: list) -> str:
    """Translate parsed inline Markdown into escaped ReportLab markup."""
    parts = []
    for token in tokens:
        if token.type == "text":
            parts.append(html.escape(token.content))
        elif token.type in ("strong_open", "strong_close", "em_open", "em_close"):
            tag = "b" if token.type.startswith("strong") else "i"
            parts.append(f"<{'/' if token.type.endswith('close') else ''}{tag}>")
        elif token.type == "code_inline":
            parts.append(f'<font name="Courier">{html.escape(token.content)}</font>')
        elif token.type == "link_open":
            target = html.escape(token.attrGet("href") or "", quote=True)
            parts.append(f'<a href="{target}" color="#24465a">')
        elif token.type == "link_close":
            parts.append("</a>")
        elif token.type == "softbreak":
            parts.append(" ")
        elif token.type == "hardbreak":
            parts.append("<br/>")
        else:
            raise ValueError(f"Unsupported inline Markdown: {token.type}")
    return "".join(parts)


def image_flowable(token: object, source: pathlib.Path, width: float) -> reportlab.platypus.Image:
    """Embed a local preview, preserving its aspect ratio and limiting height.

    :param token: Parsed Markdown image token.
    :param source: Source Markdown path used to resolve relative images.
    :param width: Maximum printed width in points.
    :returns: A centered image no taller than 300 points.
    :raises ValueError: If the image uses a remote URL.
    """
    target = urllib.parse.urlsplit(token.attrGet("src") or "")
    if target.scheme or target.netloc:
        raise ValueError("PDF previews must be local image paths.")
    path = source.parent / urllib.parse.unquote(target.path)
    with PIL.Image.open(path) as image:
        scale = min(width / image.width, 300 / image.height, 1)
        dimensions = (image.width * scale, image.height * scale)
    result = reportlab.platypus.Image(str(path), width=dimensions[0], height=dimensions[1])
    result.hAlign = "CENTER"
    result.spaceAfter = 16
    return result


def render_pdf(source: pathlib.Path, output: pathlib.Path) -> None:
    """Render a Markdown report without replacing existing output.

    :param source: Markdown document with local image links.
    :param output: New PDF destination.
    :raises ValueError: If unsupported Markdown is encountered.
    :raises OSError: If an input is missing or the output exists.
    """
    source = source.expanduser().resolve()
    if output.exists():
        raise FileExistsError(f"Output already exists: {output}")
    register_fonts()
    styles = reportlab.lib.styles.getSampleStyleSheet()
    for name in ("BodyText", "Title", "Heading1", "Heading2", "Heading3"):
        styles[name].fontName = "Review-Bold" if name != "BodyText" else "Review"
        styles[name].textColor = reportlab.lib.colors.HexColor("#202930")
    styles["BodyText"].fontSize = 10
    styles["BodyText"].leading = 14
    styles["BodyText"].spaceAfter = 11
    styles["Title"].fontSize = 22
    styles["Title"].leading = 27
    styles["Heading2"].fontSize = 14
    styles["Heading2"].leading = 19
    styles["Heading2"].spaceAfter = 13
    styles.add(reportlab.lib.styles.ParagraphStyle(
        "ListBody", parent=styles["BodyText"], leftIndent=16, firstLineIndent=0, bulletIndent=0,
    ))
    buffer = io.BytesIO()
    document = reportlab.platypus.SimpleDocTemplate(
        buffer, pagesize=reportlab.lib.pagesizes.letter,
        rightMargin=48, leftMargin=48, topMargin=40, bottomMargin=44,
        title=source.stem.replace("_", " ").title(), author="Camera Scripts",
    )
    story = []
    heading = None
    section_seen = False
    lists = []
    bullet = None
    tokens = markdown_it.MarkdownIt("commonmark", {"html": False}).parse(source.read_text(encoding="utf-8"))
    for token in tokens:
        if token.type == "heading_open":
            heading = int(token.tag[1:])
            if heading == 2:
                if section_seen:
                    story.append(reportlab.platypus.PageBreak())
                section_seen = True
        elif token.type == "heading_close":
            heading = None
        elif token.type in ("bullet_list_open", "ordered_list_open"):
            lists.append(None if token.type == "bullet_list_open" else int(token.attrGet("start") or 1))
        elif token.type in ("bullet_list_close", "ordered_list_close"):
            lists.pop()
        elif token.type == "list_item_open":
            bullet = "•" if lists[-1] is None else f"{lists[-1]}."
            if lists[-1] is not None:
                lists[-1] += 1
        elif token.type == "list_item_close":
            bullet = None
        elif token.type == "inline":
            children = token.children or []
            if len(children) == 1 and children[0].type == "image":
                story.append(image_flowable(children[0], source, document.width - 12))
                continue
            style = styles["Title" if heading == 1 else f"Heading{min(heading, 3)}"] if heading else styles["ListBody" if lists else "BodyText"]
            story.append(reportlab.platypus.Paragraph(inline_markup(children), style=style, bulletText=bullet))
            bullet = None
        elif token.type in ("paragraph_open", "paragraph_close", "blockquote_open", "blockquote_close"):
            continue
        elif token.type in ("fence", "code_block"):
            story.append(reportlab.platypus.Preformatted(token.content, style=styles["Code"]))
        elif token.type == "hr":
            story.append(reportlab.platypus.HRFlowable(width="100%", spaceBefore=8, spaceAfter=12))
        else:
            raise ValueError(f"Unsupported Markdown block: {token.type}")
    if not story:
        raise ValueError("Markdown document is empty.")

    def draw_footer(canvas: object, doc: object) -> None:
        """Draw the report label and page number within the print margins."""
        canvas.saveState()
        canvas.setFont("Review", 8)
        canvas.setFillColor(reportlab.lib.colors.HexColor("#667078"))
        canvas.drawString(48, 24, "Photography review")
        canvas.drawRightString(reportlab.lib.pagesizes.letter[0] - 48, 24, str(doc.page))
        canvas.restoreState()

    document.build(story, onFirstPage=draw_footer, onLaterPages=draw_footer)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("xb") as destination:
        destination.write(buffer.getvalue())


def main() -> int:
    """Convert one Markdown path to a PDF beside it or at a chosen destination."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=pathlib.Path, help="Markdown report")
    parser.add_argument("-o", "--output", type=pathlib.Path, help="New PDF path (default: beside Markdown)")
    args = parser.parse_args()
    output = args.output.expanduser().resolve() if args.output else args.source.expanduser().resolve().with_suffix(".pdf")
    try:
        render_pdf(args.source, output)
    except (OSError, ValueError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    print(output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
