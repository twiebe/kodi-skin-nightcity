# Nightcity design rules

Rules every view follows. Tests in `tests/static` hold them where they can be checked.

## Navigation

The remote moves through levels, not through confirmations.

- **Up and Left go one level up, Down and Right one level down.** Up on the top row of a page
  leaves it (Back). Left on a settings page goes back to its categories, Right enters them.
- **The level lies across the way a zone moves.** Every focus zone is one of three kinds, and its
  keys follow from the kind:
  - a **list or column** (vertical): Up and Down move along it, Left goes one level up, Right
    one level down (or acts as OK where nothing lies to the right);
  - a **row** (horizontal: tabs, cards, buttons): Left and Right move along it, Up goes one level
    up, Down one level down;
  - a **value row** (a setting with a value): see Values below.
- **No dead ends.** Every control a remote can reach has a way back to where the window started.
- **Lists and rows wrap round.** Every list, column and row wraps on the axis it moves along:
  the last item leads to the first and the first to the last. Scrolling ones too (the cards of a
  row, the cast, the chapters, the music queue): jumping to the end is what the wrap is for. In
  grids (the library's, the video and music windows') Up on the top row goes to the last row and
  Down on the last row to the first, the column kept (the last item where the last row is
  shorter); a single row of posters stays where it is. The wrap stays on the zone's level, so the
  edges keep no hint for it. Not wrapped:
  - **controls of a value** clamp at their ends: the position bar of the library grid, the
    sliders;
  - **an edge that leads on by design**: the spotlight's buttons step to the previous or next
    title off their ends;
  - **a column whose ends lead to another level**: the tracks of an album under its info page's
    buttons, the album queue under the music player's controls (Up at the top goes to them);
  - **key pads** keep their layout (the keyboard, the numeric pad), and the tour's pages are a
    sequence with a first and a last page.
- **Buttons beside a list are its next column, buttons under it close its round.** A column of
  buttons to the right of a list (the library's menu, the add-on browser, the event log) is the
  next column: Right goes in, Left comes back. A row of buttons under a list (the select dialogs,
  the file browser, the add-on settings, the player's settings dialogs) is the last stop of the
  list's wrap: Down on the last row goes to the buttons, Down on the buttons to the first row, Up
  on the first row to the buttons, Up on the buttons to the last row.
- **Down on a bottom row opens, as OK.** Where a row of people or titles is the lowest of its
  page and nothing lies below, Down goes one level deeper like OK and opens the focused item:
  the player's cast row, a person's films, shows and crew jobs, the cast and crew of a movie, a
  show or an episode (TMDb's and Kodi's own), the more row of a music info page. It runs the
  row's own click (`Action(Select)`), so both keys open the same page. This holds on pages of
  details (info pages, the player), not on the pages of Home: there Down is how the rows are
  scrolled, and one press too many on the last row must not open a page. It does nothing there.
- **Right on a settings row opens, as OK.** In the last column of a settings page Right leads
  nowhere, so a row that opens something or switches runs its own click (`Action(Select)`): the
  skin settings (Colours, Fonts, the check boxes, the buttons, the delay slider, which it takes),
  the profiles, and the rows Kodi clones for its own settings and an add-on's (button, check box,
  colour). Rows whose value Left and Right change keep that: Kodi's spinner and slider, a taken
  slider of the skin, an edit row's cursor. On a slot row Right opens the choice of its option.
- **Back returns where you left.** Back (or Up at the top) from a page opened by OK lands on the
  element that opened it: the same item, the same tab. A TMDb chain reopens the page before as a
  new page, so the click keeps the way back (`info_leave`, `info_back`, `osd_back` in
  `scripts/nightcity.py`); a chain from the player's cast row ends on that row, on that person.
  Info pages have no way-back button: Up from the button row is the way, and the hint in the
  middle of the path line names where it leads (↑ previous page, ↑ video, ↑ movies). Only a row
  that would be empty otherwise (a person without a biography, the page of the title that plays
  without a description) keeps one, so something takes the focus; it names the page before
  ("‹ The Matrix"), on the chain's first page and over the playing video where the chain
  started.
- **Back held goes back to where the browsing started**, past every page of a chain: to the
  page the chain started from, on the element that started it, or to the player's controls on
  their first button (play or resume) when the chain started from the player's cast row.
  In the player's chapter panel and cast row it goes to those controls too, on their first
  button.
  Outside a chain, and on its first page, it is a Back.

### Key hints

Where a key leads to another level and the screen does not show it, a quiet line says so: the
key, then the level it leads to (`LevelHint` in `Includes_Base.xml`,
`tests/static/test_level_hints.py`).

- **Keys are glyphs, OK is OK:** ↑ ↓ ← → for the directions, ↑↓ and ←→ for a move along a
  list or row, and for OK the word OK, as on the remote's key, in the same dimmed blue as the
  arrows (every font of both skins has it; the return arrow read as Enter, a keyboard's key).
  No other key words ("Left", "Up/Down"). The Back key gets no hint: it always goes back, and
  every hinted level has an arrow back. Should one ever be needed it is the word Back, not a
  glyph.
- **The label names where the key leads**, not what it does: ↓ cast, ← system,
  OK controls. The player's OSD bar is "controls" everywhere (OK from the seek bar, ↑ from the
  cast row, ↓ from a panel); "menu" is a column or row of buttons beside a list (the
  library's, Home's top menu). Where the level depends on how the screen was opened, the
  hint names it from there (`HintInfoBack`, `HintWindowBack` in `Variables.xml`: the page of
  Home, the library, the video, the page before in a TMDb chain), "back" only where nothing
  tells. Where Left is Kodi's Back through folders (the add-on browser's list) it names the
  folder above as "parent folder", for Kodi does not name it, and the window before at the top of
  the folders (`HintAddonsBack`). The file manager's left pane leaves the window on Left from any
  folder (Back goes a folder up there), so its ← names the window before (`HintWindowBack`). A footer
  of keys acting on the spot (skin settings slots: OK choose, → option,
  ↑↓ move, OK drop; the console: OK open) names the action.
