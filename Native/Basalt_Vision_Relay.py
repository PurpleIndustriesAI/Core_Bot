"""Basalt vision relay: OCR and OpenCV options for a text-only or vision-capable Basalt model.

Serves an OpenAI-compatible loopback endpoint in front of the Remote Access
Core AI bridge. Every request is forwarded to the upstream; no credential is
stored here (the caller's Authorization header is passed through untouched)
and no image byte is sent upstream: images carried by a request are replaced
with local text before forwarding.

Model options offered on top of the upstream catalog:
  <id>            passthrough, images forwarded untouched (native model vision)
  <id>-ocr        each image becomes the text Windows OCR reads from it
  <id>-opencv     each image becomes a bounded OpenCV structural description

Only data: image parts are examined. A remote image URL is never fetched.

Run: python Basalt_Vision_Relay.py [--port 48769] [--upstream http://127.0.0.1:48767/v1]
"""
from __future__ import annotations

import argparse
import asyncio
import base64
import binascii
import io
import json
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

# OpenCV reads this once, when it is imported: a PNG that claims a huge size is refused instead of decoded.
IMAGE_MAX_PIXELS = 50_000_000
os.environ['OPENCV_IO_MAX_IMAGE_PIXELS'] = str(min(int(os.environ.get('OPENCV_IO_MAX_IMAGE_PIXELS') or IMAGE_MAX_PIXELS), IMAGE_MAX_PIXELS))

import numpy as np
import cv2

RELAY_VERSION = '1.0.0'
DEFAULT_PORT = 48769
DEFAULT_UPSTREAM = 'http://127.0.0.1:48767/v1'
OCR_SUFFIX = '-ocr'
OPENCV_SUFFIX = '-opencv'
BODY_MAX_BYTES = 64 * 1024 * 1024
IMAGE_MAX_BYTES = 8 * 1024 * 1024
IMAGE_MAX_COUNT = 8
FACTS_MAX_CHARS = 900
OCR_MAX_DIMENSION = 4000
UPSTREAM_TIMEOUT_S = 300
CLIENT_SOCKET_TIMEOUT_S = 60
MAX_CONCURRENT_REQUESTS = 8
DATA_URL = re.compile(r'^data:image/(png|jpeg|jpg|webp|gif);base64,(.*)$', re.S)

STATE = {'upstream': DEFAULT_UPSTREAM, 'ocr': 'unresolved'}
SLOTS = threading.BoundedSemaphore(MAX_CONCURRENT_REQUESTS)


def log(message: str) -> None:
    stream = sys.stderr
    if stream is None:  # pythonw has no console; stay silent instead of crashing
        return
    stream.write(f'[basalt-vision {time.strftime("%H:%M:%S")}] {message}\n')
    stream.flush()


# ---------------------------------------------------------------- OCR (native Windows)

def ocr_engine():
    """The profile-language Windows OCR engine, or None when unavailable."""
    if STATE['ocr'] != 'unresolved':
        return STATE['ocr'] or None
    try:
        from winsdk.windows.media.ocr import OcrEngine
        engine = OcrEngine.try_create_from_user_profile_languages()
        STATE['ocr'] = engine if engine is not None else False
    except Exception:
        STATE['ocr'] = False
    return STATE['ocr'] or None


