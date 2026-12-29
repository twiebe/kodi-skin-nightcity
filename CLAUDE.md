# Working on Nightcity

Rules for anyone (human or agent) changing this skin. The look and the navigation rules are in
DESIGN.md (colour guide, tabs switch on focus, ...); the development setup is in README.md.

## Tests

- Run pytest as `.venv/bin/python -m pytest`, not `.venv/bin/pytest`.
- Unit and static, after every change, all of them (about 15 s; the first run after a change of
  an include builds the fingerprints of the windows that use it again, kept in
  `.pytest_cache/fingerprint`):
  `.venv/bin/python -m pytest tests/unit tests/static -q -p no:cacheprovider -n 8`
- Test first: write the failing test, watch it fail, then change the skin.

### When to run the e2e tests

The e2e suite checks behaviour (navigation, focus, what a key does), not looks. A full run takes
about 5 minutes on a kodi-dev pool of 12 workers (`./kdev pool up 12`), about 7 on 8.

- **Looks only** (colours, positions, sizes, textures, fonts, strings): unit/static and a
  screenshot. No e2e, also not before a release.
- **Behaviour** (navigation, focus, `onclick`/`onfocus`/`onup`..., visible and enable
  conditions, windows and dialogs, the Python service): per change only the e2e tests that cover
  it (single tests or one file). Before a release one full run, if behaviour changed since the
  last full run.
- **Unsure:** a diff that touches a condition or an action counts as behaviour.

Full run (the pool mounts the main checkout, do not edit it while the run is on):

```
.venv/bin/python tools/e2e.py              # -n N for N workers, default every worker that answers
```

It runs what failed once more on its own (one worker, no load) and names flakes (failed under
load, passed alone) apart from failures (failed both times); `_build/e2e/history.jsonl` keeps
every run, and the report lists the tests that flaked most often. Files or `-k` narrow the run.
The plain pytest call underneath:

```
KDEV_POOL=1 .venv/bin/python -m pytest tests/e2e -m e2e -n auto --dist loadfile -q -p no:cacheprovider -rfEs
```

The chain tests need the fork's TMDb Helper. Each pool copies it from its own template: after a new helper release replace `instances/<pool>/data/kodi-template/addons/plugin.video.themoviedb.helper` in kodi-dev, then `kdev pool reset`. The Jellyfin add-on is mounted from the `/workspaces/jellyfin-kodi` checkout, which must stay on its `release` branch.

A test that fails in the full run but passes when run again on its own is a flake: say so in
the report, do not hide it. A test that flakes again and again (history) is worth making sturdy.

Live TV (`MyPVR*.xml`, `DialogPVR*.xml`, `Includes_Pvr.xml`, `Includes_Tv.xml`, the live parts of the player) has its own e2e file on
a Kodi of its own with a PVR client; everywhere else it is skipped. Run it only for changes there
and before a release (about 40 s):

```sh
/workspaces/kodi-dev/tools/pvr.py up --skin "$PWD" --skin ../kodi-font-nightcity/_build/addons/resource.font.nightcity.jp
KDEV_POOL=pvr .venv/bin/python -m pytest tests/e2e/test_pvr.py -m e2e -q -p no:cacheprovider
```

`tools/pvr.py up --public` puts the German public broadcasters on it for a look over VNC.

### The Confuse skin

`tools/kodidev_setup.py` mounts both skins: this checkout as `skin.nightcity`, the assembled
`_build/confuse` as `skin.confuse`. An e2e run assembles `_build/confuse` at its start and writes
only what differs: with no change in the skin it touches nothing, so runs on two pools can overlap.
A run started after a change of the skin does rewrite those files under a Confuse run, so do not
start one then. `tests/e2e/test_skin_switch.py` switches between both skins on one Kodi.

Confuse has a pool of its own, whose template starts on Confuse. Make it once, with the default
kodi-dev stopped for the copy, then put kodi-dev back on Nightcity:

```
.venv/bin/python tools/kodidev_setup.py --skin confuse
(cd /workspaces/kodi-dev && ./kdev down && KDEV_POOL=confuse ./kdev pool up 1)
.venv/bin/python tools/kodidev_setup.py
```

Tests and screenshots on Confuse:

```
NC_SKIN=confuse KDEV_POOL=confuse .venv/bin/python -m pytest tests/e2e/test_skin_loads.py -m e2e -q -p no:cacheprovider
.venv/bin/python tools/screenshots.py --skin confuse    # writes skins/confuse/resources/screenshots
```

Tests marked `nightcity_look` check Nightcity's colours or palettes and are skipped there.

## Releases

Every zip that leaves the machine has its own version:

1. Bump the version in `tests/static/test_addon.py` (version and zip name) and watch it fail.
2. Bump `addon.xml` and put a news entry at the front of `<news>`: plain English sentences about
   what changed for the user, entries separated by `[CR]`. The release tag lists them.
3. Unit/static, then `.venv/bin/python tools/build.py <dir>`.
4. Commit as "Release <version>". Push only when asked.

Before the full e2e run of a release, build a prerelease for the user to try on their own Kodi
while the run is on: `.venv/bin/python tools/build.py --pre /dist`. It needs no bump or commit:
the zip carries the next version with a counter, `skin.nightcity-0.4.79~beta1.zip`, `~beta2`
on the next build, which Kodi orders below the release. Build a new one after every change the
user should see before the release.

## Fades

Something fading out keeps its look until it is gone. Kodi plays the fade on what the controls
show in each frame, so whatever changes in it while it fades is seen: a bar back at full length,
a label gone empty, a control that steps in for another. So when a state ends, clear only what
the window's or group's own `<visible>` hangs on; leave the properties and skin strings that
decide what is shown inside it as they are, and set them anew when it next comes up. Conditions
of the controls inside do not repeat the condition the fade runs on.
`tests/static/test_fade_content.py` checks that no Python function or action list clears both.

## Writing

- Strings go to `language/resource.language.en_gb/strings.po` and, in the same order, to the 29
  translations next to it (`LANGUAGES` in `tests/static/test_translations.py`: the seven first
  ones by hand, the others machine-translated for the languages Kodi covers to 95 % or more, not
  Arabic), worded after Kodi's own translation of each language; the test checks them, also their
  width in fixed buttons. Japanese, Korean and Chinese need the glyphs of the font add-on
  (resource.font.nightcity.jp); their width tests skip without a build of kodi-font-nightcity.
  The loading screen's BOOTING and ONLINE stay English in every language.
  After adding or changing English strings: `python tools/strings.py todo` lists what each
  language lacks (and what changed, with the old wording) in `_build/strings/todo.tsv`; fill in
  its translation column and put it in with `python tools/strings.py apply _build/strings/todo.tsv`,
  which also keeps every file in the English order and drops strings the English lost.
- No em dashes or en dashes anywhere (strings, news, docs, comments, commit messages); use a
  plain hyphen.
- Match the surrounding XML: includes, naming, comment density.
