"""Bounded, independent retrieval of public evidence cited by CedarLocate."""

import hashlib
import http.client
import ipaddress
import socket
import ssl
from dataclasses import dataclass
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit

import pymupdf

MAX_BYTES = 3_000_000
MAX_PAGES = 8
MAX_CHECKS = 3
TIMEOUT = 3
TLS = ssl.create_default_context()


@dataclass(frozen=True)
class PublicPage:
    sections: tuple[str, ...]
    official_links: tuple[tuple[str, str], ...] = ()
    content_sha256: str = ""


class PageText(HTMLParser):
    boundaries = {"section", "article", "main", "header", "footer", "aside", "nav", "hr", "tr"}

    def __init__(self, url):
        super().__init__()
        self.url = url
        self.sections = []
        self.official_links = []
        self.text = []
        self.pending_links = []
        self.link = None
        self.hidden = None

    def split(self):
        if self.text:
            text = " ".join(self.text)
            self.sections.append(text)
            self.official_links.extend((text, url) for url in self.pending_links)
            self.text.clear()
            self.pending_links.clear()

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style", "template", "noscript"}:
            self.hidden = tag
        if self.hidden:
            return
        if tag in self.boundaries:
            self.split()
        if tag == "a":
            href = dict(attrs).get("href")
            self.link = (urljoin(self.url, href), []) if href else None

    def handle_data(self, data):
        if not self.hidden and data.strip():
            self.text.append(data.strip())
            if self.link:
                self.link[1].append(data.strip())

    def handle_endtag(self, tag):
        if tag == self.hidden:
            self.hidden = None
        if self.hidden:
            return
        if tag == "a" and self.link:
            url, label = self.link
            if " ".join(label).casefold().strip(" :") in {"official website", "company website", "business website"}:
                self.pending_links.append(url)
            self.link = None
        if tag in self.boundaries:
            self.split()


def decode_page(url, media_type, payload):
    digest = hashlib.sha256(payload).hexdigest()
    if media_type == "application/pdf" and payload.startswith(b"%PDF-"):
        with pymupdf.open(stream=payload, filetype="pdf") as pdf:
            sections = tuple(page.get_text(sort=True) for page in pdf.pages(0, min(len(pdf), MAX_PAGES)))
        return PublicPage(sections, content_sha256=digest)
    if media_type in {"text/html", "application/xhtml+xml"}:
        parser = PageText(url)
        parser.feed(payload.decode("utf-8", errors="replace"))
        parser.close()
        parser.split()
        return PublicPage(tuple(parser.sections), tuple(parser.official_links), digest)
    return None


def fetch_public_page(url):
    """Connect to a checked public IP and verify TLS for the original host."""
    parsed = urlsplit(url)
    host = parsed.hostname
    if parsed.scheme != "https" or not host or parsed.username or parsed.password or parsed.port not in {None, 443}:
        return None
    conn = http.client.HTTPSConnection(host, timeout=TIMEOUT, context=TLS)
    try:
        addresses = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
        resolved = [ipaddress.ip_address(entry[4][0]) for entry in addresses]
        if not resolved or any(not ip.is_global or ip.is_multicast or ip.is_reserved for ip in resolved):
            return None
        # Open the socket ourselves so DNS cannot change between validation and connection.
        with socket.create_connection((str(resolved[0]), 443), timeout=TIMEOUT) as sock:
            conn.sock = TLS.wrap_socket(sock, server_hostname=host)
            conn.request("GET", parsed.path + ("?" + parsed.query if parsed.query else ""), headers={
                "Accept": "text/html,application/pdf", "User-Agent": "CedarPayEvidence/1.0", "Connection": "close",
            })
            with conn.getresponse() as response:
                # Redirected pages need their own search citation. Never contact the redirect destination here.
                if response.status != 200:
                    return None
                payload = response.read(MAX_BYTES + 1)
                if len(payload) > MAX_BYTES:
                    return None
                return decode_page(url, response.headers.get_content_type(), payload)
    except (OSError, ValueError, http.client.HTTPException, RuntimeError):
        return None
    finally:
        conn.close()
