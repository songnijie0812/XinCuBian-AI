"""Offline unit tests for instagram_publisher.

All HTTP calls are replaced by a fake transport.  These tests must never
access the network or use real credentials.
"""

import io
import json
import os
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch

from instagram_publisher import (
    InstagramAPIError,
    InstagramClient,
    InstagramConfig,
    InstagramConfigError,
    InstagramContainerError,
    InstagramContainerTimeout,
    InstagramValidationError,
    TransportResponse,
    build_reel_container_payload,
    main,
    validate_public_https_url,
)


FAKE_TOKEN = "fake-token-for-tests-only"
VIDEO_URL = "https://media.example.com/reels/lesson-001.mp4"
COVER_URL = "https://media.example.com/covers/lesson-001.jpg"


class FakeTransport:
    def __init__(self, responses):
        self.responses = list(responses)
        self.requests = []

    def __call__(self, method, url, headers, form_data, timeout_seconds):
        self.requests.append(
            {
                "method": method,
                "url": url,
                "headers": dict(headers),
                "form_data": dict(form_data) if form_data is not None else None,
                "timeout_seconds": timeout_seconds,
            }
        )
        if not self.responses:
            raise AssertionError(f"Unexpected request: {method} {url}")
        return self.responses.pop(0)


def make_client(responses, **kwargs):
    transport = FakeTransport(responses)
    client = InstagramClient(
        InstagramConfig(
            access_token=FAKE_TOKEN,
            user_id="123456789",
            api_version="v25.0",
        ),
        transport=transport,
        **kwargs,
    )
    return client, transport


class ValidationTests(unittest.TestCase):
    def test_public_https_url_is_accepted(self):
        self.assertEqual(validate_public_https_url(VIDEO_URL), VIDEO_URL)

    def test_non_https_and_private_urls_are_rejected(self):
        bad_urls = [
            "http://media.example.com/video.mp4",
            "https://localhost/video.mp4",
            "https://127.0.0.1/video.mp4",
            "https://10.0.0.5/video.mp4",
            "https://192.168.1.20/video.mp4",
            "https://[::1]/video.mp4",
            "https://user:password@media.example.com/video.mp4",
        ]
        for url in bad_urls:
            with self.subTest(url=url):
                with self.assertRaises(InstagramValidationError):
                    validate_public_https_url(url)

    def test_caption_length_is_validated(self):
        with self.assertRaises(InstagramValidationError):
            build_reel_container_payload(
                video_url=VIDEO_URL,
                caption="x" * 2201,
            )

    def test_dry_run_needs_no_credentials_or_network(self):
        stdout = io.StringIO()
        with patch.dict(os.environ, {}, clear=True), redirect_stdout(stdout):
            exit_code = main(
                [
                    "--dry-run",
                    "--video-url",
                    VIDEO_URL,
                    "--caption",
                    "中越雙語生活資訊",
                    "--ai-generated",
                ]
            )

        self.assertEqual(exit_code, 0)
        result = json.loads(stdout.getvalue())
        self.assertTrue(result["dry_run"])
        self.assertEqual(
            result["container_payload"]["media_type"],
            "REELS",
        )
        self.assertEqual(
            result["container_payload"]["is_ai_generated"],
            "true",
        )
        self.assertNotIn("access_token", stdout.getvalue())


