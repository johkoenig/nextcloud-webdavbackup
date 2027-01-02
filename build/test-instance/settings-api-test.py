#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
"""Exercise the settings API through a real Nextcloud HTTP server.

All credentials are synthetic fixtures. The script deliberately prints only
sanitized assertions and never prints response bodies, tokens, cookies, or
stored password hashes.
"""

from __future__ import annotations

import html
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from http.cookiejar import CookieJar
from pathlib import Path
from typing import Any


# Synthetic fixtures only; never replace these with real credentials.
FIRST_PASSWORD = "settings-api-first-16-chars"  # secrets-scan: allow (synthetic fixture)
SECOND_PASSWORD = "settings-api-second-16-chars"  # secrets-scan: allow (synthetic fixture)
POLICY_PASSWORD = "synthetic-policy-rejected-password"  # secrets-scan: allow (synthetic fixture)
NONADMIN_PASSWORD = "testuser1-pass"  # secrets-scan: allow (synthetic fixture)

BASE_URL = os.environ.get("NC_URL", "http://127.0.0.1:8080").rstrip("/")
ADMIN_USER = os.environ.get("NC_ADMIN_USER", "admin")
ADMIN_PASSWORD = os.environ.get("NC_ADMIN_PASSWORD", "admin")
NONADMIN_USER = os.environ.get("NC_NONADMIN_USER", "testuser1")
NONADMIN_PASSWORD = os.environ.get("NC_NONADMIN_PASSWORD", NONADMIN_PASSWORD)
SERVER_ROOT = Path(os.environ.get("SERVER_ROOT", "../server")).resolve()
NC_VERSION = os.environ.get("NC_VERSION", "unknown")

# These values are taken from the pinned NC 34/35 SecurityMiddleware sources:
# NotLoggedInException=401, NotAdminException=403, and
# CrossSiteRequestForgeryException=412 (STATUS_PRECONDITION_FAILED).
UNAUTHENTICATED_STATUS = 401
NONADMIN_STATUS = 403
CSRF_STATUS = 412

API_ROOT = "/index.php/apps/webdavbackup/api/v1/settings"


class TestFailure(AssertionError):
    """A sanitized test assertion failed."""


class Response:
    """Small response value object containing no logging helpers."""

    def __init__(self, status: int, headers: Any, body: bytes, url: str) -> None:
        self.status = status
        self.headers = headers
        self.body = body
        self.url = url

    @property
    def text(self) -> str:
        return self.body.decode("utf-8", errors="replace")

    def json(self) -> dict[str, Any]:
        try:
            value = json.loads(self.body)
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise TestFailure("response is not valid JSON") from error
        if not isinstance(value, dict):
            raise TestFailure("JSON response is not an object")
        return value


class Client:
    """HTTP client with an isolated cookie jar for one synthetic identity."""

    def __init__(self) -> None:
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(CookieJar()),
        )

    def request(
        self,
        method: str,
        path: str,
        *,
        data: bytes | None = None,
        headers: dict[str, str] | None = None,
    ) -> Response:
        request_headers = {"Accept": "application/json"}
        if headers:
            request_headers.update(headers)
        request = urllib.request.Request(
            BASE_URL + path,
            data=data,
            headers=request_headers,
            method=method,
        )
        try:
            with self.opener.open(request, timeout=30) as raw:
                return Response(raw.status, raw.headers, raw.read(), raw.url)
        except urllib.error.HTTPError as error:
            return Response(error.code, error.headers, error.read(), error.url)


def fail(message: str) -> None:
    raise TestFailure(message)


def assert_status(response: Response, expected: int, label: str) -> None:
    if response.status >= 500:
        fail(f"{label}: 5xx response is forbidden (got {response.status})")
    if response.status != expected:
        fail(f"{label}: expected HTTP {expected}, got {response.status}")


