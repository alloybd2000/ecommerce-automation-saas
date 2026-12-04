# LinkResultRow

**Table:** `link_results`  
**Defined in:** `backend/app/models.py` (`LinkResultRow`)

## Purpose

What the link pipeline made of one link in a draft: what it is, where it sits in the post, and its affiliate link or failure reason. It mirrors `app.links.pipeline.LinkResult`.

## Fields

"null" means the column is nullable; every other column is `NOT NULL`.

| Field | Type | Constraints | Meaning |
| --- | --- | --- | --- |
| `id` | uuid | PK | |
| `draft_id` | uuid | FK `drafts.id`, unique with `position` | The draft |
| `position` | int | unique with `draft_id` | The link's place among the draft's links, in reading order |
| `location` | jsonb | | Where the link is in the content (`Location.to_json()`) |
| `original_url` | text | | The URL as forwarded |
| `resolved_url` | text | null | Where it led once expanded, when different |
| `merchant` | varchar(32) | null | The merchant adapter's ID, for a merchant link |
| `product_key` | varchar(100) | null | The product, as the cache keys it |
| `clean_url` | text | null | The product URL without anyone's affiliate tag |
| `affiliate_url` | text | null | The operator's affiliate link, once made |
| `status` | varchar(32) | | `LinkStatus`: `pending`, `converted`, `cached`, `failed`, `unresolved`, `other`, `removed` |
| `error` | text | null | Why it failed or could not be resolved |

## Relationships

Many-to-one to [`drafts`](draft.md), `ON DELETE CASCADE`.

## Use cases

| Operation | Business action | Where |
| --- | --- | --- |
| Create | Store one row per link when a draft's links are processed | `backend/app/links/drafts.py` `process_links` |
| Read | Load a draft's links to build the preview and summary | `backend/app/links/drafts.py` `link_results` |
| Read | Find the links still waiting to be converted | `backend/app/links/conversion.py` `convert` |
| Update | Record each link's result: converted, cached or failed | `backend/app/links/conversion.py` `record` |
| Update | Retry: failed links go back to `pending` | `backend/app/links/drafts.py` `retry_failed_links` |
| Delete | Only by cascade, when the draft is deleted | `backend/app/review.py` `_act`; `backend/app/publishing.py` `finish` |

## Notes

None.
