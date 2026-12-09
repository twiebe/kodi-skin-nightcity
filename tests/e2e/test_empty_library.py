"""Home with an empty video library: a spotlight with nothing to show counts as off (no hero, the
rows start at the top, Down from the menu goes into them), and a page with nothing at all says so.
The Kodi under test starts on a video and a music database of its own, empty (advancedsettings.xml
videodatabase, musicdatabase), with two favourites and a favourites row on Home; the module restarts
it twice. Titles that come while Home is open (a scan, a sync of jellyfin-kodi or Jellybear, which
ends in one) build Home again with its spotlight, without a page switch; the first albums bring the
Music page with its rows, the first music videos theirs."""
import glob
import pathlib
import re
import shutil
import sqlite3
import sys

import pytest

from conftest import POOL, _data, _wait_for_service, action, builtin, builtins, cond, info, kdev, rpc, screenshot, wait_for

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / 'tools'))
import make_musicvideos  # noqa: E402

pytestmark = [pytest.mark.e2e, pytest.mark.skipif(not POOL, reason='restarts Kodi: on a pool only')]

EMPTY_DB = 'MyVideosEmpty'
EMPTY_MUSIC_DB = 'MyMusicEmpty'
# a movie folder in the Kodi profile (/home/kodi/.kodi in the container), scanned with local information only
MEDIA = 'nc-empty-media'
# two music videos made by tools/make_musicvideos.py, scanned from there
MUSICVIDEOS = 'nc-empty-musicvideos'
# an album of the pool's music, copied there for a music scan
MUSIC = 'nc-empty-music'
ALBUM = ('The Low Orbit', 'Blue Satellite')
FAVOURITES = '''<favourites>
    <favourite name="Kodi settings">ActivateWindow(10004)</favourite>
    <favourite name="File manager">ActivateWindow(10003)</favourite>
</favourites>
'''


def true(condition):
    return cond(condition)[condition]


def restart():
    kdev('restart')
    _wait_for_service()
    builtins('ClearProperty(nc.news.pending,home)', 'Dialog.Close(1180,true)',
             'ClearProperty(nc.onboard.pending,home)', 'Dialog.Close(all,true)')


@pytest.fixture(scope='module')
def empty_library():
    userdata = _data() / 'kodi' / 'userdata'
    settings, favourites = userdata / 'advancedsettings.xml', userdata / 'favourites.xml'
    kept = {path: path.read_text() if path.exists() else None for path in (settings, favourites)}
    if kept[settings]:  # what a stopped run left
        kept[settings] = re.sub(r'\n *<(video|music)database>.*?</(video|music)database>', '', kept[settings], flags=re.S)
    for db in empty_dbs(userdata):
        db.unlink()
    text = kept[settings] or '<advancedsettings version="1.0">\n</advancedsettings>\n'
    settings.write_text(text.replace('</advancedsettings>', ''.join(
        '    <{0}>\n        <type>sqlite3</type>\n        <name>{1}</name>\n    </{0}>\n'.format(tag, name)
        for tag, name in (('videodatabase', EMPTY_DB), ('musicdatabase', EMPTY_MUSIC_DB))) + '</advancedsettings>'))
    favourites.write_text(FAVOURITES)
    builtins('Skin.SetString(nc.home.slot4,favourites)', 'Dialog.Close(all,true)')
    try:
        restart()
        yield
    finally:
        for path, text in kept.items():
            if text is None:
                path.unlink(missing_ok=True)
            else:
                path.write_text(text)
        builtin('Skin.Reset(nc.home.slot4)')
        restart()
        for db in empty_dbs(userdata):
            db.unlink()
        shutil.rmtree(_data() / 'kodi' / MEDIA, ignore_errors=True)
        shutil.rmtree(_data() / 'kodi' / MUSIC, ignore_errors=True)
        shutil.rmtree(_data() / 'kodi' / MUSICVIDEOS, ignore_errors=True)


def empty_dbs(userdata):
    return [db for name in (EMPTY_DB, EMPTY_MUSIC_DB) for db in (userdata / 'Database').glob(name + '*.db')]


@pytest.fixture
def empty_home(empty_library):
    builtin('Dialog.Close(all,true)')
    builtin('ReplaceWindow(Home)')
    wait_for('Window.IsActive(home)')
    builtin('SetFocus(9101)')
    wait_for('Control.HasFocus(9101) + String.IsEqual(Window(Home).Property(nc.page),home)')
    wait_for('Integer.IsEqual(Container(9204).NumItems,2)', timeout=15)


def test_the_library_is_empty(empty_home):
    assert not true('Library.HasContent(movies)') and not true('Library.HasContent(tvshows)')
    assert not true('Library.HasContent(music)') and not true('Control.IsVisible(9107)')  # no Music tab


