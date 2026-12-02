# Get New Releases

OAuth 2.0

Deprecated

Get a list of new album releases featured in Spotify (shown, for example, on a Spotify player’s “Browse” tab).

Important policy note

* Spotify data may not be transferred

  Please keep in mind that you can not enable transfers of data to another service, except for the purpose of enabling a user to transfer their personal data or the metadata of the user's playlists to another service.

  [More information](/policy/#iii-some-prohibited-applications:~:text=Do not build an SDA that enables the transfer of data,.)

## Request

GET/browse/new-releases

* limitinteger

  The maximum number of items to return. Default: 20. Minimum: 1. Maximum: 50.

  Default: `limit=20`Range: `0` - `50`Example: `limit=10`
* offsetinteger

  The index of the first item to return. Default: 0 (the first item). Use with limit to get the next set of items.

  Default: `offset=0`Example: `offset=5`

## Response

* 200
* 401
* 403
* 429

A paged set of albums

* albumsobject

  Required

  + hrefstring

    Required

    A link to the Web API endpoint returning the full result of the request

    Example: `"https://api.spotify.com/v1/me/shows?offset=0&limit=20"`
  + limitinteger

    Required

    The maximum number of items in the response (as set in the query or by default).

    Example: `20`
  + nextstring

    Required

    Nullable

    URL to the next page of items. ( `null` if none)

    Example: `"https://api.spotify.com/v1/me/shows?offset=1&limit=1"`
  + offsetinteger

    Required

    The offset of the items returned (as set in the query or by default)

    Example: `0`
  + previousstring

    Required

    Nullable

    URL to the previous page of items. ( `null` if none)

    Example: `"https://api.spotify.com/v1/me/shows?offset=1&limit=1"`
  + totalinteger

    Required

    The total number of items available to return.

    Example: `4`
  + itemsarray of SimplifiedAlbumObject

    Required

    - album\_typestring

      Required

      The type of the album.

      Allowed values: `"album"`, `"single"`, `"compilation"`Example: `"compilation"`
    - total\_tracksinteger

      Required

      The number of tracks in the album.

      Example: `9`
    - available\_marketsarray of strings

      Required

      Deprecated

      The markets in which the album is available: [ISO 3166-1 alpha-2 country codes](http://en.wikipedia.org/wiki/ISO_3166-1_alpha-2). ***NOTE**: an album is considered available in a market when at least 1 of its tracks is available in that market.*

      Example: `["CA","BR","IT"]`
    - external\_urlsobject

      Required

      Known external URLs for this album.

      * spotifystring

        The [Spotify URL](/documentation/web-api/concepts/spotify-uris-ids) for the object.
    - hrefstring

      Required

      A link to the Web API endpoint providing full details of the album.
    - idstring

      Required

      The [Spotify ID](/documentation/web-api/concepts/spotify-uris-ids) for the album.

      Example: `"2up3OPMp9Tb4dAKM2erWXQ"`
    - imagesarray of ImageObject

      Required

      The cover art for the album in various sizes, widest first.

      * urlstring

        Required

        The source URL of the image.

        Example: `"https://i.scdn.co/image/ab67616d00001e02ff9ca10b55ce82ae553c8228"`
      * heightinteger

        Required

        Nullable

        The image height in pixels.

        Example: `300`
      * widthinteger

        Required

        Nullable

        The image width in pixels.

        Example: `300`
    - namestring

      Required

      The name of the album. In case of an album takedown, the value may be an empty string.
    - release\_datestring

      Required

      The date the album was first released.

      Example: `"1981-12"`
    - release\_date\_precisionstring

      Required

      The precision with which `release_date` value is known.

      Allowed values: `"year"`, `"month"`, `"day"`Example: `"year"`
    - restrictionsobject

      Included in the response when a content restriction is applied.

      * reasonstring

        The reason for the restriction. Albums may be restricted if the content is not available in a given market, to the user's subscription type, or when the user's account is set to not play explicit content.
        Additional reasons may be added in the future.

        Allowed values: `"market"`, `"product"`, `"explicit"`
    - typestring

      Required

      The object type.

      Allowed values: `"album"`
    - uristring

      Required

      The [Spotify URI](/documentation/web-api/concepts/spotify-uris-ids) for the album.

      Example: `"spotify:album:2up3OPMp9Tb4dAKM2erWXQ"`
    - artistsarray of SimplifiedArtistObject

      Required

      The artists of the album. Each artist object includes a link in `href` to more detailed information about the artist.

      * external\_urlsobject

        Known external URLs for this artist.

        + spotifystring

          The [Spotify URL](/documentation/web-api/concepts/spotify-uris-ids) for the object.
      * hrefstring

        A link to the Web API endpoint providing full details of the artist.
      * idstring

        The [Spotify ID](/documentation/web-api/concepts/spotify-uris-ids) for the artist.
      * namestring

        The name of the artist.
      * typestring

        The object type.

        Allowed values: `"artist"`
      * uristring

        The [Spotify URI](/documentation/web-api/concepts/spotify-uris-ids) for the artist.

## Request sample

cURLWgetHTTPie

```
curl --request GET \
  --url https://api.spotify.com/v1/browse/new-releases \
  --header 'Authorization: Bearer 1POdFZRZbvb...qqillRxMr2z'
```

---

## Response sample

```
{  "albums": {    "href": "https://api.spotify.com/v1/me/shows?offset=0&limit=20",    "limit": 20,    "next": "https://api.spotify.com/v1/me/shows?offset=1&limit=1",    "offset": 0,    "previous": "https://api.spotify.com/v1/me/shows?offset=1&limit=1",    "total": 4,    "items": [      {        "album_type": "compilation",        "total_tracks": 9,        "available_markets": ["CA", "BR", "IT"],        "external_urls": {          "spotify": "string"        },        "href": "string",        "id": "2up3OPMp9Tb4dAKM2erWXQ",        "images": [          {            "url": "https://i.scdn.co/image/ab67616d00001e02ff9ca10b55ce82ae553c8228",            "height": 300,            "width": 300          }        ],        "name": "string",        "release_date": "1981-12",        "release_date_precision": "year",        "restrictions": {          "reason": "market"        },        "type": "album",        "uri": "spotify:album:2up3OPMp9Tb4dAKM2erWXQ",        "artists": [          {            "external_urls": {              "spotify": "string"            },            "href": "string",            "id": "string",            "name": "string",            "type": "artist",            "uri": "string"          }        ]      }    ]  }}
```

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