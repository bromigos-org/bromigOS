import re
from collections.abc import Callable
from pathlib import Path
from typing import TypedDict

from bromigos_settings import Context
from gi.repository import Gtk


class Reply(TypedDict, total=False):
    ok: bool
    fingerprint: str
    control_repo: str
    actions: list[str]
    blockers: list[str]


def build_app_links(ctx: Context, page: Gtk.Widget, identity: Callable[[], tuple[str, str, str]]) -> None:
    group = ctx.group(page, 'Create and install your GitHub Apps',
                      'Use the organisation and App slugs entered above. GitHub opens in your browser; you approve each step there.',
                      hint='After creating each App, generate its private-key PEM and install the App on your organisation')
    detail = Gtk.Label(xalign=0, wrap=True, selectable=True)
    group.add(detail)

    def open_link(role: str, index: int) -> None:
        org, agent, runner = identity()
        def ready(doc: Reply | None, error: str) -> None:
            if doc and doc.get('ok'):
                ctx.open_url(doc['actions'][index])
                detail.set_label(doc['actions'][-1])
            else:
                detail.set_label('\n'.join(doc.get('blockers', [])) if doc else error)
        ctx.json(['bromigos', 'fleet', 'repository', 'app-links', '--org', org, '--slug',
                  agent if role == 'agent' else runner, '--role', role, '--json'], ready)

    for role, title in (('runner', 'Runner App'), ('agent', 'Agent App')):
        controls = Gtk.Box(spacing=8)
        for label, index in (('Create App', 0), ('Install App', 1), ('App settings', 2)):
            controls.append(ctx.button(label, lambda r=role, i=index: open_link(r, i), f'Open your {title} in GitHub'))
        ctx.row(group, title, control=controls)


def build_repository(ctx: Context, page: Gtk.Widget, request: Callable[[], str]) -> None:
    group = ctx.group(page, 'Publish to your control repository',
                      'Prepare and save the runtime request first. Review publication, then open a pull request in your own repository.',
                      hint='Keeps unrelated files and leaves the scheduler disabled; merging is your decision in GitHub')
    message = ctx.note(group, 'No publication reviewed yet.')
    detail = Gtk.Label(xalign=0, wrap=True, selectable=True)
    group.add(detail)
    fingerprint = ''
    reviewed_request = ''
    pull_url = ''
    busy = False

    def invoke(operation: str) -> None:
        nonlocal busy, fingerprint, pull_url
        if busy:
            return
        selected = str(Path(request()).expanduser())
        if operation == 'publish' and (not fingerprint or reviewed_request != selected):
            fingerprint = ''
            publish.set_sensitive(False)
            detail.set_label('The setup request changed. Review publication again.')
            return
        argv = ['bromigos', 'fleet', 'repository', operation, selected, '--json']
        if operation == 'publish':
            argv.extend(['--expected-plan', fingerprint])
        busy = True
        fingerprint = ''
        pull_url = ''
        group.set_sensitive(False)
        message.set_title('Reviewing publication…' if operation == 'plan' else 'Publishing review PR…')

        def done(doc: Reply | None, error: str) -> None:
            nonlocal busy, fingerprint, reviewed_request, pull_url
            busy = False
            group.set_sensitive(True)
            fingerprint = doc.get('fingerprint', '') if operation == 'plan' and doc and doc.get('ok') else ''
            reviewed_request = selected
            publish.set_sensitive(bool(fingerprint))
            actions = doc.get('actions', []) if doc else []
            repo = doc.get('control_repo', '') if doc else ''
            pull_url = next((url for url in actions if re.fullmatch(r'https://github\.com/' + re.escape(repo) + r'/pull/[1-9][0-9]*', url)), '')
            open_pr.set_sensitive(bool(pull_url))
            message.set_title('Publication reviewed' if fingerprint else 'Review your pull request in GitHub' if pull_url else
                              'Repository configured' if doc and doc.get('ok') else 'Publication needs attention')
            detail.set_label('\n'.join(([f'Repository: {repo}'] if repo else []) + [*doc.get('blockers', []), *actions]) if doc else error)

        ctx.json(['timeout', '600', *argv], done)

    review = ctx.button('Review publication', lambda: invoke('plan'), 'Check source, repository identity and GitHub settings without changing them')
    publish = ctx.button('Publish review PR', lambda: invoke('publish'), 'Configure the reviewed repository and create a pull request; does not merge or activate')
    open_pr = ctx.button('Open review PR', lambda: ctx.open_url(pull_url), 'Review and merge in GitHub, then return to Refresh status')
    publish.set_sensitive(False)
    open_pr.set_sensitive(False)
    for title, button in (('Review the destination', review), ('Publish the reviewed source', publish), ('Merge in GitHub', open_pr)):
        ctx.row(group, title, control=button)
