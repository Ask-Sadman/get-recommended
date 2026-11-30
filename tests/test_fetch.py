import gzip
import http.server
import os
import socket
import ssl
import sys
import threading
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
from getrec import fetch  # noqa: E402

PUBLIC_IP = "93.184.215.14"


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        self.server.seen.append((self.path, dict(self.headers)))
        if self.path == "/ok":
            return self.reply(200, b"<h1>Hello</h1>", {"X-Robots-Tag": "noindex"})
        if self.path == "/missing":
            return self.reply(404, b"gone")
        if self.path == "/hop":
            return self.reply(302, b"", {"Location": "/ok"})
        if self.path == "/to-private":
            return self.reply(302, b"", {"Location": "http://internal.test/secret"})
        if self.path == "/to-file":
            return self.reply(302, b"", {"Location": "file:///etc/passwd"})
        if self.path == "/loop":
            return self.reply(302, b"", {"Location": "/loop"})
        if self.path == "/big":
            return self.reply(200, b"a" * 5000)
        if self.path == "/bomb":
            return self.reply(200, gzip.compress(b"a" * 2_000_000), {"Content-Encoding": "gzip"})
        if self.path == "/gzip":
            return self.reply(200, gzip.compress("café".encode()), {"Content-Encoding": "gzip"})
        if self.path == "/badgzip":
            return self.reply(200, b"not gzip at all", {"Content-Encoding": "gzip"})
        self.reply(200, b"other")

    def reply(self, status, body, headers=None):
        self.send_response(status)
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass


class AddressRules(unittest.TestCase):
    def test_private_and_special_addresses_are_not_public(self):
        for ip in ["127.0.0.1", "10.1.2.3", "172.16.0.1", "192.168.1.1", "169.254.169.254", "100.64.0.1",
                   "0.0.0.0", "224.0.0.1", "255.255.255.255", "192.0.2.5", "198.18.0.1", "::1", "::", "fc00::1",
                   "fe80::1", "ff02::1", "::ffff:127.0.0.1", "::ffff:93.184.215.14", "2002:7f00:1::",
                   "64:ff9b::7f00:1", "fec0::1", "192.0.0.192", "192.88.99.1", "100::1", "3fff::1", "5f00::1", "2001:0:1::1", "2001:db8::1", "fe80::1%lo0", "nonsense"]:
            with self.subTest(ip=ip):
                self.assertFalse(fetch.is_public(ip))

    def test_ordinary_internet_addresses_are_public(self):
        for ip in [PUBLIC_IP, "8.8.8.8", "2606:4700:4700::1111"]:
            with self.subTest(ip=ip):
                self.assertTrue(fetch.is_public(ip))


class UrlRules(unittest.TestCase):
    def test_unsafe_urls_are_refused(self):
        for url in ["file:///etc/passwd", "ftp://example.com/", "gopher://example.com/", "javascript:alert(1)",
                    "http://user:pass@example.com/", "http://example.com:22/", "http://example.com:99999/",
                    "http:///path", "", "http://exa mple.com/", "http://example.com/\r\nX-Bad: 1",
                    "http://[::1/", "http://example.com\\@internal.test/", "http://example.com/" + "a" * 3000]:
            with self.subTest(url=url):
                with self.assertRaises(fetch.Blocked):
                    fetch.parse(url)

    def test_fragment_is_dropped_and_empty_path_becomes_slash(self):
        self.assertEqual(fetch.parse("https://Example.com#top").url, "https://example.com/")

    def test_a_dot_after_the_name_is_the_same_site(self):
        self.assertEqual(fetch.parse("https://Example.com./a").url, "https://example.com/a")

    def test_spaces_and_accents_in_the_path_are_encoded(self):
        self.assertEqual(fetch.parse("https://example.com/café menu?q=a b").url,
                         "https://example.com/caf%C3%A9%20menu?q=a%20b")


