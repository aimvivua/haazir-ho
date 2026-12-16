"""Collects Indian law headlines from public RSS feeds into data/news.json.
Only titles, links, source names and times are kept. Standard library only."""
import html, json, re, sys, urllib.parse, urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "data" / "news.json"
g = lambda q: "https://news.google.com/rss/search?q=" + urllib.parse.quote(q) + "&hl=en-IN&gl=IN&ceid=IN:en"
FEEDS = [
    ("LiveLaw", "https://www.livelaw.in/category/top-stories/google_feeds.xml", []),
    ("LiveLaw", "https://www.livelaw.in/category/supremecourt/google_feeds.xml", ["sc"]),
    ("LiveLaw", "https://www.livelaw.in/category/constitutional-law/google_feeds.xml", ["constitution"]),
    ("LiveLaw", "https://www.livelaw.in/category/bns-ipc/google_feeds.xml", ["crime"]),
    ("Bar and Bench", "https://www.barandbench.com/feed", []),
    ("Supreme Court Observer", "https://www.scobserver.in/feed/", ["sc"]),
    ("Lawctopus", "https://www.lawctopus.com/feed/", ["career"]),
    ("", g('"AIBE" OR "CLAT PG" OR "judicial services exam" OR "civil judge recruitment" when:10d'), ["career"]),
    ("", g('(Bill OR Act) (Parliament OR notified OR gazette) India law when:7d'), ["bills"]),
    ("", g('"Supreme Court of India" judgment when:3d'), ["sc"]),
    ("", g('"High Court" India judgment ruling when:3d'), ["hc"]),
]
RULES = [
    ("sc", r"supreme court|\bCJI\b"),
    ("hc", r"high court"),
    ("crime", r"\bBNS\b|\bBNSS\b|\bBSA\b|\bIPC\b|\bCrPC\b|\bbail\b|\bFIR\b|\bPOCSO\b|\bUAPA\b|\bNDPS\b|\bPMLA\b|murder|rape|acquit|convict|arrest|criminal|S\.?\s?138"),
    ("constitution", r"\bArticle \d+|constitution|fundamental right|free speech|privacy|amendment"),
    ("bills", r"\bBill\b|\bOrdinance\b|Parliament|Lok Sabha|Rajya Sabha|\bGazette\b|notifie[sd]|\bRules, 20\d\d|\bAct, 20\d\d"),
    ("career", r"\bAIBE\b|\bCLAT\b|\bAILET\b|judicial service|civil judge|\bPCS[- ]?J\b|internship|moot|call for papers|law officer|Bar Council|law student|law school|\bNLU\b"),
]

def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; law-headlines/1.0)", "Accept": "application/rss+xml, application/xml, text/xml, */*"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read(6_000_000)

def when(s):
    if not s:
        return None
    try:
        d = parsedate_to_datetime(s)
    except Exception:
        try:
            d = datetime.fromisoformat(s.replace("Z", "+00:00"))
        except Exception:
            return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return d.astimezone(timezone.utc)

def clean(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()

def tag(title, url, base):
    cats = set(base)
    for name, pat in RULES:
        if re.search(pat, title, re.I if name not in ("bills",) else 0):
            cats.add(name)
    if "/high-court/" in url:
        cats.add("hc")
        cats.discard("sc")
    if "/supreme-court" in url and "/high-court/" not in url:
        cats.add("sc")
    return sorted(cats)

def parse(raw, source, base):
    out = []
    if b"<!DOCTYPE" in raw[:2000].upper() and b"<RSS" not in raw[:4000].upper():
        return out
    root = ET.fromstring(raw)
    nodes = [e for e in root.iter() if e.tag.split("}")[-1] in ("item", "entry")]
    for n in nodes:
        f = {}
        for c in n:
            k = c.tag.split("}")[-1]
            if k == "link" and c.get("href"):
                if c.get("rel") in (None, "alternate"):
                    f.setdefault("link", c.get("href"))
            elif k not in f:
                f[k] = "".join(c.itertext()).strip()
        title, link = clean(f.get("title")), (f.get("link") or "").strip()
        d = when(f.get("pubDate") or f.get("published") or f.get("updated") or f.get("date"))
        src = source or clean(f.get("source")) or "Google News"
        if not source and title.endswith(" - " + src):
            title = title[: -len(src) - 3]
        if title and re.match(r"https?://", link) and d:
            out.append({"t": title[:240], "u": link, "s": src[:60], "d": d.strftime("%Y-%m-%dT%H:%M:%SZ"), "c": tag(title, link, base)})
    return out

def one(feed):
    src, url, base = feed
    try:
        items = parse(get(url), src, base)
        print(f"{len(items):3d}  {url[:90]}")
        return items
    except Exception as e:
        print(f"FAIL {url[:90]}  {type(e).__name__}: {e}")
        return []

def merge(new, old, now=None):
    now = now or datetime.now(timezone.utc)
    lo, hi = (now - timedelta(days=21)), (now + timedelta(hours=6))
    seen, titles, out = {}, {}, []
    for x in new + old:
        d = when(x.get("d"))
        if not d or not (lo <= d <= hi):
            continue
        tk = re.sub(r"[^a-z0-9]", "", x["t"].lower())[:90]
        hitx = seen.get(x["u"]) or titles.get(tk)
        if hitx:
            hitx["c"] = sorted(set(hitx["c"]) | set(x["c"]))
            continue
        x = dict(x)
        seen[x["u"]] = titles[tk] = x
        out.append(x)
    out.sort(key=lambda x: x["d"], reverse=True)
    return out[:260]

def main():
    old = []
    if OUT.exists():
        try:
            old = json.loads(OUT.read_text("utf-8")).get("items", [])
        except Exception:
            pass
    with ThreadPoolExecutor(6) as ex:
        new = [x for l in ex.map(one, FEEDS) for x in l]
    if not new:
        sys.exit("No feed answered, keeping the old file.")
    items = merge(new, old)
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps({"updated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "items": items}, ensure_ascii=False, indent=0), "utf-8")
    print(len(items), "headlines saved")

if __name__ == "__main__":
    main()
