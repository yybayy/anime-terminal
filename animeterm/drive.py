import json
import re

from .core import get


def drive_data(ident, query=""):
    url = "https://drive.google.com/drive/folders/" + ident
    if query:
        url += "?" + query
    page = get(url).content.decode("utf-8")
    # Drive embeds the public folder listing as a JavaScript-escaped JSON string.
    match = re.search(r"""_DRIVE_ivd['"]\]\s*=\s*'((?:\\.|[^'\\])*)'""", page)
    if not match:
        raise ValueError("Drive dosya listesini göstermedi. Erişim izni gerekebilir.")
    raw = re.sub(r"\\x([0-9a-fA-F]{2})", lambda m: chr(int(m[1], 16)), match[1])
    data = json.loads(raw)
    return data
