# Scopes

Scopes provide Spotify users using third-party apps the confidence that only
the information they choose to share will be shared, and nothing more.

## Pre-requisites

Scopes are needed when implementing some of the authorization grant types. Make
sure you have read the
[Authorization](/documentation/web-api/concepts/authorization) guide to
understand the basics.

## List of Scopes

* Images
  + [ugc-image-upload](/documentation/web-api/concepts/scopes#ugc-image-upload)
* Spotify Connect
  + [user-read-playback-state](/documentation/web-api/concepts/scopes#user-read-playback-state)
  + [user-modify-playback-state](/documentation/web-api/concepts/scopes#user-modify-playback-state)
  + [user-read-currently-playing](/documentation/web-api/concepts/scopes#user-read-currently-playing)
* Playback
  + [app-remote-control](/documentation/web-api/concepts/scopes#app-remote-control)
  + [streaming](/documentation/web-api/concepts/scopes#streaming)
* Playlists
  + [playlist-read-private](/documentation/web-api/concepts/scopes#playlist-read-private)
  + [playlist-read-collaborative](/documentation/web-api/concepts/scopes#playlist-read-collaborative)
  + [playlist-modify-private](/documentation/web-api/concepts/scopes#playlist-modify-private)
  + [playlist-modify-public](/documentation/web-api/concepts/scopes#playlist-modify-public)
* Follow
  + [user-follow-modify](/documentation/web-api/concepts/scopes#user-follow-modify)
  + [user-follow-read](/documentation/web-api/concepts/scopes#user-follow-read)
* Listening History
  + [user-read-playback-position](/documentation/web-api/concepts/scopes#user-read-playback-position)
  + [user-top-read](/documentation/web-api/concepts/scopes#user-top-read)
  + [user-read-recently-played](/documentation/web-api/concepts/scopes#user-read-recently-played)
* Library
  + [user-library-modify](/documentation/web-api/concepts/scopes#user-library-modify)
  + [user-library-read](/documentation/web-api/concepts/scopes#user-library-read)
* Users
  + [user-read-email](/documentation/web-api/concepts/scopes#user-read-email)
  + [user-read-private](/documentation/web-api/concepts/scopes#user-read-private)
  + [user-personalized](/documentation/web-api/concepts/scopes#user-personalized)
* Open Access
  + [user-soa-link](/documentation/web-api/concepts/scopes#user-soa-link)
  + [user-soa-unlink](/documentation/web-api/concepts/scopes#user-soa-unlink)
  + [soa-manage-entitlements](/documentation/web-api/concepts/scopes#soa-manage-entitlements)
  + [soa-manage-partner](/documentation/web-api/concepts/scopes#soa-manage-partner)
  + [soa-create-partner](/documentation/web-api/concepts/scopes#soa-create-partner)

### `ugc-image-upload`

|  |  |
| --- | --- |
| **Description** | Write access to user-provided images. |
| **Visible to users** | Upload images to Spotify on your behalf. |

**Endpoints that require the `ugc-image-upload` scope**

* [Add Custom Playlist Cover Image](/documentation/web-api/reference/upload-custom-playlist-cover)

### `user-read-playback-state`

|  |  |
| --- | --- |
| **Description** | Read access to a user’s player state. |
| **Visible to users** | Read your currently playing content and Spotify Connect devices information. |

**Endpoints that require the `user-read-playback-state` scope**

* [Get a User's Available Devices](/documentation/web-api/reference/get-a-users-available-devices)
* [Get Information About The User's Current Playback](/documentation/web-api/reference/get-information-about-the-users-current-playback)
* [Get the User's Currently Playing Track](/documentation/web-api/reference/get-recently-played)

### `user-modify-playback-state`

|  |  |
| --- | --- |
| **Description** | Write access to a user’s playback state |
| **Visible to users** | Control playback on your Spotify clients and Spotify Connect devices. |

**Endpoints that require the `user-modify-playback-state` scope**

* [Pause a User's Playback](/documentation/web-api/reference/pause-a-users-playback)
* [Seek To Position In Currently Playing Track](/documentation/web-api/reference/seek-to-position-in-currently-playing-track)
* [Set Repeat Mode On User’s Playback](/documentation/web-api/reference/set-repeat-mode-on-users-playback)
* [Set Volume For User's Playback](/documentation/web-api/reference/set-volume-for-users-playback)
* [Skip User’s Playback To Next Track](/documentation/web-api/reference/skip-users-playback-to-next-track)
* [Skip User’s Playback To Previous Track](/documentation/web-api/reference/skip-users-playback-to-previous-track)
* [Start/Resume a User's Playback](/documentation/web-api/reference/start-a-users-playback)
* [Toggle Shuffle For User’s Playback](/documentation/web-api/reference/toggle-shuffle-for-users-playback)
* [Transfer a User's Playback](/documentation/web-api/reference/transfer-a-users-playback)
* [Add An Item To The End Of User's Current Playback Queue](/documentation/web-api/reference/seek-to-position-in-currently-playing-track)

### `user-read-currently-playing`

|  |  |
| --- | --- |
| **Description** | Read access to a user’s currently playing content. |
| **Visible to users** | Read your currently playing content. |

**Endpoints that require the `user-read-currently-playing` scope**

* [Get the User's Currently Playing Track](/documentation/web-api/reference/get-recently-played)
* [Get the User's Queue](/documentation/web-api/reference/get-queue)

### `app-remote-control`

|  |  |
| --- | --- |
| **Description** | Remote control playback of Spotify. This scope is currently available to Spotify iOS and Android SDKs. |
| **Visible to users** | Communicate with the Spotify app on your device. |

**Endpoints that require the `app-remote-control` scope**

* [iOS SDK](/documentation/ios)
* [Android SDK](/documentation/android)

### `streaming`

|  |  |
| --- | --- |
| **Description** | Control playback of a Spotify track. This scope is currently available to the Web Playback SDK. The user must have a Spotify Premium account. |
| **Visible to users** | Play content and control playback on your other devices. |

**Endpoints that require the `streaming` scope**

* [Web Playback SDK](/documentation/web-playback-sdk)

### `playlist-read-private`

|  |  |
| --- | --- |
| **Description** | Read access to user's private playlists. |
| **Visible to users** | Access your private playlists. |

**Endpoints that require the `playlist-read-private` scope**

* [Check if Users Follow a Playlist](/documentation/web-api/reference/check-if-user-follows-playlist)
* [Get a List of Current User's Playlists](/documentation/web-api/reference/get-a-list-of-current-users-playlists)
* [Get a List of a User's Playlists](/documentation/web-api/reference/get-list-users-playlists)

### `playlist-read-collaborative`

|  |  |
| --- | --- |
| **Description** | Include collaborative playlists when requesting a user's playlists. |
| **Visible to users** | Access your collaborative playlists. |

**Endpoints that require the `playlist-read-collaborative` scope**

* [Get a List of Current User's Playlists](/documentation/web-api/reference/get-a-list-of-current-users-playlists)
* [Get a List of a User's Playlists](/documentation/web-api/reference/get-list-users-playlists)

### `playlist-modify-private`

|  |  |
| --- | --- |
| **Description** | Write access to a user's private playlists. |
| **Visible to users** | Manage your private playlists. |

**Endpoints that require the `playlist-modify-private` scope**

* [Follow a Playlist](/documentation/web-api/reference/follow-playlist)
* [Unfollow a Playlist](/documentation/web-api/reference/unfollow-playlist)
* [Add Items to a Playlist](/documentation/web-api/reference/add-items-to-playlist)
* [Change a Playlist's Details](/documentation/web-api/reference/change-playlist-details)
* [Create a Playlist](/documentation/web-api/reference/create-playlist)
* [Remove Items from a Playlist](/documentation/web-api/reference/remove-items-playlist)
* [Reorder a Playlist's Items](/documentation/web-api/reference/reorder-or-replace-playlists-items)
* [Replace a Playlist's Items](/documentation/web-api/reference/reorder-or-replace-playlists-items)
* [Upload a Custom Playlist Cover Image](/documentation/web-api/reference/upload-custom-playlist-cover)

### playlist-modify-public

|  |  |
| --- | --- |
| **Description** | Write access to a user's public playlists. |
| **Visible to users** | Manage your public playlists. |

**Endpoints that require the `playlist-modify-public` scope**

* [Follow a Playlist](/documentation/web-api/reference/follow-playlist)
* [Unfollow a Playlist](/documentation/web-api/reference/unfollow-playlist)
* [Add Items to a Playlist](/documentation/web-api/reference/add-items-to-playlist)
* [Change a Playlist's Details](/documentation/web-api/reference/change-playlist-details)
* [Create a Playlist](/documentation/web-api/reference/create-playlist)
* [Remove Items from a Playlist](/documentation/web-api/reference/remove-items-playlist)
* [Reorder a Playlist's Items](/documentation/web-api/reference/reorder-or-replace-playlists-items)
* [Replace a Playlist's Items](/documentation/web-api/reference/reorder-or-replace-playlists-items)
* [Upload a Custom Playlist Cover Image](/documentation/web-api/reference/upload-custom-playlist-cover)

### `user-follow-modify`

|  |  |
| --- | --- |
| **Description** | Write/delete access to the list of artists and other users that the user follows. |
| **Visible to users** | Manage who you are following. |

**Endpoints that require the `user-follow-modify` scope**

* [Follow Artists or Users](/documentation/web-api/reference/follow-artists-users)
* [Unfollow Artists or Users](/documentation/web-api/reference/unfollow-artists-users)

### `user-follow-read`

|  |  |
| --- | --- |
| **Description** | Read access to the list of artists and other users that the user follows. |
| **Visible to users** | Access your followers and who you are following. |

**Endpoints that require the `user-follow-read` scope**

* [Check if Current User Follows Artists or Users](/documentation/web-api/reference/check-current-user-follows)
* [Get User's Followed Artists](/documentation/web-api/reference/get-followed)

### `user-read-playback-position`

|  |  |
| --- | --- |
| **Description** | Read access to a user’s playback position in a content. |
| **Visible to users** | Read your position in content you have played. |

**Endpoints that require the `user-read-playback-position` scope**

* [Get an Episodes](/documentation/web-api/reference/get-an-episode)
* [Get Several Episodes](/documentation/web-api/reference/get-multiple-episodes)
* [Get a Show](/documentation/web-api/reference/get-a-show)
* [Get Several Shows](/documentation/web-api/reference/get-multiple-shows)
* [Get a Show's Episodes](/documentation/web-api/reference/get-a-shows-episodes)

### `user-top-read`

|  |  |
| --- | --- |
| **Description** | Read access to a user's top artists and tracks. |
| **Visible to users** | Read your top artists and content. |

**Endpoints that require the `user-top-read` scope**

* [Get a User's Top Artists and Tracks](/documentation/web-api/reference/get-users-top-artists-and-tracks)

### `user-read-recently-played`

|  |  |
| --- | --- |
| **Description** | Read access to a user’s recently played tracks. |
| **Visible to users** | Access your recently played items. |

**Endpoints that require the `user-read-recently-played` scope**

* [Get Current User's Recently Played Tracks](/documentation/web-api/reference/get-the-users-currently-playing-track)

### `user-library-modify`

|  |  |
| --- | --- |
| **Description** | Write/delete access to a user's "Your Music" library. |
| **Visible to users** | Manage your saved content. |

**Endpoints that require the `user-library-modify` scope**

* [Remove Albums for Current User](/documentation/web-api/reference/remove-albums-user)
* [Remove User's Saved Tracks](/documentation/web-api/reference/remove-tracks-user)
* [Remove User's Saved Episodes](/documentation/web-api/reference/remove-episodes-user)
* [Save Albums for Current User](/documentation/web-api/reference/save-albums-user)
* [Save Tracks for User](/documentation/web-api/reference/save-tracks-user)
* [Save Episodes for User](/documentation/web-api/reference/save-episodes-user)

### `user-library-read`

|  |  |
| --- | --- |
| **Description** | Read access to a user's library. |
| **Visible to users** | Access your saved content. |

**Endpoints that require the `user-library-read` scope**

* [Check User's Saved Albums](/documentation/web-api/reference/check-users-saved-albums)
* [Check User's Saved Tracks](/documentation/web-api/reference/check-users-saved-tracks)
* [Get Current User's Saved Albums](/documentation/web-api/reference/get-users-saved-albums)
* [Get a User's Saved Tracks](/documentation/web-api/reference/get-users-saved-tracks)
* [Check User's Saved Episodes](/documentation/web-api/reference/check-users-saved-episodes)
* [Get User's Saved Episodes](/documentation/web-api/reference/get-users-saved-episodes)

### `user-read-email`

|  |  |
| --- | --- |
| **Description** | Read access to user’s email address. |
| **Visible to users** | Get your real email address. |

**Endpoints that require the `user-read-email` scope**

* [Get Current User's Profile](/documentation/web-api/reference/get-current-users-profile)

### `user-read-private`

|  |  |
| --- | --- |
| **Description** | Read access to user’s subscription details (type of user account). |
| **Visible to users** | Access your subscription details. |

**Endpoints that require the `user-read-private` scope**

* [Search for an Item](/documentation/web-api/reference/search)
* [Get Current User's Profile](/documentation/web-api/reference/get-current-users-profile)

### `user-personalized`

|  |  |
| --- | --- |
| **Description** | Get personalized content for the user. |

### `user-soa-link`

|  |  |
| --- | --- |
| **Description** | Link a partner user account to a Spotify user account |

**Endpoints that require the `user-soa-link` scope**

* [Register new user](/documentation/open-access/reference/register-user)

### `user-soa-unlink`

|  |  |
| --- | --- |
| **Description** | Unlink a partner user account from a Spotify account |

**Endpoints that require the `user-soa-unlink` scope**

* [Unlink user](/documentation/open-access/reference/unlink-user)

### `soa-manage-entitlements`

|  |  |
| --- | --- |
| **Description** | Modify entitlements for linked users |

**Endpoints that require the `soa-manage-entitlements` scope**

* [Add user entitlements](/documentation/open-access/reference/add-entitlements)
* [Get user entitlements](/documentation/open-access/reference/get-entitlements)
* [Removes user entitlements](/documentation/open-access/reference/delete-entitlements)
* [Replace user entitlements](/documentation/open-access/reference/replace-entitlements)

### `soa-manage-partner`

|  |  |
| --- | --- |
| **Description** | Update partner information |

**Endpoints that require the `soa-manage-partner` scope**

* [Set partner logo](/documentation/documentation/open-access/reference/upload-logo)

### `soa-create-partner`

|  |  |
| --- | --- |
| **Description** | Create new partners, platform partners only |

**Endpoints that require the `soa-create-partner` scope**

* [Create new partner](/documentation/documentation/open-access/reference/create-partner)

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