- **Look:** the key in the dimmed blue of a hint (`state_text`), the label muted
  (`text_mute`), small caps (`font_caps_small`, `LookLabelCase`), a shadow over video.
- **Per page, stable:** a hint belongs to the page, not to the focused element. Each edge's hint
  says where its key leads from the page's outermost element towards that edge: ← what Left
  does on the leftmost column or list, ↑ what Up does on the top row, ↓ what Down does on the
  bottom row. It shows wherever the focus is on the page and does not change when the focus
  moves. Where that key does nothing on the outermost element, or only wraps round within it, the
  edge has no hint (the library's grid, the lists of the video and music windows, the
  categories of add-on settings). The label may follow the page's own state (the folder the add-on browser or file
  manager is in), never the focus. The player's levels are pages of their own: the seek bar
  over the bare video, the controls (also while a panel above a button is open, the chapter
  panel too), the cast row, the music player's queue under its controls. A hint fades out and
  the next one in after it, never on top of it; a window's hint hides under a dialog, and like
  the pages it does not fade over a playing video.
- **Exceptions, open for now:** the → of a settings page with categories (shown while they have
  the focus, see below); the player's ↑ on its controls (↑ film, episode or video on the buttons
  without a panel above them; on subtitles, audio, video and chapters Up opens their panel, see
  The player's panels); the episodes on an info page show ↓ cast while they have the focus; the
  skin settings' slot footer (OK choose, → option; ↑↓ move, OK drop) shows on the slot rows,
  for its keys act on the slot. A bottom row where Down opens the focused item (Navigation
  above) shows ↓ and what it opens while the row has the focus: person, movie, TV show (Kodi's
  own words), title where TMDb names no kind. The player's footer adds OK all settings while subtitles, audio
  or video has the focus (↓ cast & crew   OK all settings). The console's footer (OK open) does
  not depend on the focus. Home's footer names, while the focus is in the top line, where Down
  leads into the shown page (↓ spotlight, ↓ rows where the spotlight is off, ↓ search for a
  title, ↓ quick menu from its icon) and on the movies, shows and music tabs OK all movies,
  all shows or all albums, on the quick menu's icon OK settings: the tabs act on the page below
  them.
- **Hints that follow the focus stand right of the standing ones**, in footers and headers
  alike: what holds on the whole page first, the shortcut of the focused element after it.
