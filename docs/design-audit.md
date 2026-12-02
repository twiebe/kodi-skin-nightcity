# Nightcity design audit (2026-12-02)

Branch `audit/design` from main e0960e7, head: see `git log` (the commit before this one is 6ef18ad). Not pushed, not merged.
Beta: `/dist/skin.nightcity-0.4.117~beta6.zip` (round two). Round one was `/dist/skin.nightcity-0.4.117~beta3.zip` (built at 83941e3).
Contact sheet of the top before/after pairs: `_build/design-audit/contact-sheet.png`.
Evidence: `_build/design-audit/` (shots/before, shots/after, shots/k22, sheets m1..m16, crops, design_check.txt).
Judged at 1920x1080 (gui 1080) on kdev pool `design` (design-0 showcase library, design-1 test library) and
Kodi 22 on `design22-0`.

## Method

1. Rules: DESIGN.md, CLAUDE.md, docs/music-design.md and the constants in 1080i/Includes_Look.xml
   (page edges 64/1856, hero grid 394/384/487, poster 290x435 at 64,116, library column 1431 + 439,
   pill 74 rect = 54 visual, field 84 rect = 64 visual, glow textures draw 10 px inside their rect).
2. Inventory: 63 window states, scripted in `_build/design-audit/capture.py` (home and pages, settings,
   libraries, info pages, player, dialogs). Unreliable states: osd_playing, osd_chapters, music_osd,
   text_viewer, news, media_source (opened empty or not at all).
3. Screenshots: Kodi 21 full inventory (shots/before); Kodi 22 for windows with version conditions
   (shots/k22: home, info_movie, search_results, music_page, info_album; osd and process_info did not
   open there because the k22 instance has no playable clip). Nothing in the k22 shots differs in layout
   from Kodi 21.
4. Measured pass: `_build/design-audit/design_check.py` expands each window's includes and reports
   ROW (side by side controls of unequal visual height) and EDGE (left edges 1 to 12 px apart); output in
   design_check.txt. ROW found the search row (F1). EDGE is noisy and was used as a lead list only.
   A second pass listed controls past the page edges (it found F4, F5, F7).
5. Visual pass over every sheet.

Classes: (a) DESIGN.md violation, fixed; (b) inconsistent with no rule: rule proposed and fixed, rule
proposed in DESIGN.md (the owner approved the rules in 3f84580); (c) taste: owner list.

## Findings

