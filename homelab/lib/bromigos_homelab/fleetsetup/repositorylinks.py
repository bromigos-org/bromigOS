import re
from enum import StrEnum
from typing import assert_never
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from bromigos_homelab.business.setup import RUNNER_PERMISSIONS, new_app_url

from .config import SetupError
from .result import Result


class Role(StrEnum):
    RUNNER = 'runner'
    AGENT = 'agent'


def links(org: str, slug: str, role: str) -> Result:
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9-]{0,38}', org) or not re.fullmatch(r'[a-z0-9][a-z0-9-]{0,99}', slug):
        raise SetupError('Enter your GitHub organisation and the selected App slug first.')
    try:
        selected = Role(role)
    except ValueError as error:
        raise SetupError('Select the runner or agent App role.') from error
    match selected:
        case Role.RUNNER:
            permissions = RUNNER_PERMISSIONS
            description = 'Register this company’s self-hosted fleet runners.'
        case Role.AGENT:
            permissions = {'contents': 'write', 'issues': 'write', 'pull_requests': 'write',
                           'checks': 'read', 'actions': 'read', 'statuses': 'read', 'metadata': 'read'}
            description = 'Run this company’s coding workflows.'
        case unreachable:
            assert_never(unreachable)
    url = urlsplit(new_app_url(org, slug, permissions))
    query = dict(parse_qsl(url.query))
    query['description'] = description
    return Result(True, 'configured', actions=(
        urlunsplit(url._replace(query=urlencode(query))),
        f'https://github.com/apps/{slug}/installations/new',
        f'https://github.com/organizations/{org}/settings/apps/{slug}',
        ('Create your private App, generate its PEM, then install it on your organisation. '
         'Return to Check GitHub identity before saving the company.')))