- **Where a hint stands follows its key**, nothing else:
  - ↑ at the top: centred on the path line of a page (top 30, the title kept left of the
    middle, `pathwidth` 780) and of the player's controls and cast row, on the top edge of the quick menu's panel;
  - ← up the screen's left edge, written bottom to top and centred on it (`LevelHintLeft`). The
    line is turned a quarter to the left, so it runs along the edge and its key, an ↑ in the
    text, shows as ←. In a dialog (an overlay over a window) ← and → belong to the dialog: they
    stand inside its frame, along its inner edges, centred on them (24 in), the dialog wider by
    their room and its content in by as much, so they never stand on the list nor outside the
    frame over the window below (the select dialogs, the context menu, the add-on settings);
  - ↓ and OK in the footer line at the bottom, centred (top 1030), as ↑ is centred at the top; in
    the player too. The episodes' footer (an exception above) may hold several directions:
    ←→ episode, ↑ season, ↓ cast, OK select;
  - → down the screen's right edge, written top to bottom and centred on it (`LevelHintRight`,
    `LevelHintLeft` mirrored, its ↑ turned to →), in a dialog inside its frame as ←. It names the way into the
    next column with one label everywhere, → select: on the settings rail (the section), from
    the categories of a settings page, the skin settings or an add-on's settings into their
    settings, and in the select dialogs (the skin's and Kodi's) and the context menu a list of
    choices taking the focused one (not a multi-select, where Right stays). Where it leads out of one column of several (the
    settings' categories) it shows only while the focus is in that column, as the hints that
    follow the focus do; in the last column, where Right leads nowhere, there is none. Kodi
    keeps the chosen category focused while its settings have the focus, so a page of Kodi's
    rules its settings list (5) out. The alternative tried for dialogs: ← and → at the
    screen's edges, as on a page;
  - the footers of a settings page (the console's, the skin settings' slots) stay under their
    description.
- No hint where the level is in sight anyway: Home's top menu over the rows (Up), the queue under
  the music OSD, the tabs over their lists.
- **Off in the skin settings:** Show the key hints (Main menu, under Appearance, on by default)
  hides every hint, the footers of keys acting on the spot too (`HintsShown` in
  `Includes_Base.xml`, `tests/static/test_hints_toggle.py`). The room kept for them goes too: a
  dialog's 64 for its side hints becomes 40 (Dialogs), the context menu's 64 on its left too.

### The position bar of the library grid

All movies and all shows have a faint rail at the far right with a mark of where the grid stands.
Right goes grid, menu, bar, Left comes back the same way. On the bar the mark becomes a cursor that
names its group, whatever the sort: a letter, a year, a month, a whole rating or a half hour of runtime (1:30). Up and Down move one
group, evenly over the rail whatever the sizes of the groups, and the grid follows at once (focus
applies). OK goes to the group's first title, Left stays there too, Back returns to the card it came
from. With fewer than three groups there is no bar: Right stays on the menu.

The cursor glides from group to group. The column beside it (menu, title and plot) keeps its left
edge and the same distance to the cards and to the rail; while the bar has the focus its right edge
comes in as far as the widest label needs.

The music library has the same bar in both views, on the lists of albums, artists and genres sorted by
title, artist, album, genre or year. Other sorts have no groups to name, and nobody jumps through a
list of songs, so no bar there. The parent
folder and "all albums" belong to no group. Esc and the like stay what they were off the bar: they
leave the window.

### The skin's select dialogs

The filter dialogs (the library grid's and the music library's) and the details dialog of the list
have one OK and no Cancel: Left goes one level up and keeps what is ticked (in a group it confirms,
on the list of groups it closes), Right one level down (on the list of groups it opens the group,
in a multi-select it stays), Back cancels. Kodi's own select dialogs act the same way: Right
takes the focused choice as OK does (in a multi-select it stays). In every select dialog the
buttons under the list close its round (Navigation above): Down on the last row and Up on the
first go to them, Up from the buttons back to the last row, Down to the first.

### The context menu's levels

Right takes the focused entry of the context menu as OK does, on every entry: Kodi does not tell
which ones lead further. So Right on an entry that acts at once (Mark as watched, Play) acts at once
too; what cannot be undone asks first, and its question starts on No.

An entry may lead one level down: an add-on's submenu in a select dialog, or a group, which Kodi
shows as a second context menu. Left and Back there go one level up, to the context menu of the
same title on the same entry, and the ← hint says menu. Only the first dialog an entry opens has
that way back. A second one (a playlist picker after the submenu) stands over an action already
begun, so Left and Back just close it. A multi-select keeps its keys: Left takes what is ticked,
only Back returns to the menu.

A held Right stops at the dialog it opened: it acts there again once it was let go (no key for a
second, or any other key). Pressed again before that it acts too: a held key repeats, a new press has
none after it (`MenuRight` in `scripts/nightcity.py`).

The menu is closed by the time the add-on opens its dialog, so the skin remembers the entry
(`nc.menu.from` and the others in `DialogContextMenu.xml`) and forgets it on the next key, over a
playing video, or after ten seconds.

### Selectors are skipped from above

A selector is a row that chooses what the content below it shows: season tabs above the
episodes, cast and crew above the credits, movies and shows on a person page, the categories
of a page.

- Down from the element above a selector lands on the content, past the selector.
- Up from the content lands on the selector, up again on the element above.
- The selector is never the place the focus falls into by itself.

Example: on an episode, Play, Down: the episodes. Up: the season tabs. Up: Play.

### Focus applies, OK goes

- **Moving onto an element that changes the current view applies it at once.** A tab, a
  season, cast or crew, movies or shows: the cursor on it is the choice, no OK needed.
- **An element that leaves the view needs OK.** Opening an info page, playing, opening the
  episodes of a show from the spotlight, opening a dialog or another window.

Rule of thumb: if the screen around the focus stays and only its content changes, focus applies
it. If the screen changes, OK does.

The spotlight of Home follows it too (home, movies, shows and music pages): the cursor on a title card of a row (movie, show, episode, season) shows that title in the
hero with what the spotlight shows of a title, whatever kind the spotlight holds. An episode has
its show and SxxEyy in the kicker and the poster of its show. The rotation stands meanwhile, and
the pills, chevrons and progress line are hidden: they act on the spotlight's own title. Up from
the top row still goes to the buttons. The hero is the spotlight again as soon as the cursor is
anywhere else: on its buttons, in the top menu, on a card that is no title (a genre tab). The same
title stands there and its interval starts anew.

The Music page's album spotlight does the same on an album or an artist card, with what it shows of
an album as far as the card has it; a genre leaves it alone. All of it from the library, no online
lookups, and no ratings since that spotlight has none. Its buttons are out of sight meanwhile.

The Music videos page (only with music videos in the video library) is built like the Music page:
a spotlight of random music videos (16:9 thumb, the artist as kicker, year, genre, length, album),
rows of 16:9 cards with the artist under the title, and the same follow on a music video card.
Music videos are watched, not read: OK on a card plays it, Info opens its page. An artist or a genre
card opens the video library on that artist's or genre's videos, one level.

The rows of the Music and Music videos pages are slots like those of Home, Movies and Shows, with
their own catalogue and today's rows as defaults; their categories in the skin settings hold only
the slots, as their spotlights have no settings. A genre row is tabs (the three biggest genres and a
picker, like Movies) or a card per genre, tabs by default. The artists of the music videos show a
wide picture that does not need the music library: Kodi has pictures for a music video artist only
when the music library knows the artist by name, so the service picks the artist's fanart, a
fanart.jpg next to the newest video, that video's fanart, its thumb, and the artist's own photo
last.

The TV page (only with a PVR client) is built like the Music videos page: the spotlight goes through
channels with what is on there now, its buttons play the channel and open the guide and the
recordings. It has settings of its own (category TV): the channels watched last, all of them or one
channel group; in random order (the default, as in the other spotlights), the last watched first or
by number; the interval. In the order of the last watched it goes back to the first when another
channel was watched. It passes channels without a programme as long as others have one. Without the
chosen channels (none watched yet, the group gone) it takes them all. A programme's title too long
for the hero's line goes on two lines in font_title.
Its rows are fixed: the channels watched last, the first 30 channels, recordings, timers. A channel's
card is its logo, for that is how a channel is found; the programme's picture is in the hero, which
follows the cursor on every card. OK on a channel plays it, on a recording it opens its page (Kodi's
default select action), Info opens the page of either, OK on a timer the timers with the cursor on it, OK on the tab opens the channels in full. Those pages (channels, guide, recordings, timers) are windows of
Kodi's own, tied together by one line of tabs that switch on focus; the two that do not are TV/radio
(it would flip on every pass) and the group (it opens a dialog).
Kodi's managers of channels and groups open from "Manage..." in a channel's menu. In the group manager
OK moves a channel between the two lists, a + or - on the row says which way; none shows in a group of
the PVR client, which Kodi does not change.

Home, movies and shows each have their own spotlight, with its source and change interval. A page
whose spotlight is off has no hero: its rows start at the top, Down from the menu goes into them, Up
from the first row back to the menu. A spotlight with nothing to show (no movies or no shows in the
library) counts as off, with no empty poster or buttons; once titles come while Home is open (a
scan, a sync), Home is built again with its spotlight, and without them again when the last go. A page with neither hero nor rows says
"Nothing here yet." in the middle; Down from the menu stays there and the footer names no Down. A
spotlight whose interval is "still" keeps its hero and its
buttons (play, info, all movies or all shows), but shows the title Down would land on instead of one
of its own: the current title of the row that had the cursor last, before any the first row with
titles. The buttons act on that title (play plays a movie or an episode, a show opens its next
episode, anything else its page), Left and Right only move between them, Down lands on exactly that
title, Up from the rows comes back to the buttons. Moving along the menu to such a page shows its
title at once; on a title card the hero follows the card as above.

Both swaps fade 400 ms, as long as the spotlight's own crossfade of poster, logo and backdrop. Onto
a card the spotlight fades out under the card's hero fading in. Off a card the card's hero goes at
once (it shows whatever has the focus, there is nothing left to fade out) and the spotlight fades
in, text and pills with it. Between two cards it is a title change as in the spotlight: text at
once, poster and backdrop crossfade.

The combo row (continue watching + next up) holds what was started, then next up. Where next up
starts, a thin rule in the gap before its first card and the words next up under that card, in the
dimmed blue of a separator; the cursor passes it like any gap. A show whose episode was started stands
in the first part with that episode and not again in next up (both would open the same episode).

Ratings are on everywhere by default: the spotlight has them wherever the cursor is, also in the top
menu while it rotates. "Ratings only on title pages" (off by default) saves the requests: spotlight
and rows then show none and fetch none, a title's page shows them as ever.

The online ratings of the card come once the cursor stood still on it for 1.5 s (the service points
TMDb Helper at the row, 2 s at worst until the request goes out): moving along a row costs no
request, coming back to a card none either. Until they are there the line shows nothing, never the
ratings of another title. Cards without a library id (Trending) get them too.

Each page of the top menu can be hidden in the skin settings, home too, but never the last one
shown: its switch is locked. Without the home page the first page shown takes its place
wherever Home opens without a page: after startup, on the Home key, and right from the icon
next to the clock wrapping round.

The quick menu on Home follows it too: the cursor on the icon next to the clock shows the menu,
Down goes into it, OK opens the settings page (Back held there returns like Back on the icon),
Up from its top comes out onto the icon with the menu still shown, Left or Right off the icon
hide it. Back, in the menu or on the icon, closes it: the focus goes back
to where it came onto the icon from (a settings row, a row of a page, the top menu), or to the
shown page's own entry. The keys that open the quick menu (Home held, the S key, Kodi's power
menu) go to the icon on every page of Home, which shows the menu; the same key again closes it
like Back. Only over other windows (an info page, the player)
the quick menu is a dialog.

