"""The reusable MAKIMONO entry renders through the locked providers and PSWB views."""
from __future__ import annotations

from pathlib import Path
import subprocess
import sys

import pytest
import pysaiyanweboo as ui

from makimono import markdown_lib
from makimono.rich_markdown import render_document
from makimono.vendor_support import load_cli_args


ROOT = Path(__file__).resolve().parents[1]
SOURCE = """# Arbitrary caller document

| Item | Count |
| --- | --- |
| Example | 2 |

<div class="ui-grid" markdown="1">
<section class="ui-card" markdown="1">

### Authored fraction {#fraction}

```mathml
<math><mfrac><mi>a</mi><mi>b</mi></mfrac></math>
```

Markdown caption &amp; text.

</section>
<section class="ui-card" markdown="1">

### Authored notes

**Built by Markdown.py**

</section>
</div>

```unregistered
<script>not executable</script>
```
"""


@pytest.mark.parametrize("theme", ["github-like", "terminal"])
def test_rich_document_embeds_in_existing_pswb_views(theme):
    document = render_document(SOURCE, theme=theme, title="Report <A>",
                               raw_html=True, attr_list=True)
    assert '<title>Report &lt;A&gt;</title>' in document
    assert f'data-ui-theme="{theme}"' in document
    assert '<table>' in document and '<td>Example</td>' in document
    assert '<div class="ui-grid">' in document
    assert document.count('<section class="ui-card">') == 2
    assert '<h3 id="fraction">Authored fraction</h3>' in document
    assert '<strong>Built by Markdown.py</strong>' in document
    assert '<p>Markdown caption &amp; text.</p>' in document
    assert '<mfrac><mi>a</mi><mi>b</mi></mfrac>' in document
    assert 'xmlns="http://www.w3.org/1998/Math/MathML"' in document
    assert '&lt;script&gt;not executable&lt;/script&gt;' in document
    assert '<script' not in document

    views = ui.component_parts(
        "views", [{"source": "tools/#report", "document": document}],
        at="tools/index.html",
    )
    page = ui.render_document(title="Tools", theme=theme,
                              trusted_html=views["html"], css=views["css"])
    page = ui.add_part(page, {"js": views["js"]})
    assert '<section id="report"' in page and 'data-ui-view' in page
    assert '<template>' in page and '<mfrac><mi>a</mi><mi>b</mi></mfrac>' in page
    assert '<td>Example</td>' in page and 'Authored fraction' in page
    assert '<a href="#report">Report &lt;A&gt;</a>' in page
    assert page.count('<html ') == 1 and page.count('<body ') == 1
    assert '<script type="module">' in page
    assert 'https://cdn.plot.ly/' not in page


def test_default_mode_escapes_authored_html():
    source = '<section class="ui-card" markdown="1">\n<script>alert(1)</script>\n</section>'
    document = render_document(source)
    assert '<script>' not in document and '<section class="ui-card">' not in document
    assert '&lt;script&gt;alert(1)&lt;/script&gt;' in document


def test_pswb_receives_completed_html_not_markdown(monkeypatch):
    from pswlib import render_market

    def forbidden(*args, **kwargs):
        pytest.fail("Markdown assembly must not be delegated to PSWB")

    original = ui.render_document
    built = []

    def embed(*args, **kwargs):
        built.append(kwargs['trusted_html'])
        return original(*args, **kwargs)

    monkeypatch.setattr(render_market, "render_document", forbidden)
    monkeypatch.setattr(ui, "render_document", embed)
    render_document(SOURCE, raw_html=True, attr_list=True)
    assert len(built) == 1
    assert '<h1>Arbitrary caller document</h1>' in built[0]
    assert '<table>' in built[0] and '<mfrac>' in built[0]
    assert 'markdown="1"' not in built[0] and '```mathml' not in built[0]


@pytest.mark.parametrize("body", [
    '<math><script>alert(1)</script></math>',
    '<math><mi onclick="alert(1)">x</mi></math>',
    '<math><mfrac><mi>x</mi></mfrac></math>',
])
def test_invalid_mathml_is_rejected_by_pswb(body):
    with pytest.raises(ValueError):
        render_document(f"```mathml\n{body}\n```\n")


def test_unselected_figure_provider_stays_code_and_interactive_requires_provider():
    source = '```dragowing-figure\n{"kind":"bar"}\n```\n'
    document = render_document(source)
    assert 'language-dragowing-figure' in document
    assert '<script' not in document
    with pytest.raises(ValueError, match="DRAgoWing provider"):
        render_document(source, interactive=True)


def test_explicit_ascii_provider_renders_through_its_canonical_api():
    ascii_artist = load_cli_args().load_vendored(
        "makimono_rich_markdown_ascii_artist", ROOT / "vendor/ascii_artist.py",
    )
    figure = ascii_artist.make_figure("checklist", title="Caller checklist", sections=[
        {"heading": "Integration", "items": [{"label": "Rendered", "state": "done"}]},
    ])
    source = ascii_artist.figure_markdown(figure)
    plain = render_document(source)
    document = render_document(source, ascii_artist=ascii_artist, theme="github-like")
    assert 'language-ascii-figure' in plain
    assert 'language-ascii-figure' not in document
    assert ascii_artist.figure_html(figure) in document
    assert ascii_artist.flow_fragment_css(theme="github-like") in document
    assert '<script' not in document


def test_modified_markdown_is_rejected_before_execution(tmp_path, monkeypatch):
    modified = tmp_path / "markdown.py"
    modified.write_bytes(markdown_lib.markdown_py_path().read_bytes() + b"\n# drift\n")
    monkeypatch.setattr(markdown_lib, "markdown_py_path", lambda: modified)
    with pytest.raises(ValueError, match="does not match vendor.lock.json"):
        render_document(SOURCE)


def test_adapter_import_does_not_require_or_load_providers(tmp_path):
    code = """
import sys
sys.path.insert(0, sys.argv[1])
from makimono.rich_markdown import render_document
assert callable(render_document)
assert not any(name == 'pswlib' or name.startswith('pswlib.') for name in sys.modules)
assert 'pysaiyanweboo' not in sys.modules
assert 'lab_vendored_markdown' not in sys.modules
"""
    result = subprocess.run(
        [sys.executable, "-I", "-S", "-c", code, str(ROOT / "src")],
        cwd=tmp_path, capture_output=True, text=True, check=False,
    )
    assert result.returncode == 0, result.stderr
