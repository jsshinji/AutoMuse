# February 2026 Web API Dev Mode Changes - Migration Guide

This guide is here to help developers with existing apps migrate to the updated Web API following the [February 2026 announcement](/blog/2026-02-06-update-on-developer-access-and-platform-security). It covers what's changing, who is affected, and provides step-by-step migration paths for common use cases.

## Who is affected?

**Extended Quota Mode apps:** No migration required. Apps in extended quota mode are not affected by any of the changes described in this guide — all existing endpoints, fields, and behaviors remain unchanged. You can optionally adopt the new generic library endpoints (`PUT/DELETE /me/library`) but your existing integrations will remain fully functional.

**Development Mode apps:** This guide is for you. Read on for the full details of what's changing and how to update your app.

## Timeline

| Date | What happens |
| --- | --- |
| **February 11, 2026** | New Development Mode apps are created with new restrictions |
| **March 9, 2026** | Existing Development Mode apps are migrated to new restrictions |

## Account and App Limit Changes

### Premium Requirement

All Development Mode apps require the app owner to have an active Spotify Premium subscription. If the owner's Premium subscription lapses, the app will stop working. It will resume functioning once the owner resubscribes.

### App Limits

| Requirement | New apps |
| --- | --- |
| Client IDs per developer | 1 |
| Users per app | 5 |

**Existing apps are grandfathered:** If you already have multiple Client IDs or more than 5 users, you will retain them. These limits only restrict what you can create or add going forward.

---

## Endpoint Changes

### Library Management

The entity type specific save, remove, follow, and unfollow endpoints have been replaced with generic library endpoints that work with Spotify URIs.

#### Saving items and following

**Before:**

`1

PUT /me/tracks

2

PUT /me/albums

3

PUT /me/episodes

4

PUT /me/shows

5

PUT /me/audiobooks

6

PUT /me/following

7

PUT /playlists/{id}/followers`

**After:**

`1

PUT /me/library`

The new [`PUT /me/library`](/documentation/web-api/reference/save-library-items) endpoint accepts [Spotify URIs](/documentation/web-api/concepts/spotify-uris-ids) instead of IDs, allowing you to save or follow any supported content type in a single request. Appropriate scopes need to be passed depending on the entities being saved.

#### Removing items and unfollowing

**Before:**

`1

DELETE /me/tracks

2

DELETE /me/albums

3

DELETE /me/episodes

4

DELETE /me/shows

5

DELETE /me/audiobooks

6

DELETE /me/following

7

DELETE /playlists/{id}/followers`

**After:**

`1

DELETE /me/library`

Like the save endpoint, [`DELETE /me/library`](/documentation/web-api/reference/remove-library-items) accepts [Spotify URIs](/documentation/web-api/concepts/spotify-uris-ids) instead of IDs.

#### Checking if items are saved

The individual "contains" endpoints have been replaced with a single generic endpoint.

**Before:**

`1

GET /me/tracks/contains

2

GET /me/albums/contains

3

GET /me/episodes/contains

4

GET /me/shows/contains

5

GET /me/audiobooks/contains

6

GET /me/following/contains

7

GET /playlists/{id}/followers/contains`

**After:**

`1

GET /me/library/contains`

The new [`GET /me/library/contains`](/documentation/web-api/reference/check-library-contains) endpoint accepts [Spotify URIs](/documentation/web-api/concepts/spotify-uris-ids) instead of IDs.

---

### Playlist Endpoint Renames

The playlist track management endpoints have been renamed from `/tracks` to `/items`:

