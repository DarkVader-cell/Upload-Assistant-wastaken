---
name: ua-maintenance
description: Update Upload Assistant from wastaken, validate fork ports, publish main and its multi-arch Docker image, or roll out explicitly requested clients. Use for upstream checks and release handoffs.
---
# Upload Assistant update sequence

Treat porting, pushing, image publication and live rollout as separate checkpoints. A request to push is not a request to restart clients.

1. In the maintained checkout run `git status -sb`, `git fetch --no-tags origin main`, and `git fetch --no-tags wastaken development`. Record both remote SHAs. Compare `git log --oneline LAST_REVIEWED..wastaken/development` (last verified upstream anchor: `ab1c3e82`). Never use the fork SHA as the upstream cursor. If the anchor is not an ancestor, stop and inspect the rewrite. Record the new cursor only after accounting for every intervening commit.
2. Use a clean topic worktree based on current main. Compare patch content against previous fork ports before picking anything; preserve privacy defaults, tracker-specific behavior and local deployment safeguards. Port selected commits with `git cherry-pick -x` or document the equivalent fork implementation. Never replace the fork wholesale.
3. Test affected Python and Node suites; for broad changes run both full suites. Use the project's supported interpreter and JS dependencies. Separate missing dependencies/localhost restrictions from real failures, then retest. Run `git diff --check`; for Docker changes also run the Docker contract tests and `docker buildx build --check .`.
4. If publication is authorized, fast-forward main, push without force and compare `git ls-remote origin refs/heads/main` to the tested SHA. Don't stage logs, local configs, caches or credentials.
5. Before a container rollout, verify that the `docker-image.yml` run for that SHA finished successfully, and inspect the published manifest with `docker buildx imagetools inspect`. Record the desired digest and old runtime image ID/digest; a moved `latest` tag is not proof of the intended build.
6. On this operator's machine use **ua-seedbox-access** for current inventory, authentication and HBD source deployments. Use `scripts/ua-update local` or `scripts/ua-update whatbox-hdd` only for the explicitly requested container target. Do not use a bare `ua update` as a fleet command. Check running uploads before any restart, keep persistent mounts and secrets untouched, and stop rather than guessing a unit, port or rollback image.
7. Roll out one host at a time. Verify running revision/digest, local WebUI health, and persistence before proceeding. If verification fails, halt remaining hosts; use the recorded previous image/revision only under approved rollback scope. Report upstream SHA, fork SHA, test results, digest and per-host state (updated, held, failed, or not requested).
