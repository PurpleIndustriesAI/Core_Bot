"""The vision relay as a running loopback server: who may talk to it and where its upstream traffic can go.

A stub upstream runs in the same process. Nothing leaves this computer.
"""
import http.client
import json
import os
import threading
import unittest
from unittest import mock
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from test_basalt_vision_relay import load_relay

CHAT = json.dumps({'model': 'qwen-ocr', 'messages': [{'role': 'user', 'content': 'hi'}]}).encode()
JSON_HEADERS = {'Content-Type': 'application/json'}


class StubUpstream(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'
    seen = []

    def _answer(self, status, body, extra=()):
        self.send_response(status)
        for key, value in extra:
            self.send_header(key, value)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        StubUpstream.seen.append(self.path)
        if self.path.endswith('/redirect/models'):
            return self._answer(307, b'{}', [('Location', 'http://127.0.0.2:9/stolen')])
        self._answer(200, json.dumps({'data': [{'id': 'qwen'}]}).encode())

    def do_POST(self):
        StubUpstream.seen.append(self.path)
        self.rfile.read(int(self.headers.get('Content-Length') or 0))
        if self.path.startswith('/redirect/'):
            return self._answer(307, b'{}', [('Location', 'http://127.0.0.2:9/stolen')])
        self._answer(200, json.dumps({'choices': [{'message': {'content': 'ok'}}]}).encode())

    def log_message(self, *_):
        pass


class RelayServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.relay = load_relay()
        cls.upstream = ThreadingHTTPServer(('127.0.0.1', 0), StubUpstream)
        cls.server = ThreadingHTTPServer(('127.0.0.1', 0), cls.relay.Handler)
        for server in (cls.upstream, cls.server):
            threading.Thread(target=server.serve_forever, daemon=True).start()
        cls.port = cls.server.server_address[1]
        cls.relay.STATE['upstream'] = f'http://127.0.0.1:{cls.upstream.server_address[1]}'

    @classmethod
    def tearDownClass(cls):
        for server in (cls.upstream, cls.server):
            server.shutdown()
            server.server_close()

    def ask(self, method, path, body=None, headers=None, host=None):
        connection = http.client.HTTPConnection('127.0.0.1', self.port, timeout=20)
        connection.putrequest(method, path, skip_host=True)
        connection.putheader('Host', f'127.0.0.1:{self.port}' if host is None else host)
        for key, value in (headers or {}).items():
            connection.putheader(key, value)
        if body is not None:
            connection.putheader('Content-Length', str(len(body)))
        connection.endheaders(body)
        response = connection.getresponse()
        data = response.read()
        connection.close()
        return response.status, data

    def test_a_normal_local_request_is_served(self):
        self.assertEqual(self.ask('GET', '/v1/models')[0], 200)
        self.assertEqual(self.ask('POST', '/v1/chat/completions', CHAT, JSON_HEADERS)[0], 200)
        self.assertEqual(self.ask('GET', '/v1/models', host=f'localhost:{self.port}')[0], 200)

    def test_a_foreign_host_header_is_refused_before_anything_is_forwarded(self):
        before = len(StubUpstream.seen)
        for host in ('attacker.example', f'attacker.example:{self.port}', f'127.0.0.1.attacker.example:{self.port}', ''):
            self.assertEqual(self.ask('GET', '/v1/models', host=host)[0], 403, host)
            self.assertEqual(self.ask('POST', '/v1/chat/completions', CHAT, JSON_HEADERS, host=host)[0], 403, host)
        self.assertEqual(len(StubUpstream.seen), before)

    def test_a_request_sent_by_a_web_page_is_refused(self):
        before = len(StubUpstream.seen)
        page = {'Origin': 'https://attacker.example'}
        self.assertEqual(self.ask('GET', '/v1/models', headers=page)[0], 403)
        self.assertEqual(self.ask('POST', '/v1/chat/completions', CHAT, {**JSON_HEADERS, **page})[0], 403)
        self.assertEqual(len(StubUpstream.seen), before)

    def test_a_post_that_is_not_json_is_refused(self):
        for headers in ({}, {'Content-Type': 'text/plain'}, {'Content-Type': 'application/x-www-form-urlencoded'}):
            self.assertEqual(self.ask('POST', '/v1/chat/completions', CHAT, headers)[0], 415, headers)
        self.assertEqual(self.ask('POST', '/v1/chat/completions', CHAT, {'Content-Type': 'Application/JSON; charset=utf-8'})[0], 200)

    def test_a_garbled_content_length_is_a_clean_400(self):
        connection = http.client.HTTPConnection('127.0.0.1', self.port, timeout=20)
        connection.putrequest('POST', '/v1/chat/completions')
        connection.putheader('Content-Type', 'application/json')
        connection.putheader('Content-Length', 'banana')
        connection.endheaders()
        self.assertEqual(connection.getresponse().status, 400)
        connection.close()

    def test_an_upstream_redirect_is_not_followed_and_not_passed_on(self):
        original = self.relay.STATE['upstream']
        self.relay.STATE['upstream'] = original + '/redirect'
        try:
            before = len(StubUpstream.seen)
            status, body = self.ask('POST', '/v1/chat/completions', CHAT, {**JSON_HEADERS, 'Authorization': 'Bearer test'})
            self.assertEqual(status, 502, body)
            self.assertEqual(StubUpstream.seen[before:], ['/redirect/chat/completions'], 'the Location target must not be requested')
            self.assertEqual(self.ask('GET', '/v1/models')[0], 502)
        finally:
            self.relay.STATE['upstream'] = original

    def test_ambient_proxy_settings_are_ignored(self):
        # With a proxy in the environment, a relay built with the default opener would send this to port 9 and fail.
        with mock.patch.dict(os.environ, {'http_proxy': 'http://127.0.0.1:9', 'HTTP_PROXY': 'http://127.0.0.1:9'}):
            fresh = load_relay()
        url = f'http://127.0.0.1:{self.upstream.server_address[1]}/models'
        with fresh.OPENER.open(url, timeout=10) as response:
            self.assertEqual(response.status, 200)

    def test_the_upstream_must_be_a_plain_http_address(self):
        for bad in ('file:///C:/Windows/win.ini', 'ftp://127.0.0.1/', 'javascript:1', '', 'http://', '127.0.0.1:8080'):
            with self.assertRaises(ValueError, msg=bad):
                self.relay.validate_upstream(bad)
        self.assertEqual(self.relay.validate_upstream('http://127.0.0.1:48767/v1/'), 'http://127.0.0.1:48767/v1')

    def test_the_decoded_image_size_is_capped_before_opencv_allocates(self):
        self.assertLessEqual(int(self.relay.os.environ['OPENCV_IO_MAX_IMAGE_PIXELS']), self.relay.IMAGE_MAX_PIXELS)
        import struct, zlib
        def chunk(kind, data):
            return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data))
        # a valid header that claims 30000 x 30000 pixels (900 million), with almost no data behind it
        bomb = b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', 30000, 30000, 8, 2, 0, 0, 0)) \
            + chunk(b'IDAT', zlib.compress(b'\x00' * 64)) + chunk(b'IEND', b'')
        with self.assertRaises(RuntimeError):
            self.relay.opencv_facts(bomb)


if __name__ == '__main__':
    unittest.main()
