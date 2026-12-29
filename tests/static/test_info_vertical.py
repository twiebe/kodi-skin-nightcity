"""The info page is walked level by level with Up and Down, like the settings with Left and Right.

Down goes one row deeper and never wraps; Up goes one row back, and Up on the button row at the
top leaves the page one level up (Action(Back)): to the row it was opened from, or one page back
in a TMDb chain. An episode lists its own cast and crew (guest stars included) from TMDb Helper
below the episode list.
"""
from conftest import ROOT, parse
from navigation import load

SKIN = ROOT / '1080i'
EPISODE = 'String.IsEqual(ListItem.DBType,episode)'
# an episode page built on its season and episode lists: not an add-on's episode alone
LISTS = '$EXP[InfoEpisodeLists]'
FOCUSED_EP = 'Container(5100).ListItem.DBID'


def _root():
    return parse(SKIN / 'DialogVideoInfo.xml')


def _control(cid, root=None):
    found = (root if root is not None else _root()).find('.//control[@id="{}"]'.format(cid))
    assert found is not None, cid
    return found


def _nav(cid, direction):
    return [(e.get('condition') or '', (e.text or '').strip()) for e in _control(cid).findall(direction)]


def _values(name):
    var = next(v for v in parse(SKIN / 'Variables.xml').iter('variable') if v.get('name') == name)
    return [(v.get('condition') or '', v.text or '') for v in var.findall('value')]


def _timer(name):
    return next(t for t in parse(SKIN / 'Timers.xml').iter('timer') if t.findtext('name') == name)


def _onloads():
    return [o.text or '' for o in _root().iter('onload')]


def test_up_on_the_button_row_goes_back():
    """The button row is the top of every info page (library, TMDb title, person): Up leaves it."""
    assert _nav(9000, 'onup') == [('', 'Action(Back)')]


def test_episode_rows_scroll_with_the_credits():
    """Season tabs and episodes are the first row of the vertical grouplist 5400, the cast and
    crew row comes below them, one row on screen at a time like on a movie."""
    rows = _control(5400)
    assert rows.findtext('orientation') == 'vertical'
    assert 'String.IsEqual(ListItem.DBType,episode)' not in (rows.findtext('visible') or '')
    first = rows.findall('control')[0]
    assert first.findtext('visible') == LISTS
    for cid in ('5200', '5100'):
        assert first.find('.//control[@id="{}"]'.format(cid)) is not None, cid


PERSON = 'String.IsEqual(ListItem.Property(tmdb_type),person)'


def _credits(cid, after, person=''):
    """Down into the credits list `cid` (5500 or 5510) from `after`: the list when it is in, the
    wait for it while it loads or still shows the page before (nc_info_enter), the tabs only when
    the chosen tab has nothing. DESIGN.md: the tabs are a selector, skipped from above."""
    shown = '' if cid == '5510' else 'Control.IsVisible(5403) + '
    ready = '$EXP[TmdbFresh{0}] + !Container({0}).IsUpdating + Integer.IsGreater(Container({0}).NumItems,0)'.format(cid)
    loading = shown + '[Container({0}).IsUpdating | Integer.IsGreater(Container({0}).NumItems,0)]'.format(cid)
    return [(person + ready, cid),
            (person + loading, 'SetProperty(nc.info.enter,{},home)'.format(cid)),
            (person + loading, 'SetProperty(nc.info.enter.from,{},home)'.format(after)),
            ((person + shown).rstrip(' +'), '5520')]


def test_down_from_the_episodes_opens_their_credits():
    # only into credits of this episode (test_rows_focus.py)
    assert _nav(5100, 'ondown') == _credits('5500', '5100') + [
        ('!Control.IsVisible(5403) + Control.IsVisible(50)', '50'),
        ('', 'noop'),
    ]


def test_down_from_the_buttons_skips_the_credits_tabs():
    nav = _nav(9000, 'ondown')
    assert nav[0] == (LISTS, '5100')
    assert nav[1:] == _credits('5510', '$INFO[System.CurrentControlId]', PERSON + ' + ') + \
        _credits('5500', '$INFO[System.CurrentControlId]', '!' + PERSON + ' + ') + [
        ('!' + PERSON + ' + !Control.IsVisible(5403)', '50')]


