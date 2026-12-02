# Getting started with Web API

This tutorial will help you to make your first Web API call by
retriving an artist's metadata. The steps to do so are the following:

1. [Create an app](/documentation/web-api/tutorials/getting-started#create-an-app), if you haven't done so.
2. [Request an access token](/documentation/web-api/tutorials/getting-started#request-an-access-token).
3. Use the access token to [request the artist data](/documentation/web-api/tutorials/getting-started#request-artist-data).

Here we go, let's rock & roll!

## Prerequisites

* This tutorial assumes you have a Spotify Premium account.
* We will use `cURL` to make API calls. You can install it from
  [here](https://curl.se/download.html) our using the package manager of your
  choice.

## Set Up Your Account

Login to the [Spotify Developer Dashboard](/dashboard). If necessary, read the
latest [Developer Terms of Service](/terms) to complete your account set up.

## Create an app

An app provides the *Client ID* and *Client Secret* needed to request an
*access token* by implementing any of the
[authorization](/documentation/web-api/concepts/authorization) flows.

To create an app, go to [your Dashboard](/dashboard), click on the *Create an
app* button and enter the following information:

* App Name: *My App*
* App Description: *This is my first Spotify app*
* Redirect URI: You won't need this parameter in this example, so let's use `http://127.0.0.1:3000`.

Finally, check the *Developer Terms of Service* checkbox and tap on the
*Create* button.

## Request an access token

The *access token* is a string which contains the credentials and permissions
that can be used to access a given resource (e.g artists, albums or tracks) or
user's data (e.g your profile or your playlists).

In order to request the *access token* you need to get your *Client\_ID* and
*Client Secret*:

1. Go to the [Dashboard](/dashboard)
2. Click on the name of the app you have just created (`My App`)
3. Click on the *Settings* button

The *Client ID* can be found here. The *Client Secret* can be found behind the *View client secret* link.

With our credentials in hand, we are ready to request an access token. This
tutorial uses the [Client
Credentials](/documentation/web-api/tutorials/client-credentials-flow), so we
must:

* Send a POST request to the token endpoint URI.
* Add the `Content-Type` header set to the `application/x-www-form-urlencoded` value.
* Add a HTTP body containing the *Client ID* and *Client Secret*, along with the `grant_type` parameter set to `client_credentials`.

`1

curl -X POST "https://accounts.spotify.com/api/token" \

2

-H "Content-Type: application/x-www-form-urlencoded" \

3

-d "grant_type=client_credentials&client_id=your-client-id&client_secret=your-client-secret"`

The response will return an *access token* valid for 1 hour:

`1

{

2

"access_token": "BQDBKJ5eo5jxbtpWjVOj7ryS84khybFpP_lTqzV7uV-T_m0cTfwvdn5BnBSKPxKgEb11",

3

"token_type": "Bearer",

4

"expires_in": 3600

5

}`

## Request artist data

For this example, we will use the [Get Artist](/documentation/web-api/reference/get-an-artist) endpoint to request
information about an artist. According to the API Reference, the endpoint
needs the [Spotify ID](/documentation/web-api/concepts/spotify-uris-ids) of the artist.

An easy way to get the Spotify ID of an artist is using the Spotify Desktop App:

1. Search the artist
2. Click on the three dots icon from the artist profile
3. Select *Share > Copy link to artist*. The Spotify ID is the value that comes right after the `open.spotify.com/artist` URI.

Our API call must include the *access token* we have just generated using the
`Authorization` header as follows:

`1

curl "https://api.spotify.com/v1/artists/4Z8W4fKeB5YxbusRsdQVPb" \

2

-H "Authorization: Bearer BQDBKJ5eo5jxbtpWjVOj7ryS84khybFpP_lTqzV7uV-T_m0cTfwvdn5BnBSKPxKgEb11"`

If everything goes well, the API will return the following JSON response:

`1

{

2

"external_urls": {

3

"spotify": "https://open.spotify.com/artist/4Z8W4fKeB5YxbusRsdQVPb"

4

},

5

"followers": {

6

"href": null,

7

"total": 7625607

8

},

9

"genres": [

10

"alternative rock",

11

"art rock",

12

"melancholia",

13

"oxford indie",

14

"permanent wave",

15

"rock"

16

],

17

"href": "https://api.spotify.com/v1/artists/4Z8W4fKeB5YxbusRsdQVPb",

18

"id": "4Z8W4fKeB5YxbusRsdQVPb",

19

"images": [

20

{

21

"height": 640,

22

"url": "https://i.scdn.co/image/ab6761610000e5eba03696716c9ee605006047fd",

23

"width": 640

24

},

25

{

26

"height": 320,

27

"url": "https://i.scdn.co/image/ab67616100005174a03696716c9ee605006047fd",

28

"width": 320

29

},

30

{

31

"height": 160,

32

"url": "https://i.scdn.co/image/ab6761610000f178a03696716c9ee605006047fd",

33

"width": 160

34

}

35

],

36

"name": "Radiohead",

37

"popularity": 79,

38

"type": "artist",

39

"uri": "spotify:artist:4Z8W4fKeB5YxbusRsdQVPb"

40

}`

Congratulations! You made your first API call to the Spotify Web API.

## Summary

* The Spotify Web API provides different endpoints depending on the data we want
  to access. The API calls must include the `Authorization` header along with a
  valid access token.
* This tutorial makes use of the [client credentials](/documentation/web-api/tutorials/client-credentials-flow) grant
  type to retrieve the access token. That works fine in scenarios where you
  control the API call to Spotify, for example where your backend is connecting
  to the Web API. It will not work in cases where your app will connect on
  behalf of a specific user, for example when getting private playlist or profile
  data.

## What's next?

* The tutorial used the Spotify Desktop App to retrieve the Spotify ID of the
  artist. The ID can also be retrieved using the [Search
  endpoint](/documentation/web-api/reference/search). An interesting exercise
  would be to extend the example with a new API call to the `/search` endpoint.
  Do you accept the challenge?
* The [authorization](/documentation/web-api/concepts/authorization) guide
  provides detailed information about which authorization flow suits you best.
  Make sure you read it first!
* You can continue your journey by reading the [API
  calls](/documentation/web-api/concepts/api-calls) guide which describes in
  detail the Web API request and responses.
* Finally, if you are looking for a more practical documentation, you can follow the
  [Display your Spotify Profile Data in a Web App](/documentation/web-api/howtos/web-app-profile) how-to which implements a
  step-by-step web application using [authorization code flow](/documentation/web-api/tutorials/code-flow) to request the *access
  token*.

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