from django.core.cache import cache
from django.test import TestCase

from openforms.submissions.tests.factories import SubmissionFactory

from ..auth import TokenAccessAuth
from .factories import TokenExchangeConfigurationFactory


class CustomAuthClassTests(TestCase):
    api_root = "http://external-api-with-token-exchange.org/"
    url = api_root + "user/data/111"

    def test_no_exchange_token_configuration(self):
        submission = SubmissionFactory.create(auth_info__plugin="digid_oidc")
        key = f"accesstoken:{submission.uuid}"
        cache.set(key, "original-token")
        self.addCleanup(cache.delete, key)

        self.assertIsNone(TokenAccessAuth.for_request(self.url, submission))

    def test_no_authenticated_submission(self):
        TokenExchangeConfigurationFactory.create(service__api_root=self.api_root)
        submission = SubmissionFactory.create()

        self.assertIsNone(TokenAccessAuth.for_request(self.url, submission))

    def test_no_access_token_in_cache(self):
        TokenExchangeConfigurationFactory.create(service__api_root=self.api_root)
        submission = SubmissionFactory.create(auth_info__plugin="digid_oidc")

        self.assertIsNone(TokenAccessAuth.for_request(self.url, submission))