class Fetching(unittest.TestCase):
    def setUp(self):
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.seen = []
        threading.Thread(target=self.server.serve_forever, args=(0.02,), daemon=True).start()
        self.dialled = []
        self.names = {"example.com": [PUBLIC_IP], "internal.test": ["10.0.0.5"],
                      "mixed.test": [PUBLIC_IP, "127.0.0.1"], "empty.test": []}

        def dial(ip, port, timeout):
            self.dialled.append((ip, port))
            return socket.create_connection(("127.0.0.1", self.server.server_port), timeout)

        self.client = fetch.Client(resolve=lambda host, port: self.names[host], dial=dial, max_bytes=1000)

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()

    def test_reads_a_page(self):
        page = self.client.get("http://example.com/ok")
        self.assertEqual((page.status, page.text, page.headers["x-robots-tag"], page.error),
                         (200, "<h1>Hello</h1>", "noindex", ""))

    def test_the_size_after_unpacking_is_recorded(self):
        self.assertEqual(self.client.get("http://example.com/gzip").size, 5)

    def test_connects_to_the_checked_address_and_keeps_the_host_name(self):
        self.client.get("http://example.com/ok")
        self.assertEqual(self.dialled, [(PUBLIC_IP, 80)])
        self.assertEqual(self.server.seen[0][1]["Host"], "example.com")

    def test_sends_no_cookies_or_logins(self):
        self.client.get("http://example.com/ok")
        sent = {key.lower() for key in self.server.seen[0][1]}
        self.assertFalse(sent & {"cookie", "authorization", "referer"})

    def test_an_error_page_is_a_result_not_a_crash(self):
        self.assertEqual(self.client.get("http://example.com/missing").status, 404)

    def test_follows_a_safe_redirect_and_records_it(self):
        page = self.client.get("http://example.com/hop")
        self.assertEqual(page.url, "http://example.com/ok")
        self.assertEqual(page.redirects, [{"from": "http://example.com/hop", "status": 302}])

    def test_each_redirect_is_checked_before_it_is_asked_for(self):
        asked = []

        def allow(url):
            asked.append(url)
            return "robots.txt"
        page = self.client.get("http://example.com/hop", allow)
        self.assertEqual((page.stopped, page.next_url, page.status), ("robots.txt", "http://example.com/ok", 302))
        self.assertEqual(asked, ["http://example.com/ok"])
        self.assertEqual([path for path, _ in self.server.seen], ["/hop"])

    def test_an_allowed_redirect_is_followed(self):
        self.assertEqual(self.client.get("http://example.com/hop", lambda url: "").status, 200)

    def test_private_hosts_are_never_dialled(self):
        for url in ["http://internal.test/", "http://mixed.test/", "http://empty.test/"]:
            with self.subTest(url=url):
                with self.assertRaises(fetch.Blocked):
                    self.client.get(url)
        self.assertEqual(self.dialled, [])

    def test_a_redirect_cannot_reach_a_private_host_or_file(self):
        for path in ["/to-private", "/to-file"]:
            with self.subTest(path=path):
                self.dialled.clear()
                with self.assertRaises(fetch.Blocked):
                    self.client.get("http://example.com" + path)
                self.assertEqual(len(self.dialled), 1)

    def test_endless_redirects_stop(self):
        page = self.client.get("http://example.com/loop")
        self.assertEqual(page.error, "too many redirects")
        self.assertEqual(len(self.dialled), fetch.MAX_REDIRECTS + 1)

    def test_large_pages_are_cut_and_marked(self):
        page = self.client.get("http://example.com/big")
        self.assertEqual((len(page.text), page.truncated), (1000, True))

    def test_a_compressed_bomb_stops_at_the_same_limit(self):
        page = self.client.get("http://example.com/bomb")
        self.assertEqual((len(page.text), page.truncated), (1000, True))

    def test_normal_compression_is_read(self):
        self.assertEqual(self.client.get("http://example.com/gzip").text, "café")

    def test_broken_compression_is_reported(self):
        self.assertEqual(self.client.get("http://example.com/badgzip").error, "could not read the compressed page")

    def test_slow_services_can_be_given_more_time(self):
        given = []

        def refuse(ip, port, timeout):
            given.append(timeout)
            raise ConnectionRefusedError("refused")
        fetch.Client(resolve=lambda h, p: [PUBLIC_IP], dial=refuse, socket_seconds=90, total_seconds=200).get("http://example.com/")
        self.assertEqual(given, [90])

    def test_a_failed_connection_is_reported(self):
        def refuse(ip, port, timeout):
            raise ConnectionRefusedError("refused")
        page = fetch.Client(resolve=lambda h, p: [PUBLIC_IP], dial=refuse).get("http://example.com/")
        self.assertEqual((page.status, page.error), (0, "could not connect"))


class RawServer:
    """Sends exact bytes, so a test can act like a broken or hostile server."""

    def __init__(self, case, *parts, repeat=None, pause=0.02):
        self.parts, self.repeat, self.pause, self.seen = parts, repeat, pause, b""
        self.listener = socket.create_server(("127.0.0.1", 0))
        self.stop = threading.Event()
        threading.Thread(target=self.serve, daemon=True).start()
        case.addCleanup(self.listener.close)
        case.addCleanup(self.stop.set)

    def serve(self):
        try:
            connection, _ = self.listener.accept()
            with connection:
                self.seen = connection.recv(65536)
                for part in self.parts:
                    connection.sendall(part)
                while self.repeat and not self.stop.wait(self.pause):
                    connection.sendall(self.repeat)
        except OSError:
            pass

    def client(self, **options):
        port = self.listener.getsockname()[1]
        return fetch.Client(resolve=lambda h, p: [PUBLIC_IP],
                            dial=lambda ip, p, timeout: socket.create_connection(("127.0.0.1", port), timeout), **options)


HEAD = b"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\n"


