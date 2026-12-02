"""The Betfair reader for the live dogs tool (`python -m dogsreader`, unit puntmore-dogsreader).

Its own service, apart from the Scraper (Callum, 1 Dec 2026: "It's a different use case") and
from `hub/` (which never loads a page): one Chrome with its own profile and data dir, on the
Hub's virtual screen, signed in to Betfair, reading the greyhound card and ONE race page, the
race in focus, once a second. It hands the Hub's live dogs service one small file a second
(`handoff.py`); the Hub does the sums and posts to Render. AGENTS.md has the rules.
"""
