"""The reader's settings: from `dogsreader/.env` (git-ignored; `.env.example` lists every name)
and the environment, the environment winning.

The .env file is read into a dict, never into the process environment, so the Betfair login is
not in the environment Chrome or anything else this process starts would inherit. The login is
read only when a sign-in is about to be sent (`credentials`), and never logged or written.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Mapping, Optional

HERE = Path(__file__).resolve().parent
ENV_FILE = HERE / ".env"
LOGIN_NAMES = ("BETFAIR_USERNAME", "BETFAIR_PASSWORD")


def read_env_file(path: Path = ENV_FILE) -> dict[str, str]:
    out: dict[str, str] = {}
    try:
        text = Path(path).read_text()
    except OSError:
        return out
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        out[key.strip()] = value.strip().strip('"').strip("'")
    return out


def _get(name: str, file: Mapping[str, str], default: str) -> str:
    raw = os.environ.get(name)
    if raw is not None and raw.strip():
        return raw.strip()
    raw = file.get(name)
    return raw.strip() if raw is not None and raw.strip() else default


def _flag(raw: str) -> bool:
    return raw.strip().lower() not in ("", "0", "false", "no", "off")


@dataclass(frozen=True)
class Settings:
    enabled: bool                 # PUNTMORE_DOGSREADER=1 turns it on
    data_dir: Path                # its own: never the Scraper's
    profile_dir: Path             # its own Chrome profile
    chrome_path: str
    env_file: Path = ENV_FILE
    live: bool = False            # PUNTMORE_DOGSREADER_LIVE=1: hand prices over as live (else OBSERVE)

    @property
    def live_file(self) -> Path:
        return self.data_dir / "live.json"

    @property
    def status_file(self) -> Path:
        return self.data_dir / "status.json"

    def with_overrides(self, **kw) -> "Settings":
        return replace(self, **kw)


def load(env_file: Path = ENV_FILE) -> Settings:
    file = read_env_file(env_file)
    data = Path(_get("DOGSREADER_DATA_DIR", file, str(HERE / "data")))
    return Settings(
        enabled=_flag(_get("PUNTMORE_DOGSREADER", file, "0")),
        data_dir=data,
        profile_dir=Path(_get("DOGSREADER_PROFILE_DIR", file, str(data / "profile"))),
        chrome_path=_get("DOGSREADER_CHROME_PATH", file, "/usr/bin/google-chrome"),
        env_file=env_file,
        live=_flag(_get("PUNTMORE_DOGSREADER_LIVE", file, "0")),
    )


def credentials(cfg: Settings) -> Optional[tuple[str, str]]:
    """The Betfair login (Callum: "it's a dummy account"), or None unless both are set. Read at
    the moment of a sign-in, from .env (or the environment)."""
    file = read_env_file(cfg.env_file)
    user = _get("BETFAIR_USERNAME", file, "")
    password = _get("BETFAIR_PASSWORD", file, "")
    return (user, password) if user and password else None


def chrome_env(environ: Optional[Mapping[str, str]] = None) -> dict[str, str]:
    """The environment Chrome is started with: this process's, less the Betfair login names."""
    env = dict(os.environ if environ is None else environ)
    for name in LOGIN_NAMES:
        env.pop(name, None)
    return env
