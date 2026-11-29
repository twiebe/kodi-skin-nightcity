"""The Music videos page of Home (Includes_MusicVideos.xml): its entry in the top menu after music,
only with music videos in the library and hideable; a spotlight on a music video with play, info
and the library; rows of 16:9 cards where OK plays a video and opens an artist or a genre in the
library. Navigation and dead ends are covered by test_navigation.py and test_home_page_optional.py
like every page; here what is particular to it."""
from conftest import ROOT, parse
from focus import Page, State
from navigation import load

PAGE = 'String.IsEqual(Window(Home).Property(nc.page),musicvideos)'
ROWS = ['990{}'.format(n) for n in range(1, 6)]


def controls(root):
    return {c.get('id'): c for c in root.iter('control') if c.get('id')}


def actions(el, tag='onclick'):
    return [(a.get('condition') or '', (a.text or '').strip()) for a in el.findall(tag)]


def include(name):
    return next(i for i in parse(ROOT / '1080i' / 'Includes_MusicVideos.xml').iter('include') if i.get('name') == name)


def _home_state():
    extra = {'Skin.HasSetting(nc.menu.hide.{})'.format(n): False for n in ('movies', 'shows', 'music', 'musicvideos', 'search')}
    extra.update({'Library.HasContent(music)': False, 'Library.HasContent(musicvideos)': True, 'Player.HasAudio': False})
    for name in ('SpotlightSource', 'nc.movies.spotlight', 'nc.shows.spotlight'):
        extra['String.IsEqual(Skin.String({}),off)'.format(name)] = False
    return State(props={'nc.page': 'musicvideos'}, extra=extra,
                 containers=dict({'9005': 'items', '9922': 'items', '9924': 'items'}, **{r: 'items' for r in ROWS}))


def test_tab_after_music_only_with_music_videos():
    c = controls(load('Home.xml'))
    ids = [k.get('id') for k in c['9100'].findall('control')]
    assert ids.index('9107') < ids.index('9120') < ids.index('9104')
    assert c['9120'].findtext('visible') == '$EXP[PageShownMusicVideos]'
    assert actions(c['9120'], 'onfocus') == [('', 'SetProperty(nc.page,musicvideos,home)')]
    # OK: all of them in the video library, as the spotlight's last button
    want = 'ActivateWindow(Videos,videodb://musicvideos/titles/,return)'
    assert actions(c['9120'])[0] == ('', want)
    assert actions(c['9954'])[0] == ('', want)


def test_page_shown_expression_and_switch():
    exps = {e.get('name'): e.text for e in parse(ROOT / '1080i' / 'Includes_Home.xml').iter('expression')}
    assert exps['PageShownMusicVideos'] == '!Skin.HasSetting(nc.menu.hide.musicvideos) + Library.HasContent(musicvideos)'
    c = controls(load('SkinSettings.xml'))
    assert c['517'].findtext('onclick') == 'Skin.ToggleSetting(nc.menu.hide.musicvideos)'
    menu = [k.get('id') for k in c['500'].findall('control')]
    assert menu.index('516') < menu.index('517') < menu.index('513')  # in the order of the menu
    home = parse(ROOT / '1080i' / 'Home.xml')
    loads = [(o.get('condition') or '', o.text) for o in home.findall('onload')]
    assert ('{} + !$EXP[PageShownMusicVideos]'.format(PAGE), 'SetProperty(nc.page,home,home)') in loads


def test_page_walks_down_and_up():
    """Tab, Down: the spotlight's buttons (play first); Down: the rows; Up: the buttons; Up: the
    menu."""
    page, state = Page('Home.xml'), _home_state()
    assert page.move('9120', 'ondown', state)[0] == '9952'
    assert page.move('9952', 'ondown', state)[0] == '9901'
    assert page.move('9901', 'onup', state)[0] == '9952'
    assert page.move('9901', 'ondown', state)[0] == '9902'
    assert controls(load('Home.xml'))['9950'].findtext('onup') == '9100'


