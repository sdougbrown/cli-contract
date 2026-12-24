# Releasing an SDK

Use a clean `main` matching `origin/main`, Python 3.11+ (`python3`), Git, Make,
and the [selected SDK's test prerequisites](README.md#implementations). Run
one release at a time. Do not run these commands from a pull request.

| Command | Example tag | Distribution |
| --- | --- | --- |
| `make release-go` | `v0.11.0` | Go module and checker |
| `make release-python` | `python/v0.1.0` | PyPI: `pip install cli-contract` |
| `make release-typescript` | `typescript/v0.1.0` | npm: `npm install cli-contract` |
| `make release-blood` | `blood/v0.1.0` | Git: `blood/` subdirectory |

## Before the first publication

Configure trusted publishing for **sdougbrown/cli-contract** on each registry.
Use GitHub-hosted runners. Configure the matching GitHub environments, restrict
which tags may deploy, and add a required reviewer if you want manual approval.
Protect release tags with repository rulesets. No registry token belongs in GitHub.

- [PyPI](https://pypi.org/manage/account/publishing/): project `cli-contract`,
  workflow `publish-python.yml`, environment `pypi`, tags `python/v*`. A pending
  publisher creates the project on first publication.
- [npm](https://docs.npmjs.com/trusted-publishers/): bootstrap the package once,
  then configure `publish-typescript.yml`, environment `npm`, tags `typescript/v*`.
  Allow direct publication. Complete the first trusted publish within two days.
  Use Node 24 and npm 11.5.1 or newer. The bootstrap version `0.0.0` is not a Git release.

## Preview, then publish

```sh
git switch main
git pull --ff-only
make release-python DRY_RUN=1
# Only after reviewing the version:
make release-python
```

`DRY_RUN=1` reads remote refs and prints the proposed tag without changing
files, running tests, committing or pushing. The first release uses the current
manifest version. Later releases increment the highest stable tag for that SDK
by one patch. Choose `BUMP=minor`, `BUMP=major` or `VERSION=0.2.0` instead.
Don't combine `VERSION` and `BUMP`. Go v2 needs a module migration first.

The command updates the SDK manifest and npm lockfile where applicable, tests
the selected SDK, commits any version change, creates an annotated tag and
pushes main and the tag atomically. You need permission to push to main.
If the push fails, inspect the local commit and tag before retrying. Never move
an already published tag.

Go and Blood are available through Git as soon as the tag lands. For Python
and TypeScript, check Actions and approve the environment if required. The
build job validates the version and tests the artifacts. Only the publish job
gets an identity token. After verification or publication, GitHub release
notes list SDK and shared spec changes since that SDK's previous stable tag.

If publishing fails, check the registry before retrying. If the version is
absent, correct the trusted publisher or environment and rerun the failed jobs.
If only notes failed, rerun only that job. Never republish an existing version.