| Removed endpoint | Replacement | Comment |
| --- | --- | --- |
| `POST /playlists/{id}/tracks` | [`POST /playlists/{id}/items`](/documentation/web-api/reference/add-items-to-playlist) |  |
| `GET /playlists/{id}/tracks` | [`GET /playlists/{id}/items`](/documentation/web-api/reference/get-playlists-items) | Only available for playlists the user owns or collaborates on. Fields have been renamed in the response, see [Playlist field changes](/documentation/web-api/tutorials/february-2026-migration-guide#playlist) for response changes. |
| `DELETE /playlists/{id}/tracks` | [`DELETE /playlists/{id}/items`](/documentation/web-api/reference/remove-items-playlist) | Parameter `tracks` renamed to `items` |
| `PUT /playlists/{playlist_id}/tracks` | [`PUT /playlists/{id}/items`](/documentation/web-api/reference/reorder-or-replace-playlists-items) |  |

---

### Batch/Bulk Fetch Endpoints (Removed)

The following batch endpoints are no longer available. Fetch items individually instead.

| Removed endpoint | Replacement |
| --- | --- |
| `GET /tracks` | [`GET /tracks/{id}`](/documentation/web-api/reference/get-track) (one request per track) |
| `GET /albums` | [`GET /albums/{id}`](/documentation/web-api/reference/get-an-album) |
| `GET /artists` | [`GET /artists/{id}`](/documentation/web-api/reference/get-an-artist) |
| `GET /episodes` | [`GET /episodes/{id}`](/documentation/web-api/reference/get-an-episode) |
| `GET /shows` | [`GET /shows/{id}`](/documentation/web-api/reference/get-a-show) |
| `GET /audiobooks` | [`GET /audiobooks/{id}`](/documentation/web-api/reference/get-an-audiobook) |
| `GET /chapters` | [`GET /chapters/{id}`](/documentation/web-api/reference/get-a-chapter) |

**Migration example:**

`` 1

// Before: Batch fetch

2

const response = await fetch('/v1/tracks?ids=id1,id2,id3');

3

const { tracks } = await response.json();

45

// After: Individual fetches

6

const trackIds = ['id1', 'id2', 'id3'];

7

const tracks = await Promise.all(

8

trackIds.map(id =>

9

fetch(`/v1/tracks/${id}`).then(r => r.json())

10

)

11

); ``

### Browse and Artist Endpoints (Removed)

| Removed endpoint | Description |
| --- | --- |
| `GET /browse/new-releases` | New album releases |
| `GET /browse/categories` | Browse categories list |
| `GET /browse/categories/{id}` | Single category details |
| `GET /artists/{id}/top-tracks` | Artist's top tracks by country |

---

### Other User Data (Removed)

| Removed endpoint | Replacement |
| --- | --- |
| `GET /users/{id}` | No replacement - use [`GET /me`](/documentation/web-api/reference/get-current-users-profile) for current user |
| `GET /users/{id}/playlists` | No replacement - use [`GET /me/playlists`](/documentation/web-api/reference/get-a-list-of-current-users-playlists) for current user |
| `POST /users/{user_id}/playlists` | [`POST /me/playlists`](/documentation/web-api/reference/create-playlist) |
| `GET /markets` | No replacement |

---

### Search Endpoint

The [`GET /search`](/documentation/web-api/reference/search) endpoint's `limit` parameter has been updated:

| Parameter | Before | After |
| --- | --- | --- |
| `limit` maximum | 50 | 10 |
| `limit` default | 20 | 5 |

If your app relies on fetching more than 10 results per search request, you will need to paginate through results using the `offset` parameter.

---

## Field Changes by Content Type

The following field changes apply across all endpoints that return these content types.

### Removed fields

The following fields have been removed from response objects. Update your code to handle their absence gracefully.

#### Track

`available_markets`, ~~`external_ids`~~ *(reverted — see [March 2026 changelog](/documentation/web-api/references/changes/march-2026))*, `linked_from`, `popularity`

#### Album

`album_group`, `available_markets`, ~~`external_ids`~~ *(reverted — see [March 2026 changelog](/documentation/web-api/references/changes/march-2026))*, `label`, `popularity`

#### Artist

`followers`, `popularity`

#### User (from `GET /me`)

`country`, `email`, `explicit_content`, `followers`, `product`

#### Show

`available_markets`, `publisher`

#### Audiobook / Chapter

`available_markets`, `publisher` (audiobook only)

### Renamed fields

#### Playlist

The `tracks` field has been renamed:

| Before | After |
| --- | --- |
| `tracks` | `items` |
| `tracks.tracks` | `items.items` |
| `tracks.tracks.track` | `items.items.item` |

**Important:** Playlist contents (`items`) are only returned for playlists the user owns or collaborates on. For other playlists, only metadata is returned and the `items` field will be absent from the response.

---

## Migration Checklist

Use this checklist to ensure your app is ready:

* [ ]  **Account:** Ensure the app owner has Spotify Premium
* [ ]  **Library endpoints:** Replace content-specific save/remove/follow/unfollow calls with `PUT/DELETE /me/library`
* [ ]  **Contains checks:** Replace content-specific "contains" calls with `GET /me/library/contains`
* [ ]  **Batch fetches:** Replace batch endpoints with individual fetch calls
* [ ]  **Browse and artist endpoints:** Remove features using browse categories, new releases, or artist top tracks
* [ ]  **Other users:** Remove features that fetch other users' profiles or playlists
* [ ]  **Playlist endpoints:** Update `/playlists/{id}/tracks` calls to `/playlists/{id}/items`
* [ ]  **Playlist handling:** Update code for the `tracks` → `items` field rename
* [ ]  **Removed fields:** Handle missing fields gracefully (check for undefined/null)
* [ ]  **Search pagination:** Update search requests to handle the reduced `limit` maximum (10) and paginate if needed
* [ ]  **Global recommendation:** Limit API calls to avoid hitting rate limits

---

## Common Migration Patterns

### Pattern 1: Updating library save calls

`1

// Before

2

await spotify.put('/me/tracks', { ids: ['trackId1', 'trackId2'] });

3

await spotify.put('/me/albums', { ids: ['albumId1'] });

4

await spotify.put('/me/following', { ids: ['artistId1'], type: 'artist' });

56

// After — all entity types in a single call

7

await spotify.put('/me/library', {

8

uris: [

9

'spotify:track:trackId1',

10

'spotify:track:trackId2',

11

'spotify:album:albumId1',

12

'spotify:artist:artistId1'

13

]

14

});`

### Pattern 2: Handling missing popularity field

`1

// Before

2

const sortedTracks = tracks.sort((a, b) => b.popularity - a.popularity);

34

// After - popularity is no longer available

5

// Consider alternative sorting criteria or remove this feature

6

const sortedTracks = tracks.sort((a, b) =>

7

a.name.localeCompare(b.name)

8

);`

### Pattern 3: Handling playlist field rename

`1

// Before

2

const trackCount = playlist.tracks.total;

3

const firstTrack = playlist.tracks.items[0].track;

45

// After

6

const trackCount = playlist.items?.total ?? 0;

7

const firstTrack = playlist.items?.items?.[0]?.item;

89

// Note: items may be undefined for playlists you don't own

10

if (!playlist.items) {

11

console.log('Track details not available for this playlist');

12

}`

---

## Need Help?

* [Full list of available endpoints](/documentation/web-api/references/changes/february-2026#endpoints-still-available)
* [Developer Community forum](https://community.spotify.com/t5/Community-Prep/February-2026-Spotify-for-Developers-update-thread/m-p/7330564)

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