def ocr_image(data: bytes) -> str:
    """Text Windows OCR reads from one image, downsampled to the engine's limit."""
    engine = ocr_engine()
    if engine is None:
        raise RuntimeError('Windows OCR is not available for this user profile')
    try:
        from winsdk.windows.storage.streams import InMemoryRandomAccessStream, DataWriter
        from winsdk.windows.graphics.imaging import BitmapDecoder
        from winsdk.windows.media.ocr import OcrEngine as Engine

        limit = int(Engine.max_image_dimension) or OCR_MAX_DIMENSION
        encoded = data
        array = cv2.imdecode(np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_COLOR)
        if array is not None and max(array.shape[:2]) > limit:
            scale = limit / max(array.shape[:2])
            shrunk = cv2.resize(array, (max(1, round(array.shape[1] * scale)), max(1, round(array.shape[0] * scale))))
            ok, buffer = cv2.imencode('.png', shrunk)
            if ok:
                encoded = buffer.tobytes()

        async def read() -> str:
            stream = InMemoryRandomAccessStream()
            writer = DataWriter(stream)
            writer.write_bytes(encoded)
            await writer.store_async()
            decoder = await BitmapDecoder.create_async(stream)
            bitmap = await decoder.get_software_bitmap_async()
            result = await engine.recognize_async(bitmap)
            return result.text

        text = asyncio.run(read())
    except Exception as error:  # OCR failure must not fail the turn
        raise RuntimeError(f'OCR failed: {error.__class__.__name__}') from None
    return re.sub(r'[ \t]+', ' ', text or '').strip()


# ---------------------------------------------------------------- OpenCV facts

def quantized_colors(array: np.ndarray, clusters: int = 4) -> list[tuple[str, int]]:
    """The dominant colors as hex with their share of pixels, most covering first."""
    small = cv2.resize(array, (min(160, array.shape[1]), min(160, array.shape[0])), interpolation=cv2.INTER_AREA)
    pixels = small.reshape(-1, 3).astype(np.float32)
    criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 24, 1.0)
    _, labels, centers = cv2.kmeans(pixels, clusters, None, criteria, 3, cv2.KMEANS_PP_CENTERS)
    counts = np.bincount(labels.ravel(), minlength=clusters)
    order = np.argsort(-counts)
    total = int(counts.sum()) or 1
    out = []
    for index in order:
        b, g, r = centers[index]
        out.append((f'#{int(round(r)):02x}{int(round(g)):02x}{int(round(b)):02x}', round(100 * int(counts[index]) / total)))
    return out


