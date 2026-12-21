"""Create a portable checklist with embedded thumbnails and no network dependencies."""
from base64 import b64encode
from concurrent.futures import ThreadPoolExecutor, wait
from http.client import HTTPSConnection, HTTPException
import re

# Only the store's fixed thumbnail service and product path. Never follow redirects.
PHOTO = re.compile(
    r"https://www\.instacart\.com(/image-server/197x197/filters:fill\(FFFFFF,true\)"
    r":format\(jpg\)/d2lnr5mha7bycj\.cloudfront\.net/product-image/file/"
    r"[A-Za-z0-9_-]{1,120}\.(?:png|jpg|jpeg|webp))"
)
pool = ThreadPoolExecutor(max_workers=4)


def thumbnail(url):
    match = PHOTO.fullmatch(url)
    if not match:
        return ""
    connection = HTTPSConnection("www.instacart.com", timeout=4)
    try:
        connection.request("GET", match[1])
        response = connection.getresponse()
        if response.status == 200 and response.headers.get_content_type() == "image/jpeg":
            data = response.read(100001)
            if data.startswith(b"\xff\xd8") and len(data) <= 100000:
                return "data:image/jpeg;base64," + b64encode(data).decode("ascii")
    except (HTTPException, OSError):
        pass  # A missing photo should never prevent exporting the list.
    finally:
        connection.close()
    return ""


def photos(rows):
    jobs = {url: pool.submit(thumbnail, url) for url in {row["image"] for row in rows} if url}
    done, pending = wait(jobs.values(), timeout=10)
    for future in pending:
        future.cancel()
    return {url: task.result() for url, task in jobs.items() if task in done}
