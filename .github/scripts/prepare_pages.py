"""Prepare the Pages copy of the reports, keeping the original HTML in list/ intact."""
import argparse
import base64
import binascii
import gzip
import hashlib
import json
import re
import shutil
from pathlib import Path


MEDIA = re.compile(
    rb"""(<(?:img|video|source)\b[^<>]*?\bsrc\s*=\s*)(["'])data:(image/png|image/jpeg|image/webp|video/mp4);base64,([a-zA-Z0-9+/=\r\n]+)\2""",
    re.IGNORECASE,
)
EXTENSIONS = {b'image/png': 'png', b'image/jpeg': 'jpg', b'image/webp': 'webp', b'video/mp4': 'mp4'}
SCRIPT = re.compile(rb'''<script(?:\s+type=["']text/javascript["'])?\s*>(.*?)</script>''', re.IGNORECASE | re.DOTALL)
# Only replace the standalone initializer emitted by plotly.py. Other scripts run as written.
PLOT = re.compile(
    rb'\s*window\.PLOTLYENV\s*=\s*window\.PLOTLYENV\s*\|\|\s*\{\};\s*'
    rb'if\s*\(document\.getElementById\("([\w-]+)"\)\)\s*\{\s*'
    rb'Plotly\.newPlot\(\s*"\1",\s*(\[.*)\)\s*\};\s*',
    re.DOTALL,
)


def reject_non_json_number(value):
    raise ValueError(f'{value} is not a JSON number')


def prepare(source, destination, base_path):
    if not source.is_dir() or destination.resolve().is_relative_to(source.resolve()):
        raise ValueError('Choose a source directory and a separate build destination')
    assets = destination / '_report_assets'
    assets.mkdir(parents=True)
    asset_url = (base_path.rstrip('/') + '/_report_assets/').encode()
    shutil.copyfile(Path(__file__).with_name('report-plots.js'), assets / 'report-plots.js')

    def save_asset(data, extension):
        digest = hashlib.sha256(data).hexdigest()
        name = f'{digest[:2]}/{digest[2:]}.{extension}'
        path = assets / name
        if not path.exists():
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(data)
        return asset_url + name.encode()

    def replace_media(match):
        prefix, quote, mime, encoded = match.groups()
        try:
            data = base64.b64decode(encoded.translate(None, b'\r\n'), validate=True)
        except binascii.Error:
            return match[0]
        return prefix + quote + save_asset(data, EXTENSIONS[mime.lower()]) + quote

    def build_file(source_file, output_file):
        path, target = Path(source_file), Path(output_file)
        if path.suffix != '.html':
            shutil.copyfile(path, target)
            return

        plots = []

        def collect_plot(script):
            if script[1].lstrip().startswith(b'/**\n* plotly.js v'):
                return b'<script src="' + save_asset(script[1], 'js') + b'"></script>'
            match = PLOT.fullmatch(script[1])
            if not match:
                return script[0]
            args = b'[' + match[2].strip() + b']'
            try:
                json.loads(args, parse_constant=reject_non_json_number)
            except ValueError:
                return script[0]
            plots.append(b'["' + match[1] + b'",' + args + b']')
            return b''

        html = MEDIA.sub(replace_media, path.read_bytes())
        html = SCRIPT.sub(collect_plot, html)
        if plots:
            specs = b'[' + b','.join(plots) + b']'
            url = save_asset(gzip.compress(specs, compresslevel=6, mtime=0), 'bin')
            loader = b'<script defer src="' + asset_url + b'report-plots.js" data-plots="' + url + b'"></script>'
            before, end, after = html.rpartition(b'</body>')
            html = before + loader + end + after if end else html + b'\n' + loader
        target.write_bytes(html)

    # The master/ and release/ directory aliases must have real files in the Pages artifact.
    shutil.copytree(source, destination, copy_function=build_file, dirs_exist_ok=True)
    total = sum(p.stat().st_size for p in destination.rglob('*') if p.is_file())
    print(f'Pages payload: {total:,} bytes')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('destination', type=Path)
    parser.add_argument('base_path', help='URL path where Pages publishes this repository')
    args = parser.parse_args()
    prepare(args.source, args.destination, args.base_path)