A choice that loads a TMDb list waits while another TMDb list loads (`TmdbBusy`,
`nc_credits_tab`): two plugin lists at once crash Kodi. The cursor still decides, the list
follows a moment later.

Not applied on focus, on purpose:

- **Toggles and cycles** (sort field and direction, posters or list in the library, "more" in the
  OSD): on focus they would flip on every pass.
- **Recent search terms**: each one runs a new search and moves to the front of the list, so
  the terms would reorder under the cursor. OK runs it.

### OK shows, Play starts

- **OK on a title shows it**: its info page (a show: the page of its next episode).
- **The remote's Play key starts it**, in full screen, wherever the title has the focus: a card
  on Home (every row, custom folders and search too), a card of the library window, an episode
  or a season on an info page, the buttons of an info page (the page's title, an episode page
  the episode its row is on). It plays as the page's Play button would: from the resume point
  without asking, the show's following episodes behind an episode. A show or a season starts
  its next episode (the one OK on it would show). An info page stays until the video is up and
  closes then. After the title ends or is stopped, the screen is where Play was pressed: the info
  page (on the episode that played last), or the window it came from with the focus on the same
  row and card.
- Where the focus is on no title (a tab, a button of Home), and while something plays, the key
  keeps Kodi's own action: over a playing video it pauses and resumes it.

