"""Resolve explicit private route overrides. This module never sends requests."""

import re
from urllib.parse import quote, urlsplit

from .gateway import read_json


PLACEHOLDER_HOST = "u-tokyo.edu"
ROUTES = read_json("service_routes.json")["routes"]
TOKEN = re.compile(r"\{([a-z_]+)\}")


class EndpointBindings:
    def __init__(self, overrides):
        unknown = overrides.keys() - ROUTES.keys()
        if unknown:
            raise ValueError("Unknown route identifier")
        self.overrides = dict(overrides)

    def url(self, route_id, **variables):
        if route_id not in self.overrides:
            raise ValueError("An explicit private URL is required for this route")
        template = self.overrides[route_id]
        expected = set(TOKEN.findall(template))
        if set(variables) != expected:
            raise ValueError("URL template variables do not match the binding")
        url = TOKEN.sub(lambda match: quote(str(variables[match[1]]), safe=""), template)
        parsed = urlsplit(url)
        host = (parsed.hostname or "").rstrip(".").casefold()
        if (parsed.scheme != "https" or not host or parsed.username or parsed.password
                or host == PLACEHOLDER_HOST or host.endswith("." + PLACEHOLDER_HOST)):
            raise ValueError("A private HTTPS URL is required; reference URLs are never executable")
        return url
