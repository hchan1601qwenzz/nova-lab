"""Shared NOVA LAB artwork and browser-tab identity."""

from base64 import b64encode
from functools import lru_cache

import streamlit as st

from nova_lab.data import ROOT

BRANDS = ROOT / "assets" / "branding"
PAGE_TITLE = "NOVA LAB | Python Business Analytics"


@lru_cache(maxsize=2)
def image_data(name):
    return "data:image/png;base64," + b64encode((BRANDS / name).read_bytes()).decode()


def brand_header(sidebar=False):
    wordmark = f'<div class="nova-wordmark"><img src="{image_data("nova-logo.png")}" alt="NOVA LAB"></div>'
    if sidebar:
        return wordmark
    return f'<header class="brandbar">{wordmark}<span class="brand-meta">Python · Business Intelligence · Simulation</span></header>'


def sync_browser_identity():
    """Apply the app's title/icon to its own same-origin Community Cloud wrapper."""
    icon = image_data("favicon-32x32.png")
    st.html(f"""<script>
    (() => {{
      if (window.parent === window || location.hostname !== 'nova-business-lab.streamlit.app') return;
      try {{
        if (window.parent.location.origin !== location.origin) return;
        const hostPage = window.parent.document;
        hostPage.title = {PAGE_TITLE!r};
        const icon = '{icon}';
        const links = hostPage.querySelectorAll('link[rel~="icon"]');
        if (!links.length) {{
          const node = hostPage.createElement('link');
          node.rel = 'icon';
          hostPage.head.appendChild(node);
        }}
        for (const node of hostPage.querySelectorAll('link[rel~="icon"]')) {{
          node.type = 'image/png';
          node.href = icon;
        }}
      }} catch (_) {{ /* The standard Streamlit page icon remains in effect. */ }}
    }})();
    </script>""", unsafe_allow_javascript=True)
