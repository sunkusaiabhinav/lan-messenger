import asyncio
import json
import unittest
from types import SimpleNamespace

from fastapi.exceptions import RequestValidationError

from app.core.exception_handlers import (
    handle_unexpected_error,
    handle_validation_error,
)


def make_request():
    return SimpleNamespace(
        method="POST",
        url=SimpleNamespace(path="/api/v1/test"),
    )


class ExceptionHandlerTests(unittest.TestCase):
    def test_validation_errors_keep_fastapi_detail_shape(self):
        error = RequestValidationError(
            [
                {
                    "type": "missing",
                    "loc": ("body", "username"),
                    "msg": "Field required",
                    "input": None,
                }
            ]
        )

        response = asyncio.run(handle_validation_error(make_request(), error))

        self.assertEqual(response.status_code, 422)
        self.assertEqual(
            json.loads(response.body)["detail"][0]["msg"],
            "Field required",
        )

    def test_unexpected_error_returns_generic_message(self):
        error = RuntimeError("sensitive internal detail")

        with self.assertLogs(
            "app.core.exception_handlers",
            level="ERROR",
        ) as captured_logs:
            try:
                raise error
            except RuntimeError as caught_error:
                response = asyncio.run(
                    handle_unexpected_error(make_request(), caught_error)
                )

        body = json.loads(response.body)

        self.assertEqual(response.status_code, 500)
        self.assertEqual(body["detail"], "An unexpected error occurred")
        self.assertNotIn("sensitive internal detail", response.body.decode())
        self.assertEqual(len(captured_logs.records), 1)
        self.assertIs(captured_logs.records[0].exc_info[1], error)
        self.assertIsNotNone(captured_logs.records[0].exc_info[2])


if __name__ == "__main__":
    unittest.main()
