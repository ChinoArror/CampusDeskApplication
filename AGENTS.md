# Local implementation instructions

- Begin with AGENT_PROMPT.md, REQUIREMENTS.md, AUDIT.md, SOURCE_GUIDE.md and CHECKPOINT.md.
- Implement the complete checkpoint scope and document evidence for every ID.
- Use `python -B run.py` and `python -B check.py`. Test only synthetic data, mocked clients or loopback servers. Never invoke owner-live mode or any external campus request. The account owner handles real login and live validation.
- Keep the English UI and existing visual system. Real upstream values are rendered as received at runtime. Keep repository text and retained test artifacts free of literal Chinese characters, private identities, credentials and session artifacts.
- The default app must continue to run offline in this folder after your edits. Preserve the owner gate and isolated temporary test profile.
