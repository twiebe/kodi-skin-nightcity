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


def rows(skin=None):
    """{list id: (include params of its row as built, content paths)} of the page's rows."""
    c = controls(load('Home.xml', skin))
    found = {}
    for group in c['9910'].findall('control'):
        lst = next((x for x in group.iter('control') if x.get('type') == 'list'), None)
        if lst is not None:
            found[lst.get('id')] = [x.text for x in lst.findall('content') if x.text and x.text.strip()]
    return found


def test_rows_are_slots_with_todays_rows_by_default():
    """The rows are 12 slots like Movies (Includes_Sections.xml, skin settings Music videos):
    without a setting new, unwatched, artists, more by and genres as tabs."""
    found = rows()
    assert list(found) == ROWS
    assert found['9901'] == ['videodb://recentlyaddedmusicvideos/']
    assert found['9902'] == ['special://skin/playlists/MusicVideoUnwatched.xsp']
    assert found['9903'] == []  # the service's artists (static items)
    assert found['9904'] == ['$VAR[MusicVideoMoreBy]']
    assert found['9905'] == ['videodb://musicvideos/genres/$INFO[Window(Home).Property(nc.mvgenre.id)]/']


def test_genre_row_as_tabs_or_cards():
    c = controls(load('Home.xml'))
    assert {'9930', '9931', '9932', '9933', '9934'} <= set(c)
    assert [a.text for a in c['9934'].iter('onclick')] == ['NotifyAll(nightcity,genre_pick:musicvideo)']
    assert c['9905'].findtext('onup') == '9930'  # the list, not the tabs, from above
    cards = rows({'nc.musicvideos.slot5.opt': 'cards'})
    assert cards['9905'] == ['videodb://musicvideos/genres/']
    assert '9930' not in controls(load('Home.xml', {'nc.musicvideos.slot5.opt': 'cards'}))


def test_rows_move_and_empty_like_every_slot():
    skin = {'nc.musicvideos.slot1': 'musicgenres', 'nc.musicvideos.slot5': 'newmusicvideos',
            'nc.musicvideos.slot2': 'none'}
    found = rows(skin)
    assert found['9901'][0].startswith('videodb://musicvideos/genres/')
    assert found['9905'] == ['videodb://recentlyaddedmusicvideos/']
    assert '9902' not in found


def test_rows_have_16_9_cards_with_the_artist_under_the_title():
    c = controls(load('Home.xml'))
    for row in ('9901', '9902', '9904', '9905'):
        cards = [i for i in c[row].iter('control') if i.findtext('label') == '$VAR[MusicVideoCardTitle]']
        assert cards, row
    assert [a.text for a in c['9901'].findall('onclick')][0] == \
        'NotifyAll(nightcity,play:musicvideo:$INFO[ListItem.DBID]:resume:home)'
    card = include('MusicVideoCard')
    cut = {p.get('name'): p.get('value') for p in card.find('.//include[@content="CutCard"]').findall('param')}
    assert (cut['width'], cut['height'], cut['mask']) == ('400', '225', 'ui/mask_400x225.png')
    labels = [c.findtext('label') for c in card.iter('control') if c.get('type') == 'label']
    assert labels == ['$VAR[MusicVideoCardTitle]', '$INFO[ListItem.Artist]']


def test_artists_row_takes_its_pictures_from_the_service():
    """Kodi's artists of music videos have pictures only from the music library: the service
    fills the row (nightcity.py mv_artists) and OK opens the artist's videos."""
    c = controls(load('Home.xml'))
    items = c['9903'].find('content').findall('item')
    assert len(items) == 40
    first = items[0]
    assert first.findtext('label') == '$INFO[Window(Home).Property(nc.mva.1.label)]'
    assert first.findtext('thumb') == '$INFO[Window(Home).Property(nc.mva.1.art)]'
    assert first.findtext('onclick') == \
        'ActivateWindow(Videos,videodb://musicvideos/titles/?artistid=$INFO[Window(Home).Property(nc.mva.1.id)],return)'
    assert first.findtext('visible') == '!String.IsEmpty(Window(Home).Property(nc.mva.1.label))'
    # not by its own items: a hidden list never updates them
    assert c['9913'].findtext('visible') == '!String.IsEmpty(Window(Home).Property(nc.mva.1.label))'


def test_skin_settings_have_a_music_videos_category():
    c = controls(load('SkinSettings.xml'))
    assert c['9010'].findtext('label') == '$LOCALIZE[20389]'
    assert [c[str(1300 + 20 + n)].get('type') for n in range(1, 13)] == ['button'] * 12
    # right switches a genre slot between tabs and cards
    steps = {a.text for a in c['1325'].findall('onright')}
    assert {'Skin.SetString(nc.musicvideos.slot5.opt,cards)', 'Skin.Reset(nc.musicvideos.slot5.opt)'} <= steps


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


def test_the_hero_stands_on_the_heads_grid():
    """The 16:9 thumb as high as a video poster: 773 by 435 at 64, 126, its bottom on the pills'
    visual bottom (561). The kicker's right edge at 1584 like the music kickers, the pills on the
    heads' pill line (LookHeroPillsTop), under the text column 40 right of the thumb."""
    look = {c.get('name'): int(c.text) for c in parse(ROOT / '1080i' / 'Includes_Look.xml').iter('constant')
            if c.text.strip().isdigit()}
    body = include('MusicVideoHeroBody').find('definition')
    thumb = body.find('control')
    assert (thumb.findtext('left'), thumb.findtext('top')) == ('64', '126')
    card = {p.get('name'): p.get('value') for p in thumb.find('include[@content="CutCard"]').findall('param')}
    assert (card['width'], card['height'], card['mask']) == ('773', '435', 'ui/mask_773x435.png')
    assert 126 + 435 == look['LookHeroPillsTop'] + 74 - 10
    left = look['LookMusicVideoHeroLeft']
    assert left == 64 + 773 + 40
    kicker = {p.get('name'): p.get('value') for p in body.find('include[@content="Kicker"]').findall('param')}
    assert kicker['left'] == 'LookMusicVideoHeroLeft' and left + int(kicker['width']) == 1584
    pills = controls(include('MusicVideoHero'))['9950']
    assert pills.findtext('top') == 'LookHeroPillsTop'
    assert pills.findtext('left') == 'LookMusicVideoHeroPillsLeft' and look['LookMusicVideoHeroPillsLeft'] + 10 == left