def assert_json(
    response: Response,
    expected_status: int,
    label: str,
    keys: set[str] | None = None,
) -> dict[str, Any]:
    assert_status(response, expected_status, label)
    content_type = response.headers.get("Content-Type", "")
    if not content_type.lower().startswith("application/json"):
        fail(f"{label}: expected JSON content type, got {content_type or 'missing'}")
    value = response.json()
    if keys is not None and set(value) != keys:
        fail(f"{label}: unexpected JSON schema")
    return value


def assert_error(response: Response, expected_status: int, label: str) -> None:
    value = assert_json(response, expected_status, label, {"message"})
    if not isinstance(value["message"], str) or not value["message"]:
        fail(f"{label}: error message must be a non-empty string")


def extract_token(document: str) -> str:
    patterns = (
        r"name=[\"']requesttoken[\"'][^>]*value=[\"']([^\"']+)",
        r"data-requesttoken=[\"']([^\"']+)",
        r"requesttoken[\"']?\s*[:=]\s*[\"']([^\"']+)",
    )
    for pattern in patterns:
        match = re.search(pattern, document, re.IGNORECASE)
        if match:
            return html.unescape(match.group(1))
    fail("could not locate the Nextcloud request token")


def login(client: Client, user: str, password: str, *, require_success: bool = True) -> None:
    page = client.request("GET", "/login", headers={"Accept": "text/html"})
    assert_status(page, 200, "login form")
    token = extract_token(page.text)
    form = urllib.parse.urlencode(
        {
            "user": user,
            "password": password,
            "requesttoken": token,
        },
    ).encode()
    result = client.request(
        "POST",
        "/login",
        data=form,
        headers={
            "Accept": "text/html",
            "Content-Type": "application/x-www-form-urlencoded",
            "Origin": BASE_URL,
        },
    )
    if require_success and urllib.parse.urlparse(result.url).path.endswith("/login"):
        fail("synthetic login did not leave the login page")


def api(
    client: Client,
    method: str,
    path: str,
    *,
    token: str | None = None,
    payload: dict[str, Any] | None = None,
) -> Response:
    headers = {"Accept": "application/json"}
    data = None
    if token is not None:
        headers["requesttoken"] = token
    if payload is not None:
        data = json.dumps(payload).encode()
        headers["Content-Type"] = "application/json"
    elif method in {"POST", "PUT"}:
        data = b"{}"
        headers["Content-Type"] = "application/json"
    return client.request(method, API_ROOT + path, data=data, headers=headers)


def settings_token(client: Client) -> str:
    page = client.request(
        "GET",
        "/settings/admin/webdavbackup",
        headers={"Accept": "text/html"},
    )
    assert_status(page, 200, "admin settings page")
    return extract_token(page.text)


def assert_status_schema(response: Response, has_password: bool) -> dict[str, Any]:
    value = assert_json(
        response,
        200,
        "settings status",
        {"handle", "hasPassword", "windowsCompatibility"},
    )
    if value["handle"] != "backup" or value["hasPassword"] is not has_password:
        fail("settings status: unexpected account state")
    if not isinstance(value["windowsCompatibility"], bool):
        fail("settings status: windowsCompatibility must be boolean")
    return value


def assert_secret_response(response: Response, expected: str) -> None:
    value = assert_json(response, 200, "secret response", {"handle", "password"})
    if value["handle"] != "backup" or value["password"] != expected:
        fail("secret response: unexpected handle or synthetic secret")