class HostileServers(unittest.TestCase):
    def test_one_time_limit_covers_every_way_to_be_slow(self):
        cases = {
            "status line": RawServer(self, repeat=b"H"),
            "100 Continue forever": RawServer(self, repeat=b"HTTP/1.1 100 Continue\r\n\r\n"),
            "slow headers": RawServer(self, b"HTTP/1.1 200 OK\r\nX-A: ", repeat=b"a"),
            "slow body": RawServer(self, HEAD + b"\r\n", repeat=b"a"),
            "chunk endings forever": RawServer(self, HEAD + b"Transfer-Encoding: chunked\r\n\r\n1\r\na\r\n0\r\n", repeat=b"X-A: b\r\n"),
        }
        for name, server in cases.items():
            with self.subTest(name=name):
                started = time.monotonic()
                page = server.client(total_seconds=0.6).get("http://example.com/")
                self.assertLess(time.monotonic() - started, 2)
                self.assertEqual((page.error, page.text), ("timed out", ""))

    def test_the_time_limit_covers_the_secure_handshake(self):
        server = RawServer(self, repeat=b"\x16")
        started = time.monotonic()
        self.assertTrue(server.client(total_seconds=0.6).get("https://example.com/").error)
        self.assertLess(time.monotonic() - started, 2)

    def test_junk_after_a_compressed_page_is_not_collected(self):
        body = gzip.compress(b"hello") + b"\0" * 30_000_000
        server = RawServer(self, HEAD + b"Content-Encoding: gzip\r\n\r\n", body)
        started = time.monotonic()
        page = server.client().get("http://example.com/")
        self.assertEqual(page.text, "hello")
        self.assertLess(time.monotonic() - started, 1)

    def test_compressed_bytes_have_a_limit_too(self):
        # Empty gzip blocks take up space but unpack to nothing.
        start = gzip.compress(b"")[:10]
        server = RawServer(self, HEAD + b"Content-Encoding: gzip\r\n\r\n" + start, repeat=b"\0\0\0\xff\xff" * 4000, pause=0)
        page = server.client(max_bytes=200_000).get("http://example.com/")
        self.assertTrue(page.truncated)

    def test_pages_that_stop_early_are_marked_as_cut_short(self):
        packed = gzip.compress(b"hello " * 500)
        for name, reply in {"length": HEAD + b"Content-Length: 500\r\n\r\n<p>half",
                            "gzip": HEAD + b"Content-Encoding: gzip\r\n\r\n" + packed[:-12]}.items():
            with self.subTest(name=name):
                self.assertTrue(RawServer(self, reply).client().get("http://example.com/").truncated)

    def test_slow_or_odd_text_codes_are_never_used(self):
        for name in (b"idna", b"punycode", b"utf-7", b"unicode_escape", b"nonsense", b"zlib"):
            with self.subTest(name=name):
                reply = b"HTTP/1.1 200 OK\r\nContent-Type: text/html; charset=" + name + b"\r\n\r\n\xc3\xa9-a"
                self.assertEqual(RawServer(self, reply).client().get("http://example.com/").text, "\u00e9-a")

    def test_common_older_text_codes_are_read(self):
        reply = b"HTTP/1.1 200 OK\r\nContent-Type: text/html; charset=\"Windows-1252\"\r\n\r\n\x93hi\x94"
        self.assertEqual(RawServer(self, reply).client().get("http://example.com/").text, "\u201chi\u201d")

    def test_the_page_can_name_its_text_code(self):
        reply = HEAD + b"\r\n<meta charset=windows-1252>\x93hi\x94"
        self.assertIn("\u201chi\u201d", RawServer(self, reply).client().get("http://example.com/").text)

    def test_each_search_rule_header_is_kept_apart(self):
        reply = HEAD + b"X-Robots-Tag: otherbot: noindex\r\nX-Robots-Tag: nosnippet\r\n\r\n"
        self.assertEqual(RawServer(self, reply).client().get("http://example.com/").robots_headers, ["otherbot: noindex", "nosnippet"])


class SecureSites(unittest.TestCase):
    def test_the_host_name_is_sent_without_a_port(self):
        server = RawServer(self, HEAD + b"\r\nok")
        client = server.client()
        client.secure = lambda sock, host: sock
        self.assertEqual(client.get("https://example.com/").text, "ok")
        self.assertIn(b"\r\nHost: example.com\r\n", server.seen)
        self.assertEqual(server.seen.lower().count(b"\r\nhost:"), 1)

    def test_certificate_problems_are_told_apart(self):
        for code, message in ((10, fetch.EXPIRED), (62, fetch.WRONG_NAME), (20, fetch.UNCHECKED), (18, fetch.UNCHECKED)):
            with self.subTest(code=code):
                problem = ssl.SSLCertVerificationError()
                problem.verify_code = code
                self.assertEqual(fetch.certificate_message(problem), message)
        self.assertEqual(fetch.certificate_message(ssl.SSLError()), fetch.UNCHECKED)


if __name__ == "__main__":
    unittest.main()