| # | Window | Finding | Class | Before / after | Rule | Fix |
|---|---|---|---|---|---|---|
| F1 | Search (Home 9750/9776) | Clear pill 54 high next to the 64 high field (owner example 1) | b | shots/before/search-clear-focus.png / shots/after/search-clear-focus.png | DESIGN.md Sizes and edges: a pill beside a field is as tall as the field | 226fc1a |
| F2 | Music library and video files (MyMusicNav, MyVideoNav 9060) | Kodi's view/sort menu as check box rows, text at 1451 while the cover sits at 1431 (owner example 2) | b | shots/before/music_nav_menu.png, video_files_menu.png / shots/after/music_nav_menu.png, video_files_menu.png | Sizes and edges: the library column's pills, art and text share 1431, last pill level with the list's last row | f407043 |
| F3 | Music page heads, album and artist page | cover 280, text 384, pills 7 px higher, rows at 600: off the video heads' grid (owner example 2) | a | shots/before/info_album.png, music_page.png / shots/after/info_album.png, music_page.png, info_artist.png | Sizes and edges: music heads on the video head grid (cover 290, text 394, pills 497..551) | 474b531, 0e3dd0e, 9e0f4a6, 83941e3 |
| F4 | Notification, progress toast, volume bar, quick menu | right edge 1872/1880, past the clock's 1856 | b | shots/before/notification.png, volume.png, quick.png / shots/after/same | Sizes and edges: a page keeps 64 on both sides; top right panels end at 1856 | 0c9a2cb |
| F5 | Stats for nerds (DialogPlayerProcessInfo) | plate 56..1864, off the page edges; covers half the seek bar's info block, the rest shows below | b | shots/before/process_info.png / shots/after/process_info.png | Sizes and edges: panels over the video sit on the page edges and cover whole blocks | 29ee7fe (e2e test_stats, test_playback, test_level_hints passed on design-1) |
| F6 | Keyboard (DialogKeyboard) | heading pink lowercase font_label, not a kicker; three right edges (1040, 1020, 988), layout key label cut | a | shots/before/keyboard.png / shots/after/keyboard.png | DESIGN.md Dialogs (kicker 40 below the frame, 40 inset) | 08f203e, 34371dc |
| F7 | Seek bar | jump bubble reaches x 16 at the start and 1904 at the end | b | shots/before/seekbar.png / shots/after/seekbar.png | page-edge rule (F4) | b6706c5 |
| F8 | MyVideoNav 9070 (library pills) | last pill ends at 1053, Kodi's menu 9060 now at 1024 | b | shots/after/video_nav_menu.png | none | owner (fix reverted: 9070 is pinned to the library grid 1110's 5100, which also ends at 1053; lists start at 84 there and 118 here) |
| F9 | Home top menu | first tab's pill at 54, its text at 72, page edge 64 | c | shots/before/home.png | | c5fbdde (D4) |
| F10 | Hero (home, person, episode) | a 3 line plot leaves about 14 px to the pill row | c | shots/before/home.png, info_person.png, info_episode.png | | 0ae36ab, dba0623 (D5) |
| F11 | Modal dialogs over pages (keyboard, context menu, select) | the control underneath keeps its cyan focus: two cursors | b | shots/after/keyboard.png, context_menu.png | | 812cd5f, a37b598 (D1) |
| F12 | All | pill gaps differ by context: pages 16, OSD 12, dialog footers 24, keyboard 8 | c | | | c78fa68 (D11, OSD gap 16) |
| F13 | Video files pane | plot only 2 lines (78 high) after F2 | c | shots/after/video_files_menu.png | | kept (owner) |
| F14 | Search | empty band between recent terms and results | c | shots/before/search_results.png | | 129a5c8 (D7) |
| F15 | Album page | empty band under the tags when there is no description | c | shots/after/info_album.png | | de53f65 (D8) |
| F16 | Episode page | the "..." more mark sits far right of the text | c | shots/before/info_episode.png | | 74f5de5 (D9) |
| F17 | MusicVisualisation | still cover 280 / text 384 (not part of F3) | c | shots/before/music_player.png | | dc0daf3, 72de090, 175ade2 (D6) |
| F18 | Library lists | list starts at 120, header at 64 | c | shots/before/video_nav.png | | kept (owner) |
| F19 | Notification and volume bar | both use the same place: a notification and the volume bar shown together overlap | b | _build/design-audit/crop_edges.png (bottom right) | | 2bb6f2a (D2) |
| F20 | Seek bar | the jump bubble overlaps the last plot line of the info block | c | shots/after/seekbar.png | | 8e0d0fe (D10) |
| F21 | Select dialog (DialogSelect, e.g. library filter) | title case heading "Filter", unlike the kicker headings elsewhere | b | shots/after/select_filter.png | | c6c08b8 (D3) |

Counts: class a 2 (F3, F6), class b 9 (F1, F2, F4, F5, F7, F8, F11, F19, F21), class c 10 (F9, F10, F12 to F18, F20).
Fixed: F1 to F7 (7) in round one; F9 to F12, F14 to F17, F19 to F21 (11) in round two. Kept by the owner: F8, F13, F18 (3).

## DESIGN.md rules added (approved by the owner)

All in the new section "## Sizes and edges":
1. A pill beside a field is as tall as the field (F1).
2. The library column: pills, art and text start at 1431, 439 wide; Kodi's menu is a column of pills whose
   last pill is level with the list's last row (F2).
3. Music heads on the video heads' grid: cover 290 at 64,116, text column at 394 (`LookHeroLeft` on Home),
   pills on the video poster's bottom line (551) (F3).
4. A page keeps 64 on both sides; panels in the top right end at 1856; panels over the video sit on the
   page edges and cover whole blocks (F4, F5).

## Other changes worth knowing

- Music bar: when the library bar (5200) has the focus, Kodi's menu pills narrow like the library grid's
  (scripts/nightcity.py `MUSIC_MENU_BUTTONS`, onunfocus `music_bar:leave`).
