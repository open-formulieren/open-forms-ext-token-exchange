from django.core.cache import cache
from django.test import TestCase

from mozilla_django_oidc_db.tests.factories import OIDCClientFactory
from mozilla_django_oidc_db.tests.mixins import OIDCMixin

from openforms.authentication.registry import register as auth_register
from openforms.submissions.tests.factories import SubmissionFactory

from ..auth import TokenAccessAuth
from .factories import TokenExchangeConfigurationFactory

OIDC_PLUGIN = "digid_oidc"


class CustomAuthClassTests(OIDCMixin, TestCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()

        OIDCClientFactory.create(
            identifier=auth_register[OIDC_PLUGIN].oidc_plugin_identifier
        )

    def setUp(self):
        super().setUp()
        self.addCleanup(cache.clear)

    def test_requires_authenticated_submission(self):
        url = "https://some-service.example.com/"
        TokenExchangeConfigurationFactory.create(service__api_root=url)
        submissions = (
            None,
            SubmissionFactory.create(auth_info=None),
        )
        for submission in submissions:
            with self.subTest(submission=submission):
                auth = TokenAccessAuth.for_request(url, submission)

                self.assertIsNone(auth)

    def test_requires_oidc_based_auth(self):
        url = "https://some-service.example.com/"
        TokenExchangeConfigurationFactory.create(service__api_root=url)
        submission = SubmissionFactory.create(
            auth_info__plugin="digid",
            auth_info__value="000000000",
            auth_info__attribute="bsn",
        )
        assert submission.is_authenticated

        auth = TokenAccessAuth.for_request(url, submission)

        self.assertIsNone(auth)

    def test_requires_access_token_in_cache(self):
        url = "https://some-service.example.com/"
        TokenExchangeConfigurationFactory.create(service__api_root=url)
        submission = SubmissionFactory.create(
            auth_info__plugin=OIDC_PLUGIN,
            auth_info__value="000000000",
            auth_info__attribute="bsn",
        )
        assert submission.is_authenticated
        assert not cache.has_key(f"accesstoken:{submission.uuid}")

        auth = TokenAccessAuth.for_request(url, submission)

        self.assertIsNone(auth)

    def test_requires_token_exchange_config_to_exist_for_service(self):
        url = "https://some-service.example.com/"
        submission = SubmissionFactory.create(
            auth_info__plugin=OIDC_PLUGIN,
            auth_info__value="000000000",
            auth_info__attribute="bsn",
        )
        assert submission.is_authenticated
        cache.set(f"accesstoken:{submission.uuid}", "original-token")

        auth = TokenAccessAuth.for_request(url, submission)

        self.assertIsNone(auth)

    def test_returns_auth_instance_if_preconditions_are_met(self):
        url = "https://some-service.example.com/"
        config = TokenExchangeConfigurationFactory.create(service__api_root=url)
        submission = SubmissionFactory.create(
            auth_info__plugin=OIDC_PLUGIN,
            auth_info__value="000000000",
            auth_info__attribute="bsn",
        )
        assert submission.is_authenticated
        cache.set(f"accesstoken:{submission.uuid}", "original-token")

        auth = TokenAccessAuth.for_request(url, submission)

        assert auth is not None
        self.assertEqual(auth.audience, config.audience)
        self.assertEqual(auth.access_token, "original-token")