The keys: a remote's Play (CEC and IR remotes, Kodi maps it to PlayPause), a keyboard's
play/pause media key and P (`play_key` in scripts/nightcity.py, its keymap sections on Home, the
info pages and the library window). Kodi alone started the title only in some lists and left
an info page over the video.

### Values

A setting's value is set by what kind of value it is. Nothing cycles forward only: every value
can be reached again without going round.

- **On or off:** a check box. OK toggles it, Right as OK.
- **A number or steps of one** (seconds, a count, an interval): a slider of the skin. OK takes it
  (Right as OK), Left and Right then move it a step either way, OK or leaving the row lets it go.
  While it is not taken Left goes back as on every row. The spotlight's change interval is one
  (10, 15, 30, 60 s, still), as are the controls' hide time, the undo of a jump and the longest
  jump back with subtitles.
- **A named choice** (two or more named values that are not on and off): OK opens a select
  dialog of all values, the current one focused, Right as OK. The spotlight's source, the sort of
  the library and of a plugin's library (pills in the menu column beside a list: there Right is
  the next column, as Navigation says, and only OK opens the choice), the subtitle language after a jump back and, in the
  player's subtitle settings, whether switching subtitles is allowed. The option of a slot is one
  too, opened with Right (OK on a slot chooses its section; the footer says so: OK choose,
  → option).
- **Free text or a free number:** the keyboard or the numeric pad (a row's name, its limit).

Left stays the way back on every row of the skin's own, as a value only moves while it is taken.

Kodi's own controls keep Kodi's mechanics, named here as the exceptions they are:

- **Kodi's spinners and sliders** on its settings pages, in add-on settings and in the player's
  settings dialogs change their value with Left and Right at once. On such a row Left does not go
  back to the categories; Back does.
- **Kodi's level button** (Basic, Standard, Advanced, Expert) steps forward through the levels.
- **The file manager** has two panes of one rank side by side, for copying from one to the
  other: Left and Right move between them, Left on the left pane leaves the window.

Everything else of Kodi's windows (settings, setting categories, add-on settings, the file
manager, the add-on browser, the select dialogs) follows the rules of this page where the skin
decides the keys.

### The player's panels

