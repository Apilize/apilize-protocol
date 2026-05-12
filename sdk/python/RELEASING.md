# Releasing `apilize-protocol` to PyPI

This SDK is published to PyPI and TestPyPI via **OIDC-based trusted publishing** through the GitHub Actions workflow at [`.github/workflows/publish-sdk-python.yml`](../../.github/workflows/publish-sdk-python.yml). No long-lived API tokens are stored in repository secrets; each publish authenticates to PyPI via a short-lived OIDC token issued by GitHub.

## One-time setup

Before the first publish, configure trusted publishers on both PyPI and TestPyPI. Each is a separate account / configuration.

### 1. Configure TestPyPI

1. Sign in to <https://test.pypi.org/account/login/>. Create the account if needed.
2. Go to <https://test.pypi.org/manage/account/publishing/>.
3. Under **Add a new pending publisher**, fill in:
   - **PyPI project name:** `apilize-protocol`
   - **Owner:** `Apilize`
   - **Repository name:** `apilize-protocol`
   - **Workflow name:** `publish-sdk-python.yml`
   - **Environment name:** `release-testpypi`
4. Submit. TestPyPI now expects an OIDC token from this exact repo + workflow + environment combination.

### 2. Configure PyPI (production)

Same as above, against <https://pypi.org/manage/account/publishing/>:

- **PyPI project name:** `apilize-protocol`
- **Owner:** `Apilize`
- **Repository name:** `apilize-protocol`
- **Workflow name:** `publish-sdk-python.yml`
- **Environment name:** `release-pypi`

### 3. Configure GitHub environments

The workflow uses two environments — `release-testpypi` and `release-pypi`. GitHub auto-creates them on first workflow run, but configure them in advance to add reviewer approval gates if desired:

1. Go to <https://github.com/Apilize/apilize-protocol/settings/environments>.
2. Create environment `release-pypi`. Add yourself (and any other release approvers) under **Required reviewers**. Optionally restrict to specific branches (e.g. `main`).
3. Create environment `release-testpypi`. No reviewers needed — TestPyPI is for validation.

## Releasing a new version

### 1. Land the version bump on `main`

The SDK's version lives in `sdk/python/pyproject.toml`. To release a new version:

1. Bump `version = "x.y.z"` in `sdk/python/pyproject.toml` in a feature branch.
2. Open PR, merge to `main`.

PyPI rejects re-uploads of the same version — once `1.1.0` is published, a re-release requires bumping to `1.1.1`.

### 2. Publish to TestPyPI first

1. Go to <https://github.com/Apilize/apilize-protocol/actions/workflows/publish-sdk-python.yml>.
2. Click **Run workflow**.
3. Select target: `testpypi`.
4. Run. The job builds the distribution, runs `twine check`, and uploads to TestPyPI.
5. Verify by installing in a clean venv:

   ```bash
   python -m venv /tmp/check-testpypi
   source /tmp/check-testpypi/bin/activate
   pip install -i https://test.pypi.org/simple/ apilize-protocol
   python -c "from apilize_protocol import Model, Kind; print(Kind.VALUATION)"
   ```

6. Check the package page on TestPyPI: README renders correctly, metadata is right, version is correct.

### 3. Publish to PyPI

After TestPyPI validation succeeds:

1. Re-run the workflow with target=`pypi`.
2. If the `release-pypi` environment has a reviewer gate, approve the job from the Actions UI.
3. The workflow publishes the same artifact to PyPI.

### 4. Verify

```bash
python -m venv /tmp/check-pypi
source /tmp/check-pypi/bin/activate
pip install apilize-protocol
python -c "from apilize_protocol import Model, Kind; print(Kind.VALUATION)"
```

The package is now installable from PyPI by anyone, anywhere.

## Versioning policy

SDK versions track protocol minor versions:

- SDK `1.x.y` targets protocol `1.x.0`.
- SDK `y` (patch) is bumped for SDK-internal additive changes that do not change the protocol.
- Protocol minor (`x`) bumps when additive protocol changes ship; SDK version follows.
- Major version (`2.0.0`) requires a protocol-major bump (breaking) — see the repo's CLAUDE.md for the v1-additive-only rule.

## Troubleshooting

**OIDC publish fails with "no matching pending publisher"** — the publisher configuration on PyPI/TestPyPI doesn't match the actual workflow file path / environment name. Compare against the values in this document.

**`twine check` fails on README** — `pyproject.toml` declares `readme = "README.md"`. If the README has invalid Markdown or unsupported HTML, twine will reject it. Run `python -m twine check sdk/python/dist/*` locally before pushing.

**Symlinks not resolved in built artifact** — `setuptools` resolves symlinks at sdist/wheel build time on Linux/macOS. If you build on Windows and symlinks aren't enabled, the wheel will contain dangling pointers. CI runs on `ubuntu-latest`, so this is a non-issue for the canonical publish path.

**Trying to re-publish the same version** — PyPI rejects this hard. Bump the version in `pyproject.toml`, merge to `main`, re-run the workflow.
