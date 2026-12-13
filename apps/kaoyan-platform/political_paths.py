"""Pack the controlled note_flow.py HTML dialect into reflowable outline runs."""
from collections import defaultdict
from functools import lru_cache
from itertools import zip_longest
import re

_DEF = re.compile(r'<path id="(p\d+)" transform="translate\(0 .87\) scale\(([\d.]+) -\2\)" d="([^"]*)"/>')
_TOKEN = re.compile(r'<span class="token">(.*?)</span>')
_LETTER = re.compile(r'<svg class="letter" style="([^"]*)width:([\d.]+)em;height:1em" viewBox="[^"]+"><use href="#(p\d+)"/></svg>')
_COMMAND = re.compile(r'([MLHVQZ])([\d. -]*)')
_UNITS = 2000


@lru_cache(maxsize=8192)
def _contours(scale, path):
    # Keep curves exact for the main 1000-unit font. Other fonts are rounded
    # to within 1/4000 em. Relative segments need no per-placement rewriting.
    unit = float(scale) * _UNITS
    contours = []
    end = 0
    for match in _COMMAND.finditer(path):
        op, args = match.groups()
        if match.start() != end:
            raise ValueError('unknown note outline command')
        end = match.end()
        coords = [round(float(v) * unit) for v in args.split()]
        if op == 'M':
            x0, y0 = x, y = coords[:2]
            parts = []
            for i in range(2, len(coords), 2):
                parts.append(f'l{coords[i]-x} {coords[i+1]-y}')
                x, y = coords[i:i+2]
        elif op == 'Z':
            contours.append((x0, y0, ''.join(parts) + 'z'))
        elif op == 'H':
            parts.append(f'h{coords[0]-x}')
            x, = coords
        elif op == 'V':
            parts.append(f'v{coords[0]-y}')
            y, = coords
        else:
            if len(coords) != (4 if op == 'Q' else 2):
                raise ValueError('unknown segment size')
            parts.append(op.lower() + ' '.join(str(v - (y if i % 2 else x))
                                                for i, v in enumerate(coords)))
            x, y = coords[-2:]
    if end != len(path) or path.count('M') != len(contours):
        raise ValueError('incomplete note contour')
    return contours


def _run(glyphs):
    # Interleave closed contours in one coordinate system, preserving winding.
    # There is one path per paint, even if that paint occurs in separate words.
    layers = defaultdict(list)
    x = 0
    marks = []
    for style, width, contours in glyphs:
        layers[style].append([f'M{x+x0} {y0}{tail}' for x0, y0, tail in contours])
        if 'border-bottom' in style:
            marks.append(f'<path d="M{x} -215h{width}" stroke="#8e2b84" stroke-width="85"/>')
        x += width
    w = x / _UNITS
    out = [f'<span class="token"><svg class="letter" style="width:{w}em;height:1em" '
           f'viewBox="0 0 {w} 1"><g transform="translate(0 .87) scale(.0005 -.0005)">']
    for style, shapes in layers.items():
        d = ''.join(''.join(row) for row in zip_longest(*shapes, fillvalue=''))
        out.append(f'<path style="{style}" d="{d}"/>')
    return ''.join(out + marks) + '</g></svg></span>'


def protect_flow(raw: bytes) -> bytes:
    definitions, sep, body = raw.decode().partition('</defs></svg>')
    if not sep:
        raise ValueError('missing note definitions')
    shapes = {key: _contours(scale, d) for key, scale, d in _DEF.findall(definitions)}
    # Keep the generator's unbreakable units (ASCII words, paired punctuation).
    # Stop at table cells, manual breaks, spaces, equations and other elements.
    out = []
    pending = []
    pos = 0
    count = 0

    def flush():
        start = 0
        while start < len(pending):
            # Avoid an isolated fourth token and keep small screens readable.
            limit = 2 if len(pending) - start == 4 else 3
            block = []
            width = 0
            for token in pending[start:start + limit]:
                extra = sum(g[1] for g in token)
                if block and width + extra > 3.5 * _UNITS:
                    break
                block.extend(token)
                width += extra
                start += 1
            out.append(_run(block))
        pending.clear()

    for token in _TOKEN.finditer(body):
        if pos < token.start():
            flush()
            out.append(body[pos:token.start()])
        letters = [(re.sub(r'background:#[\da-fA-F]+;', '', style),
                    round(float(width) * _UNITS), shapes[key])
                   for style, width, key in _LETTER.findall(token[1])]
        if not letters:
            raise ValueError('empty note token')
        count += len(letters)
        pending.append(letters)
        pos = token.end()
    flush()
    out.append(body[pos:])
    if count != body.count('<use') or count != body.count('class="letter"'):
        raise ValueError('unexpected note glyph')
    return ''.join(out).encode()