The panels of subtitles, audio, video and chapters open above their buttons, so the level lies
where it shows: Up on the button goes into its panel, Down leaves it for the button. Left and
Right in a list of tracks go to the next button and open its panel; the chapters are a row and
wrap round instead, so their panel is left with Down or Back. Back in a panel goes one level: the
focus goes back to its button (a track panel shows with its button, as after Down), the controls
stay.

On a button without a panel above it (the left row of the video's controls, the stats button,
both rows of the music player's controls) Up closes the controls, as at the top of a page, and
the ↑ hint names what is under them (the film, the episode, the video, the visualisation).

### Over the bare video

Seeking, jumping (a chapter too), winding or paused, the seek line stands alone with its times,
bubble and hint, over a gradient just high enough for it: the picture is what one looks at. What
plays (poster, title, plot, tags) comes with the controls or the info key (`PlayerDetailsAsked`),
and stays while one seeks with them open.

### Pages over the playing video

The cast and crew row and the info pages of a chain over the video show the video under one
dim (`video_scrim`). From OK on a person to the chain's pages and back to the row the dim never
lets go: the player screen holds it (`nc.osd.dim`, VideoFullScreen.xml 5098) while the row and
the OSD close, TMDb Helper's window under the pages shows the video dimmed the same way
(ChainBackground), and a page counts as over the video from its first frame. Between two pages
only the content changes, never the brightness of the video. Every other start of the player
screen or the OSD is over the bare video.

## Dialogs

A dialog keeps 40 inside its frame to what you see: the left edge of its text, the top of the
kicker's caps (or of the heading's, without a kicker), the bottom of its buttons without their
glow. The glow may reach into those 40.

On an axis where a key hint can stand inside the frame, both sides of that axis keep 64
instead, so the content stays centred between the hints: left and right for ← and →, top and
bottom for ↑, ↓ and OK. What counts is whether a hint can stand there, not whether it shows
right now: the select dialogs keep 64 left and right in a select without a level above. With the
key hints switched off in the skin settings no hint can stand anywhere, so these sides keep 40 as
well: the frame is 24 narrower on each side and stays centred, the content stays where it is
(`DialogFrameSides`; a heading that stood 40 in moves with the frame, `HintRoomLeft`).

| Dialog | Left / right | Top / bottom |
| --- | --- | --- |
| select dialogs, context menu, add-on settings, text viewer, tour | 64 (← / →), 40 with the key hints off | 40 |
| confirm, settings, media source, file browser, playlist editor and rule, numeric, keyboard, subtitles, video manager, news, update prompt | 40 | 40 |

`DialogHeading` puts the heading's caps 40 below the frame; a dialog with a kicker of its own
puts the kicker's caps there. The keyboard's and the select dialogs' headings are kickers (pink caps
from `font_caps_small_upper`), as Kodi sets their text itself.

The tour's focus starts on its pages: Left and Right turn them, which ← and → inside the frame
name, and OK does nothing there, so it has no hint. Down leads to the buttons and Up back; the
buttons are in sight, so no ↓ hint. In the button row Left and Right go along the buttons and
the side hints hide. On the last page Done shows alone (the answer there; Back still brings the
tour back later) and takes the focus; Left on it goes back a page, Done hides and the focus
returns to the pages.

A dialog of the skin's own (the tour) fades in and rises 10 as a page does, and goes the same
way back (`DialogFade`); the dim under it only fades (`DialogDimFade`). Kodi's own dialogs open
without one: they are often opened from one another.

The context menu is such a dialog without a heading, as high as its entries (80 + 52 each, 17 at
most, then it scrolls), in the rows and the frame of the select dialog. Kodi stretches one control
of it to the entries (999, which draws nothing); the frame has three layers, so there is one
`ContextMenuFrame` per number of entries, with its ← and → in the middle
(`tests/static/test_dialog_margins.py`).

## Sizes and edges

Controls side by side in one row are equally tall: a pill next to a field takes the field's
height, and both share top and bottom edges. `PillButton` takes a `height` (default 74); the
search page's Clear pill gives 84, the field's. `tests/static/test_rows.py` holds it.

The search page's results start the page's gap of 36 under the last block above them: under the
recent terms, or under the field when no terms are kept (the group around the rows slides up 114
then). Their top is 498 in `Home.xml`, not `LookPageRowsTop`, which the other pages share.
`tests/static/test_rows.py` holds it.

A library's side column (the focused title, its art, its text and the menu of pills under them) has one
left edge, the visual edge of the pills: the art, the text and the pills' frames start at 1431, in the
video and the music library alike. A menu beside a list is pills, not rows with check boxes. Kodi's
menu of view and sort (9060 in `MyMusicNav.xml` and `MyVideoNav.xml`) is `PillButton`s 439 wide as you
see them, the direction a pill like the library's, the last pill level with the list's last row and
the description 24 above the first. While the music bar's cursor has the focus, pills and text narrow
as in the library grid. `tests/static/test_library_column.py` holds it.

