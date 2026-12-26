Read AGENTS.md and docs/PROGRESS.md. Execute only this stage.

Build the PDF intake and quote API. Validate actual readable PDF content, reject encrypted, malformed, excessive size or dimensions, enforce 5 MiB, 20 pages, 1–5 copies and valid page ranges. Support grayscale at ₹2 and colour at ₹10 per selected page per copy. Quote before confirmation, recompute server-side, prevent duplicate confirmation and expire abandoned uploads. Test file limits, invalid ranges, forged totals, retries and the three-page sample costing ₹12 for two grayscale copies.

Follow the verification and reporting instructions in AGENTS.md.
