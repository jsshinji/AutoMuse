---
name: spotify-web-api
description: Build and review applications that use the Spotify Web API with strict schema accuracy and policy compliance. Use when implementing or validating Spotify endpoints, OAuth flow selection (PKCE/code flow/client credentials), redirect URI rules, scope minimization, token refresh, rate limit backoff, deprecated endpoint migration, and Spotify Developer Terms constraints.
---

# Spotify Web API Skill

Follow these steps in order.

## 1) Define feature and data class

Classify requested data before writing code:
- Use user-specific endpoints only when the feature needs a signed-in user.
- Use public, non-user data endpoints only when user context is unnecessary.

## 2) Select authorization flow

Select only one flow per feature:
- Use Authorization Code with PKCE for user-specific data in client/mobile/public apps.
- Use Authorization Code (server-side) only when a secure backend can protect client secret.
- Use Client Credentials only for non-user public data.
- Never use Implicit Grant.

## 3) Validate redirect URI constraints

Apply redirect URI rules:
- Use HTTPS redirect URIs in production.
- Allow `http://127.0.0.1` only for local development.
- Never use `http://localhost`.
- Never use wildcard redirect URIs.

## 4) Resolve endpoints from schema

Treat schema as source of truth:
- Read endpoint paths, parameters, and response schemas from Spotify OpenAPI schema.
- Do not guess endpoint paths, parameter names, field names, or error schema.
- Avoid deprecated endpoints.
- Prefer `/playlists/{id}/items` over `/playlists/{id}/tracks`.
- Prefer `/me/library` over type-specific library endpoints.

Read [spotify-api-rules.md](references/spotify-api-rules.md) for required sources and links.

## 5) Request minimum scopes

Apply least-privilege access:
- Request only scopes required by current feature.
- Do not request broad scopes preemptively.
- Re-check scope list on every feature change.

## 6) Implement token security and refresh

Protect and maintain tokens:
- Store tokens securely.
- Never expose client secret in client-side code.
- Implement refresh-token flow so access-token expiry does not break UX.

## 7) Implement rate-limit handling

Handle throttling robustly:
- On HTTP 429, read and respect `Retry-After`.
- Use exponential backoff for retries.
- Never retry in tight loops or immediate bursts.

## 8) Implement full error handling

Handle documented errors explicitly:
- Implement handling for all documented HTTP error responses in schema.
- Parse returned error message and return meaningful user feedback.

## 9) Enforce Spotify terms constraints

Enforce Developer Terms in product behavior:
- Do not cache Spotify content longer than immediate operational need.
- Attribute content to Spotify where required.
- Do not use Spotify API data to train machine learning models.

## 10) Final implementation checklist

Before shipping, verify all:
- Endpoint paths and fields match OpenAPI schema.
- OAuth flow choice matches feature data class.
- Redirect URI rules are satisfied.
- Scope list is minimal.
- Token refresh path is tested.
- 429 handling respects `Retry-After` and backoff.
- No deprecated endpoints.
- Terms constraints are implemented.
