# Public vs. private fields

Every page an anonymous visitor or an unrelated logged-in user can reach — the public found-items
board (`/board/`) and the public item-detail page (`/items/<code>/` for anyone who isn't the
reporter or Security) — is built exclusively from `items/public.py`'s `PublicItemView` dataclass.
That module never imports `PrivateDetail`, never touches the reporter's account, and only exposes
the fields listed below — so there is no field left to accidentally leak through a template change,
rather than relying on template discipline alone. See `items/tests.py`'s `PublicBoardPrivacyTest`
for the test that checks this holds for every item status.

## `Item` — public fields

These are safe for anyone to see on a found item that's still publicly listed (see "When an item
stops being public" below):

| Field | Notes |
|---|---|
| `item_code` | e.g. `EUR-0012` — the only identifier ever shown publicly |
| `title` | |
| `description` | Truncated to 140 characters on the board list; full text on the detail page |
| `colour`, `brand` | |
| `category` | Shown by name only, e.g. "Laptop" |
| `location` | **Parent-level only** — "Block 34", never "Block 34 / Room 301" |
| `created_at` (as `date`) | The date the report was logged, not the exact time |
| `status` / `status_display` | |
| Photo URLs | Served through `items.views.serve_photo`, never a raw `/media/...` path — see below |

## `Item` — private fields (never on a public page)

| Field | Where it's actually used |
|---|---|
| `reporter` (the finder's account) | Shown only to the reporter themself and to Security, on the owner/Security item-detail view |
| `finder_note` | Security-only (walk-in intake note) |
| `event_time` (exact time) | Only the report *date* is public; the precise time isn't |
| `disposal_warning_sent` | Internal bookkeeping for `age_items`, never rendered to a user at all |

## `PrivateDetail` (hidden verification Q&A) — always private

A found item's hidden question/answer pairs are the mechanism a claimant must pass to prove
ownership, so they are **encrypted at rest** (`core.crypto.encrypt_answer`, Fernet) and are
decrypted in exactly one place: the Security full item-detail view, via
`PrivateDetail.objects.for_item(item)`. No other code path — not the public board, not the owner's
own view of their found report, not the claim form — ever sees the plaintext answer. The claim
verification flow (`claims.services.verify_and_record`) decrypts an answer only in memory, to
compare it against what a claimant typed, and stores nothing but a boolean (`VerificationAnswer.
is_correct`) — the raw submitted text and the decrypted expected answer are both discarded
immediately after the comparison.

## `User` — never exposed publicly

A reporter's or claimant's `email`, `reg_no` (registration/employee number), and `phone` are never
shown on any public page. They're visible only to:
- the user themself (their own profile);
- Security, on the full item-detail view and during claim review (to identify who they're dealing
  with in person);
- an Administrator, via Django admin.

## When an item stops being public

A found item drops out of the public board and public detail view the moment it's `HANDED_OVER` or
`DISPOSED` (`items.public.EXCLUDED_FOUND_STATUSES`) — it's no longer anyone's business once it's
back with its owner or gone. `Item.is_visible_to(user)` is the one rule that decides this for both
the detail page and its photos, so the two can never disagree:

```python
def is_visible_to(self, user):
    if user.is_authenticated and (user.pk == self.reporter_id or user.is_security()):
        return True
    return self.kind == self.KIND_FOUND and self.status not in ('HANDED_OVER', 'DISPOSED')
```

## Photos

Item photos (`ItemPhoto`) and a handover's proof photo (`Handover.proof_photo`) are never linked by
their raw `/media/...` URL. Every template renders them through a permission-checked Django view —
`items.views.serve_photo` (re-checks `Item.is_visible_to`) or `custody.views.serve_handover_photo`
(Security-only) — so a photo stops being servable the instant its item is handed over or disposed,
instead of staying reachable forever at whatever URL a page once rendered. Every uploaded photo is
also stripped of EXIF/GPS metadata before it's saved (`items.services.process_photo`), so a found
item's photo can never leak the finder's location or device information.
