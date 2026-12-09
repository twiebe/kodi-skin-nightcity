#!/usr/bin/env python3
"""Write a small library of synthetic music videos for the Music videos page: test patterns with
the title burned in and a tone, each with a Kodi musicvideo .nfo and local art.

    python tools/make_musicvideos.py DIR [--force]

DIR/<artist>/<artist> - <title>.mkv, .nfo next to it, <name>-thumb.jpg (16:9) for most videos,
<name>-fanart.jpg and <name>-clearlogo.png for the artists in FANART and LOGO, and a fanart.jpg of
the artist's own in the folder of the artists in FOLDER_FANART (Kodi does not read it, the
skin's artists row does: nightcity.py artist_cards). Seven artists, 24
videos, four genres; one artist with a very long name, three videos without any art. The clips
are 5 to 10 seconds, the runtime in the .nfo is a song's (minutes, as Kodi reads it). Only
ffmpeg is needed; a video that is there already is kept unless --force.
"""
import pathlib
import subprocess
import sys
from xml.sax.saxutils import escape

ROOT = pathlib.Path(__file__).resolve().parents[1]
FONT = ROOT / 'fonts' / 'Rajdhani-Bold.ttf'

LONG = 'The Extraordinarily Long Named Midnight Orchestra of Lower Neon Boulevard'
# artist: (genre, hue of its pattern, [(title, album, year, size, seconds, runtime min, plot)])
ARTISTS = {
    'Neon Drift': ('Synthwave', 300, [
        ('Afterglow Avenue', 'Afterglow Avenue', 2019, '1920x1080', 8, 4,
         'A night drive along the coast road, the city lights in the rear-view mirror.'),
        ('Pulse City', 'Pulse City', 2022, '1920x1080', 6, 3, ''),
        ('Laserline', 'Pulse City', 2022, '1920x1080', 7, 4,
         'Shot in one take on a rooftop, lit only by the laser grid behind the band.'),
        ('Midnight Arcade', 'Afterglow Avenue', 2019, '1280x720', 5, 3, ''),
    ]),
    'Chrome Saints': ('Rock', 10, [
        ('Rust and Glory', 'Rust and Glory', 2016, '1920x1080', 9, 5,
         'Live at the old steelworks: the band plays among the furnaces that closed in 1994.'),
        ('Signal Lost', 'Signal Lost', 2021, '1920x1080', 6, 4, ''),
        ('Iron Heart', 'Rust and Glory', 2016, '960x720', 8, 4,
         'The first video of the band, filmed on tape in a garage.'),
        ('Static Bloom', 'Signal Lost', 2021, '1280x720', 5, 3, ''),
    ]),
    'Kaito Mori': ('Electronic', 190, [
        ('Tidal Code', 'Tidal Code', 2020, '1920x1080', 10, 6,
         'Slow footage of the tide coming in, cut to the rhythm of the track.'),
        ('Low Tide', 'Tidal Code', 2020, '1920x1080', 7, 5, ''),
        ('Harbour Lights', 'Harbour Lights', 2024, '1920x1080', 6, 4, ''),
    ]),
    'The Low Orbit': ('Jazz', 220, [
        ('Blue Satellite', 'Blue Satellite', 2018, '960x720', 8, 6,
         'A quartet in a planetarium, the stars turning slowly above them.'),
        ('Night Shift Sessions', 'Night Shift Sessions', 2023, '1920x1080', 9, 7, ''),
        ('Orbit Waltz', 'Blue Satellite', 2018, '960x720', 6, 5, ''),
    ]),
    'Velvet Static': ('Synthwave', 270, [
        ('Glass Horizon', 'Glass Horizon', 2025, '1920x1080', 7, 4,
         'Two dancers in an empty mall after closing time.'),
        ('Cassette Hearts', 'Glass Horizon', 2025, '1920x1080', 5, 3, ''),
        ('Satin Skyline', 'Satin Skyline', 2023, '1280x720', 6, 4, ''),
    ]),
    LONG: ('Electronic', 150, [
        ('Overture for a Very Long Night on the Boulevard', 'Live on the Boulevard', 2017, '1920x1080', 10, 9,
         'The whole orchestra on a closed boulevard, forty players and one synthesizer.'),
        ('Interlude', 'Live on the Boulevard', 2017, '1920x1080', 5, 2, ''),
        ('Finale', 'Live on the Boulevard', 2017, '1280x720', 8, 6, ''),
    ]),
    'Ruby Circuit': ('Rock', 350, [
        ('Wired', 'Short Circuit', 2012, '1920x1080', 6, 3,
         'A robot learns to play the guitar in a junkyard.'),
        ('Overload', 'Short Circuit', 2012, '1280x720', 7, 4, ''),
        ('Red Line', 'Red Line', 2015, '1920x1080', 5, 3, ''),
        ('Fuse Box', 'Red Line', 2015, '960x720', 6, 3, ''),
    ]),
}
FANART = {'Neon Drift', 'Chrome Saints', LONG}
LOGO = {'Neon Drift', 'The Low Orbit'}
FOLDER_FANART = {'Velvet Static'}
# videos without any art (no thumb, no fanart, no logo)
NOART = {'Static Bloom', 'Orbit Waltz', 'Fuse Box'}


