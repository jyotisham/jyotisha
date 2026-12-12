+++
title = "Contributing"
+++

Contributions welcome! Please see some basic comments (pertaining to the time format used internally, API layers required) in the base jyotisha package though.

## Testing and autotesting
Every push to this repository SHOULD pass tests. We should have a rich, functional set of tests at various levels. Saves everyone's time.

You can see the status of failing tests and builds at https://github.com/jyotisham/jyotisha/actions . PS: You can probably subscribe to get email notification on failed workflow runs as well - I'm getting these.

## Contact
Have a problem or question? Please head to [github](https://github.com/jyotisham/jyotisha).

## Packaging
* ~/.pypirc should have your pypi login credentials.
```
python setup.py bdist_wheel
twine upload dist/* --skip-existing
```

Test installation with one of these:
```
pip install . --target=./test_installation.local -U
pip install git+https://github.com/jyotisham/jyotisha/@master --target=./test_installation.local -U
```

## Document generation
- Sphynx html docs can be generated with `cd docs; make html` Current errors:
  - Can't find xsanscript. indic_transliteration package must be updated.
- http://jyotisha.readthedocs.io/en/latest/jyotisha.html should automatically have good updated documentation - unless there are build errors. Current build errors:
  - indic_transliteration cannot be installed. [Stackexchange question](https://stackoverflow.com/questions/45929148/read-the-docs-pip-pypi-dependency-installation-error).


## Ephemeris backend
Planetary positions, rise/set times, eclipses, topocentric longitudes, the
true node, Spica's longitude (for the Chitra-180 ayanamsha) and the Lahiri
ayanamsha are computed by `jyotisha/panchaanga/temporal/ephemeris.py` using
[astropy](https://docs.astropy.org/en/stable/coordinates/solarsystem.html)
(BSD-licensed; previously the AGPL-licensed Swiss Ephemeris via pyswisseph
was used).

- Do not call the ephemeris API directly from logic code; go through the
  `temporal`/`spatio_temporal` wrapper layer / `ephemeris.py` functions.
- The default astropy built-in ephemeris is accurate to arcseconds for
  ~1900-2100 and degrades outside that range.  For wider-range historical
  work, set `JYOTISHA_ASTROPY_EPHEMERIS=de430` in the environment before
  importing jyotisha (one-time JPL DE430 download into astropy's cache; see
  `docs-guide/01-installation.md`).

## Deployment
- [api.vedavaapi.org/jyotisha](http://api.vedavaapi.org/jyotisha)
