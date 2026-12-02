# API calls

The Spotify Web API is a restful API with different endpoints which return JSON
metadata about music artists, albums, and tracks, directly from the Spotify
Data Catalogue.

## Base URL

The base address of Web API is `https://api.spotify.com`.

## Authorization

All requests to Spotify Web API require authorization. Make sure you have read
the [authorization](/documentation/web-api/concepts/authorization) guide to
understand the basics.

To access private data through the Web API, such as user profiles and
playlists, an application must get the user’s permission to access the data.

## Requests

Data resources are accessed via standard HTTP requests in UTF-8 format to an
API endpoint. The Web API uses the following HTTP verbs:

| Method | Action |
| --- | --- |
| GET | Retrieves resources |
| POST | Creates resources |
| PUT | Changes and/or replaces resources or collections |
| DELETE | Deletes resources |

## Responses

Web API normally returns JSON in the response body. Some endpoints (e.g [Change
Playlist Details](/documentation/web-api/reference/change-playlist-details))
don't return JSON but the HTTP status code

### Response Status Codes

Web API uses the following response status codes, as defined in the [RFC 2616](https://www.ietf.org/rfc/rfc2616.txt) and [RFC 6585](https://www.ietf.org/rfc/rfc6585.txt):

| Status Code | Description |
| --- | --- |
| 200 | OK - The request has succeeded. The client can read the result of the request in the body and the headers of the response. |
| 201 | Created - The request has been fulfilled and resulted in a new resource being created. |
| 202 | Accepted - The request has been accepted for processing, but the processing has not been completed. |
| 204 | No Content - The request has succeeded but returns no message body. |
| 304 | Not Modified. See [Conditional requests](/documentation/web-api/concepts/api-calls#conditional-requests). |
| 400 | Bad Request - The request could not be understood by the server due to malformed syntax. The message body will contain more information; see [Response Schema](/documentation/web-api/concepts/api-calls#response-schema). |
| 401 | Unauthorized - The request requires user authentication or, if the request included authorization credentials, authorization has been refused for those credentials. |
| 403 | Forbidden - The server understood the request, but is refusing to fulfill it. |
| 404 | Not Found - The requested resource could not be found. This error can be due to a temporary or permanent condition. |
| 429 | Too Many Requests - [Rate limiting](/documentation/web-api/concepts/rate-limits) has been applied. |
| 500 | Internal Server Error. You should never receive this error because our clever coders catch them all ... but if you are unlucky enough to get one, please report it to us through a comment at the bottom of this page. |
| 502 | Bad Gateway - The server was acting as a gateway or proxy and received an invalid response from the upstream server. |
| 503 | Service Unavailable - The server is currently unable to handle the request due to a temporary condition which will be alleviated after some delay. You can choose to resend the request again. |

### Response Error

Web API uses two different formats to describe an error:

* Authentication Error Object
* Regular Error Object

#### Authentication Error Object

Whenever the application makes requests related to authentication or authorization to Web API, such as retrieving an access token or refreshing an access token, the error response follows [RFC 6749](https://tools.ietf.org/html/rfc6749) on the OAuth 2.0 Authorization Framework.

| Key | Value Type | Value Description |
| --- | --- | --- |
| error | string | A high level description of the error as specified in [RFC 6749 Section 5.2](https://tools.ietf.org/html/rfc6749#section-5.2). |
| error\_description | string | A more detailed description of the error as specified in [RFC 6749 Section 4.1.2.1](https://tools.ietf.org/html/rfc6749#section-4.1.2.1). |

Here is an example of a failing request to refresh an access token.

`1

$ curl -H "Authorization: Basic Yjc...cK" -d grant_type=refresh_token -d refresh_token=AQD...f0 "https://accounts.spotify.com/api/token"

23

{

4

"error": "invalid_client",

5

"error_description": "Invalid client secret"

6

}`

#### Regular Error Object

Apart from the response code, unsuccessful responses return a JSON object containing the following information:

| Key | Value Type | Value Description |
| --- | --- | --- |
| status | integer | The HTTP status code that is also returned in the response header. For further information, see [Response Status Codes](/documentation/web-api/concepts/api-calls#response-status-codes). |
| message | string | A short description of the cause of the error. |

Here, for example is the error that occurs when trying to fetch information for a non-existent track:

`1

$ curl -i "https://api.spotify.com/v1/tracks/2KrxsD86ARO5beq7Q0Drfqa"

23

HTTP/1.1 400 Bad Request

4

{

5

"error": {

6

"status": 400,

7

"message": "invalid id"

8

}

9

}`

## Conditional Requests

Most API responses contain appropriate cache-control headers set to assist in client-side caching:

* If you have cached a response, do not request it again until the response has expired.
* If the response contains an ETag, set the If-None-Match request header to the ETag value.
* If the response has not changed, the Spotify service responds quickly with **304 Not Modified** status, meaning that your cached version is still good and your application should use it.

## Timestamps

Timestamps are returned in [ISO 8601](http://en.wikipedia.org/wiki/ISO_8601)
format as [Coordinated Universal Time
(UTC)](http://en.wikipedia.org/wiki/Offset_to_Coordinated_Universal_Time) with
a zero offset: `YYYY-MM-DDTHH:MM:SSZ`. If the time is imprecise (for example,
the date/time of an album release), an additional field indicates the
precision; see for example, `release_date` in an [Album
Object](/documentation/web-api/reference/get-an-album).

## Pagination

Some endpoints support a way of paging the dataset, taking an offset and limit as query parameters:

`1

$ curl

2

https://api.spotify.com/v1/artists/1vCWHaC5f2uS3yhpwWbIA6/albums?album_type=SINGLE&offset=20&limit=10`

In this example, in a list of 50 (`total`) singles by the specified artist :
From the twentieth (`offset`) single, retrieve the next 10 (`limit`) singles.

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