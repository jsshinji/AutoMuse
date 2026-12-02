# Spotify API Rules Reference

Use these official sources directly:
- OpenAPI schema: `https://developer.spotify.com/reference/web-api/open-api-schema.yaml`
- Authorization Code with PKCE: `https://developer.spotify.com/documentation/web-api/tutorials/code-pkce-flow`
- Authorization Code flow: `https://developer.spotify.com/documentation/web-api/tutorials/code-flow`
- Redirect URI requirements: `https://developer.spotify.com/documentation/web-api/concepts/redirect_uri`
- Scopes: `https://developer.spotify.com/documentation/web-api/concepts/scopes`
- Refresh tokens: `https://developer.spotify.com/documentation/web-api/tutorials/refreshing-tokens`
- Developer Terms: `https://developer.spotify.com/terms`

## Non-negotiable rules

- Resolve all endpoints, parameters, and response schemas from OpenAPI. Do not guess.
- Use PKCE for user-specific data unless a secure backend justifies standard Authorization Code flow.
- Use Client Credentials only for non-user public data.
- Never use Implicit Grant.
- Use HTTPS redirect URIs except `http://127.0.0.1` for local development.
- Never use `http://localhost` redirect URI.
- Never use wildcard redirect URIs.
- Request minimum scopes only.
- Store tokens securely.
- Never expose client secret in client-side code.
- Implement token refresh to avoid expiry breakage.
- On HTTP 429, honor `Retry-After` and apply exponential backoff.
- Do not use deprecated endpoints.
- Prefer `/playlists/{id}/items` over `/playlists/{id}/tracks`.
- Prefer `/me/library` over type-specific library endpoints.
- Handle all documented HTTP error codes and surface meaningful user feedback.
- Comply with Spotify Developer Terms:
  - Do not cache content beyond immediate use.
  - Attribute content to Spotify.
  - Do not train ML models on Spotify API data.
