from django.core.cache import cache
from django.test import TestCase

import requests
import requests_mock
from mozilla_django_oidc_db.tests.factories import OIDCClientFactory
from mozilla_django_oidc_db.tests.mixins import OIDCMixin

from openforms.authentication.registry import register as auth_register
from openforms.submissions.tests.factories import SubmissionFactory

from token_exchange.auth import TokenAccessAuth

from ..plugin import TokenExchangePreRequestHook
from .factories import TokenExchangeConfigurationFactory

OIDC_PLUGIN = "digid_oidc"
TOKEN_ENDPOINT = "https://keycloak.example.com/realms/zgw/protocol/openid-connect/token"

plugin = TokenExchangePreRequestHook(identifier="test")


class PluginTests(OIDCMixin, TestCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()

        OIDCClientFactory.create(
            identifier=auth_register[OIDC_PLUGIN].oidc_plugin_identifier,
            oidc_provider__oidc_op_token_endpoint=TOKEN_ENDPOINT,
        )
        TokenExchangeConfigurationFactory.create(
            service__api_root="https://some-service.example.com/",
        )

    def setUp(self):
        super().setUp()

        self.addCleanup(cache.clear)

    def test_no_oidc_authenticated_submission_leaves_auth_unset(self):
        submissions = (
            None,
            SubmissionFactory.create(),
            SubmissionFactory.create(
                auth_info__plugin="digid",
                auth_info__value="000000000",
                auth_info__attribute="bsn",
            ),
        )
        request_url = "https://some-service.example.com/some-path"
        request_kwargs = {}  # we expect no mutations

        with self.subTest("context absent"):
            plugin("GET", request_url, request_kwargs, None)
            self.assertEqual(request_kwargs, {})

        for submission in submissions:
            plugin("GET", request_url, request_kwargs, {"submission": submission})
            self.assertEqual(request_kwargs, {})

    def test_non_oidc_submission_with_cached_token_preserves_existing_auth(self):
        submission = SubmissionFactory.create(
            auth_info__plugin="digid",
            auth_info__value="000000000",
            auth_info__attribute="bsn",
        )
        cache.set(f"accesstoken:{submission.uuid}", "original-token")
        request_url = "https://some-service.example.com/some-path"
        request_kwargs = {"auth": ("user", "pass")}

        plugin("GET", request_url, request_kwargs, {"submission": submission})

        # we expect no mutations
        self.assertEqual(request_kwargs, {"auth": ("user", "pass")})

    def test_oidc_submission_without_token_exchange_config_does_not_mutate_auth(self):
        submission = SubmissionFactory.create(
            auth_info__plugin=OIDC_PLUGIN,
            auth_info__value="000000000",
            auth_info__attribute="bsn",
        )
        cache.set(f"accesstoken:{submission.uuid}", "original-token")
        request_url = "https://other-service.example.com/some-path"
        request_kwargs = {}

        plugin("GET", request_url, request_kwargs, {"submission": submission})

        # we expect no mutations
        self.assertEqual(request_kwargs, {})

    @requests_mock.Mocker()
    def test_service_match_and_oidc_authenticated_submission_perform_token_exchange(
        self, m: requests_mock.Mocker
    ):
        m.post(TOKEN_ENDPOINT, json={"access_token": "exchanged-token"})
        m.get(requests_mock.ANY, json={"status": "ok"})
        submission = SubmissionFactory.create(
            auth_info__plugin=OIDC_PLUGIN,
            auth_info__value="000000000",
            auth_info__attribute="bsn",
        )
        cache.set(f"accesstoken:{submission.uuid}", "original-token")
        request_url = "https://some-service.example.com/some-path"
        request_kwargs = {}

        with self.subTest("auth configuration"):
            plugin("GET", request_url, request_kwargs, {"submission": submission})

            self.assertIn("auth", request_kwargs)
            self.assertIsInstance(request_kwargs["auth"], TokenAccessAuth)

        with self.subTest("token exchange mechanism"):
            requests.get(request_url, **request_kwargs)

            assert m.last_request is not None
            self.assertTrue(any(req.url == TOKEN_ENDPOINT for req in m.request_history))
            self.assertEqual(m.last_request.url, request_url)
            self.assertEqual(m.last_request.headers["Authorization"], "exchanged-token")
