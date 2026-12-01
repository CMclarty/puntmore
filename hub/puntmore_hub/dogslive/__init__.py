"""Live dogs fair prices: odd v even and inside v outside, worked from a greyhound race's win
market on the Hub and posted to Render about once a second (`docs/dataflow.md`, "Live dogs
fair prices").

Its own service, `puntmore dogslive` (unit `puntmore-dogslive.service`), off unless
`PUNTMORE_DOGSLIVE=1`. Slice 1 has one price source, the dummy (`source.py`): invented prices,
no page loaded. The sums are Callum's (`sums.py`); the posting loop is `service.py`.
"""
