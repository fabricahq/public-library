"""The 5k shell: the fonts, palette, top bar, menu, Settings modal and About dialog
every 5k skill's page shares.

The library keeps one copy in its 5k stack's shared folder, and `trailguide library
build` copies this folder into each 5k skill as `5k-shell/`. A page marks where the
shell goes with the comment `/* 5k-shell */` inside a <style> element; `inline`
puts shell.css there, with the fonts embedded, so every page works offline and as
a standalone file.
"""
import base64
from pathlib import Path

HERE = Path(__file__).resolve().parent
MARK = '/* 5k-shell */'
FONTS = {'__INTER__': 'inter.woff2', '__MONO__': 'jetbrains-mono.woff2'}


def css():
    text = (HERE / 'shell.css').read_text()
    for key, name in FONTS.items():
        text = text.replace(key, base64.b64encode((HERE / name).read_bytes()).decode())
    return text.rstrip()


def inline(page, where='page'):
    if page.count(MARK) != 1:
        raise ValueError(f'{where} must mark the 5k shell with exactly one {MARK}')
    return page.replace(MARK, css())

