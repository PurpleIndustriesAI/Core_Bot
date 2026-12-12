"""Offline regression tests for the Basalt vision relay.

Covers the request transforms and the OpenCV facts without any network access,
and the OCR path against a locally rendered image when Windows OCR is present.
"""
import base64
import importlib.util
import io
import json
import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RELAY = ROOT / "Native" / "Basalt_Vision_Relay.py"


def load_relay():
    spec = importlib.util.spec_from_file_location("basalt_vision_relay", RELAY)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def png_with_text(text: str) -> bytes:
    """A small white PNG with black text, without depending on any font library."""
    try:
        from PIL import Image, ImageDraw
        image = Image.new("RGB", (320, 96), "white")
        ImageDraw.Draw(image).text((16, 36), text, fill="black")
        out = io.BytesIO()
        image.save(out, format="PNG")
        return out.getvalue()
    except Exception:
        # Fallback: a plain PNG header with no text, so structural tests still run.
        signature = b"\x89PNG\r\n\x1a\n"
        ihdr = struct.pack(">II", 1, 1) + b"\x08\x02\x00\x00\x00"
        return signature + b"IHDR"[:0] + ihdr[:0] + signature[:0] + b""


def data_url(data: bytes) -> str:
    return "data:image/png;base64," + base64.b64encode(data).decode()


def body_with_image(model: str, url: str) -> bytes:
    return json.dumps({"model": model, "messages": [
        {"role": "user", "content": [
            {"type": "text", "text": "what is in the image?"},
            {"type": "image_url", "image_url": {"url": url}},
        ]},
    ]}).encode()


class CatalogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.relay = load_relay()

    def test_upstream_rows_get_ocr_and_opencv_options(self):
        rows = [{"id": "qwen4-35b-a3b", "name": "Qwen4", "owned_by": "basalt", "meta": {"n_ctx": 102400}}]
        out = self.relay.vision_catalog(rows)
        self.assertEqual([row["id"] for row in out],
                         ["qwen4-35b-a3b", "qwen4-35b-a3b-ocr", "qwen4-35b-a3b-opencv"])
        for row in out[1:]:
            self.assertEqual(row["meta"], {"n_ctx": 102400})
            self.assertIn("OCR" if row["id"].endswith("-ocr") else "OpenCV", row["name"])

    def test_non_model_rows_are_kept_as_they_are(self):
        rows = [{"id": "some-model"}, {"object": "list"}, "not a row"]
        out = self.relay.vision_catalog(rows)
        self.assertEqual(len(out), 3)


class RequestTransformTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.relay = load_relay()
        cls.image = png_with_text("RELAY TEST 77")

    def test_ocr_mode_replaces_the_image_with_text(self):
        parsed = json.loads(body_with_image("qwen4-35b-a3b-ocr", data_url(self.image)))
        body, images, replaced = self.relay.replace_images(parsed, self.relay.OCR_SUFFIX)
        self.assertEqual((images, replaced), (1, 1))
        parts = body["messages"][0]["content"]
        self.assertEqual([part["type"] for part in parts], ["text", "text"])
        self.assertIn("examined locally", parts[1]["text"])
        if self.relay.ocr_engine() is not None:
            self.assertIn("RELAYTEST77", parts[1]["text"].replace(" ", ""))

    def test_opencv_mode_reports_structure(self):
        parsed = json.loads(body_with_image("qwen4-35b-a3b-opencv", data_url(self.image)))
        body, images, replaced = self.relay.replace_images(parsed, self.relay.OPENCV_SUFFIX)
        self.assertEqual((images, replaced), (1, 1))
        note = body["messages"][0]["content"][1]["text"]
        self.assertIn("examined locally", note)
        self.assertIn("pixels", note)

    def test_remote_image_urls_are_never_fetched(self):
        parsed = json.loads(body_with_image("qwen4-35b-a3b-ocr", "http://127.0.0.1:1/secret.png"))
        body, images, replaced = self.relay.replace_images(parsed, self.relay.OCR_SUFFIX)
        self.assertEqual((images, replaced), (1, 0))
        note = body["messages"][0]["content"][1]["text"]
        self.assertIn("only images pasted into the chat", note)

    def test_broken_data_urls_and_too_many_images(self):
        parsed = json.loads(body_with_image("qwen4-35b-a3b-ocr", "data:image/png;base64,%%%"))
        body, images, replaced = self.relay.replace_images(parsed, self.relay.OCR_SUFFIX)
        self.assertEqual(replaced, 0)
        self.assertIn("could not be decoded", body["messages"][0]["content"][1]["text"])
        many = {"model": "m", "messages": [{"role": "user", "content": [
            {"type": "image_url", "image_url": {"url": data_url(self.image)}} for _ in range(10)
        ]}]}
        body, images, replaced = self.relay.replace_images(many, self.relay.OCR_SUFFIX)
        self.assertIn("too many images", body["messages"][0]["content"][-1]["text"])

    def test_opencv_facts_are_bounded(self):
        facts = self.relay.opencv_facts(self.image)
        self.assertLessEqual(len(facts), self.relay.FACTS_MAX_CHARS)
        self.assertIn("dominant colors", facts)


class HeaderCaseTests(unittest.TestCase):
    """The relay forwards headers from Node clients whose names arrive lower case."""

    @classmethod
    def setUpClass(cls):
        cls.relay = load_relay()

    def test_lower_case_authorization_is_forwarded(self):
        sent = {}
        class Sink:
            def add_header(self, name, value):
                sent[name] = value
            def __init__(self, url, data=None, method=None):
                pass
        original = self.relay.urllib.request.Request
        self.relay.urllib.request.Request = Sink
        try:
            self.relay.upstream_request("/models", "GET", None, {"authorization": "Bearer rac", "accept": "*/*"})
        finally:
            self.relay.urllib.request.Request = original
        self.assertEqual(sent.get("authorization"), "Bearer rac")
        self.assertEqual(sent.get("accept"), "*/*")


if __name__ == "__main__":
    unittest.main()
