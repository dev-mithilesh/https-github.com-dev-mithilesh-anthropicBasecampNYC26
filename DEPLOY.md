# Deploy: switch on the AI News Swarm site (GitHub Pages)

**Who:** a repo admin of `dev-mithilesh/https-github.com-dev-mithilesh-anthropicBasecampNYC26`. Collaborators with push access can't do this; GitHub reserves both settings for admins.

**When:** once. After that, every `python swarm/run_swarm.py` publishes its run automatically by pushing to the `gh-pages` branch, and GitHub Pages redeploys on its own.

**Result:** the site is live at https://dev-mithilesh.github.io/https-github.com-dev-mithilesh-anthropicBasecampNYC26/ and the repo's "About" panel links to it.

## What's already in place

- The `gh-pages` branch holds the built site: `index.html`, `runs/<run_id>.html`, `assets/`, `data/runs/*.json` (run history), `data/search.js` and `.nojekyll`. It was created by the first `swarm/run_swarm.py` run.
- No GitHub Actions workflow is needed. Pages serves the branch as-is.

## Steps (by hand, about 2 minutes)

1. Open the repo on GitHub > **Settings** > **Pages**.
2. Under **Build and deployment**, set **Source** to **Deploy from a branch**.
3. Set **Branch** to `gh-pages` and the folder to `/ (root)`, then **Save**.
4. Wait 1 to 2 minutes. The Pages settings page then shows "Your site is live at ...".
5. Go back to the repo's main page. Click the gear next to **About**, paste `https://dev-mithilesh.github.io/https-github.com-dev-mithilesh-anthropicBasecampNYC26/` into **Website**, tick nothing else, and **Save changes**.
6. Open the site. It should show the latest run, the run list in the sidebar, and a working search bar.

## Steps for Claude (give this file to your Claude Code session)

> Claude: you are helping the repo admin switch on GitHub Pages for this repo. Use the `gh` CLI, signed in as the admin. Follow these steps in order, and stop to report if a step fails. Don't change any other setting, branch, file or permission. Don't push anything, and don't delete or rewrite branches. Ask the admin to confirm before steps 3 and 4, because they change repo settings.

**Step 1: confirm who you are and that you're an admin** (read-only).

```bash
gh api user --jq .login
gh api repos/dev-mithilesh/https-github.com-dev-mithilesh-anthropicBasecampNYC26 --jq '.permissions.admin'
```

Expected: the admin's login, and `true`. If it prints `false`, stop: this account can't enable Pages.

**Step 2: confirm the site branch exists and Pages isn't already on** (read-only).

```bash
gh api repos/dev-mithilesh/https-github.com-dev-mithilesh-anthropicBasecampNYC26/branches/gh-pages --jq '.name'
gh api repos/dev-mithilesh/https-github.com-dev-mithilesh-anthropicBasecampNYC26/pages 2>&1 | head -3
```

Expected: `gh-pages`, then a 404 "Not Found" (Pages is off). If Pages is already on, skip to step 4.

**Step 3: switch on Pages from `gh-pages` at the root** (changes a repo setting; confirm first).

```bash
gh api -X POST repos/dev-mithilesh/https-github.com-dev-mithilesh-anthropicBasecampNYC26/pages \
  -f "source[branch]=gh-pages" -f "source[path]=/"
```

Expected: JSON that includes `"html_url": "https://dev-mithilesh.github.io/https-github.com-dev-mithilesh-anthropicBasecampNYC26/"`.

**Step 4: set the repo's website link** (changes a repo setting; confirm first).

```bash
gh repo edit dev-mithilesh/https-github.com-dev-mithilesh-anthropicBasecampNYC26 \
  --homepage "https://dev-mithilesh.github.io/https-github.com-dev-mithilesh-anthropicBasecampNYC26/"
```

**Step 5: verify** (read-only; the first build can take 1 to 2 minutes).

```bash
gh api repos/dev-mithilesh/https-github.com-dev-mithilesh-anthropicBasecampNYC26/pages --jq '.status, .html_url, .source'
gh api repos/dev-mithilesh/https-github.com-dev-mithilesh-anthropicBasecampNYC26/pages/builds/latest --jq '.status, .error.message'
gh api repos/dev-mithilesh/https-github.com-dev-mithilesh-anthropicBasecampNYC26 --jq '.homepage'
curl -s -o /dev/null -w '%{http_code}\n' https://dev-mithilesh.github.io/https-github.com-dev-mithilesh-anthropicBasecampNYC26/
```

Expected: status `built`, the URL above, source `gh-pages` and `/`, the homepage set, and HTTP `200`. Report these back to the admin.

## Troubleshooting

| Symptom | Fix |
|---|---|
| Step 1 shows `admin: false` | Only an admin can do this. Ask the repo owner. |
| Step 2: no `gh-pages` branch | No run has been published yet. A teammate runs `python swarm/run_swarm.py` once, then retry. |
| Step 3 returns 409 "already exists" | Pages is already on. Check the source with `gh api .../pages --jq .source`; if it isn't `gh-pages` and `/`, update it with `gh api -X PUT .../pages -f "source[branch]=gh-pages" -f "source[path]=/"`. |
| Build status `errored` | Check `.error.message` from step 5. The branch has a `.nojekyll` file, so Jekyll shouldn't run; if it's missing, a teammate re-runs the swarm, which rebuilds it. |
| Site shows 404 for a few minutes | First deploys take a moment. Retry after 2 minutes. |
| The repo is made private later | Pages on private repos needs a paid plan; the site would go offline. |

## After it's on

Nothing more to do. Each `python swarm/run_swarm.py` adds a run page, rebuilds the history, search and sidebar, and pushes to `gh-pages`, and Pages redeploys. Old runs are never deleted.