class ClientTests(unittest.TestCase):
    def test_check_account_request(self):
        client, transport = make_client(
            [
                TransportResponse(
                    200,
                    {
                        "user_id": "123456789",
                        "username": "xincubian.ai",
                        "account_type": "CREATOR",
                    },
                )
            ]
        )

        account = client.check_account()

        self.assertEqual(account["username"], "xincubian.ai")
        request = transport.requests[0]
        self.assertEqual(request["method"], "GET")
        self.assertEqual(
            request["url"],
            "https://graph.instagram.com/v25.0/me?"
            "fields=user_id%2Cusername%2Caccount_type",
        )
        self.assertEqual(
            request["headers"]["Authorization"],
            f"Bearer {FAKE_TOKEN}",
        )

    def test_create_container_request_shape(self):
        client, transport = make_client(
            [TransportResponse(200, {"id": "container-1"})]
        )

        container_id = client.create_reel_container(
            video_url=VIDEO_URL,
            caption="新厝邊 AI",
            cover_url=COVER_URL,
            share_to_feed=False,
        )

        self.assertEqual(container_id, "container-1")
        request = transport.requests[0]
        self.assertEqual(request["method"], "POST")
        self.assertEqual(
            request["url"],
            "https://graph.instagram.com/v25.0/123456789/media",
        )
        self.assertEqual(
            request["form_data"],
            {
                "media_type": "REELS",
                "video_url": VIDEO_URL,
                "share_to_feed": "false",
                "caption": "新厝邊 AI",
                "cover_url": COVER_URL,
            },
        )
        self.assertNotIn("is_ai_generated", request["form_data"])

    def test_ai_generated_flag_only_sent_when_enabled(self):
        client, transport = make_client(
            [TransportResponse(200, {"id": "container-ai"})]
        )

        client.create_reel_container(
            video_url=VIDEO_URL,
            ai_generated=True,
        )

        self.assertEqual(
            transport.requests[0]["form_data"]["is_ai_generated"],
            "true",
        )

    def test_polling_waits_until_finished(self):
        sleeps = []
        client, transport = make_client(
            [
                TransportResponse(
                    200,
                    {"status_code": "IN_PROGRESS", "status": "Processing"},
                ),
                TransportResponse(
                    200,
                    {"status_code": "FINISHED", "status": "Finished"},
                ),
            ],
            sleep=sleeps.append,
            clock=lambda: 100.0,
        )

        result = client.wait_for_container(
            "container-1",
            poll_interval_seconds=5,
            timeout_seconds=30,
        )

        self.assertEqual(result["status_code"], "FINISHED")
        self.assertEqual(sleeps, [5])
        self.assertEqual(len(transport.requests), 2)

    def test_polling_error_is_reported(self):
        client, _transport = make_client(
            [
                TransportResponse(
                    200,
                    {
                        "status_code": "ERROR",
                        "status": "Video could not be downloaded",
                    },
                )
            ]
        )

        with self.assertRaisesRegex(
            InstagramContainerError,
            "Video could not be downloaded",
        ):
            client.wait_for_container("container-1")

    def test_polling_timeout(self):
        now = [0.0]

        def fake_sleep(seconds):
            now[0] += seconds

        client, _transport = make_client(
            [
                TransportResponse(200, {"status_code": "IN_PROGRESS"}),
                TransportResponse(200, {"status_code": "IN_PROGRESS"}),
            ],
            sleep=fake_sleep,
            clock=lambda: now[0],
        )

        with self.assertRaises(InstagramContainerTimeout):
            client.wait_for_container(
                "container-1",
                poll_interval_seconds=5,
                timeout_seconds=5,
            )

    def test_publish_flow(self):
        client, transport = make_client(
            [
                TransportResponse(200, {"id": "container-1"}),
                TransportResponse(200, {"status_code": "FINISHED"}),
                TransportResponse(200, {"id": "media-1"}),
            ]
        )

        result = client.publish_reel(
            video_url=VIDEO_URL,
            caption="人工確認後發布",
            ai_generated=True,
            poll_interval_seconds=1,
            timeout_seconds=10,
        )

        self.assertEqual(
            result,
            {
                "container_id": "container-1",
                "media_id": "media-1",
                "status_code": "PUBLISHED",
            },
        )
        self.assertEqual(
            [request["method"] for request in transport.requests],
            ["POST", "GET", "POST"],
        )
        self.assertEqual(
            transport.requests[2]["url"],
            "https://graph.instagram.com/v25.0/123456789/media_publish",
        )
        self.assertEqual(
            transport.requests[2]["form_data"],
            {"creation_id": "container-1"},
        )

    def test_api_error_redacts_token(self):
        client, _transport = make_client(
            [
                TransportResponse(
                    400,
                    {
                        "error": {
                            "message": (
                                f"Invalid token {FAKE_TOKEN}; "
                                f"access_token={FAKE_TOKEN}"
                            ),
                            "type": "OAuthException",
                            "code": 190,
                            "error_subcode": 463,
                        }
                    },
                )
            ]
        )

        with self.assertRaises(InstagramAPIError) as raised:
            client.check_account()

        message = str(raised.exception)
        self.assertNotIn(FAKE_TOKEN, message)
        self.assertIn("[REDACTED]", message)
        self.assertEqual(raised.exception.status_code, 400)
        self.assertEqual(raised.exception.error_code, 190)


class ConfigurationTests(unittest.TestCase):
    def test_missing_credentials_are_named_without_values(self):
        with self.assertRaises(InstagramConfigError) as raised:
            InstagramConfig.from_env({})

        message = str(raised.exception)
        self.assertIn("INSTAGRAM_ACCESS_TOKEN", message)
        self.assertIn("INSTAGRAM_USER_ID", message)

    def test_cli_check_account_fails_closed_without_token(self):
        stderr = io.StringIO()
        with patch.dict(os.environ, {}, clear=True), redirect_stderr(stderr):
            exit_code = main(["--check-account"])

        self.assertEqual(exit_code, 2)
        self.assertIn("INSTAGRAM_ACCESS_TOKEN", stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
