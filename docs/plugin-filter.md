# Filter of a plugin's list

A plugin folder that can filter itself says so through container properties. Nightcity then
offers the library's filter for it. The contract names no add-on, the properties are the only
signal. Jellybear implements it (docs/browse-filter.md in the Jellybear repository is the
binding text).

## What the plugin sets

`xbmcplugin.setProperty` on the folder, read as `Container.Property(...)`:

| property | value |
|---|---|
| filter.groups | the folder's groups, comma-separated: `watched`, `genre`, `res`, `hdr`, `audio`, `channels`, `studio` |
| filter.genre | the genres of the unfiltered folder, `\|`-separated, sorted |
| filter.studio | the studios of the unfiltered folder, `\|`-separated, sorted |
| filter.base | the folder's URL without filter parameters |
| filter.active | the filter in force as a query string, empty when none |

The values of `watched`, `res`, `hdr`, `audio` and `channels` are the keys of the library
filter (`LIB_FILTER_OPTIONS` in scripts/nightcity.py). Each value is a parameter of its own,
the key repeated for several. The values of one group are OR, the groups AND.

## What the skin does

- Video window (MyVideoNav.xml): a filter pill in the library's column (9075) for movies and
  shows, in Kodi's menu (9061) for any other content, visible on `$EXP[PluginFilterable]`. OK
  opens the library's dialog (`plugin_filter`): the groups the plugin names, the values of
  genre and studio from its properties, the choice from `filter.active`. Every change runs
  `Container.Update(<base>?<query>)`, a step of its own: with `replace` Kodi would build the
  history anew from the URL's path, whose parents need not be folders of the plugin, and Back
  would leave the window. Back steps through the filters tried, then up.
- Music window (MyMusicNav.xml): the genre pill (9061) also on a plugin folder whose
  `filter.groups` names genre; a multi-select of `filter.genre`, the other groups of the
  filter kept.
- The header and the pill name the choice while its folder shows (Home's
  `nc.pluginfilter.path` and `.label`, the music window's `nc.musicfilter.*`).
- The jump bar of the music library also works on a plugin's video list (`video_bar`), for
  the sorts it can name (`VIDEO_BAR_SORTS`), and by pages for any other sort or fewer than
  three groups.

tests/e2e/fixtures/plugin.video.nightcity.filter is a minimal plugin that implements the
contract for the e2e tests.
