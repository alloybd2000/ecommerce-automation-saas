# 05 — Album changes are mirrored item by item

**What to build:** For a followed album, a caption edit, a replaced item and a deleted item are mirrored by position, in the master channel and every destination channel.

**Blocked by:** 03, and 01 for replacing media.

**Status:** ready-for-agent

- [ ] The followed-post record keeps the album's message IDs in order, at the source and everywhere it was sent, and which items remain.
- [ ] Caption edit: converted and applied to the item that carries the caption, by the rules of 03 and 04.
- [ ] Item replaced: the same position is replaced everywhere.
- [ ] Item deleted: the same position is deleted everywhere. If it carried the caption, the caption is put on the first remaining item.
- [ ] Every item deleted, together or one after another: a source deletion (02), with one deletion record.
- [ ] A waiting album draft follows the same changes and publishes what remains.
- [ ] Tests: caption edited; second photo replaced; second of three deleted; first (captioned) of three deleted → caption on the next; all deleted one by one → record once; waiting album loses an item, then Publish now → two items sent.

## Comments
