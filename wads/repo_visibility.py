"""Who can read the repository a GitHub Actions run belongs to: public, private or unknown.

What CI puts on a public site is public, whatever the repository is. So the defaults that
publish (:meth:`wads.ci_config.CIConfig.docs_site`) ask here first, and only
:data:`PUBLIC` lets a default publish: :data:`PRIVATE` (GitHub's "internal" included) and
:data:`UNKNOWN` do not.

Two readings, the newest wins:

- **live**: GitHub's API, asked when the caller gives a token. Three short attempts.
- **the event** that started the run. It is a snapshot: a re-run gets the event of the
  first attempt, however long ago that was, so the event only answers for a first attempt.

It runs inside an action, from a checkout: the standard library only.
"""

from __future__ import annotations

import http.client
import json
import os
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping
from typing import Optional

PUBLIC = "public"
PRIVATE = "private"
UNKNOWN = "unknown"

API_URL = "https://api.github.com"
LIVE_ATTEMPTS = 3
LIVE_TIMEOUT_SEC = 10
LIVE_PAUSE_SEC = 2


def in_github_actions(environ: Mapping[str, str] = os.environ) -> bool:
    """Whether this process is a step of a workflow run.

    >>> in_github_actions({"GITHUB_ACTIONS": "true"}), in_github_actions({})
    (True, False)
    """
    return environ.get("GITHUB_ACTIONS") == "true"


def visibility_of(repository) -> str:
    """The visibility in a ``repository`` object of GitHub's API or of an event.

    Public only when nothing in it says otherwise; an "internal" repository is private.

    >>> visibility_of({"private": False, "visibility": "public"})
    'public'
    >>> visibility_of({"private": True, "visibility": "internal"})
    'private'
    >>> visibility_of({}), visibility_of(None), visibility_of({"private": None})
    ('unknown', 'unknown', 'unknown')
    """
    if not isinstance(repository, Mapping):
        return UNKNOWN
    private = repository.get("private")
    visibility = repository.get("visibility", PUBLIC if private is False else None)
    if private is False and visibility == PUBLIC:
        return PUBLIC
    if private is True or visibility in (PRIVATE, "internal"):
        return PRIVATE
    return UNKNOWN


def repository_visibility(
    environ: Mapping[str, str] = os.environ,
    *,
    token: str = "",
    read_live: Optional[Callable[[Mapping[str, str], str], str]] = None,
) -> str:
    """:data:`PUBLIC`, :data:`PRIVATE` or :data:`UNKNOWN`, for the run ``environ`` describes.

    ``token`` lets the API be asked; without one only the event answers.

    >>> live = lambda answer: lambda environ, token: answer
    >>> repository_visibility({}, token="t", read_live=live("private"))
    'private'
    >>> repository_visibility({}, token="t", read_live=live("unknown"))
    'unknown'
    """
    if token:
        live = (read_live or _read_live)(environ, token)
        if live != UNKNOWN:
            return live
    if environ.get("GITHUB_RUN_ATTEMPT") != "1":
        return UNKNOWN
    if token:
        print(
            "::notice title=Repository visibility::GitHub's API did not say whether the "
            "repository is public: the event that started this run answers."
        )
    return _read_event(environ)


def _read_event(environ: Mapping[str, str]) -> str:
    try:
        with open(environ["GITHUB_EVENT_PATH"], encoding="utf-8") as f:
            event = json.load(f)
    except (KeyError, OSError, ValueError):
        return UNKNOWN
    return visibility_of(event.get("repository") if isinstance(event, dict) else None)


def _read_live(environ: Mapping[str, str], token: str) -> str:
    repo = environ.get("GITHUB_REPOSITORY")
    if not repo:
        return UNKNOWN
    return visibility_on_github(
        repo, token=token, api_url=environ.get("GITHUB_API_URL") or API_URL
    )


def visibility_on_github(repo: str, *, token: str = "", api_url: str = API_URL) -> str:
    """The visibility of ``repo`` (``OWNER/NAME``) now, as GitHub's API tells it.

    Without a ``token`` a public repository is seen, and any other is :data:`UNKNOWN`.
    """
    headers = {"Accept": "application/vnd.github+json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(f"{api_url}/repos/{repo}", headers=headers)
    for attempt in range(LIVE_ATTEMPTS):
        if attempt:
            time.sleep(LIVE_PAUSE_SEC)
        try:
            with urllib.request.urlopen(request, timeout=LIVE_TIMEOUT_SEC) as response:
                return visibility_of(json.load(response))
        except urllib.error.HTTPError as e:
            if e.code < 500 and e.code != 429:  # refused: asking again changes nothing
                return UNKNOWN
        except (OSError, ValueError, http.client.HTTPException):
            pass  # no answer, or one cut short
    return UNKNOWN
