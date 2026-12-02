# Get Featured Playlists

OAuth 2.0

Deprecated

Get a list of Spotify featured playlists (shown, for example, on a Spotify player's 'Browse' tab).

Important policy note

* Spotify data may not be transferred

  Please keep in mind that you can not enable transfers of data to another service, except for the purpose of enabling a user to transfer their personal data or the metadata of the user's playlists to another service.

  [More information](/policy/#iii-some-prohibited-applications:~:text=Do not build an SDA that enables the transfer of data,.)

## Request

GET/browse/featured-playlists

* localestring

  The desired language, consisting of an [ISO 639-1](http://en.wikipedia.org/wiki/ISO_639-1) language code and an [ISO 3166-1 alpha-2 country code](http://en.wikipedia.org/wiki/ISO_3166-1_alpha-2), joined by an underscore. For example: `es_MX`, meaning "Spanish (Mexico)". Provide this parameter if you want the category strings returned in a particular language.
   ***Note**: if `locale` is not supplied, or if the specified language is not available, the category strings returned will be in the Spotify default language (American English).*

  Example: `locale=sv_SE`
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

A paged set of playlists

* messagestring

  The localized message of a playlist.

  Example: `"Popular Playlists"`
* playlistsobject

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
  + itemsarray of SimplifiedPlaylistObject

    Required

    - collaborativeboolean

      `true` if the owner allows other users to modify the playlist.
    - descriptionstring

      The playlist description. *Only returned for modified, verified playlists, otherwise* `null`.
    - external\_urlsobject

      Known external URLs for this playlist.

      * spotifystring

        The [Spotify URL](/documentation/web-api/concepts/spotify-uris-ids) for the object.
    - hrefstring

      A link to the Web API endpoint providing full details of the playlist.
    - idstring

      The [Spotify ID](/documentation/web-api/concepts/spotify-uris-ids) for the playlist.
    - imagesarray of ImageObject

      Images for the playlist. The array may be empty or contain up to three images. The images are returned by size in descending order. See [Working with Playlists](/documentation/web-api/concepts/playlists). ***Note**: If returned, the source URL for the image (`url`) is temporary and will expire in less than a day.*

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

      The name of the playlist.
    - ownerobject

      The user who owns the playlist

      * external\_urlsobject

        Known public external URLs for this user.

        + spotifystring

          The [Spotify URL](/documentation/web-api/concepts/spotify-uris-ids) for the object.
      * hrefstring

        A link to the Web API endpoint for this user.
      * idstring

        The [Spotify user ID](/documentation/web-api/concepts/spotify-uris-ids) for this user.
      * typestring

        The object type.

        Allowed values: `"user"`
      * uristring

        The [Spotify URI](/documentation/web-api/concepts/spotify-uris-ids) for this user.
      * display\_namestring

        Nullable

        The name displayed on the user's profile. `null` if not available.
    - publicboolean

      The playlist's public/private status (if it is added to the user's profile): `true` the playlist is public, `false` the playlist is private, `null` the playlist status is not relevant. For more about public/private status, see [Working with Playlists](/documentation/web-api/concepts/playlists)
    - snapshot\_idstring

      The version identifier for the current playlist. Can be supplied in other requests to target a specific playlist version
    - itemsobject

      A collection containing a link ( `href` ) to the Web API endpoint where full details of the playlist's items can be retrieved, along with the `total` number of items in the playlist. Note, a track object may be `null`. This can happen if a track is no longer available.

      * hrefstring

        A link to the Web API endpoint where full details of the playlist's tracks can be retrieved.
      * totalinteger

        Number of tracks in the playlist.
    - tracksobject

      Deprecated

      **Deprecated:** Use `items` instead. A collection containing a link ( `href` ) to the Web API endpoint where full details of the playlist's tracks can be retrieved, along with the `total` number of tracks in the playlist. Note, a track object may be `null`. This can happen if a track is no longer available.

      * hrefstring

        A link to the Web API endpoint where full details of the playlist's tracks can be retrieved.
      * totalinteger

        Number of tracks in the playlist.
    - typestring

      The object type: "playlist"
    - uristring

      The [Spotify URI](/documentation/web-api/concepts/spotify-uris-ids) for the playlist.

## Request sample

cURLWgetHTTPie

```
curl --request GET \
  --url https://api.spotify.com/v1/browse/featured-playlists \
  --header 'Authorization: Bearer 1POdFZRZbvb...qqillRxMr2z'
```

---

## Response sample

```
{  "message": "Popular Playlists",  "playlists": {    "href": "https://api.spotify.com/v1/me/shows?offset=0&limit=20",    "limit": 20,    "next": "https://api.spotify.com/v1/me/shows?offset=1&limit=1",    "offset": 0,    "previous": "https://api.spotify.com/v1/me/shows?offset=1&limit=1",    "total": 4,    "items": [      {        "collaborative": false,        "description": "string",        "external_urls": {          "spotify": "string"        },        "href": "string",        "id": "string",        "images": [          {            "url": "https://i.scdn.co/image/ab67616d00001e02ff9ca10b55ce82ae553c8228",            "height": 300,            "width": 300          }        ],        "name": "string",        "owner": {          "external_urls": {            "spotify": "string"          },          "href": "string",          "id": "string",          "type": "user",          "uri": "string",          "display_name": "string"        },        "public": false,        "snapshot_id": "string",        "items": {          "href": "string",          "total": 0        },        "tracks": {          "href": "string",          "total": 0        },        "type": "string",        "uri": "string"      }    ]  }}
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