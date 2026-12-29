#!/usr/bin/env python3
"""The e2e suite in two rounds: python tools/e2e.py [-n N] [--core] [--kodi 22 [--all]] [PYTEST ARGS ...]

Round one runs the suite on the kodi-dev pool (KDEV_POOL, default 1) with N workers (default
auto: every worker whose Kodi answers). What fails there runs again on its own: one worker, one
test after the other, no load from the others. A test that passes then failed under load (a
flake), one that fails again is a failure. Both are named in the report, flakes too: they are
the tests to make sturdy, not to forget.

Every run adds a line to _build/e2e/history.jsonl (time, length, counts, flakes, failures, Kodi
crashes); the report ends with the tests that flaked most often there. Exit status 0 when nothing failed
twice. PYTEST ARGS narrow the run (files, -k, -m ...); without them it is the whole suite, on
Kodi 22 only the files of KODI22: what depends on Kodi itself. --all runs everything there too.
--core is the run before a release: the tests of CORE and the ones named, those of what changed.
"""
import argparse
import collections
import json
import os
import pathlib
import re
import subprocess
import sys
import time
import xml.etree.ElementTree as ET

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = ROOT / '_build' / 'e2e'
HISTORY = OUT / 'history.jsonl'
# more failures than this in round one: something is broken for all, not a flake to sort out
RERUN_MAX = 25


# What Kodi 22 can break on its own: the player, the database, windows and dialogs, live TV. The
# rest is the skin's XML and script, which the run on Kodi 21 covers.
KODI22 = [
    # player
    'playback', 'player_osd', 'osd_autohide', 'rewind_subtitles', 'segments', 'seek_undo', 'stats',
    'chapter_images', 'media_info', 'player_ratings', 'level_hints', 'trailer', 'stop_return', 'play_key',
    # database and its lists
    'library', 'library_list', 'info', 'info_watched', 'episode_page', 'music', 'music_filter',
    'musicvideos', 'widgets', 'own_playback_scan',
    # windows, dialogs, startup
    'skin_loads', 'dialogs', 'context_menu', 'file_browser', 'addon_info', 'home_key', 'script',
    'plugin_filter', 'update_prompt', 'weather', 'spotlight',
    # live TV
    'pvr',
]

# The run before a release (--core): one or two tests per thing people use every day. The tests of
# what the release changed go with it, as PYTEST ARGS.
CORE = [
    'skin_loads',
    'home_pages::test_spotlight_prev_next',
    'home_pages::test_rows_one_at_a_time',
    'widgets::test_widgets_filled',
    'widgets::test_continue_opens_next_episode',
    'info::test_resume_button',
    'info::test_stop_returns_to_episode',
    'info::test_play_never_shows_home',
    'playback::test_fullscreen_after_play',
    'playback::test_osd_opens',
    'playback::test_audio_panel_switches_track',
    'playback::test_subtitle_panel_off_and_on',
    'player_osd::test_pause_opens_the_osd_once',
    'player_osd::test_back_over_the_bare_video_stops_it',
    'osd_autohide::test_osd_hides_while_playing_stays_while_paused',
    'rewind_subtitles::test_off_before_is_off_after',
    'segments::test_skip_intro_shows_in_the_intro_and_seeks_to_its_end',
    'segments::test_next_episode_comes_up_at_the_outro',
    'library_list::test_posters_by_default_down_stays_in_the_row',
    'library_list::test_the_filter_dialog_narrows_the_grid_and_the_header_says_so',
    'library_bar::test_down_moves_a_group_and_the_grid_follows_without_the_focus',
    'context_menu::test_context_menu_on_card_shows_every_entry',
    'context_levels::test_right_opens_the_entry',
    'tmdb_chain::test_info_cast_opens_person_then_movie_and_back',
    'tmdb_chain::test_back_held_returns_to_the_page_the_chain_started_from',
    'custom_rows::test_pick_a_folder_of_an_add_on',
    'quick_menu::test_home_held_opens_and_closes',
    'settings_console::test_right_and_left_walk_the_levels',
    'music::test_a_track_plays_the_album_from_there',
    'play_key::test_play_on_a_movie_of_home_starts_it',
    'dialogs::test_dialogs_open',
    'dialogs::test_no_skin_errors_in_log',
]

CRASHES = re.compile(r'Kodi crashes in this run: (\d+)')


def pytest(args, junit):
    """Run pytest, its output through; the number of Kodi crashes it reported."""
    command = [sys.executable, '-m', 'pytest', '-q', '-p', 'no:cacheprovider', '-rfEs',
               '--junitxml', str(junit), *args]
    env = dict(os.environ, KDEV_POOL=os.environ.get('KDEV_POOL', '1'))
    print('$ ' + ' '.join(command), flush=True)
    crashes = 0
    with subprocess.Popen(command, cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          text=True) as run:
        for line in run.stdout:
            sys.stdout.write(line)
            found = CRASHES.search(line)
            if found:
                crashes += int(found.group(1))
    return crashes


