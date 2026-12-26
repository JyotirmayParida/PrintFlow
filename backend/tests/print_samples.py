"""Synthetic sources and pixel oracle shared with the Chrome download checks."""

import sys
from pathlib import Path

import pymupdf as pdf


def sample(count, mixed=False, annotated=False, gray=False):
    with pdf.open() as doc:
        doc.set_metadata({"author": "Private fixture"})
        doc.embfile_add("ignore.txt", b"sample")
        for i in range(1, count + 1):
            width, height = ((520, 360) if i % 2 == 0 else (400, 560)) if mixed else (420, 595)
            p = doc.new_page(width=width, height=height)
            ink = (0.055, 0.15, 0.25)
            accent = (0.12, 0.49, 0.51) if i % 2 else (0.23, 0.32, 0.82)
            if gray:
                ink, accent = (0.15,) * 3, (0.4,) * 3
            p.draw_rect((0, 0, width, 12), color=None, fill=accent)
            p.insert_text(
                (32, 56),
                "PRINTFLOW    /    OUTPUT TEST",
                fontsize=12,
                fontname="hebo",
                color=ink,
            )
            p.insert_text((28, 172), f"{i:02d}", fontsize=102, fontname="hebo", color=ink)
            p.draw_circle((width - 88, 131), 43, color=None, fill=accent)
            p.insert_text((32, 214), f"Source page {i} of {count}", fontsize=16, color=ink)
            for bit in range(5):
                x = 32 + bit * 37
                p.draw_rect(
                    (x, 244, x + 29, 272),
                    color=None,
                    fill=ink if i & (1 << bit) else (0.9,) * 3,
                )
            p.draw_line((32, height - 61), (width - 32, height - 61), color=accent)
            p.insert_text(
                (32, height - 34),
                "SYNTHETIC SAMPLE     /     VIRTUAL PDF PRINTER",
                fontsize=9,
                color=ink,
            )
            if annotated:
                a = p.add_rect_annot((24, 185, 240, 225))
                a.set_colors(stroke=(1, 0, 0))
                a.update()
            if mixed and i == 3:
                p.set_rotation(90)
        return doc.tobytes()


def verify(data, sequence, mono):
    with pdf.open(stream=data, filetype="pdf") as doc:
        assert len(doc) == len(sequence) and not doc.is_repaired
        assert not doc.embfile_count() and not doc.metadata.get("author")
        for page, n in zip(doc, sequence, strict=True):
            pix = page.get_pixmap()
            marker = sum(1 << i for i in range(5) if pix.pixel(46 + 37 * i, 256)[0] < 120)
            assert marker == n, (marker, n)
            rgb = pix.samples
            assert (rgb[::3] == rgb[1::3] == rgb[2::3]) == mono
            if not mono:
                assert f"Source page {n} of" in page.get_text()
                assert abs(pix.pixel(332, 131)[0] - (30 if n % 2 else 58)) < 3
            assert not page.get_links() and not page.first_annot


if __name__ == "__main__":
    file = Path(sys.argv[1])
    count = int(sys.argv[2])
    if sys.argv[3] == "make":
        file.write_bytes(sample(count))
    else:
        sequence = [1, 2, 3] * 2 if count == 3 else [2, 5, 8] * 3
        verify(file.read_bytes(), sequence, count == 3)
        print("Verified", sequence, file.stat().st_size, "bytes")
