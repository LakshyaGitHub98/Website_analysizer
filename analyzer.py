"""Single-page, read-only website analysis."""
import http.client
import ipaddress
import os
import socket
import ssl
import time
from html.parser import HTMLParser
from urllib.parse import quote, urljoin, urlsplit, urlunsplit
from technology import detect

try:
    import certifi
except ImportError:  # Optional: the platform trust store is used when unavailable.
    certifi = None

LIMIT = 2 * 1024 * 1024
AGENT = "WebsiteAnalyzer/1.0"
FALLBACK = "The page could not be read. Check its address, TLS certificate or availability."


def target(value):
    if not isinstance(value, str) or len(value) > 2048 or not value.strip():
        raise ValueError("Enter a public page URL.")
    value = value.strip()
    if any(ord(c) < 32 for c in value) or "\\" in value:
        raise ValueError("Invalid URL characters.")
    parts = urlsplit(value if "://" in value else "https://" + value)
    if parts.scheme not in ("http", "https") or not parts.hostname or parts.username is not None or parts.password is not None:
        raise ValueError("Use a public HTTP or HTTPS URL without credentials.")
    host = parts.hostname.encode("idna").decode()
    if parts.port not in (None, 80 if parts.scheme == "http" else 443):
        raise ValueError("Only standard web ports are supported.")
    authority = f"[{host}]" if ":" in host else host
    return urlunsplit((parts.scheme, authority, quote(parts.path or "/", safe="/%:@!$&'()*+,;=-._~"), quote(parts.query, safe="=&/%?:@!$'()*+,;~-._"), ""))


def reason(exc):
    """Short user-facing text for a failed read, never raw TLS or socket internals."""
    text = str(exc).strip()
    if not text or any(token in text for token in ("SSL", "_ssl", "Errno", "Traceback", "certificate verify failed")):
        return FALLBACK
    return text[:200]


def ca_bundle():
    path = certifi.where() if certifi else ""
    return path if path and os.path.exists(path) else ""


def tls_reason(hostname, asked, served):
    note = ""
    if asked == "http" and served == "https":
        note = " The site redirects HTTP to HTTPS, so the page cannot be read without a working certificate."
    return (f"The HTTPS certificate for {hostname} could not be verified. It may be expired, "
            f"self-signed or missing an intermediate certificate.{note}")


def opened(address, port, timeout, hostname=None):
    """Open a TCP connection and, when a hostname is given, a verified TLS session."""
    sock = socket.create_connection((address, port), timeout=timeout)
    if hostname is None:
        return sock
    try:
        return ssl.create_default_context().wrap_socket(sock, server_hostname=hostname)
    except ssl.SSLCertVerificationError:
        sock.close()
        bundle = ca_bundle()
        if not bundle:
            raise
        # Some platform stores cannot build current certificate chains (notably
        # Windows with OpenSSL 1.1.1). A maintained bundle separates that case
        # from a certificate that is genuinely broken.
        sock = socket.create_connection((address, port), timeout=timeout)
        try:
            return ssl.create_default_context(cafile=bundle).wrap_socket(sock, server_hostname=hostname)
        except ssl.SSLError:
            sock.close()
            raise


def public_address(host, port):
    answers = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    ips = [ipaddress.ip_address(a[4][0]) for a in answers]
    if not ips or any(not ip.is_global or ip.is_multicast or getattr(ip, "ipv4_mapped", None)
                      or (ip.version == 6 and ip not in ipaddress.ip_network("2000::/3"))
                      or (ip.version == 6 and (ip.sixtofour or ip.teredo)) for ip in ips):
        raise ValueError("This destination is outside the public web.")
    return str(ips[0])


