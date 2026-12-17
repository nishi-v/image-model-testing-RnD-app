"""Small cached AVIF gallery thumbnails; generation still uses source files."""
import base64
import io
from pathlib import Path

import streamlit as st
from PIL import Image, ImageOps


@st.cache_data(show_spinner=False, max_entries=1024)
def _thumbnail(path, modified_ns, file_size):
    with Image.open(path) as source:
        source.draft('RGB', (480, 640))
        image = ImageOps.exif_transpose(source).convert('RGB')
        image = ImageOps.pad(image, (240, 320), color='#20242c')
        output = io.BytesIO()
        image.save(output, format='AVIF', quality=45, speed=8)
    return 'data:image/avif;base64,' + base64.b64encode(output.getvalue()).decode('ascii')


def thumbnail_uri(path):
    path = Path(path)
    stat = path.stat()
    return _thumbnail(str(path.resolve()), stat.st_mtime_ns, stat.st_size)


def show_catalog_preview(path, caption=''):
    import html
    uri = thumbnail_uri(path)
    st.html(
        f'<figure style="margin:0"><img src="{uri}" alt="{html.escape(caption, quote=True)}" '
        'loading="lazy" decoding="async" width="240" height="320" '
        'style="width:100%;height:auto;aspect-ratio:3/4;object-fit:contain;border-radius:6px">'
        f'<figcaption>{html.escape(caption)}</figcaption></figure>'
    )
