# Installation

## 1. Ephemeris computations use `astropy` (no special install)

`jyotisha`'s ephemeris computations are built on
[astropy](https://www.astropy.org/) (BSD-licensed), via the backend in
`jyotisha/panchaanga/temporal/ephemeris.py`.  There is no compiled/native
ephemeris dependency to install separately — astropy is just a normal entry
in `requirements.txt`, and its built-in ephemeris needs no downloads.

Accuracy notes (ephemeris tiers, widest accurate range first):

- The default accurate range is ~1000–2100 CE.  Dates in 1550–2100 (the
  part of that range DE430 covers) automatically use JPL DE430
  (downloaded once into astropy's cache, ~120 MB; sub-arcsecond planets).
  If the download fails (e.g. offline), jyotisha falls back to the next
  tier below.
- Dates outside 1550–2100 (i.e. 1000–1550 within the default range, and
  everything beyond 2100) use a locally present DE441 kernel if you have
  downloaded one (~13200 BCE–17191 CE, 3.3 GB from
  https://ssd.jpl.nasa.gov/ftp/eph/planets/bsp/de441.bsp — place it at
  `~/.cache/jyotisha/de441.bsp`, `~/Documents/jyotisha/de441.bsp`, or point
  `JYOTISHA_DE441_PATH` at it; a `.gz` copy is decompressed on first use).
  Prefer instead the slimmed/packed extraction built by the companion
  [grahachAra](https://github.com/jyotisham/grahachAra) package
  (`pip install git+https://github.com/jyotisham/grahachAra`, then
  `grahachara-fetch-de441 --packed-helio`): it drops Uranus/Neptune/Pluto
  segments and stores only Sun/Earth/Moon/Mercury–Saturn coefficients in
  compact frames (~0.4 GB for DE441), and jyotisha reads it via that package.
- Otherwise the built-in astropy (ERFA) ephemeris is used: accurate to
  arcseconds for roughly 1900–2100 (Moon ~2″, slow planets ~10–25″ on the
  built-in; sub-arcsecond on DE430), degrading outside that range (e.g.
  the Moon's longitude is off by arcminutes by ~1000 CE).
- `JYOTISHA_ASTROPY_EPHEMERIS` overrides all of the above with any astropy
  ephemeris name/URL/local path (e.g. `de441` via a reachable URL).

## 2. Install jyotisha itself

```bash
# Latest code (recommended over the PyPI release, which lags):
pip install git+https://github.com/jyotisham/jyotisha/@master -U

# Or the released package:
pip install jyotisha -U
```

If you're working on jyotisha itself (this checkout), install it editable together with
its pinned requirements:

```bash
pip install -r requirements.txt
pip install -e .
```

## 3. Festival data is a git submodule — initialize it

Festival rule data (thousands of `.md` files with TOML frontmatter — see
[06-festivals.md](06-festivals.md)) lives in a separate repo
([`adyatithi`](https://github.com/jyotisham/adyatithi), `content` branch), vendored as a git submodule at
`jyotisha/panchaanga/temporal/festival/data`. If you cloned this repo without
`--recurse-submodules`, that directory will be empty and any computation that needs
festivals (i.e. anything beyond a bare `DailyPanchaanga`) will silently return zero
festivals rather than erroring. Initialize it with:

```bash
git submodule update --init --recursive
```

## 4. Sanity-check your install

```python
import logging
logging.disable(logging.CRITICAL)  # jyotisha's modules configure root DEBUG logging on import — quiet it

from jyotisha.panchaanga.spatio_temporal import City, daily
from jyotisha.panchaanga.temporal.time import Date

city = City.get_city_from_db("Chennai")
panchaanga = daily.DailyPanchaanga(city=city, date=Date(2024, 1, 15))
print(panchaanga.jd_sunrise)   # -> 2460324.547738522 (a Julian day number)
```

If that prints a Julian day number (a float around 2.46 million) without raising
`ModuleNotFoundError: No module named 'astropy'`, your install is good — move on to
[02-quickstart.md](02-quickstart.md).

### Pitfall: the logging setup

Several jyotisha modules call `logging.basicConfig(level=logging.DEBUG, ...)` at import
time. Because `logging.basicConfig` is a no-op after the first call in a process, whoever
imports first "wins" — but in practice this means importing almost anything from
`jyotisha.panchaanga` turns on root DEBUG logging for your whole process, including
noisy per-degree ephemeris search logs. Call `logging.disable(logging.CRITICAL)` (or
configure logging yourself *before* importing jyotisha) if you don't want that.