@pytest.mark.parametrize('key', ['down', 'select'])
def test_down_and_ok_on_home_reach_the_favourites(empty_home, key):
    """No hero to stop on: the first row with something in it, here the favourites."""
    assert not true('Control.IsVisible(9300)')  # neither poster plate nor buttons
    screenshot('empty-home')
    action(key)
    wait_for('Control.HasFocus(9204)')
    action('up')
    wait_for('Control.HasFocus(9101)')


def test_ok_on_a_favourite_runs_it(empty_home):
    action('down')
    wait_for('Control.HasFocus(9204)')
    action('select')
    wait_for('Window.IsActive(10004)')  # Kodi settings
    action('back')
    wait_for('Window.IsActive(home) + Control.HasFocus(9204)')


@pytest.mark.parametrize('tab, counter', [(9102, 9490), (9103, 9590)])
def test_an_empty_page_says_so(empty_home, tab, counter):
    """Movies and shows with no titles and only rows of the library: nothing to go down to."""
    builtin('SetFocus({})'.format(tab))
    wait_for('Control.HasFocus({})'.format(tab))
    wait_for('Control.IsVisible(9198)')
    assert not true('Control.IsVisible(9300)') and not true('Control.IsVisible(9301)')
    assert info('Container({}).NumItems'.format(counter))['Container({}).NumItems'.format(counter)] == '0'
    # no Down hint, there is nowhere to go (Home's hint fades out as the focus comes from Home)
    wait_for('!Control.IsVisible(9195)', timeout=3)
    screenshot('empty-page-{}'.format(tab))
    action('down')
    assert true('Control.HasFocus({})'.format(tab))
    builtin('SetFocus(9101)')
    wait_for('Control.HasFocus(9101)')
    assert not true('Control.IsVisible(9198)')


def add_movie():
    """A movie of a folder with an .nfo, through Kodi's own scan as a library update does it."""
    folder = _data() / 'kodi' / MEDIA / 'Empty Test (2001)'
    folder.mkdir(parents=True, exist_ok=True)
    (folder / 'Empty Test (2001).mkv').write_bytes(b'')
    (folder / 'Empty Test (2001).nfo').write_text('<movie><title>Empty Test</title><year>2001</year></movie>')
    path = '/home/kodi/.kodi/{}/'.format(MEDIA)
    database = glob.glob(str(_data() / 'kodi' / 'userdata' / 'Database' / (EMPTY_DB + '*.db')))[0]
    with sqlite3.connect(database, timeout=30) as connection:
        if not connection.execute('SELECT 1 FROM path WHERE strPath = ?', (path,)).fetchone():
            connection.execute('INSERT INTO path (strPath, strContent, strScraper, scanRecursive, useFolderNames,'
                               ' strSettings, noUpdate, exclude) VALUES (?, ?, ?, ?, 0, ?, 0, 0)',
                               (path, 'movies', 'metadata.local', 2147483647, ''))
    connection.close()
    rpc('VideoLibrary.Scan', {'directory': path, 'showdialogs': False})


def up_out_of_the_rows():
    """Up row by row (new movies and the favourites now): the first one leaves the rows."""
    for _ in range(4):
        if not true('ControlGroup(9210).HasFocus()'):
            return
        action('up')


def test_titles_that_come_bring_the_spotlight(empty_home):
    """The library fills while Home is open and the cursor is on a row: Home is built again with
    its hero, and Up from the first row reaches its buttons, Up again the menu. Empty again, the
    hero goes and Up from the row leads to the menu."""
    action('down')
    wait_for('Control.HasFocus(9204)')
    add_movie()
    wait_for('Control.IsVisible(9300) + Integer.IsEqual(Container(9000).NumItems,1)', timeout=30)
    screenshot('empty-filled')
    builtin('SetFocus(9210)')
    wait_for('ControlGroup(9210).HasFocus()')
    up_out_of_the_rows()
    wait_for('Control.HasFocus(9010)')
    action('up')
    wait_for('Control.HasFocus(9101)')
    movies = rpc('VideoLibrary.GetMovies').get('movies', [])
    for movie in movies:
        rpc('VideoLibrary.RemoveMovie', {'movieid': movie['movieid']})
    wait_for('!Library.HasContent(movies) + !Control.IsVisible(9300)', timeout=30)
    builtin('SetFocus(9210)')
    wait_for('Control.HasFocus(9204)')
    action('up')
    wait_for('Control.HasFocus(9101)')


