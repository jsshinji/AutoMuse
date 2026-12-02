# Get User's Saved Episodes

OAuth 2.0

Get a list of the episodes saved in the current Spotify user's library.

Authorization scopes

* user-library-read

  Access your saved content.

  [Read more](/documentation/web-api/concepts/scopes#user-library-read)
* user-read-playback-position

  Read your position in content you have played.

  [Read more](/documentation/web-api/concepts/scopes#user-read-playback-position)

## Request

GET/me/episodes

* marketstring

  An [ISO 3166-1 alpha-2 country code](https://en.wikipedia.org/wiki/ISO_3166-1_alpha-2).
  If a country code is specified, only content that is available in that market will be returned.
  If a valid user access token is specified in the request header, the country associated with
  the user account will take priority over this parameter.
  ***Note**: If neither market or user country are provided, the content is considered unavailable for the client.*
  Users can view the country that is associated with their account in the [account settings](https://www.spotify.com/account/overview/).

  Example: `market=ES`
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

Pages of episodes

* hrefstring

  Required

  A link to the Web API endpoint returning the full result of the request

  Example: `"https://api.spotify.com/v1/me/shows?offset=0&limit=20"`
* limitinteger

  Required

  The maximum number of items in the response (as set in the query or by default).

  Example: `20`
* nextstring

  Required

  Nullable

  URL to the next page of items. ( `null` if none)

  Example: `"https://api.spotify.com/v1/me/shows?offset=1&limit=1"`
* offsetinteger

  Required

  The offset of the items returned (as set in the query or by default)

  Example: `0`
* previousstring

  Required

  Nullable

  URL to the previous page of items. ( `null` if none)

  Example: `"https://api.spotify.com/v1/me/shows?offset=1&limit=1"`
* totalinteger

  Required

  The total number of items available to return.

  Example: `4`
* itemsarray of SavedEpisodeObject

  Required

  + added\_atstring [date-time]

    The date and time the episode was saved.
    Timestamps are returned in ISO 8601 format as Coordinated Universal Time (UTC) with a zero offset: YYYY-MM-DDTHH:MM:SSZ.
  + episodeobject

    Information about the episode.

    - audio\_preview\_urlstring

      Required

      Nullable

      Deprecated

      A URL to a 30 second preview (MP3 format) of the episode. `null` if not available.

      Important policy note

      * Spotify Audio preview clips can not be a standalone service

        Audio Preview Clips may not be offered as a standalone service or product.

        [More information](/policy/#ii-respect-content-and-creators:~:text=You must not offer metadata,as a standalone service or product.)

      Example: `"https://p.scdn.co/mp3-preview/2f37da1d4221f40b9d1a98cd191f4d6f1646ad17"`
    - descriptionstring

      Required

      A description of the episode. HTML tags are stripped away from this field, use `html_description` field in case HTML tags are needed.

      Example: `"A Spotify podcast sharing fresh insights on important topics of the moment—in a way only Spotify can. You’ll hear from experts in the music, podcast and tech industries as we discover and uncover stories about our work and the world around us."`
    - html\_descriptionstring

      Required

      A description of the episode. This field may contain HTML tags.

      Example: `"<p>A Spotify podcast sharing fresh insights on important topics of the moment—in a way only Spotify can. You’ll hear from experts in the music, podcast and tech industries as we discover and uncover stories about our work and the world around us.</p>"`
    - duration\_msinteger

      Required

      The episode length in milliseconds.

      Example: `1686230`
    - explicitboolean

      Required

      Whether or not the episode has explicit content (true = yes it does; false = no it does not OR unknown).
    - external\_urlsobject

      Required

      External URLs for this episode.

      * spotifystring

        The [Spotify URL](/documentation/web-api/concepts/spotify-uris-ids) for the object.
    - hrefstring

      Required

      A link to the Web API endpoint providing full details of the episode.

      Example: `"https://api.spotify.com/v1/episodes/5Xt5DXGzch68nYYamXrNxZ"`
    - idstring

      Required

      The [Spotify ID](/documentation/web-api/concepts/spotify-uris-ids) for the episode.

      Example: `"5Xt5DXGzch68nYYamXrNxZ"`
    - imagesarray of ImageObject

      Required

      The cover art for the episode in various sizes, widest first.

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
    - is\_externally\_hostedboolean

      Required

      True if the episode is hosted outside of Spotify's CDN.
    - is\_playableboolean

      Required

      True if the episode is playable in the given market. Otherwise false.
    - languagestring

      Deprecated

      The language used in the episode, identified by a [ISO 639](https://en.wikipedia.org/wiki/ISO_639) code. This field is deprecated and might be removed in the future. Please use the `languages` field instead.

      Example: `"en"`
    - languagesarray of strings

      Required

      A list of the languages used in the episode, identified by their [ISO 639-1](https://en.wikipedia.org/wiki/ISO_639) code.

      Example: `["fr","en"]`
    - namestring

      Required

      The name of the episode.

      Example: `"Starting Your Own Podcast: Tips, Tricks, and Advice From Anchor Creators"`
    - release\_datestring

      Required

      The date the episode was first released, for example `"1981-12-15"`. Depending on the precision, it might be shown as `"1981"` or `"1981-12"`.

      Example: `"1981-12-15"`
    - release\_date\_precisionstring

      Required

      The precision with which `release_date` value is known.

      Allowed values: `"year"`, `"month"`, `"day"`Example: `"day"`
    - resume\_pointobject

      The user's most recent position in the episode. Set if the supplied access token is a user token and has the scope 'user-read-playback-position'.

      * fully\_playedboolean

        Whether or not the episode has been fully played by the user.
      * resume\_position\_msinteger

        The user's most recent position in the episode in milliseconds.
    - typestring

      Required

      The object type.

      Allowed values: `"episode"`
    - uristring

      Required

      The [Spotify URI](/documentation/web-api/concepts/spotify-uris-ids) for the episode.

      Example: `"spotify:episode:0zLhl3WsOCQHbe1BPTiHgr"`
    - restrictionsobject

      Included in the response when a content restriction is applied.

      * reasonstring

        The reason for the restriction. Supported values:

        + `market` - The content item is not available in the given market.
        + `product` - The content item is not available for the user's subscription type.
        + `explicit` - The content item is explicit and the user's account is set to not play explicit content.

        Additional reasons may be added in the future.
        **Note**: If you use this field, make sure that your application safely handles unknown values.
    - showobject

      Required

      The show on which the episode belongs.

      * available\_marketsarray of strings

        Required

        Deprecated

        A list of the countries in which the show can be played, identified by their [ISO 3166-1 alpha-2](http://en.wikipedia.org/wiki/ISO_3166-1_alpha-2) code.
      * copyrightsarray of CopyrightObject

        Required

        The copyright statements of the show.

        + textstring

          The copyright text for this content.
        + typestring

          The type of copyright: `C` = the copyright, `P` = the sound recording (performance) copyright.
      * descriptionstring

        Required

        A description of the show. HTML tags are stripped away from this field, use `html_description` field in case HTML tags are needed.
      * html\_descriptionstring

        Required

        A description of the show. This field may contain HTML tags.
      * explicitboolean

        Required

        Whether or not the show has explicit content (true = yes it does; false = no it does not OR unknown).
      * external\_urlsobject

        Required

        External URLs for this show.

        + spotifystring

          The [Spotify URL](/documentation/web-api/concepts/spotify-uris-ids) for the object.
      * hrefstring

        Required

        A link to the Web API endpoint providing full details of the show.
      * idstring

        Required

        The [Spotify ID](/documentation/web-api/concepts/spotify-uris-ids) for the show.
      * imagesarray of ImageObject

        Required

        The cover art for the show in various sizes, widest first.

        + urlstring

          Required

          The source URL of the image.

          Example: `"https://i.scdn.co/image/ab67616d00001e02ff9ca10b55ce82ae553c8228"`
        + heightinteger

          Required

          Nullable

          The image height in pixels.

          Example: `300`
        + widthinteger

          Required

          Nullable

          The image width in pixels.

          Example: `300`
      * is\_externally\_hostedboolean

        Required

        True if all of the shows episodes are hosted outside of Spotify's CDN. This field might be `null` in some cases.
      * languagesarray of strings

        Required

        A list of the languages used in the show, identified by their [ISO 639](https://en.wikipedia.org/wiki/ISO_639) code.
      * media\_typestring

        Required

        The media type of the show.
      * namestring

        Required

        The name of the episode.
      * publisherstring

        Required

        Deprecated

        The publisher of the show.
      * typestring

        Required

        The object type.

        Allowed values: `"show"`
      * uristring

        Required

        The [Spotify URI](/documentation/web-api/concepts/spotify-uris-ids) for the show.
      * total\_episodesinteger

        Required

        The total number of episodes in the show.

endpointhttps://api.spotify.com/v1/me/episodesmarketlimitoffset

Try it

---

## Request sample

cURLWgetHTTPie

```
curl --request GET \
  --url https://api.spotify.com/v1/me/episodes \
  --header 'Authorization: Bearer 1POdFZRZbvb...qqillRxMr2z'
```

---

## Response sample

```
{  "href": "https://api.spotify.com/v1/me/shows?offset=0&limit=20",  "limit": 20,  "next": "https://api.spotify.com/v1/me/shows?offset=1&limit=1",  "offset": 0,  "previous": "https://api.spotify.com/v1/me/shows?offset=1&limit=1",  "total": 4,  "items": [    {      "added_at": "string",      "episode": {        "audio_preview_url": "https://p.scdn.co/mp3-preview/2f37da1d4221f40b9d1a98cd191f4d6f1646ad17",        "description": "A Spotify podcast sharing fresh insights on important topics of the moment—in a way only Spotify can. You’ll hear from experts in the music, podcast and tech industries as we discover and uncover stories about our work and the world around us.",        "html_description": "<p>A Spotify podcast sharing fresh insights on important topics of the moment—in a way only Spotify can. You’ll hear from experts in the music, podcast and tech industries as we discover and uncover stories about our work and the world around us.</p>",        "duration_ms": 1686230,        "explicit": false,        "external_urls": {          "spotify": "string"        },        "href": "https://api.spotify.com/v1/episodes/5Xt5DXGzch68nYYamXrNxZ",        "id": "5Xt5DXGzch68nYYamXrNxZ",        "images": [          {            "url": "https://i.scdn.co/image/ab67616d00001e02ff9ca10b55ce82ae553c8228",            "height": 300,            "width": 300          }        ],        "is_externally_hosted": false,        "is_playable": false,        "language": "en",        "languages": ["fr", "en"],        "name": "Starting Your Own Podcast: Tips, Tricks, and Advice From Anchor Creators",        "release_date": "1981-12-15",        "release_date_precision": "day",        "resume_point": {          "fully_played": false,          "resume_position_ms": 0        },        "type": "episode",        "uri": "spotify:episode:0zLhl3WsOCQHbe1BPTiHgr",        "restrictions": {          "reason": "string"        },        "show": {          "available_markets": ["string"],          "copyrights": [            {              "text": "string",              "type": "string"            }          ],          "description": "string",          "html_description": "string",          "explicit": false,          "external_urls": {            "spotify": "string"          },          "href": "string",          "id": "string",          "images": [            {              "url": "https://i.scdn.co/image/ab67616d00001e02ff9ca10b55ce82ae553c8228",              "height": 300,              "width": 300            }          ],          "is_externally_hosted": false,          "languages": ["string"],          "media_type": "string",          "name": "string",          "publisher": "string",          "type": "show",          "uri": "string",          "total_episodes": 0        }      }    }  ]}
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