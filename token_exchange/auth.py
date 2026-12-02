from dataclasses import dataclass
from typing import Self

from django.core.cache import cache

import requests
from mozilla_django_oidc_db.registry import register as oidc_registry
from requests.auth import AuthBase
from zgw_consumers.models import Service

from openforms.authentication.registry import register as registry
from openforms.contrib.auth_oidc.plugin import OIDCAuthentication
from openforms.submissions.models import Submission

from .models import TokenExchangeConfiguration

# Docs https://www.keycloak.org/docs/latest/securing_apps/#_token-exchange
GRANT_TYPE = "urn:ietf:params:oauth:grant-type:token-exchange"


@dataclass
class OIDCConfig:
    oidc_rp_client_id: str
    oidc_rp_client_secret: str
    oidc_op_token_endpoint: str


def get_plugin_config(auth_plugin: OIDCAuthentication) -> OIDCConfig:
    oidc_plugin = oidc_registry[auth_plugin.oidc_plugin_identifier]
    client_config = oidc_plugin.get_config()
    assert client_config.oidc_provider is not None
    return OIDCConfig(
        oidc_rp_client_id=client_config.oidc_rp_client_id,
        oidc_rp_client_secret=client_config.oidc_rp_client_secret,
        oidc_op_token_endpoint=client_config.oidc_provider.oidc_op_token_endpoint,
    )


@dataclass(repr=False)
class TokenAccessAuth(AuthBase):
    audience: str
    access_token: str
    plugin_config: OIDCConfig

    @classmethod
    def for_request(cls, url: str, submission: Submission | None) -> Self | None:
        """Build an auth handler if token exchange applies to this request."""
        if submission is None or not submission.is_authenticated:
            return None

        service = Service.get_service(url)
        config = TokenExchangeConfiguration.objects.filter(service=service).first()
        if config is None:
            return None

        access_token = cache.get(f"accesstoken:{submission.uuid}")
        if not access_token:
            return None

        auth_plugin = registry[submission.auth_info.plugin]
        if not isinstance(auth_plugin, OIDCAuthentication):
            return None

        return cls(
            audience=config.audience,
            access_token=access_token,
            plugin_config=get_plugin_config(auth_plugin),
        )

    def __call__(self, request):
        response = requests.post(
            self.plugin_config.oidc_op_token_endpoint,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            data={
                "grant_type": GRANT_TYPE,
                "subject_token": self.access_token,
                "client_id": self.plugin_config.oidc_rp_client_id,
                "client_secret": self.plugin_config.oidc_rp_client_secret,
                "audience": self.audience,
            },
        )
        response.raise_for_status()
        data = response.json()

        request.headers["Authorization"] = data["access_token"]
        return request
