Replaced regex-based script extraction with the repo’s existing jsdom parser. Verified that it extracts both closing-tag variants CodeQL flagged.

All four prototype tests and web lint passed offline. Appended the follow-up note to the existing `EVIDENCE.md` row. Hosted CodeQL verification is pending.