def test_up_from_the_credits_returns_to_the_episodes():
    for cid in ('5520', '50'):
        nav = _nav(cid, 'onup')
        # Kodi's own cast can sit below an empty tab row: up to the tabs first
        if cid == '50':
            assert nav.pop(0) == ('Control.IsVisible(5403)', '5520')
        assert nav[0] == (LISTS, '5100'), cid
        assert nav[-1] == ('', '9000'), cid
    # a list goes up to the tab it shows, not to the tab focused last time
    tab = 'String.IsEqual(Window(Home).Property(nc.info.tab),{})'
    assert _nav(5500, 'onup') == [(tab.format('crew'), '5522'), ('', '5521')]
    assert _nav(5510, 'onup') == [(tab.format('tv'), '5524'), (tab.format('crew'), '5525'), ('', '5523')]
    assert _nav(5200, 'onup') == [('', '9000')]
    assert _nav(5100, 'onup') == [('', '5200')]


def test_episode_credits_path():
    """Cast (with guest stars) or crew of the episode from TMDb Helper, the show found by its
    title like the OSD cast row does. Only once nc.info.ep.query names season and episode."""
    values = [(c, t) for c, t in _values('InfoPeoplePath') if c.startswith(EPISODE)]
    assert len(values) == 2
    ready = '!String.IsEmpty(Window(Home).Property(nc.info.ep.query))'
    for cond, text in values:
        assert ready in cond, cond
        assert text.startswith(('plugin://plugin.video.themoviedb.helper/?info=',
                                '$VAR[CrewOrder]plugin://plugin.video.themoviedb.helper/?info='))
        assert '&tmdb_type=tv&query=$INFO[ListItem.TVShowTitle]&$INFO[Window(Home).Property(nc.info.ep.query)]' in text
        assert text.endswith('&nextpage=false&cacheonly=true')
    assert 'String.IsEqual(Window(Home).Property(nc.info.tab),crew)' in values[0][0]
    assert 'info=crew&' in values[0][1] and 'info=cast&' in values[1][1]
    assert values[0][1].startswith('$VAR[CrewOrder]') and not values[1][1].startswith('$VAR')


def test_crew_lists_go_through_the_skins_list_order():
    """TMDb Helper keeps no order in a crew list: Nightcity's own plugin (scripts/listorder.py)
    puts writing, directing and producing first. Confuse leaves CrewOrder empty."""
    crew = [t for c, t in _values('InfoPeoplePath') if 'info=crew&' in t]
    assert len(crew) == 2
    assert all(t.startswith('$VAR[CrewOrder]plugin://') for t in crew)
    look = (ROOT / '1080i' / 'Includes_Look.xml').read_text(encoding='utf-8')
    assert 'plugin://skin.nightcity/?order=crew&amp;path=' in look


def test_the_crew_over_the_video_has_the_same_order():
    paths = [t for _, t in _values('OSDCreditsPath')]
    assert paths and all(t.startswith('$VAR[OSDCreditsOrder]plugin://') for t in paths)
    assert _values('OSDCreditsOrder') == [('String.IsEqual(Window(Home).Property(nc.osd.credits),crew)', '$VAR[CrewOrder]')]


