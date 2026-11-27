# Transitive Dependency Security Assessment

**Component:** Meteora DLMM Quote Reader  
**Assessment date:** November 27, 2026

## Scope

The assessment reviewed vulnerable transitive dependencies reported by npm audit and traced their imports and relevant execution paths within the Meteora DLMM quote-reader.

## Findings

### bigint-buffer — High

The dependency is imported by Solana buffer-layout utilities for BigInt encoding and decoding. Fixed-width integer layouts are used for decoding account data.

The dependency is present in the application's execution dependency tree. Exploitability through the application's specific account-decoding paths has not been established.

**Disposition:** Requires further investigation and upstream remediation monitoring.

### stream-json — Moderate

Jayson uses stream-json's streaming parser and verifier for JSON-RPC processing. The vulnerable filtering functionality was not identified in the inspected Jayson source.

The application consumes external RPC responses, so the dependency remains part of the attack surface. Exploitability through the quote-reader's current parsing path has not been established.

**Disposition:** Monitor upstream updates and assess compatibility before upgrading.

### toml — High

Anchor imports TOML to parse workspace configuration through its workspace convenience API.

The inspected quote-reader does not directly invoke Anchor workspace parsing during its normal quote workflow.

**Disposition:** Reduced application exposure. Avoid workspace configuration parsing in the quote-reader's runtime workflow.

### uuid — Moderate

Jayson uses UUID v4 for generating JSON-RPC request identifiers. The inspected usage does not invoke the vulnerable v3, v5 or v6 output-buffer functionality described in the advisory.

**Disposition:** Low practical exposure for the identified usage.

## Mitigation

- Avoid arbitrary dependency overrides and forced upgrades.
- Maintain dependency lockfile integrity.
- Use trusted RPC endpoints and transport encryption.
- Validate external account and quote data.
- Apply request timeouts and input limits.
- Keep the quote-reader strictly read-only.
- Reassess transitive dependencies when upstream releases become available.

## Residual Risk

npm audit continues to report unresolved transitive vulnerabilities. The findings are not considered fully remediated. Risk assessments are based on inspected code paths and must be revisited when dependencies or application functionality change.
