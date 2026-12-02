> **2026-10 对齐说明（以 https://lrclib.net/docs 为准）**：下方是旧版文档的副本，以下几点已经过时：
>
> - 客户端**必须**通过 `User-Agent` 标识自己（应用名、版本、主页或邮箱）；可选的 `Lrclib-App-Id` 头目前不强制。lyric_vdb_builder 通过 `LRCLIB_USER_AGENT` / `LRCLIB_APP_ID` 配置。
> - 现在有限流：超限返回 `429`，服务器繁忙返回 `503 ServerOverloaded`，两者都带 `Retry-After`，客户端必须遵守。`429` 的响应体不一定是 JSON。
> - 批量请求应串行发送，每次间隔 200–500 ms。
> - 歌词记录新增 `hasWordSync`、`lyricsfile`（Lyricsfile YAML）字段；`/api/search` 最多返回 20 条，`q` 优先于结构化参数。
> - 新增 `/api/flag` 接口。

API Documentation
Welcome to the beta API documentation and specification of the LRCLIB's API! Although we intend to maintain backward compatibility, please be aware that there may be breaking changes in future updates. Since this document is still in its early stages, it may lack information or contain inaccuracies in certain sections.

This API has no rate limiting in place and is openly accessible to all users and applications. There is no need for an API key or any kind of registering!

While this is not mandatory, if you are developing an application to interact with LRCLIB, we encourage you to include the User-Agent header in your requests, specifying your application's name, version, and a link to its homepage or project page. For example: LRCGET v0.2.0 (https://github.com/tranxuanthang/lrcget).

Get lyrics with a track's signature
GET
/api/get
Attempt to find the best match of lyrics for the track. You must provide the exact signature of the track, including the track title, artist name, album name, and the track's duration in seconds.

Each time you request a new track's signature, this API will attempt to access external sources in case the lyrics are not found in the internal database. Therefore, the response time will vary significantly. If you prefer to avoid this behavior, please use the /api/get-cached API instead.

Note: The provided duration is crucial. LRCLIB will attempt to provide the lyrics only when the duration matches the record in LRCLIB's database, or at least with a difference of ±2 seconds in duration.

Query parameters
Field	Required	Type	Description
track_name	true	string	Title of the track
artist_name	true	string	Name of the artist
album_name	true	string	Name of the album
duration	true	number	Track's duration in seconds

Example request
GET /api/get?artist_name=Borislav+Slavov&track_name=I+Want+to+Live&album_name=Baldur%27s+Gate+3+(Original+Game+Soundtrack)&duration=233

Example response
200 OK:

{
  "id": 3396226,
  "trackName": "I Want to Live",
  "artistName": "Borislav Slavov",
  "albumName": "Baldur's Gate 3 (Original Game Soundtrack)",
  "duration": 233,
  "instrumental": false,
  "plainLyrics": "I feel your breath upon my neck\n...The clock won't stop and this is what we get\n",
  "syncedLyrics": "[00:17.12] I feel your breath upon my neck\n...[03:20.31] The clock won't stop and this is what we get\n[03:25.72] "
}

404 Not Found:

{
  "code": 404,
  "name": "TrackNotFound",
  "message": "Failed to find specified track"
}

Get lyrics with a track's signature (cached)
GET
/api/get-cached
This API is similar to /api/get, except that it will only look for lyrics from internal database, and will NOT attempt to access external sources.

Query parameters
Field	Required	Type	Description
track_name	true	string	Title of the track
artist_name	true	string	Name of the artist
album_name	true	string	Name of the album
duration	true	number	Track's duration in seconds

Example request
GET /api/get-cached?artist_name=Jeremy+Soule&track_name=Dragonborn&album_name=The+Elder+Scrolls+V:+Skyrim:+Original+Game+Soundtrack&duration=236

Example response
Please see the /api/get's example response.

Get lyrics by LRCLIB's ID
GET
/api/get/{id}
Get a lyrics record by an absolute ID. ID of a lyrics record can be retrieved from other APIs, such as /api/search API.

URL parameters
Field	Required	Type	Description
id	true	number	ID of the lyrics record

Example request
GET /api/get/3396226

Example response
Please see the /api/get's example response.

Search for lyrics records
GET
/api/search
Search for lyrics records using keywords. This API returns an array of lyrics records that match the specified search condition(s).

At least ONE of the two parameters, q OR track_name, must be present.

Note: This API currently returns a maximum of 20 results and does not support pagination. These limitations are subject to change in the future.

Query parameters
Field	Required	Type	Description
q	conditional	string	Search for keyword present in ANY fields (track's title, artist name or album name)
track_name	conditional	string	Search for keyword in track's title
artist_name	false	string	Search for keyword in track's artist name
album_name	false	string	Search for keyword in track's album name

Example request
Search for lyrics by using only q parameter:

GET /api/search?q=still+alive+portal

Search for lyrics by using multiple fields:

GET /api/search?track_name=22&artist_name=taylor+swift

Response
JSON array of the lyrics records with the following parameters: id, trackName, artistName, albumName, duration, instrumental, plainLyrics and syncedLyrics.

Publish a new lyrics
POST
/api/publish
Note: This API is experimental and subject to potential changes in the future.

Publish a new lyrics to LRCLIB database. This API can be called anonymously, and no registration is required.

If BOTH plain lyrics and synchronized lyrics are left empty, the track will be marked as instrumental.

All previous revisions of the lyrics will still be kept when publishing lyrics for a track that already has existing lyrics.

Obtaining the Publish Token
Every POST /api/publish request must include a fresh, valid Publish Token in the X-Publish-Token header. Each Publish Token can only be used once.

The Publish Token consists of two parts: a prefix and a nonce concatenated with a colon ({prefix}:{nonce}).

To obtain a prefix, you need to make a request to the POST /api/request-challenge API. This will provide you with a fresh prefix string and a target string.

To find a valid nonce, you must solve a proof-of-work cryptographic challenge using the provided prefix and target. For implementation examples, please refer to the source code of LRCGET.

Request header
Header name	Required	Description
X-Publish-Token	true	A Publish Token that can be retrieved via solving a cryptographic challenge

Request JSON body parameters
Field	Required	Type	Description
trackName	true	string	Title of the track
artistName	true	string	Track's artist name
albumName	true	string	Track's album name
duration	true	number	Track's duration
plainLyrics	true	string	Plain lyrics for the track
syncedLyrics	true	string	Synchronized lyrics for the track

Response
Success response: 201 Created

Failed response (incorrect Publish Token):

{
  "code": 400,
  "name": "IncorrectPublishTokenError",
  "message": "The provided publish token is incorrect"
}

Request a challenge
POST
/api/request-challenge
Note: This API is experimental and subject to potential changes in the future.

Generate a pair of prefix and target strings for the cryptographic challenge. Each challenge has an expiration time of 5 minutes.

The challenge's solution is a nonce, which can be used to create a Publish Token for submitting lyrics to LRCLIB.

Example response
{
  "prefix": "VXMwW2qPfW2gkCNSl1i708NJkDghtAyU",
  "target": "000000FF00000000000000000000000000000000000000000000000000000000"
}