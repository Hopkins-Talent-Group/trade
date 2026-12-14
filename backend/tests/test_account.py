import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import create_engine, update
from sqlalchemy.orm import sessionmaker

from app.api.v1.endpoints.account import CHALLENGE, LEGACY_SESSION, SESSION, google_keys
from app.core.config import settings
from app.db.accounts import metadata, sessions
from app.db.session import get_db
from app.main import app


class AccountTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)

    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        engine = create_engine("sqlite:///" + str(Path(temp.name) / "db"))
        self.addCleanup(engine.dispose)
        metadata.create_all(engine)
        self.db = sessionmaker(engine)

        def database():
            with self.db() as session:
                yield session

        origin = "https://workspace.example"
        app.dependency_overrides[get_db] = database
        self.addCleanup(app.dependency_overrides.pop, get_db)
        for key, value in [("AUTH_FRONTEND_ORIGIN", origin), ("GOOGLE_CLIENT_ID", "web-client"), ("ENVIRONMENT", "production")]:
            patched = patch.object(settings, key, value)
            patched.start()
            self.addCleanup(patched.stop)
        jwk = jwt.algorithms.RSAAlgorithm.to_jwk(self.key.public_key(), as_dict=True)
        lookup = patch.object(google_keys, "fetch_data", return_value={"keys": [dict(jwk, kid="test", alg="RS256")]})
        lookup.start()
        self.addCleanup(lookup.stop)
        self.client = TestClient(app, base_url=origin, headers={"Origin": origin})
        self.addCleanup(self.client.close)

    def challenge(self):
        answer = self.client.post("/api/v1/auth/google/challenge")
        self.assertEqual(answer.status_code, 200, answer.text)
        return answer.json()["nonce"]

    def login(self, nonce, **claims):
        now = int(time.time())
        payload = dict(iss="https://accounts.google.com", sub="google-1", aud="web-client",
                       email="demo@example.test", email_verified=True, iat=now, exp=now + 120, nonce=nonce)
        token = jwt.encode(dict(payload, **claims), self.key, algorithm="RS256", headers={"kid": "test"})
        return self.client.post("/api/v1/auth/google", json={"credential": token})

    def test_google_key_outage_does_not_create_session_and_fresh_login_recovers(self):
        nonce = self.challenge()
        with patch.object(google_keys, "get_signing_key_from_jwt",
                          side_effect=jwt.exceptions.PyJWKClientConnectionError("synthetic timeout")):
            failed = self.login(nonce)
        self.assertEqual(failed.status_code, 503)
        self.assertEqual(failed.json()["detail"], "Google verification is temporarily unavailable.")
        self.assertNotIn(SESSION, self.client.cookies)
        self.assertEqual(self.client.get("/api/v1/auth/session").status_code, 401)
        self.assertEqual(self.login(self.challenge()).status_code, 200)
        self.assertEqual(self.client.get("/api/v1/auth/session").status_code, 200)

    def test_one_time_verified_login_and_private_onboarding(self):
        nonce = self.challenge()
        challenge_key = self.client.cookies[CHALLENGE]
        login = self.login(nonce)
        self.assertEqual(login.status_code, 200, login.text)
        self.assertIsNone(login.json()["display_name"])
        self.assertIn("HttpOnly", login.headers["set-cookie"])
        self.assertIn("Secure", login.headers["set-cookie"])
        self.assertEqual(login.headers["cache-control"], "private, no-store")
        self.client.cookies.set(CHALLENGE, challenge_key)
        self.assertEqual(self.login(nonce).status_code, 401)
        self.client.cookies.delete(CHALLENGE, domain="", path="/")
        data = {"display_name": " Sam ", "workspace_name": "Gold research"}
        created = self.client.post("/api/v1/auth/onboarding", json=data)
        self.assertEqual(created.status_code, 200, created.text)
        first_workspace = created.json()["workspaces"]
        self.assertEqual(len(first_workspace), 1)
        self.assertEqual(first_workspace[0]["role"], "owner")
        self.assertEqual(created.json()["display_name"], "Sam")
        self.assertEqual(self.client.post("/api/v1/auth/onboarding", json=data).json(), created.json())
        self.assertEqual(self.client.get("/api/v1/positions").status_code, 401)
        session = self.client.cookies[SESSION]
        self.assertEqual(self.client.post("/api/v1/auth/logout").status_code, 204)
        self.assertEqual(self.client.get("/api/v1/auth/session", headers={"Cookie": f"{SESSION}={session}"}).status_code, 401)
        self.assertEqual(self.login(self.challenge(), email="new@example.test").json()["workspaces"], first_workspace)
        self.assertEqual(self.login(self.challenge(), sub="google-2", email="new@example.test").json()["workspaces"], [])

    def test_rejects_unverified_tokens_and_expired_sessions(self):
        nonce = self.challenge()
        with patch.object(self, "key", rsa.generate_private_key(public_exponent=65537, key_size=2048)):
            self.assertEqual(self.login(nonce).status_code, 401)
        for claims in [{"aud": "different"}, {"iss": "wrong"}, {"exp": 1}, {"email_verified": False}]:
            with self.subTest(claims=claims):
                self.assertEqual(self.login(nonce, **claims).status_code, 401)
        self.assertEqual(self.login("different-nonce").status_code, 401)
        self.assertEqual(self.login(nonce).status_code, 200)
        with self.db.begin() as db:
            db.execute(update(sessions).values(expires=1))
        self.assertEqual(self.client.get("/api/v1/auth/session").status_code, 401)

    def test_existing_browser_session_gets_page_access_and_logout_revokes_it(self):
        self.assertEqual(self.login(self.challenge()).status_code, 200)
        key = self.client.cookies[SESSION]
        self.client.cookies.clear()
        self.client.cookies.set(LEGACY_SESSION, key, domain="workspace.example", path="/api/v1/auth")
        restored = self.client.get("/api/v1/auth/session")
        self.assertEqual(restored.json()["access_role"], "user")
        self.assertGreater(restored.json()["expires_at"], time.time())
        self.assertEqual(self.client.cookies[SESSION], key)
        self.assertNotIn(LEGACY_SESSION, self.client.cookies)
        self.assertIn("Path=/;", restored.headers["set-cookie"])
        self.assertEqual(self.client.post("/api/v1/auth/logout").status_code, 204)
        for name in (SESSION, LEGACY_SESSION):
            self.assertEqual(self.client.get("/api/v1/auth/session", headers={"Cookie": f"{name}={key}"}).status_code, 401)

    def test_concurrent_first_time_setup_creates_one_owned_workspace(self):
        self.assertEqual(self.login(self.challenge()).status_code, 200)
        headers = {"Origin": settings.AUTH_FRONTEND_ORIGIN, "Cookie": f"{SESSION}={self.client.cookies[SESSION]}"}

        def create_workspace(name):
            with TestClient(app, base_url=settings.AUTH_FRONTEND_ORIGIN, headers=headers) as tab:
                response = tab.post("/api/v1/auth/onboarding", json={"display_name": "Sam", "workspace_name": name})
                self.assertEqual(response.status_code, 200, response.text)
                return response.json()["workspaces"]

        with ThreadPoolExecutor(max_workers=2) as pool:
            first, second = pool.map(create_workspace, ["First team", "Second team"])
        self.assertEqual(len(first), 1)
        self.assertEqual(first, second)

    def test_writes_require_frontend_origin_and_unconfigured_login_is_explicit(self):
        for route in ("google/challenge", "logout"):
            self.assertEqual(self.client.post("/api/v1/auth/" + route, headers={"Origin": "https://other.example"}).status_code, 403)
        with patch.object(settings, "GOOGLE_CLIENT_ID", ""):
            self.assertEqual(self.client.post("/api/v1/auth/google/challenge").status_code, 503)

    def test_local_admin_requires_opt_in_loopback_and_development_for_login_and_session(self):
        async def loopback(scope, receive, send):
            await app({**scope, "client": ("127.0.0.1", 12345)}, receive, send)

        origin = "http://localhost:3000"
        credentials = {"username": "admin", "password": "admin"}
        with (TestClient(loopback, base_url=origin, headers={"Origin": origin}) as client,
              patch.object(settings, "AUTH_FRONTEND_ORIGIN", origin),
              patch.object(settings, "ENVIRONMENT", "development"),
              patch.object(settings, "LOCAL_TEST_ADMIN_PASSWORD", None)):
            path = "/api/v1/auth/test-admin"
            self.assertFalse(client.get("/api/v1/auth/methods").json()["test_admin"])
            self.assertEqual(client.post(path, json=credentials).status_code, 404)
            with patch.object(settings, "LOCAL_TEST_ADMIN_PASSWORD", SecretStr("admin")):
                self.assertTrue(client.get("/api/v1/auth/methods").json()["test_admin"])
                self.assertEqual(client.post(path, headers={"Origin": "https://example.com"}, json=credentials).status_code, 403)
                self.assertEqual(client.post(path, json=credentials).status_code, 200)
                self.assertEqual(client.get("/api/v1/positions").status_code, 401)
                for key, value in [("ENVIRONMENT", "production"), ("AUTH_FRONTEND_ORIGIN", "https://example.com")]:
                    with patch.object(settings, key, value):
                        self.assertFalse(client.get("/api/v1/auth/methods").json()["test_admin"])
                        self.assertEqual(client.post(path, headers={"Origin": settings.AUTH_FRONTEND_ORIGIN},
                                                    json=credentials).status_code, 404)
                        self.assertEqual(client.get("/api/v1/auth/session").status_code, 401)
            self.assertEqual(client.get("/api/v1/auth/session").status_code, 401)
