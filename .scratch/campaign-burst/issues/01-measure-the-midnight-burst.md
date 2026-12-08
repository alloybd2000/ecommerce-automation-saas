# 01 — Measure the midnight burst before the evidence is gone

**What to build:** Nothing shipped: numbers from production for the burst of 2026-12-08 00:00 to 01:00 Bangladesh time (2026-12-07 18:00 to 19:00 UTC), written into this ticket. They say which ceiling was actually hit and give the "before" figure for ticket 11.

**Blocked by:** nothing.

**Status:** ready-for-human

- [ ] Run the two queries under "What was not verified" in `docs/research/slow-pipeline-under-a-campaign-burst.md` (job waits and run times from `procrastinate_events`; pickups from `listener_pickups`) for that hour. Paste the results here.
- [x] Count Daraz generator calls per minute per operator. A cache row's `expires_at` is 7 days after the call:

  ```sql
  select user_id,
         date_trunc('minute', expires_at - interval '7 days') as minute,
         count(*) as links_generated
  from affiliate_link_cache
  where expires_at - interval '7 days'
        between '2026-12-07 18:00+00' and '2026-12-07 19:30+00'
  group by 1, 2
  order by 1, 2;
  ```

  Well under 40 a minute means the Daraz gap was not the limit that night; the single worker was.
- [ ] Count drafts still in converting, and drafts waiting as Duplicates, from that hour.
- [ ] Search the Render logs of that hour for `429`, `FloodWait` and `Max client connections`. Note how far back the logs go.
- [ ] Note the number of posts picked up in the hour: it sizes the burst test in ticket 11.

## Comments

**2026-12-08 — Daraz generator calls (second checkbox).** Query run in the Supabase SQL Editor; the export also holds rows from 17:39 UTC, so the window was widened a little.

| Operator (`user_id` starts) | Links generated | Busiest minute | First row | Last row |
|---|---|---|---|---|
| `556de714` | 18 | 5 (18:05 UTC) | 18:05 | 19:09 |
| `899ac5e5` | 33 | 7 (17:39 UTC) | 17:39 | 19:08 |
| `be868de4` | 23 | 4 (19:07 UTC) | 17:56 | 19:07 |

- 74 new links in about 90 minutes across three operators. The busiest minute for any operator was 7, against a ceiling of about 40. Most minutes with any call had one.
- **The Daraz gap was not reached that night.** It is not what made conversion slow. This counts new products only: links served from the cache and failed generations leave no row.
- No operator has a row between 18:30 and 19:06 UTC (00:30 to 01:06 Bangladesh time); all three then have 4 within 19:07 to 19:09. The database log shows checkpoint writes falling at the same time (18:38 UTC on). Either the burst ended, or the backend stalled or slept for half an hour. The job-events query (first checkbox) and the Render logs (fourth) tell which.
- The three operators' busy minutes match (17:59, 18:04, 19:07 to 19:09), so they listen to many of the same sources.
- Effect on ticket 07: no evidence yet for shortening the gap. Tickets 02 and 05 come first; revisit 07 with the burst test's numbers.

