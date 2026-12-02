# Track Relinking

The availability of a track depends on the country registered in the user’s
Spotify profile settings. Often Spotify has several instances of a track in its
catalogue, each available in a different set of markets. This commonly happens
when the track the album is on has been released multiple times under different
licenses in different markets.

These tracks are linked together so that when a user tries to play a track that isn’t available in their own market, the Spotify mobile, desktop, and web players try to play another instance of the track that is available in the user’s market.

## Track Relinking in the Web API

If your application supplies a `market` parameter in its call to the following track endpoints, the Web API will attempt to return information about alternative tracks that are available in the specified market:

* [Get a Track](/documentation/web-api/reference/get-track)
* [Get Several Tracks](/documentation/web-api/reference/get-several-tracks)
* [Get an Album](/documentation/web-api/reference/get-an-album)
* [Get Several Albums](/documentation/web-api/reference/get-multiple-albums)
* [Get an Album’s Tracks](/documentation/web-api/reference/get-an-albums-tracks)
* [Get a Playlist's Items](/documentation/web-api/reference/get-playlists-items)
* [Get a User’s Saved Tracks](/documentation/web-api/reference/get-users-saved-tracks)

When using the `market` query parameter, the response will contain another
instance of the tracks only if the original track is unavailable and other
instances of the track are available.

For example, the track “Heaven and Hell” by William Onyeabor is not available
in the United States (market code `US`), as shown by the request to retrieve
the track’s metadata:

`` 1

curl -X GET "https://api.spotify.com/v1/tracks/6kLCHFM39wkFjOuyPGLGeQ"` ``

`1

{

2

...

3

available_markets: [ "AT", "AU", "BE", "DK", "ES", "FI",

4

"FR", "HU", "IT", "PL", "PT", "SE",

5

"SK", "TR", "TW" ],

6

...

7

uri: "spotify:track:6kLCHFM39wkFjOuyPGLGeQ"

8

}`

If a `market` query parameter specifying the US market is appended to the call,
the Web API recognizes that the specified track is unplayable and instead
returns information about a track that is playable in the specified market. In
addition it returns information about the original track:

`` 1

curl -X GET "https://api.spotify.com/v1/tracks/6kLCHFM39wkFjOuyPGLGeQ?market=US"` ``

`1

{

2

...

3

is_playable: true

4

linked_from: {

5

external_urls: {

6

spotify: "https://open.spotify.com/track/6kLCHFM39wkFjOuyPGLGeQ"

7

},

8

href: "https://api.spotify.com/v1/tracks/6kLCHFM39wkFjOuyPGLGeQ",

9

id: "6kLCHFM39wkFjOuyPGLGeQ",

10

type: "track",

11

uri: "spotify:track:6kLCHFM39wkFjOuyPGLGeQ"

12

},

13

...

14

uri: "spotify:track:6ozxplTAjWO0BlUxN8ia0A"

15

}`

There are a number of important differences between the response you get with
and without the `market` query parameter.

When the `market` parameter is supplied:

* The `available_markets` property in the [Track](/documentation/web-api/reference/get-track) object is replaced by the `is_playable` property. (Since the request contains the `market` query parameter, there’s no need for the `available_markets` property to determine if the user can play the track or not.)
* If the track has been relinked, the response contains a `linked_from` object containing information about the original track. In the example above, the track that was requested had the Spotify URI `spotify:track:6kLCHFM39wkFjOuyPGLGeQ`. Since it’s been relinked, this original [track URI](/documentation/web-api/concepts/spotify-uris-ids) can be found in the `linked_from` object. The parent track object now contains metadata about the relinked track with URI `spotify:track:6ozxplTAjWO0BlUxN8ia0A`.
* If the `is_playable` property is `false`, the original track is not available in the given market, and Spotify did not have any tracks to relink it with. The track response will still contain metadata for the original track, and a `restrictions` object containing the reason why the track is not available: `"restrictions" : {"reason" : "market"}`.
* If the `is_playable` property is `true`, the `linked_from` object may or may not exist depending on whether the original track was available in the market. If the `linked_from` object exists, the original track has been relinked.

Info:IMPORTANT: If you plan to do further operations on tracks (for example, removing the track from a playlist or saving it to “Your Music”), it is important that you operate on the **original** track id found in the `linked_from` object. Using the ID of the linked track returned at the root level will likely return an error or other unexpected result.

Valid `market` query parameter values are [ISO 3166-1 alpha-2 codes](http://en.wikipedia.org/wiki/ISO_3166-1_alpha-2), as well as `from_token`. If `from_token` is used, an access token tied to a user must be supplied; `from_token` is the same thing as setting the market parameter to the [user’s](/documentation/web-api/reference/get-current-users-profile) `country`.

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