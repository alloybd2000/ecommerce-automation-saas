# AffiliateLinkCache

**Table:** `affiliate_link_cache`  
**Defined in:** `backend/app/models.py` (`AffiliateLinkCache`)

## Purpose

An operator's affiliate link for a product, reused until it expires so the merchant is asked as little as possible. Never shared between operators.

## Fields

"null" means the column is nullable; every other column is `NOT NULL`.

| Field | Type | Constraints | Meaning |
| --- | --- | --- | --- |
| `id` | uuid | PK | |
| `user_id` | uuid | FK `users.id`, unique with `product_key` | The operator |
| `product_key` | varchar(100) | unique with `user_id` | The product; starts with the merchant's ID and a colon |
| `affiliate_url` | text | | The operator's link for it |
| `expires_at` | timestamptz | | When the entry stops being used |

## Relationships

Many-to-one to [`users`](user.md), `ON DELETE CASCADE`.

## Use cases

| Operation | Business action | Where |
| --- | --- | --- |
| Read | Before asking the merchant, look for an unexpired link for the product | `backend/app/links/conversion.py` `cached` |
| Create or update | Keep a freshly generated link (upsert on operator and product) | `backend/app/links/conversion.py` `record` |
| Delete | Saving new credentials or disconnecting drops the merchant's cached links, which may belong to another affiliate account | `backend/app/connections.py` `_forget_affiliate_links` |

## Notes

Expired entries are ignored on read and overwritten on the next conversion; nothing prunes them. The delete matches by `product_key` prefix, so it relies on the key format.
