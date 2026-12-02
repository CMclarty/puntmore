"""Settings for the Hub.

Everything comes from environment variables (a ``.env`` in ``hub/`` is loaded if present).
Nothing operational is hard-coded, so an agent changes behaviour by editing ``.env``, never
code. See ``.env.example`` for every variable.

Scraping is not configured here: the Scraper (``scraper/``) owns every page load and its
own settings. The Hub only knows where the Scraper's data directory is.
"""
from __future__ import annotations

import dataclasses
import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(os.environ.get("PUNTMORE_HUB_ROOT", Path(__file__).resolve().parent.parent))


def _load_dotenv(path: Path) -> None:
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_dotenv(ROOT / ".env")


def _env_bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() not in ("0", "false", "no", "off", "")


def _env_bool_first(*names: str, default: bool) -> bool:
    """``_env_bool`` over the first of ``names`` that is set and non-blank (a renamed variable, then
    its old name). A blank value counts as unset, as in ``_env_first``."""
    for name in names:
        raw = os.environ.get(name)
        if raw is not None and raw.strip():
            return _env_bool(name, default)
    return default


def _env_first(*names: str, default: str) -> str:
    """The first of ``names`` that is set and non-blank (a renamed variable, then its old name)."""
    for name in names:
        raw = os.environ.get(name)
        if raw is not None and raw.strip():
            return raw
    return default


