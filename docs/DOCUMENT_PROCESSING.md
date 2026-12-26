# Private PDF intake

## Request and validation

```mermaid
flowchart TD
  A[Customer POST] --> B[Session, Origin and CSRF checks]
  B --> C[Validate headers and reserve upload slot]
  C --> D[Read bounded body]
  D --> E[Isolated PyMuPDF worker]
  E --> F[Recheck session and draft capacity]
  F --> G[Write temporary file and publish atomically]
  G --> H[Commit draft metadata]
  H --> I[Return safe metadata]
```

POST /api/v1/customer/drafts uses a raw application/pdf body. Send the
percent-encoded display name in X-PDF-Name, e.g. Lecture%20notes.pdf, and
the customer X-CSRF-Token from the existing bootstrap. Do not wrap the body
in multipart. This permits authentication before reading the file and a
single byte counter on both fixed-length and chunked requests.

Example 201 response with illustrative values

```json
{"draft_id":"0123456789abcdef0123456789abcdef","display_name":"Lecture notes.pdf",
 "source_page_count":3,"file_size_bytes":2048,"expires_at":"2026-12-23T16:30:00Z"}
```

The filename must be printable, at most 120 characters and end in .pdf.
Normalization and checks reject separators, path traversal, Windows device
names and unsafe characters. The server uses a separate random 32-hex key.
The name is never used to open a path.

The default receive limit is 5 MiB (5,242,880 bytes). Two slots cover
receiving, analysis and publication. Each body is buffered in bounded memory,
with a 45-second receive deadline. Interrupted uploads release their slot.
The parser runs outside the event loop in a child interpreter with a 10-second
timeout. On Windows a Job Object sets a 256 MiB process memory limit before
importing PyMuPDF. The worker receives bytes on stdin and reports a count or
fixed error code. Its stderr is suppressed. It checks PDF header and end marker,
encryption including blank-password encryption, parser repair and warnings,
page count (1–20), cross-reference length (at most 50,000) and finite page
dimensions (1–2,000 points per side for media and visible boxes). It parses
page display lists without annotations. It executes no embedded actions.
Intake generates no thumbnail or printed output. This conservative policy can reject
unusual readable PDFs. It is neither antivirus scanning nor an OS security sandbox.

## Files and recovery

The namespace is the configured database filename plus .files next to the database.
For the default installation this is runtime/data/printflow.db.files, containing
temp, uploads and reserved outputs directories. Every disposable test database
has a distinct namespace. Keep these folders private and under the same Windows
account. No static route exists. Only authenticated local operators can download READY outputs. Never share the
runtime folder. Back up or restore the database and matching files together.

The default total storage budget is 256 MiB. The SQLite writer reservation
serializes quota checks, publication and cleanup. Save writes a new temporary
file, flushes and syncs it, then uses a same-volume atomic rename. A failed
publish removes the partial file. A failed commit removes the newly published
file. Startup and periodic reconciliation retry abandoned temporary files and
orphaned inputs using the database as the ownership authority. Only opaque
keys in the private storage areas are eligible. Paths resolving outside their
expected location are rejected. The upload never enters a public directory.

Before quoting, confirming and approving, the service verifies size and SHA-256
against the validated input. The same file remains in place on confirmation.
Only metadata and a checksum are stored in SQLite. Unconfirmed drafts expire
after 15 minutes. See [Order management](ORDER_MANAGEMENT.md) for confirmed inputs.

## Failure responses

Errors return a sanitized detail message. 401 indicates expired access, 403 a
failed origin or CSRF check, 408 an interrupted stream, 413 a byte limit, 415 a
format mismatch, 422 invalid PDF or preferences, 429 busy slots, 503 unavailable
storage and 507 a full private budget. Use sample files during testing.

Design reference: [OWASP File Upload Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html).

## Output boundary

[Virtual printing](VIRTUAL_PRINTER.md) produces validated output bytes in a
separate memory-limited process. The supervisor checks the total storage
budget under the same SQLite write reservation as uploads. Temp and outputs
must support same-volume hard links on local NTFS. The output is never served
as a public directory. Once READY, input bytes are eligible for cleanup.
Output expiry removes download access immediately, followed by periodic deletion.