Every head (a Home page's hero, an info page's head) has the same grid: the poster (and a person's
photo) 290 by 435 at 64, 126, the text column at `LookHeroLeft` (394), the pills at `LookHeroPillsLeft`
and `LookHeroPillsTop` (as you see them 394 and 507 to 561), the rows below at 629 (`LookPageRowsTop`).
The poster's bottom is the pills' visual bottom (561). The video heads' plot is 3 lines from 367 with 24
to the pills; the music heads' plots stand higher. Square art (music) is 290 by 290 at 64, 128, its top
on the kicker's cap top; its pills stay on the video poster's bottom line (561).
The heroes of the Music and Music videos pages show their art as high as a poster, on its lines (126 to
561): the album cover 435 square, the music video's thumb 773 by 435. Their text column and pills stand
40 right of it (`LookMusicHeroLeft`, `LookMusicVideoHeroLeft`), the kickers still end at 1584.
`tests/static/test_heads.py` and `tests/static/test_musicvideos.py` hold it.

The info page of a movie or show with a poster has the head of every page, 420 lower: the poster's
bottom at 981 above the footer hint, the backdrop above it, the details (label and value on one row)
in their column top right, at 1400 from 116. Its plot runs past that column, 1176 wide from 394, three
lines. Down onto the credits slides the head (poster, text, buttons) up to its usual place in 300 ms,
the details fade and the credits come up at 629; nothing resizes or reflows on the way. A page
without a poster keeps the head up top all along. `tests/static/test_info_poster.py` holds it.

An info page (video or music) fades in over the page it was opened from and fades out to it,
180 and 150 ms: a dialog lies over its window, so this is a crossfade. The pages of a TMDb chain fade
the same way: the backdrop stands and crossfades, the content fades out and in. Not over a video. The poster does not grow out of the spotlight's: the crossfade
alone felt better (owner 2026-12-10).

On an album's page the tracks show 6 rows at a time (panel 5050, 380 high): the last ends at 1033, above
the screen bottom, also with the description. `tests/static/test_heads.py` holds it.

An album without a description leaves no empty band: its pills and rows slide up as one by the
description's height (116) in `DialogMusicInfo.xml`; artist and song pages stay as they are.
`tests/static/test_heads.py` holds it.

A page keeps 64 on both sides: what it shows lies between x 64 and 1856, the clock and the counters
end at 1856. Panels in the top right (notifications, the progress and volume toasts, the quick menu) end
at 1856 too. The libraries' side column and rail (1431 to 1870, the rail at 1898) are the exception: they
belong to the bar beside them. Panels over the video sit on the page's edges too and cover whole
blocks, never half of one: the stats for nerds plate (`StatsForNerds`) is 64 to 1856, its content
starts at 88, and the seek bar's info block (`PlayerDetails`) is hidden while it shows.
A notification slides down to 16 below the volume bar while that shows. `tests/static/test_page_edges.py`
holds it.

The player's pill rows stand 16 apart, like the pages' rows. `tests/static/test_rows.py` holds it.

The seek bubble keeps its own lane: the info block (`PlayerDetails`) stands above it, and the info key's
line (title and tags) fades out while the bubble shows. `tests/static/test_windows.py` and
`tests/static/test_osd_rows.py` hold it.

## What the colours say

| Colour | Role | Examples |
|---|---|---|
| White (`text`, graded `text_dim`/`text_mute`) | content, what you read | titles, plot, values, clock, tags, rating stars and labels |
| Cyan (`accent`) | the cursor, where you are | focus fill and line, latent cursor (next episode title), Play pill, mouse pointer |
| Dimmed blue (`state`/`state_text`) | state and hints, quiet | active tab, selected value, counters 3/25, separators, progress background, scroll chevron |
| Pink (`accent2`) | order and identity: names or numbers something, never changes with input | the kicker line over titles, dialog headings, the numbering in the settings (rail numbers), of the rows on the pages of Home and on the system page (tile numbers), the heading of a notification |
| Yellow (`accent3`/`warn`) | warnings only | notifications that warn about something |

- A tag (year, runtime, resolution) is the plate of a button with its edge, only smaller: without the
  edge it sank into the page beside the buttons, a lighter plate stood out more than they do.
- Pink never shows state or cursor; that is the dimmed blue. At most one pink element per area.
  The one exception is a running recording in the player: ● Recording under the clock and the Rec
  button, whose focus fill turns pink too, so pressing it shows at once.
- Row numbers count the rows that are shown on a page of Home (home, movies, shows, music):
  01, 02, ... without gaps, a hidden row (empty slot, nothing in it) takes no number. The
  spotlight is 00 and has no heading, so the first row is 01 also on a page without spotlight;
  the numbers are about rows. Each row is its own area for the one-pink rule.
