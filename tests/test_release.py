import base64
from io import BytesIO
import json
import os
from pathlib import Path
import socket
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
from urllib.request import Request

from forum_backend.api.server import ForumRequestHandler, ForumServer
from forum_backend.config import load_config
from forum_backend.public_http import SameOriginRedirect, public_connect, _adapter_addresses
from forum_backend.services.sites import SiteRegistry


class ReleaseTests(unittest.TestCase):
    def request(self, server, headers, peer='127.0.0.1'):
        conn = Mock()
        conn.makefile.return_value = BytesIO(f'GET /api/sites HTTP/1.0\r\n{headers}\r\n\r\n'.encode())
        chunks = []
        conn.sendall.side_effect = chunks.append
        with patch.object(ForumRequestHandler, 'log_message'):
            ForumRequestHandler(conn, (peer, 0), server)
        return b''.join(chunks)

    def test_empty_install_and_first_forum_survive_restart(self):
        with tempfile.TemporaryDirectory() as root:
            default = SimpleNamespace(config=load_config(), base_url='', database_path=str(Path(root)/'forum.db'), environment='test')
            registry = SiteRegistry(default)
            try:
                self.assertEqual(registry.listing()['items'], [])
                record = registry.add({'url':'https://example.test/', 'name':'论坛', 'forums':{'1':'讨论'}})
            finally:
                registry.close()
            sites = Path(root) / 'sites'
            legacy = Path(root) / 'forum.db.sites'
            db = sites / record['id'] / 'forum.db'
            inode = db.stat().st_ino
            sites.rename(legacy)
            reopened = SiteRegistry(default)
            try:
                self.assertFalse(legacy.exists())
                self.assertEqual(db.stat().st_ino, inode)
                self.assertEqual(reopened.listing()['items'], [record])
            finally:
                reopened.close()

    def test_management_auth_and_host(self):
        credential = b'Basic ' + base64.b64encode(b'admin:test-only')
        sites = SimpleNamespace(listing=lambda: {'items':[]})
        server = SimpleNamespace(local_only=False, credential=credential, sites=sites)
        self.assertIn(b'401 Unauthorized', self.request(server, 'Host: reader'))
        self.assertIn(b'200 OK', self.request(server, 'Host: reader\r\nAuthorization: ' + credential.decode()))
        server.local_only, server.credential = True, None
        self.assertIn(b'403 Forbidden', self.request(server, 'Host: unrelated.example'))
        with patch.dict(os.environ, {'FORUM_PASSWORD':''}), self.assertRaisesRegex(ValueError, 'FORUM_PASSWORD'):
            ForumServer(('0.0.0.0', 0), ForumRequestHandler, '', '', Path('.'))

    def test_trusted_subnet_checks_source_and_host(self):
        from ipaddress import ip_network
        server = SimpleNamespace(trusted_subnet=ip_network('192.168.1.0/24'),
                                 server_address=('192.168.1.20', 8000),
                                 sites=SimpleNamespace(listing=lambda: {'items': []}))
        self.assertIn(b'200 OK', self.request(server, 'Host: 192.168.1.20:8000', '192.168.1.33'))
        self.assertIn(b'403 Forbidden', self.request(server, 'Host: 192.168.1.20:8000', '192.168.2.33'))
        self.assertIn(b'403 Forbidden', self.request(server, 'Host: another.example', '192.168.1.33'))

    def test_windows_fake_ip_uses_checked_adapter_addresses_only(self):
        def record(ip):
            return (socket.AF_INET, socket.SOCK_STREAM, 6, '', (ip, 443))

        self.addCleanup(_adapter_addresses.cache_clear)
        with patch('forum_backend.public_http.sys.platform', 'win32'), \
             patch('socket.getaddrinfo', return_value=[record('198.18.1.2')]) as resolve, \
             patch('forum_backend.public_http.subprocess.run') as lookup, \
             patch('socket.socket') as connect:
            for bad in (b'', b'198.18.0.1', b'8.8.8.8\n127.0.0.1', b'192.168.1.2', b'malformed'):
                lookup.return_value.stdout = bad
                with self.assertRaisesRegex(ValueError, '虚拟地址'):
                    public_connect(('forum.test', 443), 1)
            connect.assert_not_called()
            lookup.return_value.stdout = b'8.8.8.8\r\n'
            public_connect(('forum.test', 443), 1)
            connect.return_value.connect.assert_called_once_with(('8.8.8.8', 443))
            self.assertEqual(lookup.call_args.kwargs['env']['TANYUE_DNS_NAME'], 'forum.test')
            lookup.reset_mock()
            with self.assertRaises(ValueError):
                public_connect(('198.18.1.2', 443), 1)
            resolve.return_value.append(record('10.0.0.1'))
            with self.assertRaises(ValueError):
                public_connect(('mixed.test', 443), 1)
            lookup.assert_not_called()

    def test_private_destinations_and_cross_origin_redirects_are_rejected(self):
        with patch('socket.getaddrinfo', return_value=[(socket.AF_INET, socket.SOCK_STREAM, 6, '', ('127.0.0.1', 443))]), patch('socket.socket') as connect:
            with self.assertRaises(ValueError):
                public_connect(('forum.example', 443), 1)
            connect.assert_not_called()
        request = Request('https://example.test/a')
        request.add_unredirected_header('Cookie', 'test-only')
        with self.assertRaises(ValueError):
            SameOriginRedirect().redirect_request(request, None, 302, '', {}, 'https://other.example/b')
