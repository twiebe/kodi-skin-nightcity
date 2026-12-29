import re
import zipfile

import pytest

from conftest import ROOT, all_xml_files, parse


def test_addon_xml_identity():
    addon = parse(ROOT / 'addon.xml')
    assert addon.get('id') == 'skin.nightcity'
    assert addon.get('version') == '0.4.129'
    res = addon.find(".//extension[@point='xbmc.gui.skin']/res")
    assert res is not None
    assert res.attrib == {'width': '1920', 'height': '1080', 'aspect': '16:9',
                          'default': 'true', 'folder': '1080i'}


def _version(text):
    return tuple(int(part) for part in text.split('.'))


def test_imports():
    imports = {i.get('addon'): i.get('version') for i in parse(ROOT / 'addon.xml').iter('import')}
    assert imports['xbmc.gui'] == '5.17.0'
    # the twiebe fork: its window manager takes a Back on a page it has not seen yet as a Back (the
    # skin dropped its guard for that); the epoch puts it above every upstream release
    assert imports['plugin.video.themoviedb.helper'] == '1:6.22.9-2'
    # the fonts of the Default fontset; the other two forms are offered when picked
    assert imports['resource.font.nightcity.jp'] == '0.1.3'
    assert not {'resource.font.nightcity.sc', 'resource.font.nightcity.tc'} & set(imports)


@pytest.mark.parametrize('path', all_xml_files(), ids=lambda p: str(p.relative_to(ROOT)))
def test_all_xml_parses(path):
    parse(path)


def test_build_into_the_source_tree_leaves_its_output_out():
    """A zip written inside the skin's folder must not pack itself (or an earlier zip there):
    it grew until the disk or a timeout stopped it."""
    import shutil
    from build import build
    out_dir = ROOT / 'build-test-out'
    try:
        out_dir.mkdir()
        (out_dir / 'old.zip').write_bytes(b'x' * 1000)
        names = zipfile.ZipFile(build(out_dir)).namelist()
        assert not [n for n in names if 'build-test-out' in n]
    finally:
        shutil.rmtree(out_dir, ignore_errors=True)


def test_build_zip(tmp_path):
    from build import build
    out = build(tmp_path)
    assert out.name == 'skin.nightcity-0.4.129.zip'
    names = zipfile.ZipFile(out).namelist()
    assert 'skin.nightcity/addon.xml' in names
    assert 'skin.nightcity/scripts/nightcity.py' in names
    fonts = {n.split('/')[-1] for n in names if '/fonts/' in n}
    assert {'Rajdhani-Medium.ttf', 'NotoSansSymbols2-Regular.ttf', 'JetBrainsMono-Regular.ttf', 'ShareTechMono-Regular.ttf',
            'NotoSans[wdth,wght].ttf', 'NotoSansSymbols[wght].ttf'}.isdisjoint(fonts)
    assert {'RetroUI-Medium.ttf', 'RetroUIMono-Regular.ttf', 'Rajdhani-OFL.txt'} <= fonts
    for excluded in ('tests/', 'docs/', 'tools/', '.superpowers/', '.venv/', 'skins/', '_build/', '.worktrees/'):
        assert not any(n.startswith('skin.nightcity/' + excluded) for n in names), excluded
    assert 'skin.nightcity/CLAUDE.md' not in names
    assert 'skin.nightcity/Makefile' not in names
    # Kodi's add-on browser shows the screenshots of the installed add-on
    shots = {'skin.nightcity/' + s.text for s in parse(ROOT / 'addon.xml').iter('screenshot')}
    assert len(shots) == 8 and shots <= set(names)
    assert not any(re.match(r'skin\.nightcity/resources/screenshot-\d+\.jpg$', n) for n in names)


def test_prerelease_zip_counts_up_below_the_next_release(tmp_path):
    from build import build
    version = parse(ROOT / 'addon.xml').get('version')
    major, minor, patch = version.split('.')[:3]
    nxt = '{}.{}.{}'.format(major, minor, int(patch) + 1)
    first = build(tmp_path, pre=True)
    assert first.name == 'skin.nightcity-{}~beta1.zip'.format(nxt)
    assert 'version="{}~beta1"'.format(nxt) in zipfile.ZipFile(first).read('skin.nightcity/addon.xml').decode()
    assert build(tmp_path, pre=True).name == 'skin.nightcity-{}~beta2.zip'.format(nxt)
    # the checkout itself keeps its release version
    assert parse(ROOT / 'addon.xml').get('version') == version


def test_news_names_version():
    addon = parse(ROOT / 'addon.xml')
    news = addon.find('.//news')
    assert news is not None and addon.get('version') in news.text


def test_string_ids_unique():
    for po in ROOT.glob('language/*/strings.po'):
        ids = re.findall(r'^msgctxt "#(\d+)"$', po.read_text(encoding='utf-8'), re.M)
        assert len(ids) == len(set(ids)), (po.parent.name, sorted({i for i in ids if ids.count(i) > 1}))


def test_summary_and_description_in_every_language():
    """Each language of the strings has a summary and a description, in both skins."""
    want = {'en_GB'} | {p.parent.name.split('.')[-1][:3] + p.parent.name[-2:].upper()
                        for p in ROOT.glob('language/*/strings.po')}
    for addon in (ROOT / 'addon.xml',):  # Confuse paused
        for tag in ('summary', 'description'):
            found = [el.get('lang') for el in parse(addon).iter(tag)]
            assert sorted(found) == sorted(want), (addon.parent.name, tag)
            assert all((el.text or '').strip() for el in parse(addon).iter(tag))
