"""Short-lived PDF inspector. stdin contains only the bounded document."""

import math
import os
import sys
import uuid


def limit_memory():
    limit = 256 * 1024 * 1024
    if os.name == "nt":
        import win32api
        import win32job

        job = win32job.CreateJobObject(None, uuid.uuid4().hex)
        kind = win32job.JobObjectExtendedLimitInformation
        info = win32job.QueryInformationJobObject(job, kind)
        info["BasicLimitInformation"]["LimitFlags"] = win32job.JOB_OBJECT_LIMIT_PROCESS_MEMORY
        info["ProcessMemoryLimit"] = limit
        win32job.SetInformationJobObject(job, kind, info)
        win32job.AssignProcessToJobObject(job, win32api.GetCurrentProcess())
        return job
    import resource

    resource.setrlimit(resource.RLIMIT_AS, (limit, limit))


def inspect_pdf(max_pages):
    import pymupdf as pdf

    pdf.TOOLS.mupdf_display_errors(False)
    pdf.TOOLS.mupdf_display_warnings(False)
    with pdf.open(stream=sys.stdin.buffer.read(), filetype="pdf") as doc:
        if not doc.is_pdf or doc.is_repaired:
            return 0
        if doc.needs_pass or doc.is_encrypted or doc.xref_get_key(-1, "Encrypt")[0] != "null":
            return -1
        if not 1 <= doc.page_count <= max_pages:
            return -2
        if doc.xref_length() > 50000:
            return 0
        for page in doc:
            for box in (page.mediabox, page.rect):
                if not all(
                    math.isfinite(n) and 1 <= n <= 2000 for n in (box.width, box.height)
                ):
                    return -3
            # Parse drawing operators without running actions or producing a raster.
            page.get_displaylist(annots=False)
        if doc.is_repaired or pdf.TOOLS.mupdf_warnings():
            return 0
        return doc.page_count


if __name__ == "__main__":
    if os.name == "nt":
        import site

        site.addsitedir(sys.argv[2])
    guard = limit_memory()
    try:
        count = inspect_pdf(int(sys.argv[1]))
    except Exception:
        count = 0
    print(count)
