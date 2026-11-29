# ADR 0005 · Publish the pilot on GitHub Pages

**Proposed · 29 Nov 2026**

**Context.** The contest already requires a public source repository and a live URL. The release needs an installable shell and dated public JSON.

**Decision.** Deploy a static Pages artifact from Actions using a job with narrowly scoped deployment permissions. Use a project-relative Vite base, hash routes including a directly shareable health route, and service-worker/manifest scopes under the repo path. Include current and preceding immutable shards. A failed capture can deploy updated health alongside the previous complete data. Confirm the live manifest before enabling sends. Roll back by redeploying the last known-good bundle with a health note.

**Alternatives.** Cloudflare Pages offers a second static host, at the cost of another deployment integration. A custom server would need operations outside the scheduled publisher.

**Consequence and revisit.** Keep raw archives out of the site. Monitor artifact size and bandwidth against free limits. Revisit Cloudflare Pages if hosting limits or cache behaviour interfere with the pilot. The public site provides information and has no trading or payment flows. [GitHub Pages limits](https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits)
