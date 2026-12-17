---
name: find-opentrons-repo
description: >-
  Locates the local Opentrons monorepo and searches app/components source for
  data-testid values, roles, and copy when fixing Playwright E2E selectors.
  Use when correcting page-object selectors, looking up test IDs, finding UI
  source for a screen, or resolving OPENTRONS_ROOT / the opentrons repo path.
---

# Find Opentrons repo

This e2e workspace does not contain the desktop app source. Selector truth lives in the monorepo.

## Resolve the monorepo root

Run:

```bash
python .cursor/skills/find-opentrons-repo/scripts/resolve_opentrons_root.py
```

It prints one absolute path. Prefer that over hardcoded machine paths.

Order: `OPENTRONS_ROOT` env, nearby `.env`, walk-up for `app/Makefile` + `robot-server/Makefile`, then sibling `../opentrons`.

If it fails, set `OPENTRONS_ROOT` in `.env` to the monorepo and rerun.

## Search for selectors

Let `$ROOT` be the script output. Search here first:

| Path | Use for |
| --- | --- |
| `$ROOT/app/src/` | Electron renderer screens, organisms, routes |
| `$ROOT/components/src/` | Shared UI primitives and test IDs |
| `$ROOT/app-shell/` | Electron main process only |

Typical lookups:

```bash
rg -n "data-testid=.*ModuleCard" "$ROOT/app/src" "$ROOT/components/src"
rg -n "Robot Settings" "$ROOT/app/src"
rg -n "getByTestId|data-testid" "$ROOT/app/src/organisms" -g '*.tsx'
```

Prefer matching the app's `data-testid`, accessible name, or role. Update the page object under `automation/app_pages/` (or `automation/app_pages_crs/`). Do not put raw selectors in test files.

## Do not

- Copy app source into this workspace
- Invent test IDs that do not appear in `$ROOT`
- Treat this workspace as the monorepo when `OPENTRONS_ROOT` points elsewhere
