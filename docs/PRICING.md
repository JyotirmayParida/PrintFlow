# Page selection and INR quotations

The [pricing service](../backend/app/services/pricing.py) accepts all or a
comma-separated sequence of positive page numbers and inclusive ranges.
Input is bounded to 160 characters. Spaces and tabs around numbers, hyphens
and commas are accepted. Every endpoint must be within the source before
a range expands. Empty parts, zero, leading zeros, signs, malformed and
descending ranges are rejected. A set removes repeats and overlaps. Sorting
returns ascending, one-based document order. A confirmed selection is stored as
comma-separated integers such as 1,2,3,6,8,9,10 for future rendering.

The server calculates impressions = unique selected pages × copies. The amount
equals impressions × unit rate in integer paise. Defaults are 200 paise for
mono and 1000 for colour. Copies are integers from 1 to 5. The browser formats
the decimal display using digits, with no floating-point money calculation.

| Source | Selection | Mode | Copies | Impressions | Paise | INR |
| ---: | --- | --- | ---: | ---: | ---: | ---: |
| 3 | all | mono | 2 | 6 | 1200 | 12.00 |
| 4 | all | colour | 3 | 12 | 12000 | 120.00 |
| 15 | 1-5,8,10-12 | mono | 2 | 18 | 3600 | 36.00 |
| 20 | all | colour | 5 | 100 | 100000 | 1000.00 |

## Example exchange

POST /api/v1/customer/quotes with JSON and the customer CSRF header

```json
{"draft_id":"0123456789abcdef0123456789abcdef","pages":"1-3,2","copies":2,"print_mode":"mono"}
```

Example response

```json
{"draft_id":"0123456789abcdef0123456789abcdef","quote_id":"abcdef0123456789abcdef0123456789",
 "source_page_count":3,"selected_pages":[1,2,3],"selected_page_count":3,
 "print_mode":"mono","copies":2,"unit_price_paise":200,"impressions":6,
 "total_amount_paise":1200,"currency":"INR","expires_at":"2026-12-23T16:20:00Z"}
```

The only current quotation belongs to its draft and ticket. It has a random
revision and a deadline equal to the earlier of five minutes or draft expiry.
Editing in the UI discards the local quote. The next successful quote replaces
the stored revision. Confirmation accepts only the draft and quote identifiers.
The server rechecks the file and computes the price again using the saved
preferences and current settings. A mismatch returns 409 and requires another
review. Expiration returns 410 while the row exists. An already removed draft
returns 404. Client-supplied totals, rates and owner fields are rejected.
Historical totals come from immutable pricing snapshots. No payment is verified.
