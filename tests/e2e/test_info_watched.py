"""Marked as watched on the info page: the resume button goes. The page's own item is a copy Kodi
does not update after "Mark as watched" (it keeps the resume point it opened with), so a movie's
resume state and "ends at" come from the one-item list of its title (9003), which Kodi loads
again."""
import json
import time

import pytest

from conftest import action, builtin, info, kdev, rpc, screenshot, seed, wait_for
from test_media_info import _minutes, _movie_head_tags, _open_info, _shown, alpha  # noqa: F401 (fixture)

pytestmark = pytest.mark.e2e



def _server_unplayed(item):
    data = seed()
    path = '/UserItems/{}/UserData?userId={}'.format(data['items'][item], data['users'][data['user']]['id'])
    kdev('jf', 'POST', path, json.dumps({'Played': False, 'PlaybackPositionTicks': 0}))


def _play_label(word, timeout=10):
    """Wait for the play button to read Play or Resume (no From start button to look for)."""
    end = time.time() + timeout
    while time.time() < end:
        if info('Control.GetLabel(9001)')['Control.GetLabel(9001)'].lower() == '▶ ' + word:
            return
        time.sleep(0.2)
    raise AssertionError(info('Control.GetLabel(9001)'))


def _unwatched(movieid):
    """Back to unwatched until it sticks: Jellyfin for Kodi writes the server's play count back."""
    for _ in range(20):
        details = rpc('VideoLibrary.GetMovieDetails', {'movieid': movieid, 'properties': ['playcount']})['moviedetails']
        if not details['playcount']:
            return
        rpc('VideoLibrary.SetMovieDetails', {'movieid': movieid, 'playcount': 0})
        time.sleep(0.5)


def _context_entry(label):
    rpc('Input.ContextMenu')
    wait_for('Window.IsVisible(contextmenu) + Control.HasFocus(1001)')
    for cid in range(1001, 1041):
        key = 'Control.GetLabel({})'.format(cid)
        if not _shown('Control.IsVisible({})'.format(cid)):
            break
        if info(key)[key] == label:
            builtin('SetFocus({})'.format(cid))
            wait_for('Control.HasFocus({})'.format(cid))
            action('select')
            return
    raise AssertionError('no {!r} in the context menu'.format(label))


@pytest.fixture
def started_alpha(alpha):
    yield alpha
    _server_unplayed('Kdev Alpha')
    _unwatched(alpha)


def test_mark_watched_drops_the_resume_button(started_alpha):
    _open_info(started_alpha)
    _play_label('resume')
    builtin('SetFocus(9003)')
    wait_for('Control.HasFocus(9003)')
    _context_entry('Mark as watched')  # Kodi's 16103
    wait_for('!Window.IsVisible(contextmenu) + Window.IsActive(movieinformation)')
    try:
        _play_label('play')
    finally:
        screenshot('info-marked-watched')
    play = info('Control.GetLabel(9001)')['Control.GetLabel(9001)']
    assert play.lower() == '▶ play', play  # not '▶ resume'
    # "ends at" counts the whole 10 minutes again, not the 5 left from the resume point
    tags = _movie_head_tags()
    wait_for(tags['own'])
    labels = info('Container(9003).ListItem.EndTimeResume', 'System.Time')
    left = (_minutes(labels['Container(9003).ListItem.EndTimeResume']) - _minutes(labels['System.Time'])) % (24 * 60)
    assert 9 <= left <= 11, labels
