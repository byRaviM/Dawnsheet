"""Does the page answer? Any answer will do, so this asks for a wrong address."""
import sys
import urllib.error
import urllib.request

sys.path.insert(0, "/app/scripts")
from config import CFG  # noqa: E402

try:
    urllib.request.build_opener(urllib.request.ProxyHandler({})).open(f"http://127.0.0.1:{CFG['page_port']}/", timeout=10)
except urllib.error.HTTPError:
    pass
