# SPDX-License-Identifier: GPL-3.0-or-later
"""Decides where the buttons of a remote go. Names in .ir files are free text, so common spellings are recognised."""
import re

# place: (label or icon, spellings)
KNOWN = {
    'power': ('system-shutdown-symbolic', 'power pwr onoff powertoggle standby poweronoff'),
    'power_on': ('On', 'poweron on turnon'),
    'power_off': ('Off', 'poweroff off turnoff'),
    'input': ('Input', 'input source inputs sources inputsource tvinput'),
    'mute': ('audio-volume-muted-symbolic', 'mute muting volmute'),
    'vol_up': ('list-add-symbolic', 'volup volplus volumeup volumeplus vol+ volume+ v+'),
    'vol_down': ('list-remove-symbolic', 'voldn voldown volminus volumedown volumeminus volumedn vol- volume- v-'),
    'ch_up': ('go-up-symbolic', 'chnext chup chplus channelup channelplus channelnext ch+ channel+ programup prog+ p+'),
    'ch_down': ('go-down-symbolic', 'chprev chdn chdown chminus channeldown channelminus channelprev ch- channel- programdown prog- p-'),
    'up': ('go-up-symbolic', 'up arrowup cursorup navup dpadup'),
    'down': ('go-down-symbolic', 'down arrowdown cursordown navdown dpaddown dn'),
    'left': ('go-previous-symbolic', 'left arrowleft cursorleft navleft dpadleft'),
    'right': ('go-next-symbolic', 'right arrowright cursorright navright dpadright'),
    'ok': ('OK', 'ok enter select center confirm okenter okselect set'),
    'back': ('Back', 'back return'),
    'home': ('go-home-symbolic', 'home smarthub hub'),
    'menu': ('open-menu-symbolic', 'menu settings setup options'),
    'exit': ('Exit', 'exit'),
    'info': ('Info', 'info display'),
    'guide': ('Guide', 'guide epg'),
    'previous': ('media-skip-backward-symbolic', 'prev previous skipback skipprev trackprev previoustrack skip- prevtrack'),
    'rewind': ('media-seek-backward-symbolic', 'rewind rew rw fastback seekback'),
    'play': ('media-playback-start-symbolic', 'play playpause pauseplay'),
    'pause': ('media-playback-pause-symbolic', 'pause'),
    'stop': ('media-playback-stop-symbolic', 'stop'),
    'forward': ('media-seek-forward-symbolic', 'forward ff fastforward fwd ffwd seekforward'),
    'next': ('media-skip-forward-symbolic', 'next skipforward skipnext tracknext nexttrack skip+ skip'),
    'record': ('media-record-symbolic', 'record rec'),
    'red': ('', 'red redbutton'), 'green': ('', 'green greenbutton'),
    'yellow': ('', 'yellow yellowbutton'), 'blue': ('', 'blue bluebutton'),
}
WORDS = {n: str(n) for n in range(10)}
SPELLING = {s: place for place, (_, all_) in KNOWN.items() for s in all_.split()}
for _n, _w in enumerate('zero one two three four five six seven eight nine'.split()):
    for _s in (str(_n), _w, f'num{_n}', f'key{_n}', f'digit{_n}', f'number{_n}', f'btn{_n}'):
        SPELLING[_s] = f'n{_n}'
SPOKEN = {'vol_up': 'Volume up', 'vol_down': 'Volume down', 'ch_up': 'Next channel', 'ch_down': 'Previous channel'}


def place(name):
    return SPELLING.get(re.sub(r'[^a-z0-9+-]', '', name.lower().replace('_', '').replace(' ', '')))


def nice(name):
    """Vol_up -> Vol up"""
    return re.sub(r'\s+', ' ', name.replace('_', ' ')).strip() or '?'


def arrange(signals):
    """{place: signal} for known buttons and a list with the rest, in the order of the file."""
    known, rest = {}, []
    for s in signals:
        p = place(s.name)
        if p and p not in known:
            known[p] = s
        else:
            rest.append(s)
    # single arrows without partners are clearer as text
    if sum(k in known for k in ('up', 'down', 'left', 'right')) < 2:
        for k in ('up', 'down', 'left', 'right'):
            if k in known:
                rest.insert(0, known.pop(k))
    return known, rest
