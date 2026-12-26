"""Standalone isolated child. Only validated PDF bytes leave this process."""

import hashlib
import json
import math
import site
import sys


def thumbnail(page):
    # Compare the visible view, including annotation appearances.
    return page.get_pixmap(dpi=36, alpha=False).samples


def render(pdf, source, plan):
    mono = plan["mode"] == "mono"
    dpi = plan["dpi"]
    pages = plan["pages"]
    with pdf.open(stream=source, filetype="pdf") as src, pdf.open() as out:
        if src.is_repaired or src.needs_pass or len(src) != plan["source"]:
            raise ValueError
        # Dynamic forms with missing appearances cannot be printed reliably.
        if src.is_form_pdf or src.xref_get_key(src.pdf_catalog(), "XFA")[0] != "null":
            raise ValueError
        expected = []
        for number in pages:
            page = src[number - 1]
            rect = page.rect
            w, h = (math.ceil(x * dpi / 72) for x in (rect.width, rect.height))
            if max(w, h) > 5000 or w * h > 18000000:
                raise OverflowError
            target = out.new_page(width=rect.width, height=rect.height)
            raster = (
                mono
                or page.rotation
                or page.first_annot
                or page.first_widget
                or page.get_links()
            )
            if not raster and page.get_contents():
                # Graft drawing resources only, never the page dictionary.
                target.show_pdf_page(target.rect, src, number - 1)
                if thumbnail(target) != thumbnail(page):
                    out.delete_page(-1)
                    target = out.new_page(width=rect.width, height=rect.height)
                    raster = True
            if raster:
                pix = page.get_pixmap(
                    dpi=dpi, colorspace=pdf.csGRAY if mono else pdf.csRGB, annots=True
                )
                target.insert_image(target.rect, pixmap=pix, keep_proportion=False)
                del pix
            expected.append(
                (rect.width, rect.height, hashlib.sha256(thumbnail(target)).digest())
            )
        # Reused page references can break the page tree for large collated sets.
        for _ in range(plan["copies"] - 1):
            for i in range(len(pages)):
                out.fullcopy_page(i)
        data = out.tobytes(garbage=4, deflate=True, no_new_id=True)
        if len(data) > plan["limit"]:
            raise OverflowError
    with pdf.open(stream=data, filetype="pdf") as check:
        sequence = expected * plan["copies"]
        if check.is_repaired or len(check) != len(sequence) or check.embfile_count():
            raise ValueError
        for page, (width, height, digest) in zip(check, sequence, strict=True):
            if abs(page.rect.width - width) > 0.01 or abs(page.rect.height - height) > 0.01:
                raise ValueError
            if page.first_annot or page.first_widget or page.get_links():
                raise ValueError
            pixels = thumbnail(page)
            if hashlib.sha256(pixels).digest() != digest:
                raise ValueError
            if mono and not pixels[::3] == pixels[1::3] == pixels[2::3]:
                raise ValueError
        for xref in range(1, check.xref_length()):
            keys = check.xref_get_keys(xref)
            if set(keys).intersection({"AA", "OpenAction", "JS", "EF", "EmbeddedFiles"}):
                raise ValueError
            if check.xref_get_key(xref, "S")[1] in ("/JavaScript", "/Launch", "/URI", "/GoToR"):
                raise ValueError
    return data


if __name__ == "__main__":
    # Wait for the parent to attach the memory and lifetime guard.
    plan = json.loads(sys.stdin.buffer.readline())
    site.addsitedir(sys.argv[1])
    import pymupdf

    pymupdf.TOOLS.mupdf_display_errors(False)
    pymupdf.TOOLS.mupdf_display_warnings(False)
    try:
        result = render(pymupdf, sys.stdin.buffer.read(), plan)
    except (OverflowError, MemoryError):
        sys.exit(3)
    except Exception:
        sys.exit(4)
    sys.stdout.buffer.write(hashlib.sha256(result).digest() + result)
