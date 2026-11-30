"""Read public web pages without ever reaching this computer or its network.

Rules, applied to the first address and again to every redirect:
- only http on port 80 and https on port 443, with no login in the address;
- every address the name resolves to has to be a public one;
- the connection goes to the address that was checked, so the name cannot change in between;
- no cookies, no logins, no proxy settings, no files;
- size limits before and after unpacking;
- one time limit that closes the connection, whatever the server is doing.
"""
import codecs
import http.client
import ipaddress
import re
import socket
import ssl
import threading
import time
import urllib.parse
import zlib
from collections import namedtuple
from dataclasses import dataclass, field

USER_AGENT = "GetRecommended/1.0 (+https://github.com/Ask-Sadman/get-recommended)"
MAX_REDIRECTS = 5
MAX_URL = 2000
MAX_BYTES = 6_000_000
SOCKET_SECONDS = 10
TOTAL_SECONDS = 30
PORTS = {"http": 80, "https": 443}
REDIRECTS = {301, 302, 303, 307, 308}
EXPIRED = "the security certificate has expired"
WRONG_NAME = "the security certificate is for a different address"
UNCHECKED = "the secure connection could not be checked"
# Python versions disagree about some special ranges, so these are always refused. The two IPv6 tunnel ranges
# can carry a private IPv4 address. Other IPv6 addresses have to be in 2000::/3, the public range.
REFUSED = [ipaddress.ip_network(n) for n in
           ("192.0.0.0/24", "192.88.99.0/24", "2001::/23", "2001:db8::/32", "2002::/16", "3fff::/20")]
PUBLIC_V6 = ipaddress.ip_network("2000::/3")
# Some of Python's other text codes are slow or can crash on hostile text.
CHARSETS = ({"utf-8", "cp874", "koi8-r", "koi8-u", "shift_jis", "cp932", "euc_jp", "euc_kr", "cp949", "gb2312", "gbk",
             "gb18030", "big5", "big5hkscs"} | {"iso8859-%d" % n for n in range(2, 17)} | {"cp125%d" % n for n in range(9)})

Target = namedtuple("Target", "url scheme host port path")


class Blocked(Exception):
    """The address is not one this tool will open."""


@dataclass
class Page:
    url: str
    status: int = 0
    headers: dict = field(default_factory=dict)
    robots_headers: list = field(default_factory=list)
    text: str = ""
    size: int = 0
    redirects: list = field(default_factory=list)
    truncated: bool = False
    seconds: float = 0.0
    error: str = ""
    stopped: str = ""  # why a redirect was not followed
    next_url: str = ""  # where that redirect pointed


class Deadline:
    """Closes a connection when its time is up. This also ends reads and handshakes that never finish."""

    def __init__(self, seconds):
        self.passed, self.sock, self.lock = False, None, threading.Lock()
        self.timer = threading.Timer(max(seconds, 0), self._end)
        self.timer.daemon = True
        self.timer.start()

    def watch(self, sock):
        with self.lock:
            self.sock = sock
            if self.passed:
                self._close()

    def _end(self):
        with self.lock:
            self.passed = True
            self._close()

    def _close(self):
        if self.sock is not None:
            try:
                socket.socket.shutdown(self.sock, socket.SHUT_RDWR)
            except OSError:
                pass

    def cancel(self):
        self.timer.cancel()


def is_public(ip):
    try:
        address = ipaddress.ip_address(ip)
    except ValueError:
        return False
    if "%" in str(ip) or any(address in net for net in REFUSED if net.version == address.version):
        return False
    if address.version == 6 and address not in PUBLIC_V6:
        return False
    return address.is_global and not (address.is_multicast or address.is_reserved or address.is_unspecified)


def parse(url):
    if not isinstance(url, str) or not url or len(url) > MAX_URL or "\\" in url or any(ord(c) < 32 or ord(c) == 127 for c in url):
        raise Blocked("that is not a web address")
    try:
        parts = urllib.parse.urlsplit(url)
        host, port = parts.hostname, parts.port
    except ValueError:
        raise Blocked("that is not a web address") from None
    scheme = parts.scheme.lower()
    if scheme not in PORTS:
        raise Blocked("only http and https addresses are opened")
    if not host or any(c.isspace() for c in parts.netloc):
        raise Blocked("that is not a web address")
    if parts.username is not None or parts.password is not None:
        raise Blocked("addresses with a login in them are not opened")
    if port not in (None, PORTS[scheme]):
        raise Blocked("only the normal web ports are opened")
    try:
        host = host if ":" in host else host.rstrip(".").encode("idna").decode("ascii").lower()
    except UnicodeError:
        raise Blocked("that is not a web address") from None
    if not host:
        raise Blocked("that is not a web address")
    path = urllib.parse.quote(parts.path or "/", safe="/%:@!$&'()*+,;=~-._")
    if parts.query:
        path += "?" + urllib.parse.quote(parts.query, safe="/%:@!$&'()*+,;=~-._?[]")
    shown = "[%s]" % host if ":" in host else host
    return Target("%s://%s%s" % (scheme, shown, path), scheme, host, PORTS[scheme], path)


def resolve_name(host, port):
    try:
        return sorted({info[4][0] for info in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)})
    except (OSError, UnicodeError):
        return []


def dial_address(ip, port, timeout):
    return socket.create_connection((ip, port), timeout)


