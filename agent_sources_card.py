"""Generate a local bilingual QR end card using only indexed, supported sources."""
from collections import Counter
from urllib.parse import urlsplit


def official_url(url):
    if not isinstance(url, str) or len(url) > 256 or not url.isascii() or any(ord(c) <= 32 or ord(c) == 127 for c in url):
        return False
    try:
        p = urlsplit(url)
        return (p.scheme == "https" and bool(p.hostname) and p.hostname.endswith(".gov.tw")
                and p.netloc == p.hostname and not p.fragment and "\\" not in url)
    except ValueError:
        return False


def select_source(report, sources, evidence):
    from evidence_engine import build_index
    if report.get("complete") is not True or report.get("conflict") is not False:
        return None
    index = build_index(evidence, sources)
    counts = Counter()
    for claim in report.get("claims", []):
        if claim.get("status") != "supported":
            continue
        counts.update({index[eid]["url"] for eid in claim.get("evidence_ids", [])
                       if eid in index and official_url(index[eid]["url"])})
    if not counts:
        return None
    urls = sorted(counts, key=lambda u: (-counts[u], u))
    return {"url":urls[0], "host":urlsplit(urls[0]).hostname,
            "other_supported_official_sources":urls[1:],
            "scope":"其中一項官方參考來源，非所有主張的完整證據或政府認證"}


def make_card(card, out):
    from reportlab.graphics.barcode.qrencoder import QRCode, QRErrorCorrectLevel
    from PIL import Image, ImageDraw, ImageFont
    from media_engine import font_path, vietnamese_font_path
    if not official_url(card["url"]) or card["host"] != urlsplit(card["url"]).hostname:
        raise ValueError("QR Code 網址不符合官方來源規則")
    qr = QRCode(None, QRErrorCorrectLevel.M)
    qr.addData(card["url"])
    qr.make()
    n = qr.getModuleCount()
    px = 480 // (n + 8)
    width = (n + 8) * px
    im = Image.new("RGB", (720,1280), "#f4f5ef")
    d = ImageDraw.Draw(im)
    zh = ImageFont.truetype(font_path(), 38)
    vi = ImageFont.truetype(vietnamese_font_path(), 28)
    small = ImageFont.truetype(vietnamese_font_path(), 22)
    green = "#174b36"
    d.text((360,170),"新厝邊 AI",font=zh,fill=green,anchor="mm")
    d.text((360,260),"官方參考資料之一",font=zh,fill=green,anchor="mm")
    d.text((360,315),"Một nguồn tham khảo chính thức",font=vi,fill=green,anchor="mm")
    left, top = (720-width)//2, 390
    d.rectangle((left,top,left+width-1,top+width-1),fill="white")
    for y,row in enumerate(qr.modules):
        for x,module in enumerate(row):
            if module:
                a,b=left+(x+4)*px,top+(y+4)*px
                d.rectangle((a,b,a+px-1,b+px-1),fill="black")
    host = card["host"]
    while d.textlength(host,font=small)>640 and small.size>10:
        small=ImageFont.truetype(vietnamese_font_path(),small.size-1)
    d.text((360,930),host,font=small,fill=green,anchor="mm")
    d.text((360,1010),"掃描查看原文",font=zh,fill=green,anchor="mm")
    d.text((360,1060),"Quét mã để xem nguồn",font=vi,fill=green,anchor="mm")
    im.save(out,format="PNG")
