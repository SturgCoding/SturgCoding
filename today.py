"""
Fetches GitHub stats and re-renders dark_mode.svg / light_mode.svg.

Runs daily from .github/workflows/build.yaml.

Environment:
  ACCESS_TOKEN  Fine-grained PAT, read-only. Repository access: All repositories.
                Repository permissions: Metadata (read), Contents (read).
                Needed so private and contributed repos are counted.
  USER_NAME     GitHub login. In Actions this is set from github.repository_owner.

Lines-of-code is expensive (every commit of every repo), so per-repo results are cached in
cache/<sha256(login)>.txt and a repo is only re-crawled when its commit count changes.
Repo names are stored hashed so the cache doesn't publish the names of private repos.
"""
import datetime as dt
import hashlib
import os
import sys
import time
from collections import Counter
from dataclasses import dataclass

import requests

import datasheet

API = 'https://api.github.com/graphql'
CACHE_DIR = 'cache'
ARCHIVE_FILE = os.path.join(CACHE_DIR, 'repository_archive.txt')
COMMENT_LINES = 7  # free-text header lines at the top of the cache file
ALL_AFFILIATIONS = ['OWNER', 'COLLABORATOR', 'ORGANIZATION_MEMBER']
RETRY_STATUS = {403, 429, 502, 503, 504}  # secondary rate limit + gateway timeouts

USER_NAME = os.environ.get('USER_NAME') or os.environ.get('GITHUB_REPOSITORY_OWNER') or 'SturgCoding'
SESSION = requests.Session()
QUERY_COUNT = Counter()


class GitHubError(Exception):
    pass


