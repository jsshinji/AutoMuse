# Building with AI

This guide explains how to use the Spotify Web API with large language models (LLMs) and AI coding assistants. We provide machine-readable documentation formats optimized for AI consumption, so you can build Spotify integrations faster with tools like Claude, ChatGPT, Cursor, GitHub Copilot, and other AI-powered development environments.

## OpenAPI specification

The Spotify Web API is documented with an [OpenAPI 3.0 specification](https://www.openapis.org/) that can be consumed directly by AI tools and code generators. This machine-readable spec includes all endpoints, request/response schemas, authentication requirements, and parameter descriptions.

`1

https://developer.spotify.com/reference/web-api/open-api-schema.yaml`

Many AI coding tools can ingest OpenAPI specs directly. For example, you can paste the spec URL into your AI assistant's context or use it with code generation tools to scaffold API clients automatically.

## Prompt for AI coding assistants

When starting a new project, give your AI assistant the following prompt to ensure it follows Spotify's API guidelines and best practices. Copy and adapt it to your needs:

`1

You are helping me build an application using the Spotify Web API. Follow these rules:

23

- OpenAPI spec: Refer to the Spotify OpenAPI specification at https://developer.spotify.com/reference/web-api/open-api-schema.yaml for all endpoint paths, parameters, and response schemas. Do not guess endpoints or field names.

4

- Authorization: Use the Authorization Code with PKCE flow (https://developer.spotify.com/documentation/web-api/tutorials/code-pkce-flow) for any user-specific data. If the app has a secure backend, the Authorization Code flow (https://developer.spotify.com/documentation/web-api/tutorials/code-flow) is also acceptable. Only use Client Credentials for public, non-user data. Never use the Implicit Grant flow (it is deprecated).

5

- Redirect URIs: Always use HTTPS redirect URIs (except http://127.0.0.1 for local development). Never use http://localhost or wildcard URIs. See https://developer.spotify.com/documentation/web-api/concepts/redirect_uri for requirements.

6

- Scopes: Request only the minimum scopes (https://developer.spotify.com/documentation/web-api/concepts/scopes) needed for the features being built. Do not request broad scopes preemptively.

7

- Token management: Store tokens securely. Never expose the Client Secret in client-side code. Implement token refresh (https://developer.spotify.com/documentation/web-api/tutorials/refreshing-tokens) logic so the app does not break when access tokens expire.

8

- Rate limits: Implement exponential backoff and respect the Retry-After header when receiving HTTP 429 responses. Do not retry immediately or in tight loops.

9

- Deprecated endpoints: Do not use deprecated endpoints. Prefer /playlists/{id}/items over /playlists/{id}/tracks, and use /me/library over the type-specific library endpoints.

10

- Error handling: Handle all HTTP error codes documented in the OpenAPI schema. Read the returned error message and use it to provide meaningful feedback to the user.

11

- Developer Terms of Service: Comply with the Spotify Developer Terms (https://developer.spotify.com/terms). In particular: do not cache Spotify content beyond what is needed for immediate use, always attribute content to Spotify, and do not use the API to train machine learning models on Spotify data.`

For feature-specific work, you can also share the relevant documentation page directly. For example, if you're implementing authorization, share the [Authorization](/documentation/web-api/concepts/authorization) page.

## Example prompts

Here are some example prompts for common tasks:

**Searching for tracks:**

> Using the Spotify Web API, write a Python function that searches for tracks by name and returns the top 5 results with their artist names. Use the Client Credentials flow for authentication.

**Creating a playlist:**

> Help me build a Node.js script that authenticates with Spotify using Authorization Code with PKCE, gets my top tracks from the last 6 months, and creates a new playlist with those tracks.

**Controlling playback:**

> Write a React component that shows the currently playing track on Spotify and provides play/pause and skip controls. Use the Web API player endpoints.

## Reviewing AI-generated code

AI models can produce code that uses outdated patterns or misses important details. Here's a checklist for reviewing Spotify API code before shipping it:

* **Authorization flow**: Is it using the right OAuth flow? Client Credentials should only be used for public data. User data requires [Authorization Code with PKCE](/documentation/web-api/tutorials/code-pkce-flow), or [Authorization Code](/documentation/web-api/tutorials/code-flow) if the app has a secure backend. It should never use the deprecated Implicit Grant flow.
* **Redirect URIs**: Are redirect URIs using HTTPS? The only exception is `http://127.0.0.1` for local development. Never use `http://localhost` or wildcard URIs. See the [Redirect URI guide](/documentation/web-api/concepts/redirect_uri).
* **Scopes**: Does it request only the [scopes](/documentation/web-api/concepts/scopes) it actually needs? Missing scopes cause 403 errors; overly broad scopes violate the principle of least privilege.
* **Token management**: Are tokens stored securely? Is the Client Secret kept out of client-side code? For long-running apps, does it [refresh tokens](/documentation/web-api/tutorials/refreshing-tokens) before they expire?
* **Rate limiting**: Does it handle [429 responses](/documentation/web-api/concepts/rate-limits) with exponential backoff using the `Retry-After` header, rather than retrying in a tight loop?
* **Error handling**: Does it handle all HTTP error codes documented in the [OpenAPI schema](/reference/web-api/open-api-schema.yaml)? Does it read returned error messages and surface them to the user?
* **Endpoint freshness**: Are the endpoints current? AI models trained on older data may use deprecated endpoints. Cross-check against the [API reference](/documentation/web-api/reference).
* **Terms compliance**: Does the code comply with the [Developer Terms of Service](/terms)? Watch for excessive caching, missing attribution, or data misuse.

## Footer

### Documentation

* [Web API](/documentation/web-api)
* [Web Playback SDK](/documentation/web-playback-sdk)
* [Ads API](/documentation/ads-api)
* [iOS](/documentation/ios)
* [Android](/documentation/android)
* [Embeds](/documentation/embeds)
* [Commercial Hardware](/documentation/commercial-hardware)

### Guidelines

* [Design](/documentation/design)
* [Accessibility](/documentation/accessibility)

### Community

* [News](/community)
* [Forum](https://community.spotify.com/t5/Spotify-for-Developers/bd-p/Spotify_Developer)

### Legal

* [Developer Terms](/terms)
* [Developer Policy](/policy)
* [Compliance Tips](/compliance-tips)
* [Third Party Licenses](/third-party-licenses)

[Legal](https://www.spotify.com/legal/end-user-agreement/)[Cookies](https://www.spotify.com/legal/cookies-policy/)© 2026 Spotify AB

We and [our partners](https://www.spotify.com/legal/cookies-vendor-list/) use cookies to personalize your experience, to show you ads based on your interests, and for measurement and analytics purposes. By using our website and services, you agree to our use of cookies as described in our [Cookie Policy.](https://www.spotify.com/legal/cookies-policy/)

![Company Logo](https://cdn.cookielaw.org/logos/static/ot_company_logo.png)

## Privacy Preference Center

When you visit any website, it may store or retrieve information on your browser, mostly in the form of cookies. This information might be about you, your preferences, or your device, and is mostly used to make the site work as you expect. The information does not usually identify you directly, but it can give you a more personalized web experience. Because we respect your right to privacy, you can choose not to allow some types of cookies. Click on the different category headings to learn more and change our default settings. Blocking some types of cookies may impact your experience of the site and the services we are able to offer.

[Cookie Policy](https://www.spotify.com/legal/cookies-policy/)

Allow All

### Manage Consent Preferences

#### Strictly Necessary Cookies

Always Active

These cookies are necessary for the service to function and cannot be switched off in our systems. They are usually only set in response to actions made by you which amount to a request for services, such as setting your privacy preferences, logging in or filling in forms. You can set your browser to block or alert you about these cookies, but some parts of the service will not then work.

#### First Party Functional Cookies

[x]   First Party Functional Cookies

These cookies enable us to provide enhanced functionality and personalisation. If you do not allow these cookies then some or all of these services may not function properly.

#### First Party Performance Cookies

[x]   First Party Performance Cookies

These cookies allow us to count visits and traffic sources so we can measure and improve the performance of our services. They help us to know which pages are the most and least popular and see how visitors move around the platform. If you do not allow these cookies we will not be able to monitor the performance of our services.

#### First Party Targeting Cookies

[x]    First Party Targeting Cookies

These cookies may be used to deliver targeted advertisements and to build a profile of your interests. If you do not allow these cookies you will still experience advertising but it will be less tailored to you.

#### Store and access information on a device

[x]   Store and access information on a device

Cookies, device or similar online identifiers together with other information (e.g. browser type and information, language, screen size, supported technologies, etc.) can be stored or read on your device to recognise it each time it connects to an app or to a website, for one or several of the purposes presented here.

#### Content Selection, Delivery, and Reporting

[x]   Content Selection, Delivery, and Reporting

These cookies are set by a range of social media services that we have added to the site to enable you to share our content with your friends and networks. They are capable of tracking your browser across other sites and building up a profile of your interests. This may impact the content and messages you see on other websites you visit. If you do not allow these cookies you may not be able to use or see these sharing tools.

#### Performance Cookies

[x]   Performance Cookies

These cookies gather data about how visitors use our services to enhance the performance of our services. For example, these cookies allow us to count visits and traffic sources so we can measure and improve the performance of our services. They help us to know which pages are the most and least popular and see how visitors interact with our services. If you do not allow these cookies we will not be able to monitor the performance of our services.

#### Targeting Cookies

[x]   Targeting Cookies

These cookies are used to deliver advertisements more relevant to you and your interests. They are also used to limit the number of times you see an advertisement as well as help measure the effectiveness of the advertising campaigns. They remember that you have visited a website and this information may be shared with other organisations such as advertisers. These cookies collect information about your browsing habits in order to make advertising relevant to you and your interests.

#### Match and combine data from other sources

[x]   Match and combine data from other sources

Information about your activity on this service may be matched and combined with other information relating to you and originating from various sources (for instance your activity on a separate online service, or your answers to a survey), in support of the purposes explained in this notice.

#### Creation and Use of Universal Identifiers

[x]   Creation and Use of Universal Identifiers

Where we have your email address, device ID, other contact details, or data accessed from your device, the following vendors may rely on your consent for this purpose in order to create a unique advertising identifier which is used for personalised advertising, measurement, and analytics subject to your choices below: The Trade Desk Inc. (EUID), LiveRamp (RampID), ID5 (ID5 ID), Google (PAIR ID).

Back Button

### Cookie List

Search Icon

Filter Icon

Clear

* [ ]  checkbox label label

Apply Cancel

Consent Leg.Interest

[ ]  checkbox label label

[ ]  checkbox label label

[ ]  checkbox label label

Confirm My Choices

[![Powered by Onetrust](https://cdn.cookielaw.org/logos/static/powered_by_logo.svg "Powered by OneTrust Opens in a new Tab")](https://www.onetrust.com/solutions/consent-and-preferences/?utm_source=cmp&utm_medium=cmpbanner)