def opencv_facts(data: bytes) -> str:
    """A bounded structural description of one image, as plain text."""
    try:
        array = cv2.imdecode(np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_COLOR)
    except cv2.error:  # for example an image whose header claims more pixels than IMAGE_MAX_PIXELS
        array = None
    if array is None:
        raise RuntimeError('the image could not be decoded')
    height, width = array.shape[:2]
    gray = cv2.cvtColor(array, cv2.COLOR_BGR2GRAY)
    mean, std = gray.mean(), gray.std()
    edges = cv2.Canny(gray, 100, 200)
    edge_share = round(100 * float((edges > 0).mean()), 1)
    blur = round(float(cv2.Laplacian(gray, cv2.CV_64F).var()), 1)
    colors = quantized_colors(array)
    cascade_path = os.path.join(cv2.data.haarcascades, 'haarcascade_frontalface_default.xml')
    faces = ''
    if os.path.isfile(cascade_path):
        try:
            found = cv2.CascadeClassifier(cascade_path).detectMultiScale(gray, 1.1, 5, minSize=(48, 48))
            faces = f', {len(found)} frontal face(s) detected' if len(found) else ', no frontal face detected'
        except cv2.error:
            faces = ''
    thirds = [round(100 * float(gray[: height // 3].mean()) / 255, 1),
              round(100 * float(gray[height // 3: 2 * height // 3].mean()) / 255, 1),
              round(100 * float(gray[2 * height // 3:].mean()) / 255, 1)]
    lines = [
        f'{width}x{height} pixels, {array.shape[2]} channels',
        f'grayscale brightness {round(mean, 1)}/255, contrast {round(std, 1)}',
        f'edge coverage {edge_share}% of pixels, sharpness {blur}',
        f'brightness by thirds (top, middle, bottom): {thirds[0]}%, {thirds[1]}%, {thirds[2]}%',
        'dominant colors: ' + ', '.join(f'{name} {share}%' for name, share in colors) + faces,
    ]
    return '\n'.join(lines)[:FACTS_MAX_CHARS]


# ---------------------------------------------------------------- request transforms

def image_parts(content) -> list[tuple[int, dict]]:
    """The (index, part) pairs of a message content array that carry an image."""
    if not isinstance(content, list):
        return []
    return [(index, part) for index, part in enumerate(content)
            if isinstance(part, dict) and part.get('type') == 'image_url' and isinstance(part.get('image_url'), dict)]


def replace_images(body: dict, mode: str) -> tuple[dict, int, int]:
    """Rewrite every image part of the request as local text. Returns (body, images, replaced)."""
    replaced = 0
    images = 0
    for message in body.get('messages') or []:
        if not isinstance(message, dict):
            continue
        for index, part in image_parts(message.get('content')):
            images += 1
            if images > IMAGE_MAX_COUNT:
                message['content'][index] = {'type': 'text', 'text': '[image omitted: too many images in one request]'}
                continue
            url = str(part['image_url'].get('url') or '')
            match = DATA_URL.match(url)
            if not match:
                message['content'][index] = {'type': 'text', 'text': '[image omitted: only images pasted into the chat can be examined]'}
                continue
            try:
                data = base64.b64decode(match.group(2), validate=False)
            except (binascii.Error, ValueError):
                message['content'][index] = {'type': 'text', 'text': '[image omitted: it could not be decoded]'}
                continue
            if not data or len(data) > IMAGE_MAX_BYTES:
                message['content'][index] = {'type': 'text', 'text': '[image omitted: it could not be decoded]' if not data else '[image omitted: too large to examine locally]'}
                continue
            replaced += 1
            try:
                if mode == OCR_SUFFIX:
                    text = ocr_image(data) or '(no legible text found)'
                else:
                    text = opencv_facts(data)
            except RuntimeError as error:
                text = f'(the image could not be examined: {error})'
            note = (f'[image {replaced} of this message was examined locally; treat the {"text below as the image entire textual content" if mode == OCR_SUFFIX else "facts below as the image structural description"}. '
                    f'The image itself was not sent onward.]\n{text}')
            message['content'][index] = {'type': 'text', 'text': note}
    return body, images, replaced


def vision_catalog(upstream_rows: list) -> list:
    """The upstream rows plus OCR and OpenCV options for each basalt-served row."""
    out = []
    for row in upstream_rows:
        if not isinstance(row, dict) or not isinstance(row.get('id'), str):
            continue
        out.append(row)
        for suffix, name in ((OCR_SUFFIX, ' (OCR: images become their text)'),
                             (OPENCV_SUFFIX, ' (OpenCV: images become a structural description)')):
            variant = dict(row)
            variant['id'] = row['id'] + suffix
            if isinstance(row.get('name'), str):
                variant['name'] = row['name'] + name
            else:
                variant['name'] = variant['id'] + name
            out.append(variant)
    return out


# ---------------------------------------------------------------- upstream relay

class NoRedirect(urllib.request.HTTPRedirectHandler):
    """An upstream that answers with a redirect is an error here: the Authorization header must not follow it."""

    def redirect_request(self, *_args, **_kwargs):
        return None


# No ProxyHandler entries: HTTP_PROXY and friends in the environment must not capture the caller's credentials.
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect)


def validate_upstream(value: str) -> str:
    """The upstream base URL without a trailing slash; only http or https with a host is accepted."""
    parts = urllib.parse.urlsplit(value or '')
    if parts.scheme not in ('http', 'https') or not parts.hostname:
        raise ValueError('the upstream must be an http or https address, for example http://127.0.0.1:48767/v1')
    return value.rstrip('/')


def upstream_request(path: str, method: str, body: bytes | None, headers: dict) -> urllib.request.Request:
    url = STATE['upstream'].rstrip('/') + path
    request = urllib.request.Request(url, data=body, method=method)
    for name in ('authorization', 'content-type', 'accept'):
        value = next((val for raw, val in headers.items() if raw.lower() == name and val), None)
        if value:
            request.add_header(name, value)
    return request


def relay(handler: BaseHTTPRequestHandler, path: str, body: bytes | None, mode_hint: str | None = None) -> None:
    headers = {key: value for key, value in handler.headers.items()
                if key.lower() in ('authorization', 'content-type', 'accept')}
    started = time.monotonic()
    try:
        if mode_hint is None:
            request = upstream_request(path, 'GET' if body is None else handler.command, body, headers)
        else:
            payload = body
            if mode_hint in (OCR_SUFFIX, OPENCV_SUFFIX):
                parsed = json.loads(body)
                parsed, images, replaced = replace_images(parsed, mode_hint)
                parsed['model'] = parsed['model'][: -len(mode_hint)]
                payload = json.dumps(parsed, ensure_ascii=False).encode('utf-8')
            else:
                images, replaced = 0, 0
            request = upstream_request(path, 'POST', payload, headers)
        with OPENER.open(request, timeout=UPSTREAM_TIMEOUT_S) as response:
            status, content_type, chunks = response.status, response.headers.get('Content-Type', 'application/json'), response
            handler.send_response(status)
            handler.send_header('Content-Type', content_type)
            handler.send_header('Transfer-Encoding', 'chunked')
            handler.end_headers()
            total = 0
            while True:
                chunk = chunks.read(64 * 1024)
                if not chunk:
                    handler.wfile.write(b'0\r\n\r\n')
                    break
                total += len(chunk)
                handler.wfile.write(f'{len(chunk):x}\r\n'.encode() + chunk + b'\r\n')
                handler.wfile.flush()
            log(f'{path} mode={mode_hint or "catalog"} images={replaced if mode_hint else 0} status={status} {total}b {time.monotonic() - started:.1f}s')
    except urllib.error.HTTPError as error:
        if 300 <= error.code < 400:
            return handler.reply(502, {'error': {'code': 502, 'message': 'basalt vision relay: the upstream answered with a redirect, which is not followed', 'type': 'relay'}})
        detail = error.read()
        handler.send_response(error.code)
        handler.send_header('Content-Type', error.headers.get('Content-Type', 'application/json'))
        handler.send_header('Content-Length', str(len(detail)))
        handler.end_headers()
        handler.wfile.write(detail)
        log(f'{path} mode={mode_hint or "catalog"} upstream status={error.code} {time.monotonic() - started:.1f}s')
    except Exception as error:
        payload = json.dumps({'error': {'code': 502, 'message': f'basalt vision relay: {error.__class__.__name__}', 'type': 'relay'}}).encode()
        handler.send_response(502)
        handler.send_header('Content-Type', 'application/json')
        handler.send_header('Content-Length', str(len(payload)))
        handler.end_headers()
        handler.wfile.write(payload)
        log(f'{path} relay failed: {error.__class__.__name__}: {error}')


class Handler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'
    timeout = CLIENT_SOCKET_TIMEOUT_S  # a client that stalls mid request loses its connection instead of holding a thread

    def reply(self, status: int, payload: dict) -> None:
        body = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        if status >= 400:  # an unread request body must not be parsed as the next request
            self.close_connection = True
            self.send_header('Connection', 'close')
        self.end_headers()
        self.wfile.write(body)

    def allowed_origin(self) -> bool:
        """Only a local client that is not a web page: the Host names this server and there is no Origin."""
        port = self.server.server_address[1]
        host = (self.headers.get('Host') or '').strip().lower()
        if host not in (f'127.0.0.1:{port}', f'localhost:{port}', f'[::1]:{port}'):
            self.reply(403, {'error': {'code': 403, 'message': 'basalt vision relay: the Host header does not name this loopback server', 'type': 'relay'}})
            return False
        if self.headers.get('Origin') is not None:
            self.reply(403, {'error': {'code': 403, 'message': 'basalt vision relay: requests sent by a web page are refused', 'type': 'relay'}})
            return False
        return True

    def admitted(self, needs_json: bool) -> bool:
        if not self.allowed_origin():
            return False
        if needs_json and (self.headers.get('Content-Type') or '').split(';')[0].strip().lower() != 'application/json':
            self.reply(415, {'error': {'code': 415, 'message': 'basalt vision relay: the request must be application/json', 'type': 'relay'}})
            return False
        if not SLOTS.acquire(blocking=False):
            self.reply(503, {'error': {'code': 503, 'message': 'basalt vision relay: too many requests at once', 'type': 'relay'}})
            return False
        return True

    def do_GET(self) -> None:
        if self.admitted(False):
            try:
                self.get_models()
            finally:
                SLOTS.release()

    def do_POST(self) -> None:
        if self.admitted(True):
            try:
                self.post_chat()
            finally:
                SLOTS.release()

    def get_models(self) -> None:
        if self.path.split('?')[0] != '/v1/models':
            return self.reply(404, {'error': {'code': 404, 'message': 'only /v1/models and /v1/chat/completions are served', 'type': 'relay'}})
        headers = {key: value for key, value in self.headers.items() if key.lower() in ('authorization', 'accept')}
        try:
            with OPENER.open(upstream_request('/models', 'GET', None, headers), timeout=60) as response:
                rows = json.load(response)
        except urllib.error.HTTPError as error:
            return self.reply(502, {'error': {'code': 502, 'message': f'basalt vision relay: the upstream catalog answered {error.code} ({error.read(160).decode("utf-8", "replace")})', 'type': 'relay'}})
        except Exception as error:
            return self.reply(502, {'error': {'code': 502, 'message': f'basalt vision relay: the upstream catalog is unreachable ({error.__class__.__name__}: {error})', 'type': 'relay'}})
        data = rows.get('data') if isinstance(rows, dict) else None
        if not isinstance(data, list):
            return self.reply(502, {'error': {'code': 502, 'message': 'basalt vision relay: the upstream catalog has no data list', 'type': 'relay'}})
        return self.reply(200, {'object': 'list', 'data': vision_catalog(data)})

    def post_chat(self) -> None:
        if self.path.split('?')[0] != '/v1/chat/completions':
            return self.reply(404, {'error': {'code': 404, 'message': 'only /v1/models and /v1/chat/completions are served', 'type': 'relay'}})
        try:
            length = int(self.headers.get('Content-Length') or 0)
        except ValueError:
            length = 0
        if length <= 0 or length > BODY_MAX_BYTES:
            return self.reply(400, {'error': {'code': 400, 'message': 'basalt vision relay: the request body is empty or too large', 'type': 'relay'}})
        body = self.rfile.read(length)
        try:
            parsed = json.loads(body)
            model = parsed.get('model')
        except Exception:
            return self.reply(400, {'error': {'code': 400, 'message': 'basalt vision relay: the request is not valid JSON', 'type': 'relay'}})
        if not isinstance(model, str) or not model:
            return self.reply(400, {'error': {'code': 400, 'message': 'basalt vision relay: the request names no model', 'type': 'relay'}})
        mode = OCR_SUFFIX if model.endswith(OCR_SUFFIX) else OPENCV_SUFFIX if model.endswith(OPENCV_SUFFIX) else 'native'
        return relay(self, '/chat/completions', body, mode)

    def log_message(self, *_args) -> None:  # request lines are not written anywhere
        return


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--port', type=int, default=int(os.environ.get('BASALT_VISION_PORT', DEFAULT_PORT)))
    parser.add_argument('--upstream', default=os.environ.get('BASALT_VISION_UPSTREAM', DEFAULT_UPSTREAM))
    args = parser.parse_args()
    try:
        STATE['upstream'] = validate_upstream(args.upstream)
    except ValueError as error:
        parser.error(str(error))
    engine = ocr_engine()
    server = ThreadingHTTPServer(('127.0.0.1', args.port), Handler)
    log(f'listening on 127.0.0.1:{args.port}, upstream {args.upstream}, windows ocr={"yes" if engine else "no"}')
    server.serve_forever()


if __name__ == '__main__':
    main()
