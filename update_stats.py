#!/usr/bin/env python3
"""Atualiza os números do card Swiss Grid (dark_mode.svg / light_mode.svg).

Leve e rápido: usa só a biblioteca padrão do Python e poucas chamadas GraphQL.
Métricas: 01// contribuições (todos os anos), 02// contribuições do ano atual,
03// pull requests, 04// repositórios e repositórios com contribuição.
"""
import datetime
import json
import os
import re
import urllib.request

API = "https://api.github.com/graphql"
TOKEN = os.environ.get("ACCESS_TOKEN") or os.environ.get("GITHUB_TOKEN")
USER_NAME = os.environ.get("USER_NAME") or os.environ.get("GITHUB_REPOSITORY_OWNER")
SVGS = ["dark_mode.svg", "light_mode.svg"]


def graphql(query, variables=None):
    body = json.dumps({"query": query, "variables": variables or {}}).encode()
    req = urllib.request.Request(API, data=body, method="POST", headers={
        "Authorization": "bearer " + TOKEN,
        "Content-Type": "application/json",
        "User-Agent": "profile-stats",
    })
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read().decode())
    if data.get("errors"):
        raise SystemExit("GraphQL error: " + json.dumps(data["errors"]))
    return data["data"]["user"]


def iso(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def contributions(start, end):
    """Soma o calendário de contribuições em janelas de até 1 ano (limite da API)."""
    query = """
    query($login: String!, $from: DateTime!, $to: DateTime!) {
      user(login: $login) {
        contributionsCollection(from: $from, to: $to) {
          contributionCalendar { totalContributions }
        }
      }
    }"""
    total = 0
    while start < end:
        chunk_end = min(start + datetime.timedelta(days=364), end)
        user = graphql(query, {"login": USER_NAME, "from": iso(start), "to": iso(chunk_end)})
        total += user["contributionsCollection"]["contributionCalendar"]["totalContributions"]
        start = chunk_end + datetime.timedelta(seconds=1)
    return total


def profile_counts():
    query = """
    query($login: String!) {
      user(login: $login) {
        createdAt
        pullRequests { totalCount }
        repositories(ownerAffiliations: OWNER) { totalCount }
        repositoriesContributedTo(includeUserRepositories: false) { totalCount }
      }
    }"""
    return graphql(query, {"login": USER_NAME})


def set_text(svg, element_id, value):
    pattern = re.compile(r'(<[^>]*\bid="' + re.escape(element_id) + r'"[^>]*>)[^<]*(</)')
    return pattern.subn(lambda m: m.group(1) + value + m.group(2), svg)


def main():
    if not TOKEN or not USER_NAME:
        raise SystemExit("Defina ACCESS_TOKEN e USER_NAME.")
    info = profile_counts()
    created = datetime.datetime.strptime(info["createdAt"], "%Y-%m-%dT%H:%M:%SZ")
    now = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)
    year = now.year

    values = {
        "commit_data": contributions(created, now),
        "commit_data_1year": contributions(datetime.datetime(year, 1, 1), now),
        "pr_data": info["pullRequests"]["totalCount"],
        "repo_data": info["repositories"]["totalCount"],
        "contrib_data": info["repositoriesContributedTo"]["totalCount"],
        "commit_year": year,
        "year_badge": year,
    }
    formatted = {k: (f"{v:,}" if isinstance(v, int) and k not in ("commit_year", "year_badge") else str(v))
                 for k, v in values.items()}

    for name in SVGS:
        if not os.path.exists(name):
            continue
        with open(name, encoding="utf-8") as f:
            svg = f.read()
        for key, value in formatted.items():
            svg, _ = set_text(svg, key, value)
        with open(name, "w", encoding="utf-8") as f:
            f.write(svg)

    print("Stats atualizadas: " + ", ".join(f"{k}={v}" for k, v in formatted.items()))


if __name__ == "__main__":
    main()
