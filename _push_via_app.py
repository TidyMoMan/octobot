#!/usr/bin/env python3
"""One-shot push of the octobot repo using the mo-arthur-agent GitHub App
installation token (same mint flow as github_backup.py). Token lives only in
the process env via GIT_ASKPASS; nothing written to URLs/logs."""
import os, time, json, subprocess, tempfile
import jwt, requests

PEM_PATH = "/home/mo/mo-arthur-agent.2026-07-31.private-key.pem"
APP_ID = "4453054"
INSTALL_ID = "150466146"
REPO = "/home/mo/octobot"
BRANCH = "main"
GIT_NAME = "mo"
GIT_EMAIL = "77814251+TidyMoMan@users.noreply.github.com"


def mint_token():
    key = open(PEM_PATH).read()
    now = int(time.time())
    jwt_tok = jwt.encode({"iat": now - 60, "exp": now + 540, "iss": APP_ID},
                         key, algorithm="RS256")
    r = requests.post(
        f"https://api.github.com/app/installations/{INSTALL_ID}/access_tokens",
        headers={"Authorization": f"Bearer {jwt_tok}",
                 "Accept": "application/vnd.github+json"},
        timeout=20,
    )
    r.raise_for_status()
    return r.json()["token"]


def run_git(args, token=None):
    env = dict(os.environ)
    env["GIT_TERMINAL_PROMPT"] = "0"
    askpass = None
    if token:
        askpass = tempfile.NamedTemporaryFile(mode="w", suffix=".sh", delete=False)
        askpass.write('#!/bin/sh\necho "$GIT_TOK"\n')
        askpass.close()
        os.chmod(askpass.name, 0o700)
        env["GIT_ASKPASS"] = askpass.name
        env["GIT_TOK"] = token
    p = subprocess.run(["git"] + args, cwd=REPO, env=env,
                       capture_output=True, text=True)
    if askpass:
        try:
            os.unlink(askpass.name)
        except OSError:
            pass
    return p


def main():
    run_git(["config", "user.name", GIT_NAME])
    run_git(["config", "user.email", GIT_EMAIL])
    token = mint_token()
    pu = run_git(["push", "origin", BRANCH], token=token)
    out = (pu.stdout + pu.stderr).replace(token, "<TOKEN>")
    print("push rc:", pu.returncode)
    print(out.strip()[:500])


if __name__ == "__main__":
    main()