def fetch(url, *, origin=None, plain=False, allowed=None):
    started = time.monotonic()
    deadline = started + 25
    asked = None
    for _ in range(5):
        url = target(url)
        u = urlsplit(url)
        asked = asked or u.scheme
        if origin and f"{u.scheme}://{u.netloc}" != origin:
            raise ValueError("The page redirected outside the verified origin.")
        if allowed and not allowed(AGENT,url):
            raise ValueError("Disallowed by robots.txt.")
        secure = u.scheme == "https"
        port = 443 if secure else 80
        try:
            address = public_address(u.hostname, port)
        except socket.gaierror:
            raise ValueError(f"The domain {u.hostname} could not be resolved.")
        conn = http.client.HTTPConnection(u.hostname, port)
        try:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise ValueError("The page took too long to respond.")
            try:
                conn.sock = opened(address, port, min(8, remaining), u.hostname if secure else None)
            except ssl.SSLCertVerificationError:
                raise ValueError(tls_reason(u.hostname, asked, u.scheme))
            except ssl.SSLError:
                raise ValueError(f"The secure connection to {u.hostname} failed during the TLS handshake.")
            except socket.timeout:
                raise ValueError("The page took too long to respond.")
            except (ConnectionError, OSError):
                raise ValueError(f"Could not connect to {u.hostname}.")
            conn.request("GET", urlunsplit(("", "", u.path, u.query, "")), headers={"User-Agent": AGENT, "Accept": "text/plain" if plain else "text/html,application/xhtml+xml", "Accept-Encoding": "identity"})
            response = conn.getresponse()
            elapsed = round((time.monotonic() - started) * 1000)
            if response.status in (301, 302, 303, 307, 308) and response.getheader("Location"):
                url = urljoin(url, response.getheader("Location"))
                continue
            if plain and response.status in (404, 410):
                return url, response.headers, "", elapsed, 0
            if not 200 <= response.status < 300:
                raise ValueError(f"The website returned HTTP {response.status}.")
            if not plain and response.headers.get_content_type() not in ("text/html", "application/xhtml+xml"):
                raise ValueError("This URL does not serve an HTML page.")
            if response.getheader("Content-Encoding", "identity").lower() != "identity":
                raise ValueError("The server requires a compressed response.")
            body = bytearray()
            while time.monotonic() < deadline:
                chunk = response.read1(65536)
                if not chunk:
                    charset = response.headers.get_content_charset() or "utf-8"
                    try:
                        html = body.decode(charset, errors="replace")
                    except LookupError:
                        html = body.decode("utf-8", errors="replace")
                    return url, response.headers, html, elapsed, len(body)
                body.extend(chunk)
                if len(body) > LIMIT:
                    raise ValueError("This HTML page exceeds the 2 MiB audit limit.")
            raise ValueError("The page exceeded the audit time limit.")
        finally:
            conn.close()
    raise ValueError("The website redirected too many times.")


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags = {}
        self.title = ""
        self.in_title = False
        self.in_svg = 0
        self.in_head = False
        self.head_meta = []

    def handle_starttag(self, tag, attrs):
        self.tags.setdefault(tag, []).append({k: v or "" for k, v in attrs})
        if tag == "head":
            self.in_head = True
        if tag == "body":
            self.in_head = False
        if tag == "meta" and self.in_head:
            self.head_meta.append(dict(attrs))
        if tag == "svg":
            self.in_svg += 1
        if tag == "title" and not self.in_svg:
            self.in_title = True

    def handle_endtag(self, tag):
        if tag == "head":
            self.in_head = False
        if tag == "title":
            self.in_title = False
        if tag == "svg":
            self.in_svg = max(0, self.in_svg - 1)

    def handle_data(self, data):
        if self.in_title:
            self.title += data


