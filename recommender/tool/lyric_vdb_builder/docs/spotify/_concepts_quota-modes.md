# Quota modes

The quota mode refers to the mode in which an app can be: **development mode** or **extended quota mode**.

You can check the current mode of your app by checking the *App Status* value in the *App Settings*:

![App status](https://developer-assets.spotifycdn.com/images/documentation/web-api/appstatus.png)

## Development mode

Newly-created apps begin in **development mode**. This mode is perfect for apps
that are under construction and apps that have been built for accessing or
managing data in a single Spotify account.

**Note:** The app owner must have a Spotify Premium account for apps in development mode to function.

Up to 5 authenticated Spotify users can use an app that is in development mode
— so you can share your app with beta testers, friends, or with fellow
developers who are working on the app. Each Spotify user who installs your app
will need to be added to your app's allowlist before they can use it.

### Adding a user to your app's allowlist

Allow another user to use your development mode app by following these steps:

1. Log in to the [Developer Dashboard](/dashboard)
2. Tap on the name of your app
3. Tap on the *Settings* button
4. Tap on the *Users Management* tab
   ![Users and Access](https://developer-assets.spotifycdn.com/images/documentation/web-api/users-and-access.png)
5. Tap on the *Add new user* button and enter the name and Spotify email address of the user that you want to enable to use your app
6. Invite the new user to install and use your app

Users may be able to log into a development mode app without having been
allowlisted by the developer. However, API requests with an access token
associated to that user and app will receive a 403 status code error

## Extended quota mode

Extended quota mode is for Spotify apps that are ready for a wider audience.
Apps in this category can be installed by an unlimited number of users and the
allowlist in development mode no longer applies. Extended quota mode apps also
have access to a higher [rate limit](/documentation/web-api/concepts/rate-limits)
than development mode apps do.

### Quota Extension Request for New Potential Partners

Please note that as of May 15th 2025, Spotify only accepts applications only from organizations (not individuals). For more information on this update, read [here](/blog/2025-04-15-updating-the-criteria-for-web-api-extended-access).

Application must be sent through a company email **by using [this form](https://docs.google.com/forms/d/1O87xdPP1zWUDyHnduwbEFpcjA57JOaefCgBShKjAqlo)**. Check out the implementation requirements below to make sure your company is compatible before submitting your application.

Implementation requirements:

1. Established Business Entity (legally registered business or organisation)
2. Operating an active, and Launched Service
3. Maintaining a minimum of active users (at least 250k MAUs)
4. Being available in key Spotify markets
5. Commercial Viability
6. Adherence to Terms

### Moving from development mode into extended quota mode

If your Partner Application form is approved, you can ask Spotify to move your app from development mode into extended quota
mode. Spotify's app review team will take a look at your app and evaluate it
for compliance with our [Developer Policy](/policy).

1. Log in to the [Developer Dashboard](/dashboard)
2. Tap on the name of your app
3. Tap on the *Settings* button
4. Tap on the *Quota extension Request* tab
   ![Request Extension link](https://developer-assets.spotifycdn.com/images/documentation/web-api/request-a-quota-extension.png)
5. Tell us about your app by filling out the provided questionnaire (4 steps)
6. Tap Submit

When you have successfully submitted your app for review you should see the word 'Sent' in blue on your app detail page. The app review team will review the information that you have provided, test out your app and send you feedback by email, to the email address associated with your Spotify account. This review process can take up to six weeks.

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