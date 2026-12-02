# Authorization

Authorization refers to the process of granting a user or application access
permissions to Spotify data and features (e.g your application needs permission
from a user to access their playlists).

Spotify implements the [OAuth
2.0](https://datatracker.ietf.org/doc/html/rfc6749) authorization framework:

![Auth Intro](https://developer-assets.spotifycdn.com/images/documentation/web-api/auth_intro.png)

Where:

* *End User* corresponds to the Spotify user. The *End User*
  grants access to the protected resources (e.g. playlists, personal information,
  etc.)
* *My App* is the client that requests access to the protected resources (e.g. a
  mobile or web app).
* *Server* which hosts the protected resources and provides authentication and
  authorization via OAuth 2.0.

The access to the protected resources is determined by one or several *scopes*.
Scopes enable your application to access specific functionality (e.g. read a
playlist, modify your library or just streaming) on behalf of a user. The set
of scopes you set during the authorization, determines the access permissions
that the user is asked to grant. You can find detailed information about scopes
in the [scopes documentation](/documentation/web-api/concepts/scopes).

The authorization process requires valid *client credentials*: a client ID and
a client secret. You can follow the [Apps guide](/documentation/web-api/concepts/apps) to learn how
to generate them.

Once the authorization is granted, the authorization server issues an access token,
which is used to make API calls on behalf the user or application.

The OAuth2 standard defines four grant types (or flows) to request and get
an access token. Spotify implements the following ones:

* [Authorization code](/documentation/web-api/tutorials/code-flow)
* [Authorization code with PKCE extension](/documentation/web-api/tutorials/code-pkce-flow)
* [Client credentials](/documentation/web-api/tutorials/client-credentials-flow)

### Which OAuth flow should I use?

Choosing one flow over the rest depends on the application you are building:

* If you are developing a long-running application (e.g. web app running on the
  server) in which the user grants permission only once, and the client secret
  can be safely stored, then the [authorization code
  flow](/documentation/web-api/tutorials/code-flow) is the
  recommended choice.
* In scenarios where storing the client secret is not safe (e.g. desktop, mobile
  apps or JavaScript web apps running in the browser), you can use the
  [authorization code with
  PKCE](/documentation/web-api/tutorials/code-pkce-flow), as it
  provides protection against attacks where the authorization code may be
  intercepted.
* For some applications running on the backend, such as CLIs or daemons, the
  system authenticates and authorizes the app rather than a user. For these
  scenarios, [Client
  credentials](/documentation/web-api/tutorials/client-credentials-flow)
  is the typical choice. This flow does not include user authorization, so only
  endpoints that do not request user information (e.g. user profile data) can be
  accessed.

The following table summarizes the flows' behaviors:

| FLOW | Access User Resources | Requires Secret Key (Server-Side) | Access Token Refresh |
| --- | --- | --- | --- |
| Authorization code | Yes | Yes | Yes |
| Authorization code with PKCE | Yes | No | Yes |
| Client credentials | No | Yes | No |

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