"""Shared helpers for all fetchers: paths, constants, polite cached HTTP."""
import csv
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
CLEAN = ROOT / "data" / "clean"

KALSHI = "https://api.elections.kalshi.com/trade-api/v2"
IEM = "https://mesonet.agron.iastate.edu"
UA = "kalshi-weather-edge research script"
MIN_GAP_S = 0.26  # <= ~4 requests/s

CITIES = {
    "NY": {"station": "KNYC", "cli_name": "Central Park", "tz": "America/New_York"},
    "CHI": {"station": "KMDW", "cli_name": "Chicago Midway", "tz": "America/Chicago"},
    "MIA": {"station": "KMIA", "cli_name": "Miami International", "tz": "America/New_York"},
}
HOLDOUT_START = date(2025, 11, 1)


def estimate(n_requests, label=""):
    print(f"  estimate {label}: {n_requests:,} requests ~ {n_requests * MIN_GAP_S / 60:.1f} min at 4 req/s")


class Fetcher:
    """Cached GET: a request whose cache file exists is never sent again.

    One file per request under data/raw/<source>/. Non-200 responses are not cached; they are logged
    to data/raw/<source>/_failures.csv and can be retried once with retry_failures().
    """

    def __init__(self, source):
        self.dir = RAW / source
        self.dir.mkdir(parents=True, exist_ok=True)
        self.fail_csv = self.dir / "_failures.csv"
        self.n_net = self.n_cache = 0
        self.failures = []  # (url, params, cache_path, status, note)
        self.quiet = []  # expected non-200 responses (quiet_codes), e.g. 404 on a probe
        self._last = 0.0

    def get(self, url, params, cache_path, quiet_codes=()):
        cache_path = Path(cache_path)
        if cache_path.exists():
            self.n_cache += 1
            return cache_path.read_text(encoding="utf-8")
        full = url + ("?" + urllib.parse.urlencode(params, doseq=True) if params else "")
        status, text = None, ""
        for attempt in range(4):
            wait = MIN_GAP_S - (time.time() - self._last)
            if wait > 0:
                time.sleep(wait)
            self._last = time.time()
            req = urllib.request.Request(full, headers={"User-Agent": UA, "Accept": "*/*"})
            try:
                with urllib.request.urlopen(req, timeout=90) as r:
                    status, text = r.status, r.read().decode("utf-8", errors="replace")
            except urllib.error.HTTPError as e:
                status, text = e.code, e.read().decode("utf-8", errors="replace")
            except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
                status, text = -1, str(e)
            if status in (429, 500, 502, 503, 504, -1) and attempt < 3:
                time.sleep(2 ** (attempt + 1))
                continue
            break
        self.n_net += 1
        if self.n_net % 500 == 0:
            print(f"  ... {self.n_net:,} network requests ({self.n_cache:,} cached) "
                  f"at {datetime.now().strftime('%H:%M:%S')}", flush=True)
        if status == 200:
            cache_path.parent.mkdir(parents=True, exist_ok=True)
            cache_path.write_text(text, encoding="utf-8")
            return text
        if status in quiet_codes:  # expected (e.g. 404 probe): not logged, not retried
            self.quiet.append((url, status))
            return None
        self.failures.append((url, params, cache_path, status, text[:200]))
        with open(self.fail_csv, "a", newline="", encoding="utf-8") as fh:
            csv.writer(fh).writerow([datetime.now(timezone.utc).isoformat(), status, full, text[:200]])
        return None

    def retry_failures(self):
        todo, self.failures = self.failures, []
        if todo:
            print(f"  retrying {len(todo)} failed requests once")
        for url, params, cache_path, _, _ in todo:
            self.get(url, params, cache_path)
        return self.failures

    def summary(self):
        print(f"  requests: {self.n_net:,} network, {self.n_cache:,} from cache, {len(self.failures)} failed, "
              f"{len(self.quiet)} expected non-200 (not retried)")
