# Implicit Grant Flow

Warning:The Implicit Grant Flow will be sunset on November 27, 2025.

Info:The implicit grant flow has some significant security flaws, so we strongly advise against using this flow. If you need to implement authorization where storing your client secret is not possible, use [Authorization code with PKCE](/documentation/web-api/tutorials/code-pkce-flow) instead. If you are already using the implicit grant flow, we recommend reading [this migration guide](/documentation/web-api/tutorials/migration-implicit-auth-code) .

The implicit grant flow is carried out on the client side and it does not
involve secret keys. Thus, you do not need any server-side code to use it.
Access tokens issued are short-lived with no refresh token to extend them when
they expire.

The following diagram shows how the *Implicit Grant Flow* works:

![Implicit Grant](https://developer-assets.spotifycdn.com/images/documentation/web-api/auth-implicit-grant.png)

#### Pre-requisites

This guide assumes that:

* You have read the [authorization guide](/documentation/web-api/concepts/authorization).
* You have created an app following the [app guide](/documentation/web-api/concepts/apps).

#### Source Code

You can find an example app implementing Implicit Grant flow on GitHub in
the [web-api-examples](https://github.com/spotify/web-api-examples/tree/master/authorization/implicit_grant) repository.

## Request User Authorization

Our application must build a `GET` request to the `/authorize` endpoint with
the following parameters:

| Query Parameter | Relevance | Value |
| --- | --- | --- |
| client\_id | *Required* | The client ID provided to you by Spotify when you register your application. |
| response\_type | *Required* | Set it to `token`. |
| redirect\_uri | *Required* | The URI to redirect to after the user grants or denies permission. This URI needs to have been entered in the Redirect URI allowlist that you specified when you registered your application (See the [app guide](/documentation/web-api/concepts/apps)). The value of `redirect_uri` here must exactly match one of the values you entered when you registered your application, including upper or lowercase, terminating slashes, and such. |
| state | *Optional,* but strongly recommended. | The state can be useful for correlating requests and responses. Because your `redirect_uri` can be guessed, using a state value can increase your assurance that an incoming connection is the result of an authentication request. If you generate a random string or encode the hash of some client state (e.g., a cookie) in this state variable, you can validate the response to additionally ensure that the request and response originated in the same browser. This provides protection against attacks such as cross-site request forgery. See [RFC-6749](https://datatracker.ietf.org/doc/html/rfc6749#section-10.12). |
| scope | *Optional* | A space-separated list of [scopes](/documentation/web-api/concepts/scopes). |
| show\_dialog | *Optional* | Whether or not to force the user to approve the app again if they’ve already done so. If false (default), a user who has already approved the application may be automatically redirected to the URI specified by `redirect_uri`. If true, the user will not be automatically redirected and will have to approve the app again. |

The request is typically sent from the browser.

The following JavaScript sample builds the authorization request:

`1

var client_id = 'CLIENT_ID';

2

var redirect_uri = 'http://127.0.0.1:8888/callback';

34

var state = generateRandomString(16);

56

localStorage.setItem(stateKey, state);

7

var scope = 'user-read-private user-read-email';

89

var url = 'https://accounts.spotify.com/authorize';

10

url += '?response_type=token';

11

url += '&client_id=' + encodeURIComponent(client_id);

12

url += '&scope=' + encodeURIComponent(scope);

13

url += '&redirect_uri=' + encodeURIComponent(redirect_uri);

14

url += '&state=' + encodeURIComponent(state);`

Once the request is processed, the user will see the authorization dialog
asking to authorize access within the scopes.

The Spotify Accounts service presents details of the
[scopes](/documentation/web-api/concepts/scopes) for which access
is being sought. If the user is not logged in, they are prompted to do so using
their Spotify credentials. When the user is logged in, they are asked to
authorize access to the resources or actions defined in the scopes.

Finally, the user is redirected back to your specified `redirect_uri`. After
the user accepts, or denies your request, the Spotify OAuth 2.0 server
redirects the user back to your `redirect_uri`. In this example, the redirect
address is `https://127.0.0.1:8888/callback`

### Response

If the user grants access, the final URL will contain a *hash fragment* with
the following data encoded as a query string.

| Query Parameter | Value |
| --- | --- |
| access\_token | An access token that can be provided in subsequent calls, for example to Spotify Web API services. |
| token\_type | Value: "Bearer" |
| expires\_in | The time period (in seconds) for which the access token is valid. |
| state | The value of the state parameter supplied in authorization URI. |

For example:

`1

https://example.com/callback#access_token=NwAExz...BV3O2Tk&token_type=Bearer&expires_in=3600&state=123`

If the user denies access, access token is not included and the final URL
includes a query string containing the following parameters:

| Query Parameter | Value |
| --- | --- |
| error | The reason authorization failed, for example: "access\_denied". |
| state | The value of the state parameter supplied in the request. |

For example:

`1

https://example.com/callback?error=access_denied&state=123`

### What's next?

Learn how to use an access token to fetch data from the Spotify Web API by reading the [access token guide](/documentation/web-api/concepts/access-token).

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