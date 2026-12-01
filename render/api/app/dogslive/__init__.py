"""Live dogs fair prices (`dogslive` grant, on `me`): Render only relays.

The Hub works the fair prices (odd v even, inside v outside) from a greyhound race's win market
and posts the whole state about once a second (`POST /api/dogs-live/state`, the `ingest`
grant). Render keeps the newest in memory with the time it arrived (`store.LiveStore`; a restart
loses it and the next post, within a second or two, fills it again) and hands it to the page as
a Server-Sent Events stream and as JSON. Nothing is stored in the database, nothing is priced
here, and Render never loads Betfair (the register, 1 Dec 2026).
"""
