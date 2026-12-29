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
    rp_client_id: str
    rp_client_secret: str
    op_token_endpoint: str


def get_plugin_config(auth_plugin: OIDCAuthentication) -> OIDCConfig:
    oidc_plugin = oidc_registry[auth_plugin.oidc_plugin_identifier]
    client_config = oidc_plugin.get_config()
    assert client_config.oidc_provider is not None
    return OIDCConfig(
        rp_client_id=client_config.oidc_rp_client_id,
        rp_client_secret=client_config.oidc_rp_client_secret,
        op_token_endpoint=client_config.oidc_provider.oidc_op_token_endpoint,
    )


class TokenAccessAuth(AuthBase):
    def __init__(self, audience: str, access_token: str, oidc_config: OIDCConfig):
        self.audience = audience
        self.access_token = access_token
        self.oidc_config = oidc_config

    @classmethod
    def for_request(cls, url: str, submission: Submission | None) -> Self | None:
        """
        Build an auth handler if token exchange applies to this request.

        Token exchange is only relevant for authenticated submissions with
        OpenID-Connect based authentication plugins, otherwise there is no access token
        to exchange.

        Additionally, a service must be defined for the target URL *and* token exchange
        must be configured for this service.
        """
        if (
            submission is None
            or not submission.is_authenticated
            or not isinstance(
                auth_plugin := registry[submission.auth_info.plugin], OIDCAuthentication
            )
            or not (access_token := cache.get(f"accesstoken:{submission.uuid}"))
            or not (service := Service.get_service(url))
            or (
                config := TokenExchangeConfiguration.objects.filter(
                    service=service
                ).first()
            )
            is None
        ):
            return None

        return cls(
            audience=config.audience,
            access_token=access_token,
            oidc_config=get_plugin_config(auth_plugin),
        )

    def __call__(self, request: requests.PreparedRequest) -> requests.PreparedRequest:
        response = requests.post(
            self.oidc_config.op_token_endpoint,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            data={
                "grant_type": GRANT_TYPE,
                "subject_token": self.access_token,
                "client_id": self.oidc_config.rp_client_id,
                "client_secret": self.oidc_config.rp_client_secret,
                "audience": self.audience,
            },
        )
        response.raise_for_status()
        data = response.json()

        request.headers["Authorization"] = data["access_token"]
        return request