def add_album():
    """An album of the pool's music, through Kodi's own scan; Jellybear's music sync ends in an
    empty one too. Copies, not links: the pool's media are hard links to its template."""
    folder = _data() / 'kodi' / MUSIC / ALBUM[0] / ALBUM[1]
    folder.mkdir(parents=True, exist_ok=True)
    tracks = list((_data() / 'media' / 'music' / ALBUM[0] / ALBUM[1]).glob('*.mp3'))
    assert tracks, 'no album {} in the pool media'.format('/'.join(ALBUM))
    for track in tracks:
        shutil.copyfile(track, folder / track.name)
    rpc('AudioLibrary.Scan', {'directory': '/home/kodi/.kodi/{}/'.format(MUSIC), 'showdialogs': False})


def test_albums_that_come_bring_the_music_page(empty_home):
    """The music library fills while Home is open: the Music tab comes, and its page is built with
    its spotlight and rows, not empty. Empty again (a clean), the tab goes and Home is built
    without the music."""
    add_album()
    wait_for('Library.HasContent(music) + Control.IsVisible(9107)', timeout=30)
    builtin('SetFocus(9107)')
    wait_for('Control.HasFocus(9107) + String.IsEqual(Window(Home).Property(nc.page),music)')
    wait_for('Integer.IsGreater(Container(9002).NumItems,0) + Integer.IsGreater(Container(9801).NumItems,0)', timeout=15)
    screenshot('empty-music-filled')
    builtin('SetFocus(9101)')
    wait_for('Control.HasFocus(9101)')
    shutil.rmtree(_data() / 'kodi' / MUSIC)
    rpc('AudioLibrary.Clean', {'showdialogs': False})
    wait_for('!Library.HasContent(music) + !Control.IsVisible(9107) + String.IsEmpty(Window(Home).Property(nc.built.music))', timeout=30)


def add_music_videos():
    """Two music videos made by the generator of the skin's own test library, registered in the
    empty video database as a musicvideos source and scanned with local information only. Written
    into the Kodi profile, which the container sees as /home/kodi/.kodi."""
    folder = _data() / 'kodi' / MUSICVIDEOS / 'Neon Drift'
    folder.mkdir(parents=True, exist_ok=True)
    genre, hue, videos = make_musicvideos.ARTISTS['Neon Drift']
    for freq, (title, album, year, size, seconds, runtime, plot) in enumerate(videos[:2], 1):
        name = 'Neon Drift - ' + title
        make_musicvideos.video(folder / (name + '.mkv'), 'Neon Drift', title, hue, '640x360', 4, 300 + 40 * freq)
        (folder / (name + '.nfo')).write_text(make_musicvideos.nfo(title, 'Neon Drift', album, year, genre, runtime, plot),
                                              encoding='utf-8')
        make_musicvideos.thumb(folder / (name + '-thumb.jpg'), folder / (name + '.mkv'), hue)
    assert len(list(folder.glob('*.mkv'))) == 2 and len(list(folder.glob('*-thumb.jpg'))) == 2, \
        'the generator made no videos: is ffmpeg installed?'
    path = '/home/kodi/.kodi/{}/'.format(MUSICVIDEOS)
    database = glob.glob(str(_data() / 'kodi' / 'userdata' / 'Database' / (EMPTY_DB + '*.db')))[0]
    with sqlite3.connect(database, timeout=30) as connection:
        if not connection.execute('SELECT 1 FROM path WHERE strPath = ?', (path,)).fetchone():
            connection.execute('INSERT INTO path (strPath, strContent, strScraper, scanRecursive, useFolderNames,'
                               ' strSettings, noUpdate, exclude) VALUES (?, ?, ?, ?, 0, ?, 0, 0)',
                               (path, 'musicvideos', 'metadata.local', 2147483647, ''))
    connection.close()
    rpc('VideoLibrary.Scan', {'directory': path, 'showdialogs': False})


def test_music_videos_that_come_bring_their_page(empty_home):
    """The first music videos come while Home is open: the Music videos tab comes, and its page is
    built with its spotlight and first row, not empty. Gone again, the tab goes and Home is built
    without the page."""
    add_music_videos()
    wait_for('Library.HasContent(musicvideos) + Control.IsVisible(9120)', timeout=60)
    builtin('SetFocus(9120)')
    wait_for('Control.HasFocus(9120) + String.IsEqual(Window(Home).Property(nc.page),musicvideos)')
    wait_for('Integer.IsGreater(Container(9005).NumItems,0) + Integer.IsGreater(Container(9901).NumItems,0)', timeout=15)
    screenshot('empty-musicvideos-filled')
    builtin('SetFocus(9101)')
    wait_for('Control.HasFocus(9101)')
    for video in rpc('VideoLibrary.GetMusicVideos').get('musicvideos', []):
        rpc('VideoLibrary.RemoveMusicVideo', {'musicvideoid': video['musicvideoid']})
    wait_for('!Library.HasContent(musicvideos) + !Control.IsVisible(9120) + String.IsEmpty(Window(Home).Property(nc.built.musicvideos))',
             timeout=30)