- Yellow only for warnings: the heading of a warning or error notification. `accent3` is not
  used. The skin tells such a notification by Kodi's icon for it (`media/DefaultIconWarning.png`,
  `DefaultIconError.png`, drawn by `tools/make_textures.py`); every other one has a pink
  heading, like the progress toasts. The text under the heading is `text_dim`, and the skin's
  type icons (info, warning, error) are a hint in
  `state_text`. An add-on's own icon keeps its colours.
- The keys in a hint line (OK open, ← system) are hints: dimmed blue, the label after them
  muted (Key hints above).
- The tour's drawings are an exception (`Includes_Onboarding.xml`): they are pictures of the
  skin in small, and pink there marks what the page points at, as the tour's draft does: the
  remote's light, a held key's ring and its HOLD, the keys of the small hints and the heading
  of the way to the settings. Page 3, about the hints, lights the tour's own hints in pink
  (`keycolor`). Nowhere else.
- `state` is border_dim made opaque over the page, so a thin line looks the same on any
  background; text and small marks take `state_text`, the same hue just light enough to read
  (4.5:1).
- Cyan also marks a few things that are where you go or act: the primary button (Play), the
  search field's outline, the quick menu's icon while the focus is in that menu (Up and Back
  lead there), slider nibs, the fill of a progress bar, the head of the seek line and the
  playing time, and the dog-ear of an unwatched title. The seek line's chapter marks are the
  colour of its track (`border_dim`).
- Every card has the cut corners, the netrunner shape, focused or not. An unfocused card has
  no frame and is as bright as the focused one: with a fine edge on every poster the page got
  restless and the focus harder to find. The focus brings the bright cyan frame and the glow.
- The cursor glows: a soft cyan halo around the focused card, button, pill, row or tile. Kodi
  draws a control only inside its own rect, so a glowing button is 10 px larger on each side
  than it looks (padded textures, `tests/static/test_glow.py`).
- **Buttons are raised, the focused one is lit.** Without the focus a button, a tile and the chosen
  category of the settings are a flat dark plate with a fine even edge (a gradient on the
  plate looked too heavy); the focus fills it with light, brightest in the middle. The label changes over at once: halfway
  through a fade it is hard to read. The light comes up in 80 ms and goes out in 120, fill, edge and
  halo as one: an edge that outlasts its fill is an empty frame, and anything slower drags. Tags, cards and the rows of a list stay flat, so what has an edge can be pressed. The same
  goes for rows, tiles, the top menu and the frame and glow of cards: the same times wherever the cursor
  moves, a card shrinks back with its light. A list draws its focused layout until the fade is over, so that layout has three
  layers (`FocusRest`, `FocusGlow`, `FocusLit`). The context menu alone changes at once: Kodi takes
  its chosen entry when the fade ends. The textures are per colour scheme (`tools/make_button_textures.py`,
  `Includes_Raised.xml`, `tests/static/test_raised_buttons.py`): a new scheme needs its set, its
  condition in `RaisedSet` and a place in the exception for the default one.
- One cursor on screen. While a modal dialog is open over a page, the page's focus dims to 30 %,
  so only the dialog's focus reads as the cursor; the rest of the page stays as it is. The dialog
  on top keeps its focus, and Kodi's busy spinner dims nothing. The dimmed focus keeps its label
  readable: the fill dims (`focus_dim`, `accent_dim`) and the label turns to `text`, at least
  4.5:1 on it. A control with a label takes the fill from its own colour (`RaisedColor`,
  `FocusFillColor`, `AccentFillColor`, `FocusTextColor`), one without a label fades (`FocusDimFade`), both on
  `FocusUnderDialog` (`tests/static/test_one_cursor.py`). Kodi gives no window to what a list
  draws in its rows, so the focus inside a list doesn't dim.
- A button Kodi disables (the add-on dialog's Configure, Uninstall, Dependencies where the add-on
  has none) greys its label out to `text_mute`; the focus skips it. A button that can be chosen
  never shows in `text_mute`, so the two tell apart at a glance (`PillButton`, `LookPillDisabled`).
- A pill's text gets its case from its font (`font_caps_pill`, capitals in Nightcity, each word
  capitalised in Confuse), so a label Kodi sets at run time matches the skin's own.
- The static test `tests/static/test_colors.py` holds the skin to this table.
- **A progress line says where you are** in something that plays or was watched: under an
  episode or a card. It stays on its item when the cursor moves away. The music queue has none:
  Kodi redraws a list item only while the cursor is on it, so a live line elsewhere stood still.
  Its playing track has a dark blue mark instead, wherever the cursor is: the bar of a current
  value before a track's number, a line a little above a card's cover. The current episode in
  the list of an episode page is marked by its title alone, in the accent colour.
