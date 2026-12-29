# Nightcity

A Kodi 21 and 22 skin with a calm cyberpunk look ("Netrunner"): dark backgrounds, cyan with pink accents, cut corners instead of framed boxes, and the artwork of your movies and shows in front.

Movies, shows and music: home with a spotlight and widget rows, the video and music libraries, info pages, playback and the dialogs Kodi needs. Ratings, cast and crew come from [TMDb Helper](https://github.com/jurialmunkey/plugin.video.themoviedb.helper), in a fork from the twiebe repository that Nightcity requires.

The look is only half of it. The other half is easy use with a remote: few key presses to everything, pages and tabs that switch as the cursor moves, Back that returns to where you came from, and the same key doing the same thing on every page.

<p align="center"><a href="https://github.com/sponsors/twiebe"><img src="https://img.shields.io/badge/Sponsor-GitHub-ea4aaa?logo=githubsponsors&logoColor=white" alt="Sponsor on GitHub"></a> <a href="https://ko-fi.com/thomaswiebe"><img src="https://img.shields.io/badge/Support-Ko--fi-ff5e5b?logo=kofi&logoColor=white" alt="Support on Ko-fi"></a></p>

## Screenshots

| Home with the spotlight | Info page with cast and crew |
|---|---|
| ![Home page with the spotlight on Blade Runner 2049 and the continue watching row](resources/screenshots/01-home.jpg) | ![Info page of The Matrix with its cast from TMDb Helper](resources/screenshots/03-info.jpg) |
| **A person in a TMDb chain** | **Player, paused** |
| ![Person page of Keanu Reeves with his films](resources/screenshots/04-person.jpg) | ![Paused player with the OSD, seek bar and chapter marks](resources/screenshots/05-player.jpg) |

More in Kodi's add-on browser: movies, music, settings and the quick menu. `tools/screenshots.py` takes them all again, see Development.

## Features

- Netrunner look: cut-corner cards and buttons, small spaced headings above the rows, a glitch title for the focused item, a path line at the top
- Home pages: home, movies, shows, search, system, power. The page switches as you move along the menu, no click needed. The fanart of the focused item fills the background, the hero shows its poster, tags, rating and plot
- Spotlight with random movies or shows: left on the play button goes back, right on the info button goes forward
- Rows: 12 slots per page (home, movies, shows) from a fixed catalogue in the skin settings (categories home, movies, shows): continue watching, next up, both in one row, new movies, new episodes, genres, random movies, top rated, favourites, TMDb trending, recently watched, sets, in progress; OK picks a section, right its option, "Move" reorders; spotlight per page (source, interval or off) and main menu entries to hide
- "all movies" / "all shows": a full poster grid, sortable by title, year, date added or rating, filtered by watched state (unwatched, in progress, watched), genre, format and studio; OK on the movies or shows tab of Home opens it
- Key hints: a quiet line names where a key leads, OK as on the remote's key; on Home, while the cursor is in the menu, the footer names where Down goes (spotlight, rows, the search field, the quick menu) and on movies, shows, music and the quick menu's icon what OK opens
- Search page: a field for the keyboard, the last five terms, rows of library movies, shows and episodes and of TMDb movies and shows
- Live TV and radio with a PVR client: channel list with what is on, programme guide, recordings, timers and reminders, one line of tabs between them; in the player channels, guide and record, pause and skip only with timeshift; channel and group manager for groups of your own. A page of Home shows what is on now in a spotlight (the channels watched last, all or a channel group, in the order you choose), the channels watched last, all channels, recordings and timers
- Settings console: the system page has one tile per group (playback and media, look and profiles, add-ons and content, system and network, tools). OK opens a rail with all settings entries under their group headings; the focused entry shows its categories on the right, and OK on one opens Kodi's page right at that category. Live TV shows up with a PVR client. Event log page
- Power page: device name, uptime, memory, address and temperature, tiles for power off, reboot, suspend, exit and restart (all but suspend ask first)
- Info page instead of a play/resume prompt: episodes show season tabs and the episode list with the clicked episode selected and play or resume (Play from beginning in the … menu); movies show details and cast with photos (TMDb Helper). Up from the buttons leaves the page, a hint at the top names where to; there is no back button
- Down on the lowest row of people or titles (the player's cast and crew, a title's cast and crew, a person's films and shows) opens the focused one like OK, and the footer names what it opens
- Trailer on a movie's info page, also on a TMDb title in a chain: it plays in full screen over the page; Back ends it on its button, OK pauses, Left and Right seek. With Kodi's "Adjust display refresh rate" on it plays in the player instead, so the TV switches to the trailer's frame rate as for a movie, and the page opens again afterwards. Most trailers are YouTube links: without the YouTube add-on the button offers to install it
- An info page over a playing video, such as a person from the player's cast and crew row, keeps the video in sight behind it, dimmed, instead of its own background and fanart; the cast and crew row dims the whole video the same way, the seek bar stays clear; from the row through every page of the chain and back the video stays dimmed, with no bright or dark frame between two pages
- Back held on an info page goes back to where the browsing started, however deep the chain of people and titles is: the movie or episode page it started from (on the person it went on from), or the player's controls (play or resume) for a chain from the cast row. Kodi knows long presses only from keyboards and remotes that send keyboard keys (most IR and Bluetooth remotes); CEC and MCE remotes have none
- Player: thin seek bar with buffer, chapter ticks and a time bubble while seeking; OSD with play controls and stop, and panels above the buttons for subtitles, audio, video and chapters (thumbnails and bookmark buttons) that show as the button gets the focus, Down to the cast and crew of a library title: move up from the button into the panel, a click switches the track, OK on the button or the last row (up from the first row) opens the full settings. Back over the playing video and the Home key stop it; Tab leaves it playing behind the menus. The player keys make Down over the video open the OSD, OK pause and Up on the play controls close it; Up and Down then skip no chapter, the channel keys and next and previous still do. A stats button can be switched on in the skin settings (Player): stats for nerds in three columns, the source (video, HDR and the Dolby Vision profile with FEL or MEL, audio, languages), playback (decoder, pixel format, VS10 and on CoreELEC the Dolby Vision kernel module, dovi or dovi5) and output (display mode, EOTF and gamut, colour, Amlogic frame rates, CPU clock, memory), with bars of the video and audio queues and the cache and the load of each core below; lines CoreELEC's Kodi alone fills are gone elsewhere
- Music: a Music page on Home with an album spotlight and rows (OK on its tab opens all albums), album and artist pages, a player screen and a music OSD with the queue
- After an episode started from its info page stops, the info page comes back on the episode that played last
- Palettes: Netrunner (default), Tokyo Night, Catppuccin (Mocha)
- Fonts: Rajdhani for text, Share Tech Mono for numbers and times, with Chinese, Japanese, Korean and rarer Cyrillic letters whatever language Kodi is set to. They come from the add-on `resource.font.nightcity.jp`, which Kodi installs along with the skin. Chinese characters have their Japanese forms; the skin settings (Main menu > Appearance > Form of Han characters) switch to the simplified or traditional Chinese ones and install their add-on
- Focus glow on cards and buttons

## Usage notes

- On first start the skin sets Kodi's "Settings > Media > Videos > Default select action" to "Show information" once, so a click in the library opens the info page too. Change it back there if you prefer; the skin does not set it again.
- A click on a show opens the info page of its next episode: the started one, else the first unwatched, else the first.

### Keys

Nightcity is made for a remote: the arrows, OK and Back reach everything. Where it differs from Kodi:

- Back over the playing video stops it; Tab (Kodi's fullscreen toggle) leaves it playing behind the menus.
- Back held on an info page goes back to where the browsing started; in the player's chapter panel and cast row to the player's controls; in the settings to where you opened them.
- The Home key opens the first page of Home from anywhere, also over an info page, and stops a playing video (music plays on). Held, it opens the quick menu.
- What's new: the first start of Kodi after an update shows the news of every version since the one used before, newest first, a second after the Startup screen; an update from the add-on manager waits for the next start. The news ship with the skin (`<news>` in addon.xml), nothing is fetched. "Don't show again" in the dialog or the skin settings (What's new, the last category) switch it off; there all news can be read too.
- Updated while Kodi runs (from the add-on manager or a zip): the skin asks for a restart right away, with Restart Kodi, Exit Kodi and Reboot where the box can do them, or Cancel. Until the restart its service still runs the old version.

Long presses come only from keyboards and remotes that send keyboard keys (most IR and Bluetooth remotes). CEC and MCE remotes send none, so Back held and Home held do nothing there.

The skin keeps these keys in two keymaps in `userdata/keymaps/`, `0_skin.nightcity.xml` (Home key) and `0_skin.nightcity.back.xml` (Back). It writes them at each start and removes them when you switch to a skin without them. Put your own keys into keymaps of your own: they load after the skin's and win where both map a key.

## Confuse

This repository also holds Confuse, an experiment: the same skin in a quieter look, with a centred spotlight, calm poster rows, a soft focus glow, colour themes and rounded buttons, inspired by media players on the Apple TV. Confuse is paused: it gets no more updates for now, and Kodi marks it as deprecated. It may come back later.

Under the look it is Nightcity: `skins/confuse/` holds only what differs (windows, colours, fonts, images, texts), and the build lays it over Nightcity (`python tools/build.py --skin confuse`). Keys, pages and add-ons work the same, and a test compares what every window does in both skins; `skins/confuse/DEVIATIONS.md` lists where Confuse behaves differently, with the reason. Confuse comes from the twiebe repository too (Look and feel > Skin > Confuse) and needs the same TMDb Helper fork.

## Install

Nightcity comes from the twiebe repository, which also keeps it up to date. It needs two repositories:

- twiebe (`https://twiebe.github.io/kodi-repo/`): Nightcity and the TMDb Helper fork it requires (1:6.22.9-2 or newer). In the fork a Back on a cast and crew page that has only just opened goes one page back; jurialmunkey's TMDb Helper keeps the chain waiting for 30 seconds then and closes it.
- jurialmunkey (`https://jurialmunkey.github.io/repository.jurialmunkey/`): the modules the fork needs (`script.module.jurialmunkey`, `script.module.infotagger`). The official Kodi repository has older versions only.

1. Settings > File manager > Add source: both addresses above.
2. Settings > Add-ons > Install from zip file: first `repository.jurialmunkey-<version>.zip` from the jurialmunkey source, then `repository.twiebe-<version>.zip` from the twiebe source.
3. Add-ons > Install from repository > twiebe Repository > Look and feel > Skin > Nightcity > Install. Kodi installs the TMDb Helper fork and the font add-on (about 40 MB) with it and offers to switch to the skin; later under Settings > Interface > Skin.

The fork replaces jurialmunkey's TMDb Helper: if that is installed, Kodi asks to replace it (Yes, its settings and data stay). Its version always ranks above jurialmunkey's, so with the twiebe repository installed Kodi keeps the fork on updates.

To go back to jurialmunkey's TMDb Helper, switch to another skin first: Nightcity needs the fork and does not load without it. Then Add-ons > My add-ons > TMDb Helper > Versions: pick a version from jurialmunkey's repository, and switch off its Auto-update there (or remove the twiebe repository), otherwise Kodi installs the fork again. Its settings and cache stay. Only coming from fork 1:6.22.6-2, clear TMDb Helper's cache once after the switch.

Ratings from IMDb, Rotten Tomatoes and Metacritic are optional. For OMDb, enter its API key in TMDb Helper's settings. MDbList is an add-on of its own in current TMDb Helper versions: install it from jurialmunkey's repository (TMDb Helper's settings link to it) and enter the key there.

To try a build of your own, install its zip (`python tools/build.py`, see Development) with Install from zip file instead of step 3. Kodi updates an add-on only from where it was installed from: to get updates again, install Nightcity from the repository once more.

## Development

```
python -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m pytest tests/static -q
.venv/bin/python -m pytest tests/unit -q
.venv/bin/python -m pytest tests/e2e -q -m e2e   # needs the kodi-dev environment, see tools/kodidev_setup.py
```

The e2e suite runs in parallel on a kodi-dev pool (several environments, each with its own Kodi and Jellyfin, see the kodi-dev README), one pytest-xdist worker per Kodi. The pool copies kodi-dev's `data/` as its template, so run `tools/kodidev_setup.py` before the first `pool up`: it also adds the titles the TMDb tests open and the font add-on the skin requires, from a build of [kodi-font-nightcity](https://github.com/twiebe/kodi-font-nightcity) next to this checkout. Each test run restarts the pool Kodis, so the skin's startup is the working tree's. `--dist loadfile` keeps each file on one Kodi, some files rely on their test order. `-m "e2e and not slow"` leaves out the tests that take more than 20 s. A pool of its own (`KDEV_POOL=NAME`) copies the default pool's template; one made from an older kdev seed (no libraries, no music) stops the run at its start with what is missing and how to make it again.

```
/workspaces/kodi-dev/kdev pool up --skin "$PWD"   # this checkout in every worker
KDEV_POOL=1 .venv/bin/python -m pytest tests/e2e -q -m e2e -n auto --dist loadfile
```

Before a release `tools/e2e.py --core [FILE ...]` is enough: the core tests (`CORE` in it, under two minutes on five Kodis) and the files named, those of what changed. Without `--core` it runs the whole suite.

The suite runs against Kodi 21 by default. Kodi 22 is tested by hand, on a pool of its own that kodi-dev builds from source (`KDEV_KODI=22`): `--kodi 22` tells the run which Kodi it expects, and a run stops when the pool runs another. The skin imports `xbmc.gui` 5.17.0, which Kodi 22 still accepts (5.18.0, abi 5.17.0), so one release serves both; what only 22 has sits behind the `KodiPiers` expression (`1080i/Includes_Base.xml`). `tools/e2e.py --kodi 22` runs only the files that depend on Kodi itself (player, library, windows, live TV; the list `KODI22` in it), `--all` the whole suite.

```
KDEV_POOL=k22 KDEV_KODI=22 /workspaces/kodi-dev/kdev pool up 4 --skin "$PWD"
KDEV_POOL=k22 .venv/bin/python tools/e2e.py --kodi 22
```

`make screenshots` takes the screenshots in `resources/screenshots/` (listed in `addon.xml`, four of them above). It runs `tools/screenshots.py` in a container, so it needs only Docker and a kodi-dev checkout next to this one (`KODI_DEV`, default `../kodi-dev`) with its pool template (`tools/kodidev_setup.py`, then `kdev pool up` once). The script starts a kodi-dev instance of its own at 1920x1080 from the pool template, gives its library films and shows with their artwork from TMDb (internet access needed), opens each view and removes the instance again; about ten minutes. TMDb Helper fetches IMDb, Rotten Tomatoes and Metacritic ratings only with an API key: export yours as `MDBLIST_API_KEY` or `OMDB_API_KEY` for the run, the container gets them from the environment. With `MDBLIST_API_KEY` the run installs TMDb Helper's MDbList module from jurialmunkey's repository into its instance. Without them the pages show TMDb's rating.

```
make screenshots                                       # all eight
make screenshots KODI_DEV=/workspaces/kodi-dev SHOTS="info player" SCREENSHOTS_ARGS=--keep
MDBLIST_API_KEY=... make screenshots                   # with IMDb and the other ratings
.venv/bin/python tools/screenshots.py --instance shots info   # without the container (needs ffmpeg), on a kept instance
```

The container runs on the host network, since kdev publishes the instance's ports on 127.0.0.1 of the Docker host, and mounts both checkouts at their own paths, since kdev hands them to the same Docker daemon.

The player tests write a clip with two audio tracks, two subtitles and three chapters with `tools/make_tracks_clip.py` (needs ffmpeg).

## Support Nightcity

Nightcity is free, and it will stay that way. If it makes your evenings with Kodi a little
better, you can say thanks on [GitHub Sponsors](https://github.com/sponsors/twiebe) or with a
coffee on [Ko-fi](https://ko-fi.com/thomaswiebe). Every bit helps keep it going.

## Credits

- [Arctic Fuse 3](https://github.com/jurialmunkey/skin.arctic.fuse.3) by jurialmunkey: the reference for the home layout and the TMDb Helper integration.
- [TMDb Helper](https://github.com/jurialmunkey/plugin.video.themoviedb.helper) by jurialmunkey: online movie and TV data.
- Cyberpunk 2077 by CD Projekt Red: the inspiration for the look; no assets are taken from it.
- [Rajdhani](https://fonts.google.com/specimen/Rajdhani) by Indian Type Foundry and [Share Tech Mono](https://fonts.google.com/specimen/Share+Tech+Mono) by Carrois Apostrophe, under the SIL Open Font License 1.1. `tools/make_fonts.py` builds the RetroUI fonts from Rajdhani plus symbols from [Noto Sans Symbols 2](https://fonts.google.com/noto/specimen/Noto+Sans+Symbols+2) and [JetBrains Mono](https://www.jetbrains.com/lp/mono/), and the characters it cannot build from Rajdhani's own glyphs from [Noto Sans](https://fonts.google.com/noto/specimen/Noto+Sans) and [Noto Sans Symbols](https://fonts.google.com/noto/specimen/Noto+Sans+Symbols) (all OFL); RetroUI Mono is built the same way from Share Tech Mono. RetroUI, RetroUIWide and RetroUI Mono are renamed derivatives under the same license. The fonts Kodi loads are made from them in [kodi-font-nightcity](https://github.com/twiebe/kodi-font-nightcity), which adds the other scripts.
- Colour palettes after [Tokyo Night](https://github.com/folke/tokyonight.nvim) and [Catppuccin](https://catppuccin.com).
- Control ids follow Kodi's window code and Estuary; no Estuary layout is copied.

## License

[CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/), see [LICENSE.txt](LICENSE.txt). Fonts are under the SIL Open Font License 1.1.
