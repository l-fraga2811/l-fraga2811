#!/usr/bin/env python3
"""Lightweight GitHub GraphQL stats updater for Swiss Grid profile SVGs."""

import datetime
import json
import os
import re
import sys
import urllib.request

GRAPHQL_URL = "https://api.github.com/graphql"
SVG_FILES = ("dark_mode.svg", "light_mode.svg")


def gql(token: str, query: str, variables: dict | None = None) -> dict:
    payload = json.dumps({"query": query, "variables": variables or {}}).encode("utf-8")
    req = urllib.request.Request(
        GRAPHQL_URL,
        data=payload,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "profile-stats-updater",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    if "errors" in data and not data.get("data"):
        raise RuntimeError(f"GraphQL error: {data['errors']}")
    return data["data"]


def fetch_stats(token: str, user_name: str) -> dict:
    # Prefer `viewer` when token belongs to user_name so private/org commits are included.
    use_viewer = False
    try:
        v = gql(token, "{ viewer { login } }")["viewer"]
        if v and v.get("login", "").lower() == user_name.lower():
            use_viewer = True
    except Exception:
        use_viewer = False

    if use_viewer:
        meta = gql(
            token,
            """
            {
              viewer {
                createdAt
                pullRequests { totalCount }
                repositories(ownerAffiliations: OWNER) { totalCount }
                repositoriesContributedTo(includeUserRepositories: false) { totalCount }
              }
            }
            """,
        )["viewer"]
    else:
        meta = gql(
            token,
            """
            query($login: String!) {
              user(login: $login) {
                createdAt
                pullRequests { totalCount }
                repositories(ownerAffiliations: OWNER) { totalCount }
                repositoriesContributedTo(includeUserRepositories: false) { totalCount }
              }
            }
            """,
            {"login": user_name},
        )["user"]

    start_year = int(meta["createdAt"][:4])
    current_year = datetime.datetime.now(datetime.timezone.utc).year

    total_commits = 0
    year_commits = 0

    for year in range(start_year, current_year + 1):
        variables = {
            "from": f"{year}-01-01T00:00:00Z",
            "to": f"{year}-12-31T23:59:59Z",
        }
        if use_viewer:
            cc = gql(
                token,
                """
                query($from: DateTime!, $to: DateTime!) {
                  viewer {
                    contributionsCollection(from: $from, to: $to) {
                      totalCommitContributions
                      restrictedContributionsCount
                    }
                  }
                }
                """,
                variables,
            )["viewer"]["contributionsCollection"]
        else:
            variables["login"] = user_name
            cc = gql(
                token,
                """
                query($login: String!, $from: DateTime!, $to: DateTime!) {
                  user(login: $login) {
                    contributionsCollection(from: $from, to: $to) {
                      totalCommitContributions
                      restrictedContributionsCount
                    }
                  }
                }
                """,
                variables,
            )["user"]["contributionsCollection"]

        count = int(cc["totalCommitContributions"]) + int(cc["restrictedContributionsCount"])
        total_commits += count
        if year == current_year:
            year_commits = count

    return {
        "commit_data": f"{total_commits:,}",
        "commit_data_1year": f"{year_commits:,}",
        "pr_data": f"{int(meta['pullRequests']['totalCount']):,}",
        "repo_data": f"{int(meta['repositories']['totalCount']):,}",
        "contrib_data": f"{int(meta['repositoriesContributedTo']['totalCount']):,}",
        "commit_year": str(current_year),
        "year_badge": str(current_year),
    }


def update_svg(path: str, values: dict) -> None:
    with open(path, "r", encoding="utf-8") as fh:
        content = fh.read()
    for elem_id, value in values.items():
        pattern = re.compile(rf'(id="{re.escape(elem_id)}"[^>]*>)([^<]*)(</(?:text|tspan)>)')
        content, count = pattern.subn(rf"\g<1>{value}\g<3>", content, count=1)
        if count == 0:
            raise RuntimeError(f"Element id={elem_id!r} not found in {path}")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(content)


def main() -> int:
    token = os.environ.get("ACCESS_TOKEN", "").strip()
    user_name = os.environ.get("USER_NAME", "l-fraga2811").strip()
    if not token:
        print("ACCESS_TOKEN is required", file=sys.stderr)
        return 1

    stats = fetch_stats(token, user_name)
    for svg in SVG_FILES:
        update_svg(svg, stats)
    print("Updated SVGs:", json.dumps(stats))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
