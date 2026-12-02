# Get Several Albums

OAuth 2.0

Deprecated

Get Spotify catalog information for multiple albums identified by their Spotify IDs.

Important policy notes

* Spotify content may not be downloaded

  You may not facilitate downloads of Spotify content or enable “stream ripping”

  [More information](/terms/#section-iv-restrictions:~:text=facilitating,make permanent copies of Spotify Content.)
* Keep visual content in its original form

  Spotify visual content must be kept in its original form, e.g. you can not crop album artwork, overlay images on album artwork, place a brand/logo on album artwork

  [More information](/documentation/design#using-our-content)
* Ensure content attribution

  Please keep in mind that metadata, cover art and artist images must be accompanied by a link back to the applicable artist, album, track, or playlist on the Spotify Service. You must also attribute content from Spotify with the logo.

  [More information](/policy/#ii-respect-content-and-creators:~:text=If you display any Spotify Content,on the Spotify Service.)

## Request

GET/albums

* idsstring

  Required

  A comma-separated list of the [Spotify IDs](/documentation/web-api/concepts/spotify-uris-ids) for the albums. Maximum: 20 IDs.

  Example: `ids=382ObEPsp2rxGrnsizN5TX,1A2GTWGtFfWp7KSQTwWOyo,2noRn2Aes5aoNVsU6iWThc`
* marketstring

  An [ISO 3166-1 alpha-2 country code](https://en.wikipedia.org/wiki/ISO_3166-1_alpha-2).
  If a country code is specified, only content that is available in that market will be returned.
  If a valid user access token is specified in the request header, the country associated with
  the user account will take priority over this parameter.
  ***Note**: If neither market or user country are provided, the content is considered unavailable for the client.*
  Users can view the country that is associated with their account in the [account settings](https://www.spotify.com/account/overview/).

  Example: `market=ES`

## Response

* 200
* 401
* 403
* 429

A set of albums

* albumsarray of AlbumObject

  Required

  + album\_typestring

    Required

    The type of the album.

    Allowed values: `"album"`, `"single"`, `"compilation"`Example: `"compilation"`
  + total\_tracksinteger

    Required

    The number of tracks in the album.

    Example: `9`
  + available\_marketsarray of strings

    Required

    Deprecated

    The markets in which the album is available: [ISO 3166-1 alpha-2 country codes](http://en.wikipedia.org/wiki/ISO_3166-1_alpha-2). ***NOTE**: an album is considered available in a market when at least 1 of its tracks is available in that market.*

    Example: `["CA","BR","IT"]`
  + external\_urlsobject

    Required

    Known external URLs for this album.

    - spotifystring

      The [Spotify URL](/documentation/web-api/concepts/spotify-uris-ids) for the object.
  + hrefstring

    Required

    A link to the Web API endpoint providing full details of the album.
  + idstring

    Required

    The [Spotify ID](/documentation/web-api/concepts/spotify-uris-ids) for the album.

    Example: `"2up3OPMp9Tb4dAKM2erWXQ"`
  + imagesarray of ImageObject

    Required

    The cover art for the album in various sizes, widest first.

    - urlstring

      Required

      The source URL of the image.

      Example: `"https://i.scdn.co/image/ab67616d00001e02ff9ca10b55ce82ae553c8228"`
    - heightinteger

      Required

      Nullable

      The image height in pixels.

      Example: `300`
    - widthinteger

      Required

      Nullable

      The image width in pixels.

      Example: `300`
  + namestring

    Required

    The name of the album. In case of an album takedown, the value may be an empty string.
  + release\_datestring

    Required

    The date the album was first released.

    Example: `"1981-12"`
  + release\_date\_precisionstring

    Required

    The precision with which `release_date` value is known.

    Allowed values: `"year"`, `"month"`, `"day"`Example: `"year"`
  + restrictionsobject

    Included in the response when a content restriction is applied.

    - reasonstring

      The reason for the restriction. Albums may be restricted if the content is not available in a given market, to the user's subscription type, or when the user's account is set to not play explicit content.
      Additional reasons may be added in the future.

      Allowed values: `"market"`, `"product"`, `"explicit"`
  + typestring

    Required

    The object type.

    Allowed values: `"album"`
  + uristring

    Required

    The [Spotify URI](/documentation/web-api/concepts/spotify-uris-ids) for the album.

    Example: `"spotify:album:2up3OPMp9Tb4dAKM2erWXQ"`
  + artistsarray of SimplifiedArtistObject

    Required

    The artists of the album. Each artist object includes a link in `href` to more detailed information about the artist.

    - external\_urlsobject

      Known external URLs for this artist.

      * spotifystring

        The [Spotify URL](/documentation/web-api/concepts/spotify-uris-ids) for the object.
    - hrefstring

      A link to the Web API endpoint providing full details of the artist.
    - idstring

      The [Spotify ID](/documentation/web-api/concepts/spotify-uris-ids) for the artist.
    - namestring

      The name of the artist.
    - typestring

      The object type.

      Allowed values: `"artist"`
    - uristring

      The [Spotify URI](/documentation/web-api/concepts/spotify-uris-ids) for the artist.
  + tracksobject

    Required

    The tracks of the album.

    - hrefstring

      Required

      A link to the Web API endpoint returning the full result of the request

      Example: `"https://api.spotify.com/v1/me/shows?offset=0&limit=20"`
    - limitinteger

      Required

      The maximum number of items in the response (as set in the query or by default).

      Example: `20`
    - nextstring

      Required

      Nullable

      URL to the next page of items. ( `null` if none)

      Example: `"https://api.spotify.com/v1/me/shows?offset=1&limit=1"`
    - offsetinteger

      Required

      The offset of the items returned (as set in the query or by default)

      Example: `0`
    - previousstring

      Required

      Nullable

      URL to the previous page of items. ( `null` if none)

      Example: `"https://api.spotify.com/v1/me/shows?offset=1&limit=1"`
    - totalinteger

      Required

      The total number of items available to return.

      Example: `4`
    - itemsarray of SimplifiedTrackObject

      Required

      * artistsarray of SimplifiedArtistObject

        The artists who performed the track. Each artist object includes a link in `href` to more detailed information about the artist.

        + external\_urlsobject

          Known external URLs for this artist.

          - spotifystring

            The [Spotify URL](/documentation/web-api/concepts/spotify-uris-ids) for the object.
        + hrefstring

          A link to the Web API endpoint providing full details of the artist.
        + idstring

          The [Spotify ID](/documentation/web-api/concepts/spotify-uris-ids) for the artist.
        + namestring

          The name of the artist.
        + typestring

          The object type.

          Allowed values: `"artist"`
        + uristring

          The [Spotify URI](/documentation/web-api/concepts/spotify-uris-ids) for the artist.
      * available\_marketsarray of strings

        Deprecated

        A list of the countries in which the track can be played, identified by their [ISO 3166-1 alpha-2](http://en.wikipedia.org/wiki/ISO_3166-1_alpha-2) code.
      * disc\_numberinteger

        The disc number (usually `1` unless the album consists of more than one disc).
      * duration\_msinteger

        The track length in milliseconds.
      * explicitboolean

        Whether or not the track has explicit lyrics ( `true` = yes it does; `false` = no it does not OR unknown).
      * external\_urlsobject

        External URLs for this track.

        + spotifystring

          The [Spotify URL](/documentation/web-api/concepts/spotify-uris-ids) for the object.
      * hrefstring

        A link to the Web API endpoint providing full details of the track.
      * idstring

        The [Spotify ID](/documentation/web-api/concepts/spotify-uris-ids) for the track.
      * is\_playableboolean

        Part of the response when [Track Relinking](/documentation/web-api/concepts/track-relinking) is applied. If `true`, the track is playable in the given market. Otherwise `false`.
      * linked\_fromobject

        Deprecated

        Part of the response when [Track Relinking](/documentation/web-api/concepts/track-relinking) is applied and is only part of the response if the track linking, in fact, exists. The requested track has been replaced with a different track. The track in the `linked_from` object contains information about the originally requested track.

        + external\_urlsobject

          Known external URLs for this track.

          - spotifystring

            The [Spotify URL](/documentation/web-api/concepts/spotify-uris-ids) for the object.
        + hrefstring

          A link to the Web API endpoint providing full details of the track.
        + idstring

          The [Spotify ID](/documentation/web-api/concepts/spotify-uris-ids) for the track.
        + typestring

          The object type: "track".
        + uristring

          The [Spotify URI](/documentation/web-api/concepts/spotify-uris-ids) for the track.
      * restrictionsobject

        Included in the response when a content restriction is applied.

        + reasonstring

          The reason for the restriction. Supported values:

          - `market` - The content item is not available in the given market.
          - `product` - The content item is not available for the user's subscription type.
          - `explicit` - The content item is explicit and the user's account is set to not play explicit content.

          Additional reasons may be added in the future.
          **Note**: If you use this field, make sure that your application safely handles unknown values.
      * namestring

        The name of the track.
      * preview\_urlstring

        Nullable

        Deprecated

        A URL to a 30 second preview (MP3 format) of the track.

        Important policy note

        + Spotify Audio preview clips can not be a standalone service

          Audio Preview Clips may not be offered as a standalone service or product.

          [More information](/policy/#ii-respect-content-and-creators:~:text=You must not offer metadata,as a standalone service or product.)
      * track\_numberinteger

        The number of the track. If an album has several discs, the track number is the number on the specified disc.
      * typestring

        The object type: "track".
      * uristring

        The [Spotify URI](/documentation/web-api/concepts/spotify-uris-ids) for the track.
      * is\_localboolean

        Whether or not the track is from a local file.
  + copyrightsarray of CopyrightObject

    Required

    The copyright statements of the album.

    - textstring

      The copyright text for this content.
    - typestring

      The type of copyright: `C` = the copyright, `P` = the sound recording (performance) copyright.
  + external\_idsobject

    Required

    Known external IDs for the album.

    - isrcstring

      [International Standard Recording Code](http://en.wikipedia.org/wiki/International_Standard_Recording_Code)
    - eanstring

      [International Article Number](http://en.wikipedia.org/wiki/International_Article_Number_%28EAN%29)
    - upcstring

      [Universal Product Code](http://en.wikipedia.org/wiki/Universal_Product_Code)
  + genresarray of strings

    Required

    Deprecated

    **Deprecated** The array is always empty.

    Example: `[]`
  + labelstring

    Required

    Deprecated

    The label associated with the album.
  + popularityinteger

    Required

    Deprecated

    The popularity of the album. The value will be between 0 and 100, with 100 being the most popular.

## Request sample

cURLWgetHTTPie

```
curl --request GET \
  --url 'https://api.spotify.com/v1/albums?ids=382ObEPsp2rxGrnsizN5TX%2C1A2GTWGtFfWp7KSQTwWOyo%2C2noRn2Aes5aoNVsU6iWThc' \
  --header 'Authorization: Bearer 1POdFZRZbvb...qqillRxMr2z'
```

---

## Response sample

```
{  "albums": [    {      "album_type": "compilation",      "total_tracks": 9,      "available_markets": ["CA", "BR", "IT"],      "external_urls": {        "spotify": "string"      },      "href": "string",      "id": "2up3OPMp9Tb4dAKM2erWXQ",      "images": [        {          "url": "https://i.scdn.co/image/ab67616d00001e02ff9ca10b55ce82ae553c8228",          "height": 300,          "width": 300        }      ],      "name": "string",      "release_date": "1981-12",      "release_date_precision": "year",      "restrictions": {        "reason": "market"      },      "type": "album",      "uri": "spotify:album:2up3OPMp9Tb4dAKM2erWXQ",      "artists": [        {          "external_urls": {            "spotify": "string"          },          "href": "string",          "id": "string",          "name": "string",          "type": "artist",          "uri": "string"        }      ],      "tracks": {        "href": "https://api.spotify.com/v1/me/shows?offset=0&limit=20",        "limit": 20,        "next": "https://api.spotify.com/v1/me/shows?offset=1&limit=1",        "offset": 0,        "previous": "https://api.spotify.com/v1/me/shows?offset=1&limit=1",        "total": 4,        "items": [          {            "artists": [              {                "external_urls": {                  "spotify": "string"                },                "href": "string",                "id": "string",                "name": "string",                "type": "artist",                "uri": "string"              }            ],            "available_markets": ["string"],            "disc_number": 0,            "duration_ms": 0,            "explicit": false,            "external_urls": {              "spotify": "string"            },            "href": "string",            "id": "string",            "is_playable": false,            "linked_from": {              "external_urls": {                "spotify": "string"              },              "href": "string",              "id": "string",              "type": "string",              "uri": "string"            },            "restrictions": {              "reason": "string"            },            "name": "string",            "preview_url": "string",            "track_number": 0,            "type": "string",            "uri": "string",            "is_local": false          }        ]      },      "copyrights": [        {          "text": "string",          "type": "string"        }      ],      "external_ids": {        "isrc": "string",        "ean": "string",        "upc": "string"      },      "genres": [],      "label": "string",      "popularity": 0    }  ]}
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