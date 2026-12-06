# ADR 0007 · Run capture from India

**Superseded · 6 Dec 2026** · [ADR 0009](0009-aws-capture-proxy.md) replaces the Mac runner. The egress observations below remain the basis for routing capture through India.

## Context

Diagnostics on `ubuntu-latest`, `windows-latest` and `macos-latest` used US egress. Both `api.data.gov.in` and `data.gov.in` refused TCP connections in about 0.25 seconds over IPv4 and IPv6 on ports 80 and 443. `enam.gov.in`, `india.gov.in` and `google.com` were reachable. The same API request returned HTTP 200 in about 0.4 seconds from the owner's Mac in India. The observed difference points to an egress restriction. The 30 Nov 07:15 IST schedule did not fire, and a manual dispatch failed with `network_error`.

## Decision

Run the capture job on the owner's ARM64 Mac in India using its registered launchd runner and the labels `self-hosted` and `india-capture`. Reserve `india-capture` for this workflow. Keep all other workflows on GitHub-hosted runners. Move capture to an always-on India-region VM when it is ready. [MP-33](../backlog.md)

## Consequences

The capture runner uses system Python 3.12 or newer, and GitHub-hosted CI still pins Python 3.12.

Jobs queue while the Mac sleeps and can run on wake if GitHub's 24-hour queue limit has yet to expire. The app already shows stale quotes and overdue attempts. [GitHub runner routing and queue limit](https://docs.github.com/en/actions/reference/runners/self-hosted-runners)

Require approval for fork PR workflows from all outside contributors in the public repository's Actions settings. Review workflow changes before approving a fork run so it cannot route work to the Mac. The capture workflow accepts only schedules and manual dispatch, checks for `refs/heads/main`, disables checkout credential persistence and grants only the `contents: write` scope needed for release assets. Checkout cleans the worktree and the job explicitly removes `pipeline/.tmp/capture` before restoring data. [GitHub fork workflow approval settings](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/enabling-features-for-your-repository/managing-github-actions-settings-for-a-repository)
