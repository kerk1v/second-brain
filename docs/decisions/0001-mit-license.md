# 0001 — MIT License

- Status: Accepted
- Date: 2026-12-18
- Deciders: repository owner (kerk1v)

## Context

The repository will contain design documentation and, in later phases, a
Next.js/TypeScript frontend and Python backend for a multi-tenant SaaS
product. The license must allow reuse, modification and commercial operation
while remaining simple and well understood.

Open question: Q13.

## Options considered

1. MIT — short, permissive, widely understood; allows commercial SaaS use and
   derivative works with attribution.
2. Apache-2.0 — permissive with an explicit patent grant and more formal
   terms.
3. AGPL-3.0 — copyleft for network use; conflicts with a proprietary SaaS
   deployment model unless carefully scoped.
4. CC BY-SA for docs plus a later software license — splits licensing and adds
   complexity for a unified repository.

## Decision

Adopt the MIT License for the repository. `LICENSE` holds the full text;
copyright holder is Volker Kerkhoff (2026). All existing documentation is
covered by this license.

## Consequences

- Anyone may use, modify and redistribute the code and docs with the
  copyright and permission notice retained.
- No patent grant is included beyond what MIT provides.
- Third-party dependencies keep their own licenses; dependency license review
  still applies before distribution.
- Documentation that was previously described as having an undecided license
  is now MIT.

## Verification

- `LICENSE` exists at the repository root with the MIT text.
- `README.md` License section names MIT and links `LICENSE`.
- GitHub detects the license as MIT after push.
