# Get Current User's Profile

OAuth 2.0

Get detailed profile information about the current user (including the
current user's username).

Authorization scopes

* user-read-private

  Access your subscription details.

  [Read more](/documentation/web-api/concepts/scopes#user-read-private)
* user-read-email

  Get your real email address.

  [Read more](/documentation/web-api/concepts/scopes#user-read-email)

## Request

GET/me

## Response

* 200
* 401
* 403
* 429

A user

* countrystring

  Deprecated

  The country of the user, as set in the user's account profile. An [ISO 3166-1 alpha-2 country code](http://en.wikipedia.org/wiki/ISO_3166-1_alpha-2). *This field is only available when the current user has granted access to the [user-read-private](/documentation/web-api/concepts/scopes#list-of-scopes) scope.*
* display\_namestring

  The name displayed on the user's profile. `null` if not available.
* emailstring

  Deprecated

  The user's email address, as entered by the user when creating their account. ***Important!** This email address is unverified; there is no proof that it actually belongs to the user.* *This field is only available when the current user has granted access to the [user-read-email](/documentation/web-api/concepts/scopes#list-of-scopes) scope.*
* explicit\_contentobject

  Deprecated

  The user's explicit content settings. *This field is only available when the current user has granted access to the [user-read-private](/documentation/web-api/concepts/scopes#list-of-scopes) scope.*

  + filter\_enabledboolean

    When `true`, indicates that explicit content should not be played.
  + filter\_lockedboolean

    When `true`, indicates that the explicit content setting is locked and can't be changed by the user.
* external\_urlsobject

  Known external URLs for this user.

  + spotifystring

    The [Spotify URL](/documentation/web-api/concepts/spotify-uris-ids) for the object.
* followersobject

  Deprecated

  Information about the followers of the user.

  + hrefstring

    Nullable

    This will always be set to null, as the Web API does not support it at the moment.
  + totalinteger

    The total number of followers.
* hrefstring

  A link to the Web API endpoint for this user.
* idstring

  The [Spotify user ID](/documentation/web-api/concepts/spotify-uris-ids) for the user.
* imagesarray of ImageObject

  The user's profile image.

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
* productstring

  Deprecated

  The user's Spotify subscription level: "premium", "free", etc. (The subscription level "open" can be considered the same as "free".) *This field is only available when the current user has granted access to the [user-read-private](/documentation/web-api/concepts/scopes#list-of-scopes) scope.*
* typestring

  The object type: "user"
* uristring

  The [Spotify URI](/documentation/web-api/concepts/spotify-uris-ids) for the user.

endpointhttps://api.spotify.com/v1/me

Try it

---

## Request sample

cURLWgetHTTPie

```
curl --request GET \
  --url https://api.spotify.com/v1/me \
  --header 'Authorization: Bearer 1POdFZRZbvb...qqillRxMr2z'
```

---

## Response sample

```
{  "country": "string",  "display_name": "string",  "email": "string",  "explicit_content": {    "filter_enabled": false,    "filter_locked": false  },  "external_urls": {    "spotify": "string"  },  "followers": {    "href": "string",    "total": 0  },  "href": "string",  "id": "string",  "images": [    {      "url": "https://i.scdn.co/image/ab67616d00001e02ff9ca10b55ce82ae553c8228",      "height": 300,      "width": 300    }  ],  "product": "string",  "type": "string",  "uri": "string"}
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