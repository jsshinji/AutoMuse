# Get Several Audiobooks

OAuth 2.0

Deprecated

Get Spotify catalog information for several audiobooks identified by their Spotify IDs. Audiobooks are only available within the US, UK, Canada, Ireland, New Zealand and Australia markets.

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

GET/audiobooks

* idsstring

  Required

  A comma-separated list of the [Spotify IDs](/documentation/web-api/concepts/spotify-uris-ids). For example: `ids=18yVqkdbdRvS24c0Ilj2ci,1HGw3J3NxZO1TP1BTtVhpZ`. Maximum: 50 IDs.

  Example: `ids=18yVqkdbdRvS24c0Ilj2ci,1HGw3J3NxZO1TP1BTtVhpZ,7iHfbu1YPACw6oZPAFJtqe`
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

A set of audiobooks. If one of the requested audiobooks is unavailable then you'll find a `null` item in the `audiobooks` array where the audiobook object would otherwise be.

* audiobooksarray of AudiobookObject

  Required

  + authorsarray of AuthorObject

    Required

    The author(s) for the audiobook.

    - namestring

      The name of the author.
  + available\_marketsarray of strings

    Required

    Deprecated

    A list of the countries in which the audiobook can be played, identified by their [ISO 3166-1 alpha-2](http://en.wikipedia.org/wiki/ISO_3166-1_alpha-2) code.
  + copyrightsarray of CopyrightObject

    Required

    The copyright statements of the audiobook.

    - textstring

      The copyright text for this content.
    - typestring

      The type of copyright: `C` = the copyright, `P` = the sound recording (performance) copyright.
  + descriptionstring

    Required

    A description of the audiobook. HTML tags are stripped away from this field, use `html_description` field in case HTML tags are needed.
  + html\_descriptionstring

    Required

    A description of the audiobook. This field may contain HTML tags.
  + editionstring

    The edition of the audiobook.

    Example: `"Unabridged"`
  + explicitboolean

    Required

    Whether or not the audiobook has explicit content (true = yes it does; false = no it does not OR unknown).
  + external\_urlsobject

    Required

    External URLs for this audiobook.

    - spotifystring

      The [Spotify URL](/documentation/web-api/concepts/spotify-uris-ids) for the object.
  + hrefstring

    Required

    A link to the Web API endpoint providing full details of the audiobook.
  + idstring

    Required

    The [Spotify ID](/documentation/web-api/concepts/spotify-uris-ids) for the audiobook.
  + imagesarray of ImageObject

    Required

    The cover art for the audiobook in various sizes, widest first.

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
  + languagesarray of strings

    Required

    A list of the languages used in the audiobook, identified by their [ISO 639](https://en.wikipedia.org/wiki/ISO_639) code.
  + media\_typestring

    Required

    The media type of the audiobook.
  + namestring

    Required

    The name of the audiobook.
  + narratorsarray of NarratorObject

    Required

    The narrator(s) for the audiobook.

    - namestring

      The name of the Narrator.
  + publisherstring

    Required

    Deprecated

    The publisher of the audiobook.
  + typestring

    Required

    The object type.

    Allowed values: `"audiobook"`
  + uristring

    Required

    The [Spotify URI](/documentation/web-api/concepts/spotify-uris-ids) for the audiobook.
  + total\_chaptersinteger

    Required

    The number of chapters in this audiobook.
  + chaptersobject

    Required

    The chapters of the audiobook.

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
    - itemsarray of SimplifiedChapterObject

      Required

      * audio\_preview\_urlstring

        Required

        Nullable

        Deprecated

        A URL to a 30 second preview (MP3 format) of the chapter. `null` if not available.

        Important policy note

        + Spotify Audio preview clips can not be a standalone service

          Audio Preview Clips may not be offered as a standalone service or product.

          [More information](/policy/#ii-respect-content-and-creators:~:text=You must not offer metadata,as a standalone service or product.)

        Example: `"https://p.scdn.co/mp3-preview/2f37da1d4221f40b9d1a98cd191f4d6f1646ad17"`
      * available\_marketsarray of strings

        Deprecated

        A list of the countries in which the chapter can be played, identified by their [ISO 3166-1 alpha-2](http://en.wikipedia.org/wiki/ISO_3166-1_alpha-2) code.
      * chapter\_numberinteger

        Required

        The number of the chapter

        Example: `1`
      * descriptionstring

        Required

        A description of the chapter. HTML tags are stripped away from this field, use `html_description` field in case HTML tags are needed.

        Example: `"We kept on ascending, with occasional periods of quick descent, but in the main always ascending. Suddenly, I became conscious of the fact that the driver was in the act of pulling up the horses in the courtyard of a vast ruined castle, from whose tall black windows came no ray of light, and whose broken battlements showed a jagged line against the moonlit sky."`
      * html\_descriptionstring

        Required

        A description of the chapter. This field may contain HTML tags.

        Example: `"<p>We kept on ascending, with occasional periods of quick descent, but in the main always ascending. Suddenly, I became conscious of the fact that the driver was in the act of pulling up the horses in the courtyard of a vast ruined castle, from whose tall black windows came no ray of light, and whose broken battlements showed a jagged line against the moonlit sky.</p>"`
      * duration\_msinteger

        Required

        The chapter length in milliseconds.

        Example: `1686230`
      * explicitboolean

        Required

        Whether or not the chapter has explicit content (true = yes it does; false = no it does not OR unknown).
      * external\_urlsobject

        Required

        External URLs for this chapter.

        + spotifystring

          The [Spotify URL](/documentation/web-api/concepts/spotify-uris-ids) for the object.
      * hrefstring

        Required

        A link to the Web API endpoint providing full details of the chapter.

        Example: `"https://api.spotify.com/v1/episodes/5Xt5DXGzch68nYYamXrNxZ"`
      * idstring

        Required

        The [Spotify ID](/documentation/web-api/concepts/spotify-uris-ids) for the chapter.

        Example: `"5Xt5DXGzch68nYYamXrNxZ"`
      * imagesarray of ImageObject

        Required

        The cover art for the chapter in various sizes, widest first.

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
      * is\_playableboolean

        Required

        True if the chapter is playable in the given market. Otherwise false.
      * languagesarray of strings

        Required

        A list of the languages used in the chapter, identified by their [ISO 639-1](https://en.wikipedia.org/wiki/ISO_639) code.

        Example: `["fr","en"]`
      * namestring

        Required

        The name of the chapter.

        Example: `"Starting Your Own Podcast: Tips, Tricks, and Advice From Anchor Creators"`
      * release\_datestring

        Required

        The date the chapter was first released, for example `"1981-12-15"`. Depending on the precision, it might be shown as `"1981"` or `"1981-12"`.

        Example: `"1981-12-15"`
      * release\_date\_precisionstring

        Required

        The precision with which `release_date` value is known.

        Allowed values: `"year"`, `"month"`, `"day"`Example: `"day"`
      * resume\_pointobject

        The user's most recent position in the chapter. Set if the supplied access token is a user token and has the scope 'user-read-playback-position'.

        + fully\_playedboolean

          Whether or not the episode has been fully played by the user.
        + resume\_position\_msinteger

          The user's most recent position in the episode in milliseconds.
      * typestring

        Required

        The object type.

        Allowed values: `"episode"`
      * uristring

        Required

        The [Spotify URI](/documentation/web-api/concepts/spotify-uris-ids) for the chapter.

        Example: `"spotify:episode:0zLhl3WsOCQHbe1BPTiHgr"`
      * restrictionsobject

        Included in the response when a content restriction is applied.

        + reasonstring

          The reason for the restriction. Supported values:

          - `market` - The content item is not available in the given market.
          - `product` - The content item is not available for the user's subscription type.
          - `explicit` - The content item is explicit and the user's account is set to not play explicit content.
          - `payment_required` - Payment is required to play the content item.

          Additional reasons may be added in the future.
          **Note**: If you use this field, make sure that your application safely handles unknown values.

## Request sample

cURLWgetHTTPie

```
curl --request GET \
  --url 'https://api.spotify.com/v1/audiobooks?ids=18yVqkdbdRvS24c0Ilj2ci%2C1HGw3J3NxZO1TP1BTtVhpZ%2C7iHfbu1YPACw6oZPAFJtqe' \
  --header 'Authorization: Bearer 1POdFZRZbvb...qqillRxMr2z'
```

---

## Response sample

```
{  "audiobooks": [    {      "authors": [        {          "name": "string"        }      ],      "available_markets": ["string"],      "copyrights": [        {          "text": "string",          "type": "string"        }      ],      "description": "string",      "html_description": "string",      "edition": "Unabridged",      "explicit": false,      "external_urls": {        "spotify": "string"      },      "href": "string",      "id": "string",      "images": [        {          "url": "https://i.scdn.co/image/ab67616d00001e02ff9ca10b55ce82ae553c8228",          "height": 300,          "width": 300        }      ],      "languages": ["string"],      "media_type": "string",      "name": "string",      "narrators": [        {          "name": "string"        }      ],      "publisher": "string",      "type": "audiobook",      "uri": "string",      "total_chapters": 0,      "chapters": {        "href": "https://api.spotify.com/v1/me/shows?offset=0&limit=20",        "limit": 20,        "next": "https://api.spotify.com/v1/me/shows?offset=1&limit=1",        "offset": 0,        "previous": "https://api.spotify.com/v1/me/shows?offset=1&limit=1",        "total": 4,        "items": [          {            "audio_preview_url": "https://p.scdn.co/mp3-preview/2f37da1d4221f40b9d1a98cd191f4d6f1646ad17",            "available_markets": ["string"],            "chapter_number": 1,            "description": "We kept on ascending, with occasional periods of quick descent, but in the main always ascending. Suddenly, I became conscious of the fact that the driver was in the act of pulling up the horses in the courtyard of a vast ruined castle, from whose tall black windows came no ray of light, and whose broken battlements showed a jagged line against the moonlit sky.",            "html_description": "<p>We kept on ascending, with occasional periods of quick descent, but in the main always ascending. Suddenly, I became conscious of the fact that the driver was in the act of pulling up the horses in the courtyard of a vast ruined castle, from whose tall black windows came no ray of light, and whose broken battlements showed a jagged line against the moonlit sky.</p>",            "duration_ms": 1686230,            "explicit": false,            "external_urls": {              "spotify": "string"            },            "href": "https://api.spotify.com/v1/episodes/5Xt5DXGzch68nYYamXrNxZ",            "id": "5Xt5DXGzch68nYYamXrNxZ",            "images": [              {                "url": "https://i.scdn.co/image/ab67616d00001e02ff9ca10b55ce82ae553c8228",                "height": 300,                "width": 300              }            ],            "is_playable": false,            "languages": ["fr", "en"],            "name": "Starting Your Own Podcast: Tips, Tricks, and Advice From Anchor Creators",            "release_date": "1981-12-15",            "release_date_precision": "day",            "resume_point": {              "fully_played": false,              "resume_position_ms": 0            },            "type": "episode",            "uri": "spotify:episode:0zLhl3WsOCQHbe1BPTiHgr",            "restrictions": {              "reason": "string"            }          }        ]      }    }  ]}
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