def sha(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def graphql(name, query, variables, retries=5):
    """POST a GraphQL query, retrying transient failures with exponential backoff."""
    QUERY_COUNT[name] += 1
    for attempt in range(retries):
        try:
            r = SESSION.post(API, json={'query': query, 'variables': variables}, timeout=60)
        except requests.RequestException as e:
            if attempt == retries - 1:
                raise GitHubError(f'{name}: {e}') from e
        else:
            if r.status_code == 200:
                body = r.json()
                if body.get('errors') and not body.get('data'):  # GraphQL errors arrive with HTTP 200
                    raise GitHubError(f"{name}: {body['errors']}")
                return body['data']
            if r.status_code not in RETRY_STATUS or attempt == retries - 1:
                raise GitHubError(f'{name}: HTTP {r.status_code} {r.text[:300]}')
        time.sleep(2 ** attempt * 2)


# --------------------------------------------------------------------------- queries

def user_info(login):
    data = graphql('user_info', '''
    query($login: String!) {
        user(login: $login) { id createdAt followers { totalCount } }
    }''', {'login': login})['user']
    return data['id'], data['createdAt'], data['followers']['totalCount']


def owned_repos_and_stars(login):
    """Number of repos I own and total stars on them (paginated, so >100 repos is fine)."""
    query = '''
    query($login: String!, $cursor: String) {
        user(login: $login) {
            repositories(first: 100, after: $cursor, ownerAffiliations: [OWNER]) {
                totalCount
                nodes { stargazerCount }
                pageInfo { endCursor hasNextPage }
            }
        }
    }'''
    stars, cursor = 0, None
    while True:
        repos = graphql('owned_repos', query, {'login': login, 'cursor': cursor})['user']['repositories']
        stars += sum(n['stargazerCount'] for n in repos['nodes'])
        if not repos['pageInfo']['hasNextPage']:
            return repos['totalCount'], stars
        cursor = repos['pageInfo']['endCursor']


def all_repos(login):
    """Every repo I own, collaborate on or can see via an org, with its default-branch commit count."""
    query = '''
    query($login: String!, $cursor: String, $aff: [RepositoryAffiliation]) {
        user(login: $login) {
            repositories(first: 60, after: $cursor, ownerAffiliations: $aff) {
                nodes {
                    nameWithOwner
                    defaultBranchRef { target { ... on Commit { history { totalCount } } } }
                }
                pageInfo { endCursor hasNextPage }
            }
        }
    }'''  # 60 per page: larger pages tend to 502 on this nested query
    nodes, cursor = [], None
    while True:
        repos = graphql('all_repos', query, {'login': login, 'cursor': cursor, 'aff': ALL_AFFILIATIONS})['user']['repositories']
        nodes += repos['nodes']
        if not repos['pageInfo']['hasNextPage']:
            return nodes
        cursor = repos['pageInfo']['endCursor']


def my_commit_stats(name_with_owner, owner_id):
    """Walk a repo's default-branch history; return (my_commits, additions, deletions)."""
    owner, name = name_with_owner.split('/')
    query = '''
    query($owner: String!, $name: String!, $cursor: String) {
        repository(owner: $owner, name: $name) {
            defaultBranchRef { target { ... on Commit {
                history(first: 100, after: $cursor) {
                    nodes { additions deletions author { user { id } } }
                    pageInfo { endCursor hasNextPage }
                }
            } } }
        }
    }'''
    mine = added = deleted = 0
    cursor = None
    while True:
        ref = graphql('commit_history', query, {'owner': owner, 'name': name, 'cursor': cursor})['repository']['defaultBranchRef']
        if ref is None:  # empty repo
            return 0, 0, 0
        history = ref['target']['history']
        for c in history['nodes']:
            user = (c['author'] or {}).get('user')
            if user and user['id'] == owner_id:
                mine += 1
                added += c['additions']
                deleted += c['deletions']
        if not history['pageInfo']['hasNextPage']:
            return mine, added, deleted
        cursor = history['pageInfo']['endCursor']


# --------------------------------------------------------------------------- cache

DEFAULT_CACHE_HEADER = [
    'Lines-of-code cache for today.py. One line per repository:\n',
    '\n',
    'sha256(owner/name)  total_commits  my_commits  lines_added  lines_deleted\n',
    '\n',
    'A repo is re-crawled only when total_commits changes. Names are hashed so that\n',
    'private repository names are not published. Safe to delete: it will rebuild.\n',
    '\n',
]


def read_cache(path):
    """Return (header_lines, {repo_hash: [total, mine, added, deleted]})."""
    try:
        with open(path, encoding='utf-8') as f:
            lines = f.readlines()
    except FileNotFoundError:
        return DEFAULT_CACHE_HEADER, {}
    rows = {}
    for line in lines[COMMENT_LINES:]:
        parts = line.split()
        if len(parts) == 5 and all(p.isdigit() for p in parts[1:]):
            rows[parts[0]] = [int(p) for p in parts[1:]]
    return lines[:COMMENT_LINES], rows


def write_cache(path, header, rows):
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.writelines(header)
        f.writelines(f'{k} {" ".join(map(str, v))}\n' for k, v in rows.items())


def update_loc_cache(repos, owner_id):
    """
    Refresh cached per-repo stats, only crawling repos whose commit count changed.
    The cache is written in a `finally`, so progress survives a crash or rate limit
    and the next run resumes where this one stopped.
    """
    path = os.path.join(CACHE_DIR, sha(USER_NAME) + '.txt')
    header, old = read_cache(path)
    fresh, crawled = {}, 0
    try:
        for repo in repos:
            key = sha(repo['nameWithOwner'])
            ref = repo['defaultBranchRef']
            total = ref['target']['history']['totalCount'] if ref else 0
            if key in old and old[key][0] == total:
                fresh[key] = old[key]
            elif total == 0:
                fresh[key] = [0, 0, 0, 0]
            else:
                fresh[key] = [total, *my_commit_stats(repo['nameWithOwner'], owner_id)]
                crawled += 1
    finally:
        # keep repo order; fall back to old rows for anything not reached before a crash
        merged = {}
        for repo in repos:
            key = sha(repo['nameWithOwner'])
            if key in fresh or key in old:
                merged[key] = fresh.get(key, old.get(key))
        write_cache(path, header, merged)
    return merged, crawled


def read_archive():
    """
    Deleted repos I contributed to, kept at their last known values.
    Lines in the archive that don't have 5 numeric-ish fields (comments) are skipped.
    Returns (repo_count, my_commits, added, deleted).
    """
    if not os.path.exists(ARCHIVE_FILE):
        return 0, 0, 0, 0
    count = commits = added = deleted = 0
    with open(ARCHIVE_FILE, encoding='utf-8') as f:
        for line in f:
            parts = line.split()
            if len(parts) == 5 and all(p.isdigit() for p in parts[1:]):
                count += 1
                commits += int(parts[2])
                added += int(parts[3])
                deleted += int(parts[4])
    return count, commits, added, deleted


# --------------------------------------------------------------------------- main

def years_since(iso_timestamp):
    created = dt.datetime.fromisoformat(iso_timestamp)  # 3.11+ understands the trailing 'Z'
    return (dt.datetime.now(dt.UTC) - created).days / 365.25


@dataclass
class Timer:
    label: str

    def __enter__(self):
        self.start = time.perf_counter()

    def __exit__(self, *_):
        print(f'   {self.label:<22}{time.perf_counter() - self.start:>9.3f} s')


def main():
    token = os.environ.get('ACCESS_TOKEN')
    if not token:
        sys.exit('ACCESS_TOKEN is not set. For a local preview without a token, run: python datasheet.py')
    SESSION.headers['Authorization'] = f'bearer {token}'

    print(f'Building datasheet for {USER_NAME}')
    with Timer('account'):
        owner_id, created_at, followers = user_info(USER_NAME)
    with Timer('owned repos + stars'):
        owned, stars = owned_repos_and_stars(USER_NAME)
    with Timer('repo list'):
        repos = all_repos(USER_NAME)
    with Timer('lines of code'):
        rows, crawled = update_loc_cache(repos, owner_id)
    arch_repos, arch_commits, arch_add, arch_del = read_archive()

    stats = datasheet.Stats(
        repos=owned,
        contributed=len(repos) + arch_repos,
        commits=sum(r[1] for r in rows.values()) + arch_commits,
        stars=stars,
        followers=followers,
        loc_add=sum(r[2] for r in rows.values()) + arch_add,
        loc_del=sum(r[3] for r in rows.values()) + arch_del,
        years=years_since(created_at),
        updated=dt.date.today(),
    )
    datasheet.write_all(stats)

    print(f'   {crawled} of {len(repos)} repos re-crawled; the rest came from cache')
    print(f'   {sum(QUERY_COUNT.values())} GraphQL calls: {dict(QUERY_COUNT)}')
    print(f'   {stats}')


if __name__ == '__main__':
    main()
