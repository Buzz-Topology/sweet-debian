# SPDX-License-Identifier: GPL-3.0-or-later
"""The remotes in the desktop's trash (freedesktop.org Trash specification). Other things in the trash are never touched."""
import configparser
import os
import urllib.parse
from typing import NamedTuple


class Item(NamedTuple):
    path: str       # where it was
    date: str
    file: str       # where it is now
    info: str


def items(trash, folder):
    """Remotes that were deleted from this folder, the latest first"""
    out = []
    try:
        names = os.listdir(os.path.join(trash, 'info'))
    except OSError:
        return out
    for n in names:
        if not n.endswith('.trashinfo'):
            continue
        info, file = os.path.join(trash, 'info', n), os.path.join(trash, 'files', n[:-10])
        c = configparser.ConfigParser(interpolation=None)
        try:
            c.read(info, encoding='utf-8')
            path = os.path.normpath(urllib.parse.unquote(c['Trash Info']['Path']))
            date = c['Trash Info'].get('DeletionDate', '')
        except (OSError, KeyError, UnicodeDecodeError, configparser.Error):
            continue
        if path.startswith(folder + os.sep) and path.lower().endswith(('.ir', '.btremote')) and os.path.isfile(file):
            out.append(Item(path, date, file, info))
    return sorted(out, key=lambda i: i.date, reverse=True)


def restore(item, to):
    os.makedirs(os.path.dirname(to), exist_ok=True)
    os.link(item.file, to)          # fails instead of overwriting something
    os.unlink(item.file)
    os.unlink(item.info)


def delete(item):
    os.unlink(item.file)
    os.unlink(item.info)