def test_episode_credits_load_once_the_focus_rested():
    """Moving along the episode list starts no plugin: the credits follow the selected episode
    a second after it stopped changing, once info_select is done and no list loads."""
    timer = _timer('nc_info_ep')
    start = timer.findtext('start')
    assert timer.find('start').get('reset') == 'true'
    for part in ('Window.IsActive(movieinformation)', EPISODE,
                 '!String.IsEmpty(Window(Home).Property(nc.info.ready))',
                 '!String.IsEmpty({})'.format(FOCUSED_EP),
                 '!String.IsEqual(Window(Home).Property(nc.info.ep.id),{})'.format(FOCUSED_EP)):
        assert part in start, part
    assert [o.text for o in timer.findall('onstart')] == ['SetProperty(nc.info.ep.pending,$INFO[{}],home)'.format(FOCUSED_EP)]
    stop = timer.findtext('stop')
    assert '!String.IsEqual(Window(Home).Property(nc.info.ep.pending),{})'.format(FOCUSED_EP) in stop
    assert 'Integer.IsGreaterOrEqual(Skin.TimerElapsedSecs(nc_info_ep),1) + !Container(5500).IsUpdating' in stop
    onstops = [(o.get('condition') or '', o.text) for o in timer.findall('onstop')]
    same = 'Window.IsActive(movieinformation) + String.IsEqual(Window(Home).Property(nc.info.ep.pending),{})'.format(FOCUSED_EP)
    assert onstops == [
        # its people from the first on
        (same + ' + Integer.IsGreater(Container(5500).CurrentItem,1)', 'Control.Move(5500,-$INFO[Container(5500).CurrentItem])'),
        (same + ' + Integer.IsGreater(Container(5500).CurrentItem,1)', 'Control.Move(5500,1)'),
        (same, 'SetProperty(nc.first.id,$INFO[Container(5500).ListItem.Property(tmdb_id)],home)'),
        (same, 'SetProperty(nc.info.ep.query,season=$INFO[Container(5100).ListItem.Season]&episode=$INFO[Container(5100).ListItem.Episode],home)'),
        (same, 'SetProperty(nc.info.ep.id,$INFO[Window(Home).Property(nc.info.ep.pending)],home)'),
    ]
    onloads = _onloads()
    for name in ('query', 'id', 'pending'):
        assert 'ClearProperty(nc.info.ep.{},home)'.format(name) in onloads, name


def test_episode_credits_row_shows_while_it_can_load():
    """A hidden list does not update: the credits row stays visible on an episode page once the
    path is set, so the list sees it change."""
    visible = _control(5403).findtext('visible')
    assert '[{} + !String.IsEmpty(Window(Home).Property(nc.info.ep.query))]'.format(EPISODE) in visible


def test_kodi_cast_of_an_episode_only_for_the_opened_one():
    """Kodi fills list 50 with the cast of the episode the page was opened for: shown only when
    TMDb has none for it and that episode is selected."""
    visible = _control(5401).findtext('visible')
    assert '[!{} | [String.IsEqual({},ListItem.DBID) + String.IsEqual(Window(Home).Property(nc.info.ep.id),{})]]'.format(
        LISTS, FOCUSED_EP, FOCUSED_EP) in visible


def test_episode_person_click_returns_to_the_selected_episode():
    """The chain's origin for an episode page is the episode the credits row shows, not the one
    the page opened with: Back from the person page shows the episode whose cast was clicked.
    Not Container(5100).ListItem.DBID: in a list's onclick that reads the clicked item."""
    assert _values('ChainOriginDBID') == [
        ('String.IsEqual(Window(Home).Property(nc.chain.origin.type),episode) + !String.IsEmpty(Window(Home).Property(nc.info.ep.id))',
         '$INFO[Window(Home).Property(nc.info.ep.id)]'),
        ('', '$INFO[Window(Home).Property(nc.chain.origin.dbid)]'),
    ]
    for cid in ('5500', '5510'):
        call = next(c for c in _control(cid).iter('include') if c.get('content') == 'ChainClick')
        origin = next(p.get('value') for p in call.findall('param') if p.get('name') == 'origin')
        assert 'origin_dbid=$VAR[ChainOriginDBID]' in origin, cid


def test_episode_hint_names_the_cast_row():
    assert 'HintEpisodeDown' not in (ROOT / '1080i' / 'Variables.xml').read_text(encoding='utf-8')


def test_down_from_the_buttons_skips_the_season_tabs():
    """Like the cast and crew tabs: down lands on the episodes, the season tabs above them are
    reached with up from there."""
    assert _nav(9000, 'ondown')[0] == (LISTS, '5100')
