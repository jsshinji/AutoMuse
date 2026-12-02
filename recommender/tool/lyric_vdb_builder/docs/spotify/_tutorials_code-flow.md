# Authorization Code Flow

The authorization code flow is suitable for long-running applications (e.g. web
and mobile apps) where the user grants permission only once.

If you’re using the authorization code flow in a mobile app, or any other type
of application where the client secret can't be safely stored, then you should
use the PKCE extension. Keep reading to learn how to correctly implement it.

The following diagram shows how the *authorization code flow* works:

![Authorization Code Flow](https://developer-assets.spotifycdn.com/images/documentation/web-api/auth-code-flow.png)

#### Pre-requisites

This guide assumes that:

* You have read the [authorization guide](/documentation/web-api/concepts/authorization).
* You have created an app following the [apps guide](/documentation/web-api/concepts/apps).

#### Example

You can find an example app implementing Authorization Code flow on GitHub in
the [web-api-examples](https://github.com/spotify/web-api-examples/tree/master/authorization/authorization_code) repository.

## Request User Authorization

The first step is to request authorization from the user so that our app can access
to the Spotify resources on the user's behalf. To do this, our application must
build and send a `GET` request to the `/authorize` endpoint with the following
parameters:

| Query Parameter | Relevance | Value |
| --- | --- | --- |
| client\_id | *Required* | The Client ID generated after registering your application. |
| response\_type | *Required* | Set to `code`. |
| redirect\_uri | *Required* | The URI to redirect to after the user grants or denies permission. This URI needs to have been entered in the Redirect URI allowlist that you specified when you registered your application (See the [app guide](/documentation/web-api/concepts/apps)). The value of `redirect_uri` here must exactly match one of the values you entered when you registered your application, including upper or lowercase, terminating slashes, and such. |
| state | *Optional, but strongly recommended* | This provides protection against attacks such as cross-site request forgery. See [RFC-6749](https://datatracker.ietf.org/doc/html/rfc6749#section-4.1). |
| scope | *Optional* | A space-separated list of [scopes](/documentation/web-api/concepts/scopes).If no scopes are specified, authorization will be granted only to access publicly available information: that is, only information normally visible in the Spotify desktop, web, and mobile players. |
| show\_dialog | *Optional* | Whether or not to force the user to approve the app again if they’ve already done so. If `false` (default), a user who has already approved the application may be automatically redirected to the URI specified by `redirect_uri`. If `true`, the user will not be automatically redirected and will have to approve the app again. |

The following JavaScript code example implements the `/login` method using
[Express](https://expressjs.com/) framework to initiates the authorization
request:

`1

var client_id = 'CLIENT_ID';

2

var redirect_uri = 'http://127.0.0.1:8888/callback';

34

var app = express();

56

app.get('/login', function(req, res) {

78

var state = generateRandomString(16);

9

var scope = 'user-read-private user-read-email';

1011

res.redirect('https://accounts.spotify.com/authorize?' +

12

querystring.stringify({

13

response_type: 'code',

14

client_id: client_id,

15

scope: scope,

16

redirect_uri: redirect_uri,

17

state: state

18

}));

19

});`

Once the request is processed, the user will see the authorization dialog
asking to authorize access within the `user-read-private` and `user-read-email`
scopes.

The Spotify OAuth 2.0 service presents details of the
[scopes](/documentation/web-api/concepts/scopes) for which access
is being sought. If the user is not logged in, they are prompted to do so using
their Spotify credentials. When the user is logged in, they are asked to
authorize access to the data sets or features defined in the scopes.

Finally, the user is redirected back to your specified `redirect_uri`. After
the user accepts, or denies your request, the Spotify OAuth 2.0 service
redirects the user back to your `redirect_uri`. In this example, the redirect
address is `https://127.0.0.1:8888/callback`

#### Response

If the user accepts your request, then the user is redirected back to the
application using the `redirect_uri` passed on the authorized request described
above.

The callback contains two query parameters:

| Query Parameter | Value |
| --- | --- |
| code | An authorization code that can be exchanged for an access token. |
| state | The value of the `state` parameter supplied in the request. |

For example:

`1

https://my-domain.com/callback?code=NApCCg..BkWtQ&state=34fFs29kd09`

If the user does not accept your request or if an error has occurred, the response
query string contains the following parameters:

| Query Parameter | Value |
| --- | --- |
| error | The reason authorization failed, for example: "access\_denied" |
| state | The value of the `state` parameter supplied in the request. |

For example:

`1

https://my-domain.com/callback?error=access_denied&state=34fFs29kd09`

In both cases, your app should compare the `state` parameter that it received
in the redirection URI with the state parameter it originally provided to
Spotify in the authorization URI. If there is a mismatch then your app should
reject the request and stop the authentication flow.

## Request an access token

If the user accepted your request, then your app is ready to exchange the
authorization code for an access token. It can do this by sending a `POST`
request to the `/api/token` endpoint.

The body of this `POST` request must contain the following parameters encoded
in `application/x-www-form-urlencoded`:

| Body Parameters | Relevance | Value |
| --- | --- | --- |
| grant\_type | *Required* | This field must contain the value `"authorization_code"`. |
| code | *Required* | The authorization code returned from the previous request. |
| redirect\_uri | *Required* | This parameter is used for validation only (there is no actual redirection). The value of this parameter must exactly match the value of `redirect_uri` supplied when requesting the authorization code. |

The request must include the following HTTP headers:

| Header Parameter | Relevance | Value |
| --- | --- | --- |
| Authorization | *Required* | Base 64 encoded string that contains the client ID and client secret key. The field must have the format: `Authorization: Basic <base64 encoded client_id:client_secret>` |
| Content-Type | *Required* | Set to `application/x-www-form-urlencoded`. |

This step is usually implemented within the callback described on the request
of the previous steps:

`1

app.get('/callback', function(req, res) {

23

var code = req.query.code || null;

4

var state = req.query.state || null;

56

if (state === null) {

7

res.redirect('/#' +

8

querystring.stringify({

9

error: 'state_mismatch'

10

}));

11

} else {

12

var authOptions = {

13

url: 'https://accounts.spotify.com/api/token',

14

form: {

15

code: code,

16

redirect_uri: redirect_uri,

17

grant_type: 'authorization_code'

18

},

19

headers: {

20

'content-type': 'application/x-www-form-urlencoded',

21

'Authorization': 'Basic ' + (new Buffer.from(client_id + ':' + client_secret).toString('base64'))

22

},

23

json: true

24

};

25

}

26

});`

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

* Congratulations! Your fresh access token is ready to be used! How can we make
  API calls with it? take a look at to the [access
  token](/documentation/web-api/concepts/access-token) guide to learn how to make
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