def results(junit):
    """{nodeid: 'passed' | 'failed' | 'skipped'} of a JUnit XML file; an error counts as failed."""
    found = {}
    if not junit.is_file():
        return found
    for case in ET.parse(junit).iter('testcase'):
        module = case.get('classname', '').replace('.', '/')
        nodeid = '{}.py::{}'.format(module, case.get('name'))
        if case.find('failure') is not None or case.find('error') is not None:
            found[nodeid] = 'failed'
        elif case.find('skipped') is not None:
            found.setdefault(nodeid, 'skipped')
        else:
            found.setdefault(nodeid, 'passed')
    return found


def failures(junit):
    """{nodeid: the end of its failure text} of a JUnit XML file, for the history: what a flake
    looked like once round one's file is gone."""
    found = {}
    if not junit.is_file():
        return found
    for case in ET.parse(junit).iter('testcase'):
        element = case.find('failure')
        if element is None:
            element = case.find('error')
        if element is not None:
            nodeid = '{}.py::{}'.format(case.get('classname', '').replace('.', '/'), case.get('name'))
            text = (element.get('message') or '') + '\n' + (element.text or '')
            found[nodeid] = text.strip()[-1500:]
    return found


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('-n', dest='workers', default='auto')
    parser.add_argument('--kodi', default='21', choices=('21', '22'))
    parser.add_argument('--all', action='store_true', help='the whole suite on Kodi 22 too')
    parser.add_argument('--core', action='store_true', help='the core tests and the ones named')
    options, rest = parser.parse_known_args()
    core = ['tests/e2e/test_{}'.format(n.replace('::', '.py::') if '::' in n else n + '.py') for n in CORE] if options.core else []
    # options alone (-k, --durations ...) keep the default files
    if any(a.startswith('tests/') for a in rest):
        selection = rest
    elif options.kodi == '22' and not options.all:
        selection = ['tests/e2e/test_{}.py'.format(name) for name in KODI22] + rest
    else:
        selection = ['tests/e2e', *rest]
    if core:
        selection = core + rest
    kodi = ['--kodi', options.kodi]
    OUT.mkdir(parents=True, exist_ok=True)
    start = time.time()

    first = OUT / 'round1.xml'
    first.unlink(missing_ok=True)
    crashes = pytest([*selection, *kodi, '-m', 'e2e', '-n', options.workers, '--dist', 'loadfile'], first)
    round1 = results(first)
    reasons = failures(first)
    failed = sorted(t for t, outcome in round1.items() if outcome == 'failed')

    round2 = {}
    if failed and len(failed) <= RERUN_MAX:
        print('\n{} failed: each again on its own'.format(len(failed)), flush=True)
        second = OUT / 'round2.xml'
        second.unlink(missing_ok=True)
        crashes += pytest([*failed, *kodi, '-m', 'e2e', '-n', '1'], second)
        round2 = results(second)

    flaky = [t for t in failed if round2.get(t) == 'passed']
    broken = [t for t in failed if round2.get(t) != 'passed']
    counts = collections.Counter(round1.values())
    record = {'time': time.strftime('%Y-%m-%d %H:%M:%S'), 'seconds': round(time.time() - start),
              'workers': options.workers, 'kodi': options.kodi, 'selection': selection, 'passed': counts['passed'],
              'skipped': counts['skipped'], 'flaky': flaky, 'failed': broken, 'kodi_crashes': crashes,
              'reasons': {t: reasons.get(t, '') for t in failed}}
    with open(HISTORY, 'a') as handle:
        handle.write(json.dumps(record) + '\n')

    print('\n==== e2e: {} passed, {} skipped, {} flaky, {} failed, {} Kodi crashes in {} s'.format(
        counts['passed'], counts['skipped'], len(flaky), len(broken), crashes, record['seconds']))
    for test in flaky:
        print('  flaky (failed under load, passed on its own): ' + test)
    for test in broken:
        print('  FAILED (also on its own): ' + test)
    if failed and len(failed) > RERUN_MAX:
        print('  {} failed in round one: not run again, look at the run'.format(len(failed)))
    often = collections.Counter()
    runs = 0
    for line in HISTORY.read_text().splitlines():
        runs += 1
        often.update(json.loads(line).get('flaky', []))
    if often:
        print('flaky most often in {} runs of {}:'.format(runs, HISTORY.relative_to(ROOT)))
        for test, times in often.most_common(5):
            print('  {}x {}'.format(times, test))
    return 1 if broken or len(failed) > RERUN_MAX else 0


if __name__ == '__main__':
    sys.exit(main())
