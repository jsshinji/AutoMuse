# Authorization Code with PKCE Flow

The authorization code flow with PKCE is the recommended authorization flow if
you’re implementing authorization in a mobile app, single page web apps, or any
other type of application where the client secret can’t be safely stored.

The implementation of the PKCE extension consists of the following steps:

* [Code Challenge](/documentation/web-api/tutorials/code-pkce-flow#code-challenge) generation from a [Code Verifier](/documentation/web-api/tutorials/code-pkce-flow#code-verifier).
* [Request authorization](/documentation/web-api/tutorials/code-pkce-flow#request-user-authorization) from the user and retrieve the authorization code.
* [Request an access token](/documentation/web-api/tutorials/code-pkce-flow#request-an-access-token) from the authorization code.
* Finally, use the access token to make API calls.

#### Pre-requisites

This guide assumes that:

* You have read the [authorization guide](/documentation/web-api/concepts/authorization).
* You have created an app following the [apps guide](/documentation/web-api/concepts/apps).

#### Example

You can find an example app implementing Authorization Code flow with PKCE extension on GitHub in
the [web-api-examples](https://github.com/spotify/web-api-examples/tree/master/authorization/authorization_code_pkce) repository.

## Code Verifier

The PKCE authorization flow starts with the creation of a code verifier.
According to the [PKCE standard](https://datatracker.ietf.org/doc/html/rfc7636#section-4.1), a code
verifier is a high-entropy cryptographic random string with a length between 43
and 128 characters (the longer the better). It can contain letters, digits,
underscores, periods, hyphens, or tildes.

The code verifier could be implemented using the following JavaScript function:

`1

const generateRandomString = (length) => {

2

const possible = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789';

3

const values = crypto.getRandomValues(new Uint8Array(length));

4

return values.reduce((acc, x) => acc + possible[x % possible.length], "");

5

}

67

const codeVerifier = generateRandomString(64);`

## Code Challenge

Once the code verifier has been generated, we must transform (hash) it using
the SHA256 algorithm. This is the value that will be sent within the user
authorization request.

Let's use [window.crypto.subtle.digest](https://developer.mozilla.org/en-US/docs/Web/API/SubtleCrypto/digest)
to generate the value using the SHA256 algorithm from the given data:

`1

const sha256 = async (plain) => {

2

const encoder = new TextEncoder()

3

const data = encoder.encode(plain)

4

return window.crypto.subtle.digest('SHA-256', data)

5

}`

Next, we will implement a function `base64encode` that returns the `base64` representation of
the digest we just calculated with the `sha256` function:

`1

const base64encode = (input) => {

2

return btoa(String.fromCharCode(...new Uint8Array(input)))

3

.replace(/=/g, '')

4

.replace(/\+/g, '-')

5

.replace(/\//g, '_');

6

}`

Let's put all the pieces together to implement the code challenge generation:

`1

const hashed = await sha256(codeVerifier)

2

const codeChallenge = base64encode(hashed);`

## Request User Authorization

To request authorization from the user, a `GET` request must be made to the
`/authorize` endpoint. This request should include the same parameters as the
[authorization code flow](/documentation/web-api/tutorials/code-flow), along
with two additional parameters: `code_challenge` and `code_challenge_method`:

| Query Parameter | Relevance | Value |
| --- | --- | --- |
| client\_id | *Required* | The Client ID generated after registering your application. |
| response\_type | *Required* | Set to `code`. |
| redirect\_uri | *Required* | The URI to redirect to after the user grants or denies permission. This URI needs to have been entered in the Redirect URI allowlist that you specified when you registered your application (See the [app guide](/documentation/web-api/concepts/apps)). The value of `redirect_uri` here must exactly match one of the values you entered when you registered your application, including upper or lowercase, terminating slashes, and such. |
| state | *Optional, but strongly recommended* | This provides protection against attacks such as cross-site request forgery. See [RFC-6749](https://datatracker.ietf.org/doc/html/rfc6749#section-4.1). |
| scope | *Optional* | A space-separated list of [scopes](/documentation/web-api/concepts/scopes). If no scopes are specified, authorization will be granted only to access publicly available information: that is, only information normally visible in the Spotify desktop, web, and mobile players. |
| code\_challenge\_method | *Required* | Set to `S256`. |
| code\_challenge | *Required* | Set to the code challenge that your app calculated in the previous step. |

The code for requesting user authorization looks as follows:

`1

const clientId = 'YOUR_CLIENT_ID';

2

const redirectUri = 'http://127.0.0.1:8080';

34

const scope = 'user-read-private user-read-email';

5

const authUrl = new URL("https://accounts.spotify.com/authorize")

67

// generated in the previous step

8

window.localStorage.setItem('code_verifier', codeVerifier);

910

const params = {

11

response_type: 'code',

12

client_id: clientId,

13

scope,

14

code_challenge_method: 'S256',

15

code_challenge: codeChallenge,

16

redirect_uri: redirectUri,

17

}

1819

authUrl.search = new URLSearchParams(params).toString();

20

window.location.href = authUrl.toString();`

The app generates a PKCE code challenge and redirects to the Spotify
authorization server login page by updating the `window.location` object value.
This allows the user to grant permissions to our application

Please note that the code verifier value is stored locally using the
`localStorage` JavaScript property for use in the next step of the
authorization flow.

### Response

If the user accepts the requested permissions, the OAuth service redirects
the user back to the URL specified in the `redirect_uri` field. This callback
contains two query parameters within the URL:

| Query Parameter | Value |
| --- | --- |
| code | An authorization code that can be exchanged for an access token. |
| state | The value of the `state` parameter supplied in the request. |

We must then parse the URL to retrieve the `code` parameter:

`1

const urlParams = new URLSearchParams(window.location.search);

2

let code = urlParams.get('code');`

The `code` will be necessary to request the access token in the next step.

If the user does not accept your request or if an error has occurred, the response
query string contains the following parameters:

| Query Parameter | Value |
| --- | --- |
| error | The reason authorization failed, for example: "access\_denied" |
| state | The value of the `state` parameter supplied in the request. |

## Request an access token

After the user accepts the authorization request of the previous step, we can
exchange the authorization code for an access token. We must send a `POST`
request to the `/api/token` endpoint with the following parameters:

| Body Parameters | Relevance | Value |
| --- | --- | --- |
| grant\_type | *Required* | This field must contain the value `authorization_code`. |
| code | *Required* | The authorization code returned from the previous request. |
| redirect\_uri | *Required* | This parameter is used for validation only (there is no actual redirection). The value of this parameter must exactly match the value of `redirect_uri` supplied when requesting the authorization code. |
| client\_id | *Required* | The client ID for your app, available from the developer dashboard. |
| code\_verifier | *Required* | The value of this parameter must match the value of the `code_verifier` that your app generated in the previous step. |

The request must include the following HTTP header:

| Header Parameter | Relevance | Value |
| --- | --- | --- |
| Content-Type | *Required* | Set to `application/x-www-form-urlencoded`. |

The request of the token could be implemented with the following JavaScript
function:

`1

const getToken = async code => {

23

// stored in the previous step

4

const codeVerifier = localStorage.getItem('code_verifier');

56

const url = "https://accounts.spotify.com/api/token";

7

const payload = {

8

method: 'POST',

9

headers: {

10

'Content-Type': 'application/x-www-form-urlencoded',

11

},

12

body: new URLSearchParams({

13

client_id: clientId,

14

grant_type: 'authorization_code',

15

code,

16

redirect_uri: redirectUri,

17

code_verifier: codeVerifier,

18

}),

19

}

2021

const body = await fetch(url, payload);

22

const response = await body.json();

2324

localStorage.setItem('access_token', response.access_token);

25

}`

### Response

On success, the response will have a `200 OK` status and the following JSON data
in the response body:

| key | Type | Description |
| --- | --- | --- |
| access\_token | string | An access token that can be provided in subsequent calls, for example to Spotify Web API services. |
| token\_type | string | How the access token may be used: always "Bearer". |
| scope | string | A space-separated list of scopes which have been granted for this `access_token` |
| expires\_in | int | The time period (in seconds) for which the access token is valid. |
| refresh\_token | string | See [refreshing tokens](/documentation/web-api/tutorials/refreshing-tokens). |

### What's next?

* Great! We have the access token. Now you might be wondering: *what do I do with
  it?* Take a look at to the [access token](/documentation/web-api/concepts/access-token) guide to learn how to make
  an API call using your new fresh access token.
* If your access token has expired, you can learn how to issue a new one without
  requiring users to reauthorize your application by reading the [refresh token](/documentation/web-api/tutorials/refreshing-tokens) guide.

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