- New font `font_caps_small_upper` (uppercase style) in every fontset of both skins, used only by the
  keyboard heading, because Kodi replaces 311's label and drops `[UPPERCASE]`.
- New texture `ui/mask_290x290.png` (both skins).

## Review trail

Implementers sonnet (Tasks 7 and 9 haiku). Task reviews: Tasks 1 to 3 opus, Tasks 4 to 9 sonnet (a deviation from the brief's opus reviews); scoped re-reviews sonnet. The final whole-branch
review on opus found one Critical (music heads), fixed in 83941e3 and re-reviewed clean.
Deferred minors (test helper duplicated three times, a few lookups by text or width, 5410 480 inside a 468
grouplist, DESIGN.md library paragraph long) were triaged "can wait". Suite: 3154 passed (unit + static).

Round two: implementers sonnet and opus. Task reviews opus, re-reviews sonnet. The final review on opus said
"Ready with fixes" (one Important: the music player cover stood 12 px above the grid). Fixed in 175ade2,
465a0f5 and 6ef18ad, re-reviewed clean. Suite: 3225 passed, 7 skipped (unit + static). e2e for the info key
line: 57 passed on Kodi 21 and 57 passed on Kodi 22.

## Round two (owner decisions)

One line per decision. What the user sees, then the commits.

- D1: a modal dialog dims the focus of the page under it, so only one cursor shows (812cd5f, a37b598, ec3de38).
- D2: the notification sits below the volume bar while the bar shows (2bb6f2a).
- D3: the select dialog heading is a kicker like the other dialogs (c6c08b8).
- D4: the first menu tab's pill starts at the page edge (c5fbdde).
- D5: on the heads, pills, progress and rows stand 10 lower, and the poster reaches down to the pills' bottom (0ae36ab, dba0623).
- D6: the music player's cover and text follow the head grid (dc0daf3, 72de090, 175ade2).
- D7: search closes the empty band between the recent terms and the results (129a5c8).
- D8: an album without a description pulls the track list up (de53f65).
- D9: the plot is justified so the dots stand right after its last line (74f5de5).
- D10: the player's info block lifts for the seek bubble, and the poster is as tall as the text (8e0d0fe).
- D11: the player's pills stand 16 apart, as on the pages (c78fa68).
- Info key line gives way to the seek bubble (f46b333).

Decision sheets in `_build/design-audit/`: `decision-d5-plot.png`, `decision-d5-poster.png`,
`decision-d10-seek.png`, `decision-d10-full.png`, `decision-d11-osd-gap.png`.
Checks: `decision-d22-check.png`, `decision-final-check.png`.

Shots: round-two before `_build/design-audit/shots/before2`, after `shots/after2`. Task 22 and the final
fixes: `shots/before3`, `shots/after3`.

New DESIGN.md rules this round (all in "Sizes and edges"):
1. One cursor under a dialog: the page's focus is dimmed while a modal dialog shows.
2. Head grid numbers: pills 507..561, poster 290x435 at 126, rows at 629.
3. An album page shows six tracks at a time, so the last one stays on screen.
4. An album without a description pulls the list up.
5. The notification sits below the volume bar while it shows.
6. The player's pill gap is 16.
7. The seek bubble has its own lane: the info block stands above it and the info key line gives way while it shows.

Owner notes:
- Justified plots give wider word gaps. Kodi 21 has no other way to put the dots right after the text. The owner signs off before merge.
- The slid album leaves about 149 px empty below the six tracks (Minor 3, owner list).
- `test_player_ratings` pins a live TMDb vote and will fail the next full e2e run.

Deferred minors (triaged "can wait", none needed before merge): hand lists and style nits in the focus
dim (dead terms, one-line includes, a long comment), small edge cases (the busy dialog un-dims for a moment,
spin arrows keep their colour on a dimmed row, the notification covers the volume bar for 150 ms while
sliding), a few tests with hardcoded numbers or lookups by position, the results jumping 114 px when Clear
empties the terms, and CJK or RTL edge cases of the justified plot. Take one screenshot of both toasts
together before merge.
