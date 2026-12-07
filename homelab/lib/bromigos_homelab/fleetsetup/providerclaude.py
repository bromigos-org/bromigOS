import base64
import importlib
import json
import os
import pwd
import secrets
import subprocess
import tempfile
from pathlib import Path

from .. import secretstore
from ..business import manifest
from .config import SetupConfig, SetupError
from .operations import kubectl

ACCOUNTS = Path("/var/lib/bromigos/fleet/accounts")


def configured(company_id: str) -> tuple[int, ...]:
    directory = ACCOUNTS / company_id
    result = []
    if directory.is_symlink():
        return ()
    try:
        for path in directory.iterdir():
            stat = path.stat()
            if (path.name.isdigit() and 1 <= int(path.name) <= 99 and not path.is_symlink()
                    and stat.st_uid == 0 and not stat.st_mode & 0o022):
                result.append(int(path.name))
    except OSError:
        return ()
    return tuple(sorted(result))


def project(config: SetupConfig, number: int) -> None:
    company_id = manifest.load(config.company_manifest)["id"]
    try:
        token = secretstore.open_store(config={"backend": "local"}).get(account_name(company_id, number))
    except secretstore.SecretError as error:
        raise SetupError("Cannot read the signed-in Claude account from encrypted storage.") from error
    document = {"apiVersion": "v1", "kind": "Secret", "metadata": {"name": "fleet-accounts", "namespace": "fleet-" + company_id},
                "type": "Opaque", "data": {f"claude_{number}": base64.b64encode(token.encode()).decode()}}
    kubectl(config, ["apply", "--server-side", f"--field-manager=bromigos-claude-{number}", "-f", "-"], json.dumps(document))
    directory = ACCOUNTS / company_id
    directory.mkdir(parents=True, exist_ok=True, mode=0o755)
    marker = directory / str(number)
    with tempfile.NamedTemporaryFile(mode="w", dir=directory, delete=False) as stream:
        temporary = Path(stream.name)
        stream.write("configured\n")
    temporary.chmod(0o644)
    temporary.replace(marker)


def owner() -> pwd.struct_passwd:
    uid = os.environ.get("SUDO_UID", os.environ.get("PKEXEC_UID", ""))
    if not uid.isdigit() or int(uid) == 0:
        raise SetupError("Start Claude account setup with sudo from your own desktop user, not a root login.")
    try:
        person = pwd.getpwuid(int(uid))
        binary = Path("/usr/bin/claude").resolve(strict=True)
        stat = binary.stat()
        if stat.st_uid != 0 or stat.st_mode & 0o022:
            raise SetupError("Install the root-owned Claude Code package before account setup.")
    except (KeyError, OSError) as error:
        raise SetupError("Cannot find your user account or the installed Claude Code program.") from error
    return person


def account_name(company_id: str, number: int) -> str:
    if not 1 <= number <= 99:
        raise SetupError("Choose a Claude account number from 1 to 99.")
    return f"fleet/{company_id}-claude-{number}"


def login(company_id: str, number: int) -> None:
    person = owner()
    try:
        connect = importlib.import_module("bromigos_claude_connect")
    except ModuleNotFoundError as error:
        raise SetupError("Install bromigos-core to use the credential-safe Claude sign-in helper.") from error
    shield = connect.Shield()
    argv = ("/usr/bin/runuser", "-u", person.pw_name, "--", "/usr/bin/env", "-i",
            f"HOME={person.pw_dir}", "PATH=/usr/bin:/bin", "TERM=xterm-256color", "/usr/bin/claude", "setup-token")
    try:
        code = connect.run_setup_token(shield, argv=argv)
    except connect.Problem as error:
        raise SetupError("Claude sign-in did not finish; retry from your own terminal.") from error
    token = shield.token()
    if code or not connect.TOKEN_RE.fullmatch(token):
        raise SetupError("Claude did not return a complete setup token; nothing was stored.")
    try:
        secretstore.open_store(config={"backend": "local"}).put(account_name(company_id, number), token)
    except secretstore.SecretError as error:
        raise SetupError("Cannot save the Claude account in this machine's encrypted secret store.") from error


def probe(company_id: str, number: int, model: str) -> None:
    person = owner()
    try:
        token = secretstore.open_store(config={"backend": "local"}).get(account_name(company_id, number))
    except secretstore.SecretError as error:
        raise SetupError("Sign in to this company's Claude account before probing it.") from error
    nonce = secrets.token_hex(12)
    with tempfile.TemporaryDirectory(prefix="fleet-claude-probe-") as directory:
        os.chown(directory, person.pw_uid, person.pw_gid)
        env = {"PATH": "/usr/bin:/bin", "HOME": directory, "CLAUDE_CONFIG_DIR": directory,
               "CLAUDE_CODE_OAUTH_TOKEN": token, "TERM": "dumb"}
        argv = ["/usr/bin/claude", "-p", f"Reply with exactly this text and nothing else: {nonce}",
                "--output-format", "json", "--tools", ""]
        if model != "default":
            argv += ["--model", model]
        try:
            result = subprocess.run(argv, env=env, cwd=directory, user=person.pw_uid, group=person.pw_gid,
                                    extra_groups=[], capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL, check=False)
            reply = json.loads(result.stdout)
            if result.returncode or reply.get("is_error") or str(reply.get("result", "")).strip() != nonce:
                raise SetupError("Claude account probe failed; raw provider output is omitted.")
        except (OSError, ValueError, AttributeError, subprocess.TimeoutExpired) as error:
            raise SetupError("Claude account probe did not complete successfully.") from error
