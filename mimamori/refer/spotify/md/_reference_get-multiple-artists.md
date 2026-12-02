# Get Several Artists

OAuth 2.0

Deprecated

Get Spotify catalog information for several artists based on their Spotify IDs.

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

GET/artists

* idsstring

  Required

  A comma-separated list of the [Spotify IDs](/documentation/web-api/concepts/spotify-uris-ids) for the artists. Maximum: 50 IDs.

  Example: `ids=2CIMQHirSU0MQqyYHq0eOx,57dN52uHvrHOxijzpIgu3E,1vCWHaC5f2uS3yhpwWbIA6`

## Response

* 200
* 401
* 403
* 429

A set of artists

* artistsarray of ArtistObject

  Required

  + external\_urlsobject

    Known external URLs for this artist.

    - spotifystring

      The [Spotify URL](/documentation/web-api/concepts/spotify-uris-ids) for the object.
  + followersobject

    Deprecated

    Information about the followers of the artist.

    - hrefstring

      Nullable

      This will always be set to null, as the Web API does not support it at the moment.
    - totalinteger

      The total number of followers.
  + genresarray of strings

    Deprecated

    A list of the genres the artist is associated with. If not yet classified, the array is empty.

    Example: `["Prog rock","Grunge"]`
  + hrefstring

    A link to the Web API endpoint providing full details of the artist.
  + idstring

    The [Spotify ID](/documentation/web-api/concepts/spotify-uris-ids) for the artist.
  + imagesarray of ImageObject

    Images of the artist in various sizes, widest first.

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

    The name of the artist.
  + popularityinteger

    Deprecated

    The popularity of the artist. The value will be between 0 and 100, with 100 being the most popular. The artist's popularity is calculated from the popularity of all the artist's tracks.
  + typestring

    The object type.

    Allowed values: `"artist"`
  + uristring

    The [Spotify URI](/documentation/web-api/concepts/spotify-uris-ids) for the artist.

## Request sample

cURLWgetHTTPie

```
curl --request GET \
  --url 'https://api.spotify.com/v1/artists?ids=2CIMQHirSU0MQqyYHq0eOx%2C57dN52uHvrHOxijzpIgu3E%2C1vCWHaC5f2uS3yhpwWbIA6' \
  --header 'Authorization: Bearer 1POdFZRZbvb...qqillRxMr2z'
```

---

## Response sample

```
{  "artists": [    {      "external_urls": {        "spotify": "string"      },      "followers": {        "href": "string",        "total": 0      },      "genres": ["Prog rock", "Grunge"],      "href": "string",      "id": "string",      "images": [        {          "url": "https://i.scdn.co/image/ab67616d00001e02ff9ca10b55ce82ae553c8228",          "height": 300,          "width": 300        }      ],      "name": "string",      "popularity": 0,      "type": "artist",      "uri": "string"    }  ]}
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