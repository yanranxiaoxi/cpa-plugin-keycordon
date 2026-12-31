"""Build a protected SDK release as the next plugin patch, without a long-lived token."""
import json
import os
from pathlib import Path
import re
import subprocess

CORE = 'gitlab.soraharu.com/XiaoXi/keycordon'
STABLE = re.compile(r'v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)')


def run(*args, **kwargs):
    subprocess.run(args, check=True, **kwargs)


def output(*args):
    return subprocess.check_output(args, text=True).strip()


def version(tag):
    match = STABLE.fullmatch(tag)
    if not match:
        raise ValueError('Expected a stable vX.Y.Z tag')
    return tuple(map(int, match.groups()))


def latest(tags):
    return max((t for t in tags if STABLE.fullmatch(t)), key=version)


def next_patch(tag):
    major, minor, patch = version(tag)
    return f'v{major}.{minor}.{patch + 1}'


def validate_release(tag, sha, refs):
    version(tag)
    if not re.fullmatch('[0-9a-f]{40}', sha):
        raise ValueError('Invalid SDK commit')
    prefix = 'refs/tags/'
    newest = latest(ref[len(prefix):] for ref in refs if ref.startswith(prefix))
    ref = prefix + tag
    if tag != newest or refs.get(ref + '^{}', refs.get(ref)) != sha:
        raise ValueError('SDK tag is stale or does not match the upstream commit')


def dependency(ref):
    mod = output('git', 'show', ref + ':go.mod')
    return re.search(r'(?m)^\s*(?:require\s+)?' + re.escape(CORE) + r'\s+(\S+)', mod)[1]


def release(tag, sha):
    refs = output('git', 'ls-remote', '--tags', f'https://{CORE}.git')
    validate_release(tag, sha, {ref: commit for commit, ref in (row.split() for row in refs.splitlines())})
    # Refresh under the resource lock. Never force a tag or overwrite a newer main.
    run('git', 'fetch', '--tags', 'origin', 'refs/heads/main:refs/remotes/origin/main')
    remote_tags = output('git', 'ls-remote', '--refs', '--tags', 'origin')
    previous = latest(row.split()[1].removeprefix('refs/tags/') for row in remote_tags.splitlines())
    retry = dependency(previous) == tag
    if retry:
        plugin = previous
        run('git', 'checkout', '--detach', plugin)
    else:
        plugin = next_patch(previous)
        run('git', 'checkout', '--detach', 'origin/main')
        run('go', 'get', CORE + '/sdk@' + tag)
        run('go', 'mod', 'tidy')
        run('git', 'add', 'go.mod', 'go.sum')
        run('git', '-c', 'user.name=久治明千树汐', '-c', 'user.email=admin@soraharu.com',
            'commit', '--allow-empty', '-m', f'build: update KeyCordon SDK to {tag}')
    module = json.loads(output('go', 'list', '-mod=readonly', '-m', '-json', CORE))
    if module.get('Version') != tag or 'Replace' in module or dependency('HEAD') != tag:
        raise ValueError('Unexpected SDK module resolution')
    commit = output('git', 'rev-parse', 'HEAD')
    print(f'KeyCordon {tag} -> plugin {plugin} ({commit})', flush=True)
    run('go', 'test', '-mod=readonly', './...')
    run('python3', '-B', 'ci/prune_test.py')
    env = dict(os.environ, CI_COMMIT_TAG=plugin, CI_COMMIT_SHA=commit)
    run('bash', 'ci/build.sh', env=env)
    if not retry:
        # Job-token pushes do not create pipelines. This job publishes the tag itself.
        run('git', 'push', '--atomic', 'origin', 'HEAD:refs/heads/main', 'HEAD:refs/tags/' + plugin)
    run('python3', 'ci/publish.py', env=env)
    Path('patch.env').write_text(f'PLUGIN_PATCH_TAG={plugin}\nPLUGIN_PATCH_SHA={commit}\n')


if __name__ == '__main__':
    env = os.environ
    if (env.get('CI_PROJECT_PATH') != 'XiaoXi/cpa-plugin-keycordon' or
            env.get('CI_PIPELINE_SOURCE') != 'pipeline' or env.get('CI_COMMIT_BRANCH') != 'main' or
            env.get('CI_COMMIT_REF_PROTECTED') != 'true'):
        raise SystemExit('Only protected downstream main builds can release a patch')
    release(env['KEYCORDON_RELEASE_TAG'], env['KEYCORDON_RELEASE_SHA'])
