# 05 — Ask Daraz once for a product, however many drafts wait for it

**What to build:** In a campaign many sources post the same products within seconds. `_MerchantRun.convert` (`backend/app/links/conversion.py`) asks the cache before it takes the operator's turn with Daraz. Once jobs run side by side (ticket 02), ten drafts with the same product all miss the cache, then each waits its turn and calls Daraz. Ask the cache again inside the turn, so the first call serves the rest. This raises the real ceiling without calling Daraz any faster.

**Blocked by:** nothing. It matters once 02 is in.

**Status:** ready-for-agent

- [x] Inside `MerchantPacer.turn`, before `adapter.generate`, the cache is asked again; a hit is recorded as cached and the turn is given up without a call and without spending the gap.
- [x] Links served from the cache never wait for the pacer.
- [x] Within one draft, the same product appearing twice is generated once.
- [x] A log line per draft: links from cache, links generated, seconds spent waiting for the turn. It is what ticket 07 is judged by.
- [x] Tests: ten drafts with the same uncached product, converted side by side → one call to the merchant, nine cached; a cached link in a draft queued behind twenty uncached ones → recorded without waiting; a draft with the product twice → one call; a failed generation is not cached and the next draft tries again.

## Comments

**2026-12-08 — implemented on `feature/05-ask-daraz-once-per-product`.**

- Inside the operator's turn with the merchant the cache is asked again, and a converted link is recorded before the turn is given up, so drafts converting side by side ask Daraz once for a product. A turn given up without a call costs the next call no gap.
- The gap still counts from when the last call to Daraz ended. Its size is unchanged (ticket 07).
- A log line per draft and merchant, `links converted`, with `from_cache`, `generated`, `failed` and `waited_seconds`.
- Not done as written:
  - "Links served from the cache never wait for the pacer" holds for a link known when its draft starts. A link that becomes known while its draft waits for the turn still waits for the turns ahead of it, each with its gap.
  - Tests: 5 drafts side by side, not 10; 2 drafts asking Daraz ahead of the known one, not 20. The tests for a product twice in one draft, a known link not waiting, and a failed link asked for again describe behaviour that was already there.
- Not covered: when a connection expires, drafts already waiting for their turn each make one refused call. A product linked once with a SKU and once without is two products to the cache.