def analyze(url, headers, html, latency, size):
    page = Page()
    page.feed(html)
    tags = page.tags
    meta = {a.get("name", "").lower(): a.get("content", "").strip() for a in tags.get("meta", [])}
    checks = []

    def check(key, group, name, good, evidence, fix, priority="Medium"):
        checks.append(dict(id=key, group=group, name=name, passed=bool(good), evidence=evidence, fix=fix, priority=priority))

    title = page.title.strip()
    check("title", "SEO", "Page title", title, title[:180] or "No title text found.", "Write a unique title describing this page.", "High")
    check("description", "SEO", "Meta description", meta.get("description"), meta.get("description", "")[:180] or "No description found.", "Add a concise description of this page.")
    headings = len(tags.get("h1", []))
    check("heading", "SEO", "Primary heading", headings == 1, f"{headings} H1 elements.", "Use one descriptive primary heading.")
    canonical = any("canonical" in a.get("rel", "").lower().split() and a.get("href") for a in tags.get("link", []))
    check("canonical", "SEO", "Canonical URL", canonical, "Canonical link present." if canonical else "No canonical link found.", "Specify the preferred URL for this content.")
    imgs = tags.get("img", [])
    missing = sum("alt" not in a for a in imgs)
    if imgs:
        check("alt", "Accessibility", "Image alternatives", not missing, f"{missing} of {len(imgs)} images lack an alt attribute.", "Describe informative images and use empty alt text for decorative images.", "High")
    lang = next((a.get("lang", "").strip() for a in tags.get("html", [])), "")
    check("lang", "Accessibility", "Document language", lang, lang[:80] or "No document language declared.", "Set the HTML lang attribute to the page language.")
    check("viewport", "Accessibility", "Mobile viewport", "width=device-width" in meta.get("viewport", "").lower().replace(" ", ""), meta.get("viewport", "")[:140] or "No viewport declaration.", "Set viewport width to device-width and allow zoom.")
    check("weight", "Performance", "HTML transfer size", size <= 150000, f"{size:,} bytes of uncompressed HTML.", "Reduce duplicated inline markup and defer secondary content.")
    check("response", "Performance", "Response headers within one second", latency <= 1000, f"{latency:,} ms from analyzer to response headers, including redirects.", "Inspect redirect chains, caching and server processing time.")
    secure = url.startswith("https://")
    if secure:
        resources = [a.get("src", "").strip().lower() for tag in ("img","script","iframe","audio","video","source") for a in tags.get(tag, [])]
        insecure = sum(src.startswith("http://") for src in resources)
        check("mixed", "Security", "HTTPS embedded resources", not insecure, f"{insecure} embedded sources explicitly use HTTP.", "Use HTTPS URLs for embedded resources.", "High")
    cookie_lines = headers.get_all("Set-Cookie", []) if hasattr(headers, "get_all") else []
    if secure and cookie_lines:
        unprotected = sum("secure" not in {part.strip().lower() for part in line.split(";")[1:]} for line in cookie_lines)
        check("cookie-transport", "Security", "Secure cookie transport", not unprotected, f"{unprotected} of {len(cookie_lines)} response cookies omit Secure.", "Mark HTTPS-only cookies Secure.")
    if imgs:
        unsized = sum(not a.get("width") or not a.get("height") for a in imgs)
        check("image-size", "Performance", "Explicit image dimensions", not unsized, f"{unsized} of {len(imgs)} images omit width or height attributes.", "Reserve image space with dimensions or a matching CSS aspect ratio.")
    check("https", "Security", "HTTPS connection", secure, "TLS certificate verified." if secure else "Page served over HTTP.", "Serve the page over HTTPS.", "High")
    check("csp", "Security", "Content Security Policy header", headers.get("Content-Security-Policy"), "Header present." if headers.get("Content-Security-Policy") else "Header absent.", "Review resource requirements and deploy an appropriate CSP.")
    check("nosniff", "Security", "Content-type protection", headers.get("X-Content-Type-Options", "").lower() == "nosniff", headers.get("X-Content-Type-Options", "Header absent.")[:100], "Send X-Content-Type-Options with the value nosniff.")
    signals = []
    if meta.get("generator"):
        signals.append(("Generator", meta["generator"][:100]))
    scripts = [s.get("src", "") for s in tags.get("script", [])]
    for marker, label in [("/_next/static/", "Next.js"), ("/wp-content/", "WordPress"), ("/_nuxt/", "Nuxt")]:
        if any(marker in src for src in scripts):
            signals.append((label, f"Script URL contains {marker}"))
    return dict(url=url, title=title[:180], checks=checks, signals=signals,
                technologies=detect(page, headers), latency=latency, bytes=size, version="3.0")