class Client:
    def __init__(self, resolve=resolve_name, dial=dial_address, max_bytes=MAX_BYTES, total_seconds=TOTAL_SECONDS,
                 socket_seconds=SOCKET_SECONDS):
        self.resolve = resolve
        self.dial = dial
        self.max_bytes = max_bytes
        self.total_seconds = total_seconds
        self.socket_seconds = socket_seconds

    def secure(self, sock, host):
        return ssl.create_default_context().wrap_socket(sock, server_hostname=host, do_handshake_on_connect=False)

    def get(self, url, allow=None):
        """Read a page. Before each redirect, allow(url) can return a reason not to follow it."""
        target = parse(url)
        redirects = []
        started = time.monotonic()
        while True:
            page = self._once(target, started)
            page.redirects = redirects
            page.seconds = round(time.monotonic() - started, 3)
            location = page.headers.get("location")
            if page.error or page.status not in REDIRECTS or not location:
                return page
            if len(redirects) >= MAX_REDIRECTS:
                page.error = "too many redirects"
                return page
            try:
                following = parse(urllib.parse.urljoin(target.url, location))
            except ValueError:
                raise Blocked("the redirect is not a web address") from None
            reason = allow(following.url) if allow else ""
            if reason:
                page.stopped, page.next_url = reason, following.url
                return page
            redirects.append({"from": target.url, "status": page.status})
            target = following

    def _once(self, target, started):
        addresses = self.resolve(target.host, target.port)
        if not addresses:
            raise Blocked("no address was found for " + target.host)
        if not all(is_public(ip) for ip in addresses):
            raise Blocked(target.host + " points to a private or reserved address")
        page = Page(url=target.url)
        deadline = Deadline(self.total_seconds - (time.monotonic() - started))
        connection = http.client.HTTPConnection(target.host, target.port, timeout=self.socket_seconds)
        try:
            connection.sock = self._connect(target, addresses, deadline)
            connection.request("GET", target.path, headers={
                "Host": "[%s]" % target.host if ":" in target.host else target.host,
                "User-Agent": USER_AGENT, "Accept": "text/html,application/xhtml+xml,*/*;q=0.5",
                "Accept-Encoding": "gzip", "Connection": "close"})
            response = connection.getresponse()
            page.status = response.status
            for key, value in response.getheaders():
                page.headers[key.lower()] = value
            page.robots_headers = response.headers.get_all("X-Robots-Tag") or []
            body, page.truncated = self._read(response, page.headers.get("content-encoding", ""))
            page.size = len(body)
            page.text = body.decode(charset(page.headers.get("content-type", ""), body), "replace")
        except zlib.error:
            page.error = "could not read the compressed page"
        except ssl.SSLError as problem:
            page.error = certificate_message(problem)
        except socket.timeout:
            page.error = "timed out"
        except OSError:
            page.error = "could not connect"
        except (http.client.HTTPException, ValueError):
            page.error = "the server sent a reply that could not be read"
        finally:
            deadline.cancel()
            connection.close()
        if deadline.passed:
            page.error, page.text, page.size, page.truncated = "timed out", "", 0, False
        return page

    def _connect(self, target, addresses, deadline):
        problem = OSError("no address")
        for ip in addresses[:3]:
            if deadline.passed:
                raise socket.timeout()
            try:
                sock = self.dial(ip, target.port, min(self.socket_seconds, self.total_seconds))
                break
            except OSError as error:
                problem = error
        else:
            raise problem
        deadline.watch(sock)
        if target.scheme == "http":
            return sock
        try:
            sock = self.secure(sock, target.host)
            deadline.watch(sock)
            if isinstance(sock, ssl.SSLSocket):
                sock.do_handshake()
            return sock
        except Exception:
            sock.close()
            raise

    def _read(self, response, encoding):
        """Return the unpacked bytes, and whether any part of the page is missing."""
        unpack = zlib.decompressobj(16 + zlib.MAX_WBITS) if "gzip" in encoding.lower() else None
        body, received = bytearray(), 0
        while True:
            chunk = response.read1(16384)
            if not chunk:
                return bytes(body), bool(response.length or (unpack and received))
            received += len(chunk)
            room = self.max_bytes - len(body)
            body += unpack.decompress(chunk, room + 1) if unpack else chunk[:room + 1]
            if len(body) > self.max_bytes:
                return bytes(body[:self.max_bytes]), True
            if unpack and unpack.eof:
                return bytes(body), False  # Anything after the end of the compressed page is ignored.
            if received > self.max_bytes:
                return bytes(body), True


def certificate_message(problem):
    """Expired and wrong-name certificates are the site's problem. Others may be a problem on this computer."""
    code = problem.verify_code if isinstance(problem, ssl.SSLCertVerificationError) else 0
    return {10: EXPIRED, 62: WRONG_NAME}.get(code, UNCHECKED)


def charset(content_type, body):
    """Choose a safe text code from the header, then the start of the page, then UTF-8."""
    for source in (content_type, body[:2048].decode("latin-1")):
        found = re.search(r"charset\s{0,5}=\s{0,5}[\"']?([A-Za-z0-9_-]{1,30})", source, re.I)
        if found:
            try:
                name = codecs.lookup(found.group(1)).name
            except (LookupError, ValueError):
                continue
            if name in ("ascii", "iso8859-1"):
                return "cp1252"  # Browsers read both of these as Windows-1252.
            if name in CHARSETS:
                return name
    return "utf-8"
