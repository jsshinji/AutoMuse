# Refreshing tokens

A refresh token is a security credential that allows client applications to
obtain new access tokens without requiring users to reauthorize the
application.

[Access tokens](/documentation/web-api/concepts/access-token) are intentionally
configured to have a limited lifespan (1 hour), at the end of which, new tokens
can be obtained by providing the original refresh token acquired during the
authorization token request response:

`1

{

2

"access_token": "NgCXRK...MzYjw",

3

"token_type": "Bearer",

4

"scope": "user-read-private user-read-email",

5

"expires_in": 3600,

6

"refresh_token": "NgAagA...Um_SHo"

7

}`

## Request

To refresh an access token, we must send a `POST` request with the following
parameters:

| Body Parameter | Relevance | Value |
| --- | --- | --- |
| grant\_type | *Required* | Set it to `refresh_token`. |
| refresh\_token | *Required* | The refresh token returned from the authorization token request. |
| client\_id | **Only required for the** [PKCE extension](/documentation/web-api/tutorials/code-pkce-flow) | The client ID for your app, available from the developer dashboard. |

And the following headers:

| Header Parameter | Relevance | Value |
| --- | --- | --- |
| Content-Type | *Required* | Always set to `application/x-www-form-urlencoded`. |
| Authorization | **Only required for the** [Authorization Code](/documentation/web-api/tutorials/code-flow) | Base 64 encoded string that contains the client ID and client secret key. The field must have the format: `Authorization: Basic <base64 encoded client_id:client_secret>` |

### Example

The following code snippets represent two examples:

* A client side (browser) JavaScript function to refresh tokens issued following the [Authorization Code with PKCE extension flow](/documentation/web-api/tutorials/code-pkce-flow).
* A server side (nodeJS with express) Javascript method to refresh tokens issued under the [Authorization Code flow](/documentation/web-api/tutorials/code-flow).

browser

nodeJS

`1

const getRefreshToken = async () => {

23

// refresh token that has been previously stored

4

const refreshToken = localStorage.getItem('refresh_token');

5

const url = "https://accounts.spotify.com/api/token";

67

const payload = {

8

method: 'POST',

9

headers: {

10

'Content-Type': 'application/x-www-form-urlencoded'

11

},

12

body: new URLSearchParams({

13

grant_type: 'refresh_token',

14

refresh_token: refreshToken,

15

client_id: clientId

16

}),

17

}

18

const body = await fetch(url, payload);

19

const response = await body.json();

2021

localStorage.setItem('access_token', response.access_token);

22

if (response.refresh_token) {

23

localStorage.setItem('refresh_token', response.refresh_token);

24

}

25

}`

## Response

If everything goes well, you'll receive a `200 OK` response which is very
similar to the response when issuing an access token:

`1

{

2

access_token: 'BQBLuPRYBQ...BP8stIv5xr-Iwaf4l8eg',

3

token_type: 'Bearer',

4

expires_in: 3600,

5

refresh_token: 'AQAQfyEFmJJuCvAFh...cG_m-2KTgNDaDMQqjrOa3',

6

scope: 'user-read-email user-read-private'

7

}`

The refresh token contained in the response, can be used to request new tokens.
Depending on the grant used to get the initial refresh token, a refresh token
might not be included in each response. When a refresh token is not returned,
continue using the existing token.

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