def test_spotlight_buttons_play_and_open_the_info_page():
    c = controls(load('Home.xml'))
    assert actions(c['9952']) == [('', 'NotifyAll(nightcity,play:musicvideo:$INFO[Container(9005).ListItem.DBID]:resume:home)'),
                                  ('', 'noop')]
    assert actions(c['9953']) == [('', 'SetProperty(nc.spot.back,9953,home)'), ('', 'SetFocus(9005)'), ('', 'Action(Info)')]
    group = c['9950']
    assert actions(group, 'onleft') == [('', 'Skin.TimerStart(nc_spot_hold)'), ('', 'Control.Move(9005,-1)')]
    assert actions(group, 'onright') == [('', 'Skin.TimerStart(nc_spot_hold)'), ('', 'Control.Move(9005,1)')]
    # the "more by" row takes the artist shown when Down goes into the rows, not each turn's
    assert actions(group, 'ondown') == [('', 'SetProperty(nc.mv.artist,"$INFO[Container(9005).ListItem.Artist]",home)'), ('', '9910')]


def test_ok_plays_a_video_and_opens_an_artist_or_genre():
    """Music videos are watched, not read: OK plays, Info (Kodi's key) opens the info page. An
    artist opens its videos in the library, one level, not Kodi's albums of the artist."""
    assert actions(include('MusicVideoClick')) == [
        ('String.IsEqual(ListItem.DBType,musicvideo) + !String.IsEmpty(ListItem.DBID)',
         'NotifyAll(nightcity,play:musicvideo:$INFO[ListItem.DBID]:resume:home)'),
        ('String.StartsWith(ListItem.FolderPath,videodb://musicvideos/artists/)',
         'ActivateWindow(Videos,videodb://musicvideos/titles/?artistid=$INFO[ListItem.DBID],return)'),
        ('String.StartsWith(ListItem.FolderPath,videodb://musicvideos/genres/)',
         'ActivateWindow(Videos,$INFO[ListItem.FolderPath],return)')]


def test_rows_have_16_9_cards_with_the_artist_under_the_title():
    rows = [i for i in include('MusicVideoRows').findall('include') if i.get('content') == 'RowBox']
    params = [{p.get('name'): p.get('value') for p in r.findall('param')} for r in rows]
    assert [p['id'] for p in params] == ROWS
    assert [p['group'] for p in params] == ['991{}'.format(n) for n in range(1, 6)]
    assert {p['card'] for p in params} == {'MusicVideoCard'}
    assert {p['click'] for p in params} == {'MusicVideoClick'}
    assert [p['num'] for p in params] == ['$VAR[RowNumber_musicvideos_{}]'.format(n) for n in range(1, 6)]
    card = include('MusicVideoCard')
    cut = {p.get('name'): p.get('value') for p in card.find('.//include[@content="CutCard"]').findall('param')}
    assert (cut['width'], cut['height'], cut['mask']) == ('400', '225', 'ui/mask_400x225.png')
    labels = [c.findtext('label') for c in card.iter('control') if c.get('type') == 'label']
    assert labels == ['$VAR[MusicVideoCardTitle]', '$INFO[ListItem.Artist]']


def test_the_hero_follows_a_music_video_card():
    exps = {e.get('name'): e.text for e in parse(ROOT / '1080i' / 'Includes_MusicVideos.xml').iter('expression')}
    assert exps['MusicVideoFollows'] == 'ControlGroup(9910).HasFocus() + String.IsEqual(ListItem.DBType,musicvideo)'
    # the rotation stands meanwhile
    autoscroll = next(i for i in parse(ROOT / '1080i' / 'Includes_Home.xml').iter('include') if i.get('name') == 'SpotlightAutoscroll')
    assert '!Control.IsVisible(9307)' in autoscroll.find('.//autoscroll').text


def test_playlists_are_of_music_videos():
    for name in ('MusicVideoSpotlight.xsp', 'MusicVideoUnwatched.xsp'):
        pl = parse(ROOT / 'playlists' / name)
        assert pl.get('type') == 'musicvideos', name
        assert pl.findtext('order') == 'random', name
