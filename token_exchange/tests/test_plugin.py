from django.core.cache import cache
from django.test import TestCase

import requests
import requests_mock
from mozilla_django_oidc_db.models import OIDCClient
from mozilla_django_oidc_db.tests.factories import OIDCProviderFactory
from requests.auth import HTTPBasicAuth

from openforms.authentication.registry import register as auth_register
from openforms.pre_requests.clients import PreRequestClientContext
from openforms.submissions.tests.factories import SubmissionFactory

from ..plugin import TokenExchangePreRequestHook
from .factories import TokenExchangeConfigurationFactory


class TestPlugin(TestCase):
    api_root = "http://external-api-with-token-exchange.org/"
    url = api_root + "user/data/111"

    def setUp(self):
        super().setUp()
        self.hook = TokenExchangePreRequestHook(identifier="test")

    def context_with_cached_token(self, plugin):
        submission = SubmissionFactory.create(auth_info__plugin=plugin)
        key = f"accesstoken:{submission.uuid}"
        cache.set(key, "original-token")
        self.addCleanup(cache.delete, key)
        return PreRequestClientContext(submission=submission)

    def test_no_submission_leaves_auth_unset(self):
        kwargs = {}
        self.hook("GET", self.url, kwargs, PreRequestClientContext(submission=None))

        self.assertNotIn("auth", kwargs)

    def test_non_oidc_submission_with_cached_token_preserves_basic_auth(self):
        TokenExchangeConfigurationFactory.create(service__api_root=self.api_root)
        context = self.context_with_cached_token("digid")
        basic_auth = HTTPBasicAuth("user", "pass")
        kwargs = {"auth": basic_auth}

        with requests_mock.Mocker() as m:
            m.get(self.url)
            self.hook("GET", self.url, kwargs, context)
            self.assertIs(kwargs["auth"], basic_auth)
            requests.get(self.url, **kwargs)

        self.assertEqual(m.call_count, 1)
        self.assertEqual(m.last_request.headers["Authorization"], "Basic dXNlcjpwYXNz")

    def test_oidc_submission_uses_exchanged_token(self):
        TokenExchangeConfigurationFactory.create(service__api_root=self.api_root)
        auth_plugin = auth_register["digid_oidc"]
        client = OIDCClient.objects.get(identifier=auth_plugin.oidc_plugin_identifier)
        token_endpoint = "http://keycloak.nl/realms/zgw/protocol/openid-connect/token"
        client.oidc_provider = OIDCProviderFactory.create(
            oidc_op_token_endpoint=token_endpoint
        )
        client.oidc_rp_client_id = "digid-client-id"
        client.oidc_rp_client_secret = "digid-secret"
        client.save()
        context = self.context_with_cached_token(auth_plugin.identifier)
        kwargs = {"auth": HTTPBasicAuth("user", "pass")}

        with requests_mock.Mocker() as m:
            m.get(self.url)
            m.post(token_endpoint, json={"access_token": "exchanged-token"})
            self.hook("GET", self.url, kwargs, context)
            self.assertEqual(m.call_count, 0)
            requests.get(self.url, **kwargs)

        self.assertEqual(m.call_count, 2)
        self.assertEqual(m.last_request.headers["Authorization"], "exchanged-token")