PHP_STATE_CODE = r'''
require getcwd() . '/lib/base.php';
$config = \OCP\Server::get(\OCP\IAppConfig::class);
$hasher = \OCP\Server::get(\OCP\Security\IHasher::class);
$raw = $config->getValueString('webdavbackup', 'accounts', '', true);
$accounts = json_decode($raw, true);
$account = null;
foreach (is_array($accounts) ? $accounts : [] as $entry) {
    if (is_array($entry) && ($entry['handle'] ?? '') === 'backup') {
        $account = $entry;
    }
}
$current = getenv('SYNTHETIC_CURRENT_PASSWORD');
$previous = getenv('SYNTHETIC_PREVIOUS_PASSWORD');
$hash = is_array($account) && isset($account['passwordHash']) && is_string($account['passwordHash'])
    ? $account['passwordHash']
    : '';
$result = [
    'account_present' => is_array($account),
    'hash_present' => $hash !== '',
    'plaintext_absent' => !str_contains($raw, $current) && !str_contains($raw, $previous),
    'current_valid' => $hash !== '' && $hasher->verify($current, $hash),
    'previous_valid' => $hash !== '' && $hasher->verify($previous, $hash),
    'state_sha256' => hash('sha256', $raw),
];
echo json_encode($result, JSON_THROW_ON_ERROR);
'''