def text(s):
    """A drawtext argument: colons, quotes and backslashes escaped."""
    return s.replace('\\', '\\\\').replace(':', '\\:').replace("'", "’")


def ffmpeg(*args):
    subprocess.run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-y', *args], check=True)


def draw(label, size, y, color='white'):
    return "drawtext=fontfile={}:text='{}':fontsize={}:fontcolor={}:x=(w-text_w)/2:y={}:shadowx=3:shadowy=3".format(
        FONT, text(label), size, color, y)


def video(path, artist, title, hue, size, seconds, freq):
    w, h = (int(v) for v in size.split('x'))
    vf = ','.join(['hue=h={}:s=1.6'.format(hue), draw(title, h // 9, '(h-text_h)/2-h/12'),
                   draw(artist[:48], h // 18, '(h)/2+h/10', '0xEEEEEE')])
    ffmpeg('-f', 'lavfi', '-i', 'testsrc2=size={}:rate=25:duration={}'.format(size, seconds),
           '-f', 'lavfi', '-i', 'sine=frequency={}:duration={}'.format(freq, seconds),
           '-vf', vf, '-c:v', 'libx264', '-preset', 'veryfast', '-pix_fmt', 'yuv420p',
           '-c:a', 'aac', '-b:a', '96k', '-shortest', str(path))


def thumb(path, video_path, hue):
    """16:9, also for a 4:3 video: the frame centred on its artist's colour."""
    ffmpeg('-ss', '2', '-i', str(video_path), '-frames:v', '1', '-vf',
           'scale=1280:720:force_original_aspect_ratio=decrease,pad=1280:720:(ow-iw)/2:(oh-ih)/2:color=0x{:06x}'.format(
               hue_rgb(hue, 0.35)), '-q:v', '3', str(path))


def fanart(path, artist, hue):
    # no text: a name in the backdrop stands behind the hero's buttons
    ffmpeg('-f', 'lavfi', '-i', 'gradients=size=1920x1080:c0=0x{:06x}:c1=0x101018:duration=1:speed=0'.format(hue_rgb(hue, 0.6)),
           '-frames:v', '1', '-q:v', '3', str(path))


def clearlogo(path, artist, hue):
    ffmpeg('-f', 'lavfi', '-i', 'color=c=black@0.0:size=800x310,format=rgba', '-frames:v', '1', '-vf',
           draw(artist.upper(), 96, '(h-text_h)/2', '0x{:06x}'.format(hue_rgb(hue, 1.0))), str(path))


def hue_rgb(hue, value):
    import colorsys
    r, g, b = colorsys.hsv_to_rgb(hue / 360.0, 0.8, value)
    return (int(r * 255) << 16) | (int(g * 255) << 8) | int(b * 255)


def nfo(title, artist, album, year, genre, runtime, plot):
    lines = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>', '<musicvideo>',
             '    <title>{}</title>'.format(escape(title)), '    <artist>{}</artist>'.format(escape(artist)),
             '    <album>{}</album>'.format(escape(album)), '    <year>{}</year>'.format(year),
             '    <premiered>{}-06-01</premiered>'.format(year),
             '    <genre>{}</genre>'.format(escape(genre)), '    <runtime>{}</runtime>'.format(runtime)]
    if plot:
        lines.append('    <plot>{}</plot>'.format(escape(plot)))
    lines.append('</musicvideo>')
    return '\n'.join(lines) + '\n'


def main(argv):
    args = [a for a in argv if not a.startswith('--')]
    if len(args) != 1:
        print(__doc__)
        return 2
    out, force = pathlib.Path(args[0]), '--force' in argv
    freq = 330
    count = 0
    for artist, (genre, hue, videos) in ARTISTS.items():
        folder = out / artist
        folder.mkdir(parents=True, exist_ok=True)
        if artist in FOLDER_FANART:
            fanart(folder / 'fanart.jpg', artist, hue)
        for title, album, year, size, seconds, runtime, plot in videos:
            name = '{} - {}'.format(artist, title)
            path = folder / (name + '.mkv')
            freq += 37
            if force or not path.exists():
                video(path, artist, title, hue, size, seconds, freq)
            (folder / (name + '.nfo')).write_text(nfo(title, artist, album, year, genre, runtime, plot), encoding='utf-8')
            if title not in NOART:
                thumb(folder / (name + '-thumb.jpg'), path, hue)
                if artist in FANART:
                    fanart(folder / (name + '-fanart.jpg'), artist, hue)
                if artist in LOGO:
                    clearlogo(folder / (name + '-clearlogo.png'), artist, hue)
            count += 1
    print('wrote {} music videos to {}'.format(count, out))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
