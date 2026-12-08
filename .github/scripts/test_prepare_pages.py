import gzip
import json
import re
import tempfile
import unittest
from base64 import b64encode
from pathlib import Path

from prepare_pages import prepare


class ReportBuildTest(unittest.TestCase):
    def test_assets_plots_and_directory_alias(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            source, output = root / 'list', root / 'site'
            checkpoint = source / 'run' / '100'
            checkpoint.mkdir(parents=True)
            (source / 'master').symlink_to('run/100', target_is_directory=True)
            media = b'original media bytes'
            image = b'<img src="data:image/png;base64,' + b64encode(media) + b'">'
            script = b"""<script type="text/javascript">
                window.PLOTLYENV=window.PLOTLYENV || {}; if (document.getElementById("chart")) {
                    Plotly.newPlot("chart", [{"y":[1,2]}], {}, {"responsive":true})
                };</script>"""
            custom_script = b'<script>Plotly.newPlot("other", data, layout);</script>'
            report = b'<body>' + image + image + script + custom_script + b'</body>'
            (checkpoint / 'report.html').write_bytes(report)

            prepare(source, output, '/model_reports')

            page = (output / 'run/100/report.html').read_bytes()
            self.assertEqual((output / 'master/report.html').read_bytes(), page)
            self.assertEqual((checkpoint / 'report.html').read_bytes(), report)
            self.assertIn(custom_script, page)
            urls = re.findall(rb'<img src="/model_reports/([^"]+)">', page)
            self.assertEqual(len(urls), 2)
            self.assertEqual(urls[0], urls[1])
            self.assertEqual((output / urls[0].decode()).read_bytes(), media)
            spec = re.search(rb'data-plots="/model_reports/([^"]+)"', page).group(1)
            plots = json.loads(gzip.decompress((output / spec.decode()).read_bytes()))
            self.assertEqual(plots, [['chart', [[{'y': [1, 2]}], {}, {'responsive': True}]]])