def inspect_state(current: str, previous: str) -> dict[str, Any]:
    env = os.environ.copy()
    env["SYNTHETIC_CURRENT_PASSWORD"] = current
    env["SYNTHETIC_PREVIOUS_PASSWORD"] = previous
    result = subprocess.run(
        ["php", "-r", PHP_STATE_CODE],
        cwd=SERVER_ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    if result.returncode != 0:
        fail("real IAppConfig/IHasher state inspection failed")
    try:
        value = json.loads(result.stdout.strip().splitlines()[-1])
    except (IndexError, json.JSONDecodeError) as error:
        fail("real IAppConfig/IHasher state inspection returned invalid data")
    if not isinstance(value, dict):
        fail("real IAppConfig/IHasher state inspection returned invalid data")
    return value


def assert_state(
    current: str,
    previous: str,
    *,
    current_valid: bool,
    previous_valid: bool,
) -> dict[str, Any]:
    state = inspect_state(current, previous)
    expected = {
        "account_present": True,
        "hash_present": True,
        "plaintext_absent": True,
        "current_valid": current_valid,
        "previous_valid": previous_valid,
    }
    for key, wanted in expected.items():
        if state.get(key) is not wanted:
            fail(f"real IAppConfig/IHasher assertion failed: {key}")
    if not isinstance(state.get("state_sha256"), str):
        fail("real IAppConfig/IHasher state fingerprint is missing")
    return state


def assert_unchanged(before: dict[str, Any], after: dict[str, Any], label: str) -> None:
    if before["state_sha256"] != after["state_sha256"]:
        fail(f"{label}: rejected request changed the previous account state")


def main() -> int:
    try:
        anonymous = Client()
        assert_error(api(anonymous, "GET", "/status"), UNAUTHENTICATED_STATUS, "missing admin authentication")

        invalid = Client()
        login(invalid, ADMIN_USER, "synthetic-wrong-admin-password", require_success=False)
        assert_error(api(invalid, "GET", "/status"), UNAUTHENTICATED_STATUS, "invalid admin authentication")

        nonadmin = Client()
        login(nonadmin, NONADMIN_USER, NONADMIN_PASSWORD)
        assert_error(api(nonadmin, "GET", "/status"), NONADMIN_STATUS, "non-admin authentication")

        admin = Client()
        login(admin, ADMIN_USER, ADMIN_PASSWORD)
        token = settings_token(admin)
        assert_status_schema(api(admin, "GET", "/status", token=token), False)

        # Missing and invalid CSRF tokens fail before the controller and do not
        # create or rotate the synthetic account.
        assert_error(
            api(admin, "PUT", "/password", payload={"password": FIRST_PASSWORD}),
            CSRF_STATUS,
            "missing CSRF token",
        )
        assert_error(
            api(
                admin,
                "PUT",
                "/password",
                token="synthetic-invalid-csrf-token",
                payload={"password": FIRST_PASSWORD},
            ),
            CSRF_STATUS,
            "invalid CSRF token",
        )
        assert_error(
            api(admin, "POST", "/password/generate"),
            CSRF_STATUS,
            "generate without CSRF token",
        )
        assert_status_schema(api(admin, "GET", "/status", token=token), False)

        assert_error(api(admin, "PUT", "/password", token=token, payload={}), 400, "missing password")
        assert_error(
            api(admin, "PUT", "/password", token=token, payload={"password": "short"}),
            400,
            "short password",
        )
        assert_error(
            api(admin, "PUT", "/password", token=token, payload={"password": POLICY_PASSWORD}),
            400,
            "instance policy rejection",
        )
        assert_status_schema(api(admin, "GET", "/status", token=token), False)

        assert_secret_response(
            api(admin, "PUT", "/password", token=token, payload={"password": FIRST_PASSWORD}),
            FIRST_PASSWORD,
        )
        assert_status_schema(api(admin, "GET", "/status", token=token), True)
        first_state = assert_state(FIRST_PASSWORD, SECOND_PASSWORD, current_valid=True, previous_valid=False)

        # Every rejected request after persistence must preserve the exact
        # previous sanitized state, not merely return an error.
        rejected = [
            api(admin, "PUT", "/password", token=token, payload={}),
            api(admin, "PUT", "/password", token=token, payload={"password": "short"}),
            api(admin, "PUT", "/password", token=token, payload={"password": POLICY_PASSWORD}),
            api(admin, "PUT", "/password", payload={"password": SECOND_PASSWORD}),
            api(
                admin,
                "PUT",
                "/password",
                token="synthetic-invalid-csrf-token",
                payload={"password": SECOND_PASSWORD},
            ),
        ]
        for index, response in enumerate(rejected, start=1):
            expected = CSRF_STATUS if index >= 4 else 400
            assert_error(response, expected, f"rejected request {index}")
        assert_unchanged(
            first_state,
            assert_state(FIRST_PASSWORD, SECOND_PASSWORD, current_valid=True, previous_valid=False),
            "rejected requests",
        )
        status_response = api(admin, "GET", "/status", token=token)
        assert_status_schema(status_response, True)
        if any(secret in status_response.text for secret in (FIRST_PASSWORD, SECOND_PASSWORD, POLICY_PASSWORD)):
            fail("settings status disclosed a synthetic secret")

        assert_secret_response(
            api(admin, "PUT", "/password", token=token, payload={"password": SECOND_PASSWORD}),
            SECOND_PASSWORD,
        )
        second_state = assert_state(SECOND_PASSWORD, FIRST_PASSWORD, current_valid=True, previous_valid=False)
        if first_state["state_sha256"] == second_state["state_sha256"]:
            fail("password rotation did not change the stored state")

        generated_response = api(admin, "POST", "/password/generate", token=token)
        generated = assert_json(generated_response, 200, "generate password", {"handle", "password"})
        generated_password = generated["password"]
        if generated["handle"] != "backup" or not isinstance(generated_password, str):
            fail("generate password: unexpected response schema")
        if len(generated_password) != 32 or ":" in generated_password or not generated_password.isalnum():
            fail("generate password: invalid synthetic secret shape")
        generated_state = assert_state(generated_password, SECOND_PASSWORD, current_valid=True, previous_valid=False)
        if second_state["state_sha256"] == generated_state["state_sha256"]:
            fail("password generation did not rotate the stored state")
        final_status = api(admin, "GET", "/status", token=token)
        assert_status_schema(final_status, True)
        if any(secret in final_status.text for secret in (FIRST_PASSWORD, SECOND_PASSWORD, generated_password)):
            fail("settings status disclosed a rotated synthetic secret")

        print(f"ok: settings API real-HTTP suite passed on NC {NC_VERSION}")
        return 0
    except TestFailure as error:
        print(f"FAIL: {error}", file=sys.stderr)
        return 1
    except (OSError, subprocess.SubprocessError, urllib.error.URLError) as error:
        print(f"FAIL: sanitized HTTP/test harness error: {type(error).__name__}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
