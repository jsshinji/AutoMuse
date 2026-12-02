# Rate Limits

If your app makes a lot of Web API requests in a short period of time then it
may receive a 429 error response from Spotify. This indicates that your app has
reached our Web API *rate limit*. The Web API has rate limits in order to keep
our API reliable and to help third-party developers use the API in a
responsible way.

## Spotify's rate limit

Spotify's API rate limit is calculated based on the number of calls that your
app makes to Spotify in a rolling 30 second window. If your app exceeds the
rate limit for your app then you'll begin to see 429 error responses from
Spotify's Web API, and you may hear from users about unexpected behavior that
they have noticed while using your app. The limit varies depending on whether
your app is in development mode or extended quota mode.

![Rate limits](https://developer-assets.spotifycdn.com/images/documentation/web-api/rate-limit.png)

In the chart above, the app will receive an error response for the periods of
time where the 30 second window exceeds the example rate limit in red.

### Exceptions

Be aware that Spotify does sometimes implement other limits outside of the
API-wide rate limit. A few API endpoints, like the playlist image upload
endpoint, have a custom rate limit that may differ from your app-wide rate
limit. See the body of your API response from Spotify for more information
about the error that you have received.

## Building your app with rate limits in mind

Every app is different and you'll want to plan your app architecture and user
experience with rate limits in mind. Here are a few techniques that can help
you design an app that works well with Spotify's Web API rate limits:

### Apply for extended quota mode

If your app is meant to be used by many Spotify users at the same time then you
should apply for [extended quota
mode](/documentation/web-api/concepts/quota-modes).
Apps in this mode have a rate limit that is much higher than apps in
development mode, the default mode for new apps. You can apply for a quota
extension by opening your app detail page in the [Developer
Dashboard](/dashboard) and tapping on the Request Extension link.

### Develop a backoff-retry strategy

When your app has been rate limited it will receive a 429 error response from
Spotify. Your app can use this information as a cue to slow down the number of
API requests that it makes to the Web API. The header of the 429 response will
normally include a `Retry-After` header with a value in seconds. Consider
waiting for the number of seconds specified in `Retry-After` before your app
calls the Web API again.

### Use batch APIs to your advantage

Spotify has some APIs — like the [Get Multiple
Albums](/documentation/web-api/reference/get-multiple-albums)
endpoint — that allow you to fetch a batch of data in one API request. You can
reduce your API requests by calling the batch APIs when you know that you will
need data from a set of objects.

### Use the snapshot\_id

Playlist APIs expose a `snapshot_id` that corresponds to the version of the
playlist that you are working with. Downloading a playlist can be expensive so
some apps may want to store and refer to the `snapshot_id` to avoid refreshing
an entire playlist that has not changed. You can learn more about `snapshot_id`
in our [Working with
Playlists](/documentation/web-api/concepts/playlists) guide.

### Study your app's request patterns

When you load your app's detail page in the [Developer Dashboard](/dashboard)
you'll find a graph that can tell you about your API request volume over time.
Understanding anomalies in API requests — and the reasons for them — can help
you find ways to avoid hitting the rate limit. For example, if you notice that
your website receives a surge in traffic after you send out your weekly
newsletter then you might decide that you want to stagger the delivery of those
emails over the course of a day.

For more advanced insights into your app's request patterns, consider tracking
your app's API calls to Spotify using your own logging tools.

### Consider 'lazy loading' features

Users often don't want to use every feature that is available to them on a web
page, or in the view of a mobile app. You can avoid making API requests by
making API calls conditional on user interactions, like tapping on a 'learn
more' link, or scrolling to a defined region of a web page.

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