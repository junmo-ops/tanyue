"""Fetch forum pages using public destinations, including after DNS resolution."""
from http.client import HTTPConnection, HTTPSConnection
from functools import lru_cache
from ipaddress import IPv4Address, ip_address, ip_network
import os
import socket
import subprocess
import sys
import threading
import time
from urllib.parse import urlsplit
from urllib.request import HTTPHandler, HTTPSHandler, HTTPRedirectHandler, ProxyHandler, build_opener


class ForumAddressError(ValueError):
    """A fixed, credential-free explanation suitable for the login check."""


_FAKE_IP_RANGE = ip_network('198.18.0.0/15')
_dns_lock = threading.Lock()
_WINDOWS_DNS = """
$ErrorActionPreference = 'Stop'
$dns = Get-NetAdapter -Physical | Where-Object Status -eq Up |
    Get-DnsClientServerAddress -AddressFamily IPv4 |
    Select-Object -ExpandProperty ServerAddresses -First 1
if ($dns) {
    Resolve-DnsName -Name $env:TANYUE_DNS_NAME -Server $dns -Type A -DnsOnly -NoHostsFile -QuickTimeout |
        Where-Object Type -eq A | Select-Object -ExpandProperty IPAddress
}
"""


@lru_cache(maxsize=64)
def _adapter_addresses(host, minute):
    # Only the physical adapter's configured resolver is used. Pass the name as
    # data, never as PowerShell code. Keep the original hostname for TLS and HTTP.
    try:
        result = subprocess.run(
            ['powershell.exe', '-NoProfile', '-NonInteractive', '-Command', _WINDOWS_DNS],
            env={**os.environ, 'TANYUE_DNS_NAME': host}, capture_output=True, check=True, timeout=10,
        )
        addresses = tuple(IPv4Address(line.strip()) for line in result.stdout.decode('ascii').splitlines())
        if addresses and all(ip.is_global and not ip.is_multicast for ip in addresses):
            return addresses
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    raise ForumAddressError('域名解析到了虚拟地址，实体网卡 DNS 也未返回可用的公网地址。请检查代理的 Fake-IP 设置。')


def public_connect(address, timeout, source_address=None):
    host, port = address
    candidates = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    if (sys.platform == 'win32' and candidates and not host.replace('.', '').isdigit()
            and all(ip_address(row[4][0]) in _FAKE_IP_RANGE for row in candidates)):
        # Serialize cache misses so concurrent crawl workers share one lookup.
        with _dns_lock:
            addresses = _adapter_addresses(host, int(time.monotonic() // 60))
        candidates = [(socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, '', (str(ip), port))
                      for ip in addresses]
    for _, _, _, _, endpoint in candidates:
        ip = ip_address(endpoint[0])
        if not ip.is_global or ip.is_multicast or getattr(ip, 'ipv4_mapped', None):
            raise ForumAddressError('论坛地址必须指向公共网络')
    error = OSError('未找到论坛地址')
    for family, kind, proto, _, endpoint in candidates:
        sock = socket.socket(family, kind, proto)
        try:
            sock.settimeout(timeout)
            if source_address:
                sock.bind(source_address)
            sock.connect(endpoint)
            return sock
        except OSError as exc:
            error = exc
            sock.close()
    raise error


class PublicHTTPHandler(HTTPHandler):
    def http_open(self, request):
        return self.do_open(connection_factory(HTTPConnection), request)


class PublicHTTPSHandler(HTTPSHandler):
    def https_open(self, request):
        return self.do_open(connection_factory(HTTPSConnection), request)


def connection_factory(cls):
    def create(*args, **kwargs):
        conn = cls(*args, **kwargs)
        conn._create_connection = public_connect
        return conn
    return create


class SameOriginRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        old, new = urlsplit(req.full_url), urlsplit(newurl)
        if (old.scheme, old.netloc.lower()) != (new.scheme, new.netloc.lower()):
            raise ForumAddressError('论坛重定向到其他地址，请使用最终安装地址')
        redirected = super().redirect_request(req, fp, code, msg, headers, newurl)
        if redirected and req.has_header('Cookie'):
            redirected.add_unredirected_header('Cookie', req.get_header('Cookie'))
        return redirected


def open_forum(request, timeout):
    url = urlsplit(request.full_url)
    if url.scheme not in ('http', 'https') or url.username is not None or not url.hostname:
        raise ValueError('无效的论坛地址')
    opener = build_opener(ProxyHandler({}), PublicHTTPHandler(), PublicHTTPSHandler(), SameOriginRedirect())
    return opener.open(request, timeout=timeout)
