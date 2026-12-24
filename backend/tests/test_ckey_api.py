import asyncio
import unittest
from unittest.mock import patch

from app.ckey_api import CkeyAPIError, CkeyClient
from app.image_requests import build_chat_request, build_image_request, image_endpoint, image_size


class CkeyRequestTests(unittest.TestCase):
    def test_generation_payload_maps_quality_size_and_transparency(self) -> None:
        payload = build_image_request(
            model="gpt-image-test",
            prompt="A fox in a forest",
            aspect="16:9",
            size="2k",
            quality="best",
            count=3,
            transparent=True,
            avoid="watermark",
        )

        self.assertEqual(payload["model"], "gpt-image-test")
        self.assertEqual(payload["size"], "2560x1440")
        self.assertEqual(payload["quality"], "high")
        self.assertEqual(payload["n"], 3)
        self.assertEqual(payload["background"], "transparent")
        self.assertEqual(payload["output_format"], "png")
        self.assertIn("Avoid: watermark", payload["prompt"])

    def test_edit_payload_uses_first_input_dimensions(self) -> None:
        payload = build_image_request(
            model="gpt-image-test",
            prompt="Place the subject on a table",
            aspect="auto",
            first_input_size=(1600, 900),
            size="1k",
            quality="standard",
            count=1,
            transparent=False,
            avoid="",
        )

        self.assertEqual(payload["size"], "1360x768")
        self.assertEqual(payload["quality"], "medium")
        self.assertEqual(payload["background"], "opaque")

    def test_auto_text_to_image_uses_square_output(self) -> None:
        self.assertEqual(image_size("auto", "1k"), "1024x1024")
        self.assertEqual(image_size("auto", "2k"), "2048x2048")

    def test_image_endpoint_selects_generation_or_single_edit(self) -> None:
        self.assertEqual(image_endpoint(0, False), "/images/generations")
        self.assertEqual(image_endpoint(1, False), "/images/edits")

    def test_multiple_edit_images_require_explicit_model_contract_opt_in(self) -> None:
        with self.assertRaisesRegex(ValueError, "CKEY docs only confirm one image"):
            image_endpoint(2, False)
        self.assertEqual(image_endpoint(2, True), "/images/edits")

    def test_chat_request_uses_ckey_vision_message_shape(self) -> None:
        payload = build_chat_request(
            "gpt-5.5",
            "Describe this image",
            ["data:image/jpeg;base64,aW1n"],
            "Return a concise result.",
        )
        self.assertEqual(payload["model"], "gpt-5.5")
        self.assertFalse(payload["stream"])
        self.assertEqual(payload["messages"][0]["role"], "system")
        self.assertEqual(payload["messages"][1]["content"][1]["image_url"]["url"], "data:image/jpeg;base64,aW1n")

    def test_four_by_five_aspect_maps_to_exact_vertical_dimensions(self) -> None:
        self.assertEqual(image_size("4:5", "1k"), "1024x1280")
        self.assertEqual(image_size("4:5", "2k"), "2048x2560")

    def test_auto_edit_uses_input_dimensions(self) -> None:
        self.assertEqual(image_size("auto", "1k", (900, 1600)), "768x1360")


class CkeyConcurrencyTests(unittest.IsolatedAsyncioTestCase):
    async def test_provider_timeout_allows_slow_image_requests(self) -> None:
        client = CkeyClient()
        with patch("app.ckey_api.aiohttp.ClientSession") as session_factory:
            await client.start()
        timeout = session_factory.call_args.kwargs["timeout"]
        self.assertEqual(timeout.total, 600)
        self.assertEqual(timeout.sock_connect, 30)

    async def test_provider_error_includes_endpoint_for_edit_route_fallback(self) -> None:
        class Response:
            status = 404

            async def __aenter__(self):
                return self

            async def __aexit__(self, *_args):
                return None

            async def json(self, content_type=None):
                return {"error": {"message": "Not Found"}}

        class Session:
            def post(self, *_args, **_kwargs):
                return Response()

        client = CkeyClient()
        client.api_key = "mock-key"
        client.base_url = "https://provider.invalid/v1"
        client._session = Session()
        client._limit = asyncio.Semaphore(2)

        with self.assertRaisesRegex(CkeyAPIError, r"/images/edits.*404"):
            await client._post("/images/edits", form=None, body={"prompt": "test"})

    async def test_post_requests_obey_the_client_concurrency_limit(self) -> None:
        tracker = {"active": 0, "peak": 0}

        class Response:
            status = 200

            async def __aenter__(self):
                tracker["active"] += 1
                tracker["peak"] = max(tracker["peak"], tracker["active"])
                await asyncio.sleep(0.001)
                return self

            async def __aexit__(self, *_args):
                tracker["active"] -= 1

            async def json(self, content_type=None):
                return {"ok": True}

        class Session:
            def post(self, *_args, **_kwargs):
                return Response()

        client = CkeyClient()
        client.api_key = "mock-key"
        client.base_url = "https://provider.invalid/v1"
        client._session = Session()
        client._limit = asyncio.Semaphore(2)

        responses = await asyncio.gather(*(
            client._post("images/generations", body={"prompt": str(index)})
            for index in range(5)
        ))

        self.assertEqual(len(responses), 5)
        self.assertEqual(tracker["peak"], 2)


if __name__ == "__main__":
    unittest.main()