@dataclass(frozen=True)
class Settings:
    # The key the Hub posts tips to Finder on Render with (the `ingest` grant; finder.py).
    render_api_key: str = os.environ.get("PUNTMORE_RENDER_API_KEY", "")

    # Safety. Dry-run is ON unless explicitly switched off; the kill switch is a file so it can be
    # flipped with `touch` from anywhere, including by an agent, with no code change.
    dry_run: bool = _env_bool("PUNTMORE_DRY_RUN", True)
    kill_switch_file: Path = ROOT / "data" / "KILL"

    # Paths
    data_dir: Path = ROOT / "data"
    db_path: Path = ROOT / "data" / "hub.sqlite"
    sub_clients_file: Path = ROOT / "sub_clients.yaml"

    # The Scraper (scraper/) writes its heartbeat, status.json and the hub/ drop folders here:
    # the native service's data dir (in the Docker fallback, the container's /data volume).
    # PUNTMORE_WORKER_DATA / PUNTMORE_WORKER_STALE_MINUTES are the old names, still read for
    # one release when the new ones are unset.
    scraper_data_dir: Path = Path(_env_first("PUNTMORE_SCRAPER_DATA", "PUNTMORE_WORKER_DATA",
                                             default="/opt/puntmore-scraper/data"))
    scraper_stale_minutes: int = int(_env_first("PUNTMORE_SCRAPER_STALE_MINUTES",
                                                "PUNTMORE_WORKER_STALE_MINUTES", default="10"))
    # Where the Scraper's code is (the directory holding the `scraper/` package), for the console's
    # Scraper tab, which changes targets.toml through `scraper.targets` and nothing else. Default:
    # the repo this package was checked out in, so the console and the library are the same commit.
    scraper_src: Path = Path(os.environ.get("PUNTMORE_SCRAPER_SRC") or Path(__file__).resolve().parents[2])

    # Alerting and HubAI (the Hermes layer: its binary, profiles and home)
    discord_webhook: str = os.environ.get("PUNTMORE_DISCORD_WEBHOOK", "")
    hermes_bin: str = os.environ.get("PUNTMORE_HERMES_BIN", str(Path.home() / ".local" / "bin" / "hermes"))
    hermes_profile: str = os.environ.get("PUNTMORE_HERMES_PROFILE", "default")
    # The profile that gets a Scraper escalation (unhealthy_source, blocked_source) and follows
    # the runbook hub/deploy/hermes-skills/puntmore-scraper-ops; everything else goes to hermes_profile.
    hermes_scraper_profile: str = os.environ.get("PUNTMORE_HERMES_SCRAPER_PROFILE", "scraper-manager")
    hermes_home: Path = Path(os.environ.get("HERMES_HOME") or Path.home() / ".hermes")
    # AW 26 (aw26_loop.py): the daemon reads slip photos only when switched on (off until the
    # reading has been proved on real slips) and Render is configured; the `puntmore aw26`
    # commands work either way.
    aw26_read: bool = _env_bool("PUNTMORE_AW26_READ", False)
    # The profile that reads a slip photo (with the puntmore-aw26 skill),
    # how often the daemon looks for a waiting photo, and the seconds one reading may take. The
    # Hub kills a reading at budget + 60 s, which must stay under Render's STALE_AFTER (15 min,
    # render/api/app/aw26/photos.py), or Render releases the photo while HubAI is still on it.
    hermes_aw26_profile: str = os.environ.get("PUNTMORE_HERMES_AW26_PROFILE", "betting-client-manager")
    aw26_every_s: int = int(os.environ.get("PUNTMORE_AW26_EVERY_S", "60"))
    aw26_run_budget_s: int = int(os.environ.get("PUNTMORE_AW26_RUN_BUDGET_S", "600"))
    # The Bet Placer's 2-Up reader, stage 1 (placement/twoup.py): reads Render's 2-Up feed on the
    # same Render settings and records, in dry-run, what it would have placed. The daemon runs it
    # only when switched on; `puntmore placer 2up` runs one pass either way. The flat stake is a
    # test setting, not the staking logic. The account is a sub_clients.yaml entry; blank or not
    # there, a pass does nothing and says so. A row priced longer ago than the max age is skipped:
    # 5700 s, Render's slowest price tier (an hour, for games over six hours out) plus Pinnacle's
    # 30-minute plan delay plus the feed's own 5 min (Render's TWOUP_PINNACLE_MAX_AGE_S); a row
    # whose bet365 price is older than the bet365 max age (900 s) is skipped too. A board Render
    # marks stale is no-bet whatever the age.
    placer_2up: bool = _env_bool("PUNTMORE_PLACER_2UP", False)
    placer_2up_every_s: int = int(os.environ.get("PUNTMORE_PLACER_2UP_EVERY_S", "120"))
    placer_2up_account: str = os.environ.get("PUNTMORE_PLACER_2UP_ACCOUNT", "")
    placer_2up_max_age_s: int = int(os.environ.get("PUNTMORE_PLACER_2UP_MAX_AGE_S", "5700"))
    placer_2up_bet365_max_age_s: int = int(os.environ.get("PUNTMORE_PLACER_2UP_BET365_MAX_AGE_S", "900"))
    placer_flat_stake: float = float(os.environ.get("PUNTMORE_PLACER_FLAT_STAKE", "10.0"))
    # Live dogs fair prices (dogslive/): its own service, `puntmore dogslive` (unit
    # puntmore-dogslive.service), which works the fair prices on the Hub and posts them to Render
    # about once a second on the same Render settings (the key's `ingest` grant). Off unless set.
    dogslive: bool = _env_bool("PUNTMORE_DOGSLIVE", False)
    # Where its prices come from: "dummy" (the default, invented prices) or "betfair", the Betfair
    # reader's hand-off file (dogsreader/, its own service; dogslive/betfair.py reads the file).
    dogslive_source: str = os.environ.get("PUNTMORE_DOGSLIVE_SOURCE", "dummy").strip().lower() or "dummy"
    dogsreader_file: Path = Path(os.environ.get("PUNTMORE_DOGSREADER_FILE", "").strip()
                                 or ROOT.parent / "dogsreader" / "data" / "live.json")
    # PUNTMORE_ESCALATE_TO_LOCAL_AI is the old name, still read when the new one is unset.
    escalate_to_hubai: bool = _env_bool_first("PUNTMORE_ESCALATE_TO_HUBAI", "PUNTMORE_ESCALATE_TO_LOCAL_AI",
                                              default=True)
    alert_dedup_hours: float = float(os.environ.get("PUNTMORE_ALERT_DEDUP_HOURS", "6"))

    timezone: str = os.environ.get("PUNTMORE_TZ", "Europe/London")

    # The Hub Console (`puntmore web`). Bound to localhost by default: binding to a LAN address
    # exposes the actions to anyone on the LAN, so the token is then required. A blank token
    # disables every action; the read-only views still work.
    web_bind: str = os.environ.get("PUNTMORE_WEB_BIND", "127.0.0.1:8090")
    web_token: str = os.environ.get("PUNTMORE_WEB_TOKEN", "")
    llama_url: str = os.environ.get("PUNTMORE_LLAMA_URL", "http://127.0.0.1:8080")
    # The https base of Render, for its /api/ready health gate. Blank = not configured.
    render_http: str = os.environ.get("PUNTMORE_RENDER_HTTP", "")

    # Tipster emails (mail.py): one mailbox polled over IMAP (SSL) on this box, never on Render.
    # A blank host means not configured and the poll is a no-op. Which senders are tipsters, and
    # which parser reads each, is the tipsters file (tipsters.example.toml), re-read every poll.
    imap_host: str = os.environ.get("PUNTMORE_IMAP_HOST", "")
    imap_port: int = int(os.environ.get("PUNTMORE_IMAP_PORT", "993"))
    imap_user: str = os.environ.get("PUNTMORE_IMAP_USER", "")
    imap_password: str = os.environ.get("PUNTMORE_IMAP_PASSWORD", "")
    imap_folder: str = os.environ.get("PUNTMORE_IMAP_FOLDER", "INBOX")
    imap_every_min: int = int(os.environ.get("PUNTMORE_IMAP_EVERY_MIN", "10"))
    tipsters_file: Path = Path(os.environ.get("PUNTMORE_TIPSTERS_FILE") or ROOT / "data" / "tipsters.toml")

    def with_overrides(self, **changes) -> "Settings":
        return dataclasses.replace(self, **changes)

    @property
    def mail_configured(self) -> bool:
        return bool(self.imap_host.strip())

    @property
    def mail_status_file(self) -> Path:
        """What the last mail poll did (mail.py writes it; status and health read it)."""
        return self.data_dir / "mail-status.json"

    @property
    def inbox_dir(self) -> Path:
        return self.scraper_data_dir / "hub"

    @property
    def scraper_targets_file(self) -> Path:
        """What the Scraper reads (scraper/config.py `load`, with SCRAPER_DATA_DIR = our data dir)."""
        return self.scraper_data_dir / "targets.toml"

    @property
    def web_host_port(self) -> tuple[str, int]:
        host, _, port = self.web_bind.rpartition(":")
        return (host or "127.0.0.1"), int(port or 8090)

    def kill_switch_on(self) -> bool:
        return self.kill_switch_file.exists()


settings = Settings()
