Read AGENTS.md and docs/PROGRESS.md. Execute only this stage.

Build a bounded local PDF rendering worker using PyMuPDF. Preserve selected page order, collate copies, apply actual grayscale or colour, limit memory and execution time, and keep output private. Provide a guarded operator download and cleanup after 30 minutes including startup cleanup. Ensure partial failures and crashes do not double-process jobs. Test 3 pages x 2 copies = 6 pages, grayscale pixel equality, colour preservation, selection, expiry, access and failure recovery. Document raster quality limitations.

Follow the verification and reporting instructions in AGENTS.md.
