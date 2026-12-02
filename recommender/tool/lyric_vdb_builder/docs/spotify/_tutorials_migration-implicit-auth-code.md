# Migrate from Implicit Grant Flow to Authorization Code with PKCE

Since we are deprecating the Implicit Grant Flow, you should migrate your application to use the Authorization Code with PKCE flow.
This guide will help you migrate complete the migration for a Web Application.

## Prerequisites

This guide assumes that:

* You have read the [authorization guide](/documentation/web-api/concepts/authorization).
* You have created an app following the [app guide](/documentation/web-api/concepts/apps).
* You have read the [Authorization Code with PKCE](/documentation/web-api/tutorials/code-pkce-flow) guide.

## Migrate from Implicit Grant Flow to Authorization Code with PKCE

### Step 1: Update your app to use Authorization Code with PKCE

The first step of this migration is to find the code that calls the `/authorize` endpoint with the `token` response type.
You should replace the `token` response type with `code` and add the `code_challenge` and `code_challenge_method` parameters.

For instance, let's say you have the following code:

`1

var client_id = 'CLIENT_ID';

2

var redirect_uri = 'http://127.0.0.1:8888/callback';

34

var state = generateRandomString(16);

56

localStorage.setItem(stateKey, state);

7

var scope = 'user-read-private user-read-email';

89

var url = 'https://accounts.spotify.com/authorize';

10

url += '?response_type=token';

11

url += '&client_id=' + encodeURIComponent(client_id);

12

url += '&scope=' + encodeURIComponent(scope);

13

url += '&redirect_uri=' + encodeURIComponent(redirect_uri);

14

url += '&state=' + encodeURIComponent(state);`

you need to update it to:

`1

const clientId = 'YOUR_CLIENT_ID';

2

const redirectUri = 'http://127.0.0.1:8080';

34

const scope = 'user-read-private user-read-email';

5

const authUrl = new URL("https://accounts.spotify.com/authorize")

67

// generated in the previous step

8

window.localStorage.setItem('code_verifier', codeVerifier);

910

const params = {

11

response_type: 'code',

12

client_id: clientId,

13

scope,

14

code_challenge_method: 'S256',

15

code_challenge: codeChallenge,

16

redirect_uri: redirectUri

17

}

1819

authUrl.search = new URLSearchParams(params).toString();

20

window.location.href = authUrl.toString();`

As you can see there is quite a difference between the two code snippets.
The new code snippet generates a PKCE code challenge and redirects to the Spotify authorization server login page by updating the `window.location` object value.
If you are not familiar with PKCE, you can read more about it in the [Authorization Code with PKCE](/documentation/web-api/tutorials/code-pkce-flow) guide.

### Step 2: Handle the authorization code

After the user grants permissions to your application, the Spotify authorization server will redirect the user back to the URL specified in the `redirect_uri` field.
This is similar to the Implicit Grant Flow, but the response will contain an `authorization code` instead of an `access token`.

Now you need to exchange the `authorization code` for an `access token`.
To do this, you need to parse the URL to retrieve the `code` parameter:

`1

const urlParams = new URLSearchParams(window.location.search);

2

let code = urlParams.get('code');`

The `code` will be necessary to request the access token in the next step.

### Step 3: Request the access token (and refresh token)

The last step is to request the access token using the `authorization code` you received in the previous step.
You can follow the steps in the [Authorization Code with PKCE](/documentation/web-api/tutorials/code-pkce-flow) guide to request the access token.

Bear in mind that the `access token` you receive will have a refresh token.
This means that if the `access token` expires, you can use the `refresh token` to get a new `access token` without doing the whole authorization process again.
If you want to know more about refresh tokens, you can read the [refresh token guide](/documentation/web-api/tutorials/refreshing-tokens).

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