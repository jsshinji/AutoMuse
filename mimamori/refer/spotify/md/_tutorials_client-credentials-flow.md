# Client Credentials Flow

The Client Credentials flow is used in server-to-server authentication. Since
this flow does not include authorization, only endpoints that do not access
user information can be accessed.

The following diagram shows how the *Client Credentials Flow* works:

![Client Credentials Flow](https://developer-assets.spotifycdn.com/images/documentation/web-api/auth-client-credentials.png)

#### Pre-requisites

This guide assumes that:

* You have read the [authorization guide](/documentation/web-api/concepts/authorization).
* You have created an app following the [app guide](/documentation/web-api/concepts/apps).

#### Source Code

You can find an example app implementing Client Credentials flow on GitHub in
the [web-api-examples](https://github.com/spotify/web-api-examples/tree/master/authorization/client_credentials) repository.

## Request authorization

The first step is to send a `POST` request to the `/api/token` endpoint of the
*Spotify OAuth 2.0 Service* with the following parameters encoded in
`application/x-www-form-urlencoded`:

| Body Parameters | Relevance | Value |
| --- | --- | --- |
| grant\_type | *Required* | Set it to `client_credentials`. |

The headers of the request must contain the following parameters:

| Header Parameter | Relevance | Value |
| --- | --- | --- |
| Authorization | *Required* | Base 64 encoded string that contains the client ID and client secret key. The field must have the format: `Authorization: Basic <base64 encoded client_id:client_secret>` |
| Content-Type | *Required* | Set to `application/x-www-form-urlencoded`. |

The following JavaScript creates and sends an authorization request:

`1

var client_id = 'CLIENT_ID';

2

var client_secret = 'CLIENT_SECRET';

34

var authOptions = {

5

url: 'https://accounts.spotify.com/api/token',

6

headers: {

7

'Authorization': 'Basic ' + (new Buffer.from(client_id + ':' + client_secret).toString('base64'))

8

},

9

form: {

10

grant_type: 'client_credentials'

11

},

12

json: true

13

};

1415

request.post(authOptions, function(error, response, body) {

16

if (!error && response.statusCode === 200) {

17

var token = body.access_token;

18

}

19

});`

### Response

If everything goes well, you'll receive a response with a `200 OK` status and
the following JSON data in the response body:

| key | Type | Description |
| --- | --- | --- |
| access\_token | string | An access token that can be provided in subsequent calls, for example to Spotify Web API services. |
| token\_type | string | How the access token may be used: always "Bearer". |
| expires\_in | int | The time period (in seconds) for which the access token is valid. |

For example:

`1

{

2

"access_token": "NgCXRKc...MzYjw",

3

"token_type": "bearer",

4

"expires_in": 3600

5

}`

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