"""link-checker: 설명란·챕터에서 링크 추출(regex) 후 상품 매핑.

- zvzo.com 링크만 브랜드/상품에 매핑. 외부몰 링크는 matched=False 로 기록만.
- utm_content 가 해당 브랜드 상품 id 와 일치하면 상품 단위 매핑.
"""
import re
from urllib.parse import urlparse, parse_qs

URL_RE = re.compile(r"https?://[^\s<>\"')\]]+")


def check(transcript, catalog):
    links = []
    sources = [("description", transcript.get("description", ""))]
    for ch in transcript.get("chapters", []):
        sources.append(("chapter", ch.get("title", "")))

    brand_paths = []
    for b in catalog["brands"]:
        path = urlparse(b["zvzo_url"]).path.rstrip("/")
        product_ids = {p["id"] for p in b["products"]}
        brand_paths.append((path, b["brand_id"], product_ids))

    seen = set()
    for source, text in sources:
        for url in URL_RE.findall(text or ""):
            url = url.rstrip(".,);!\"'")
            if url in seen:
                continue
            seen.add(url)
            parsed = urlparse(url)
            brand, product, matched = None, None, False
            if parsed.netloc.endswith("zvzo.com"):
                path = parsed.path.rstrip("/")
                for bpath, brand_id, product_ids in brand_paths:
                    if path == bpath or path.startswith(bpath + "/"):
                        brand, matched = brand_id, True
                        utm = parse_qs(parsed.query).get("utm_content", [None])[0]
                        if utm in product_ids:
                            product = utm
                        break
            links.append({"url": url, "source": source, "brand": brand,
                          "product": product, "matched": matched,
                          "confidence": "high" if matched else "low"})
    return links
