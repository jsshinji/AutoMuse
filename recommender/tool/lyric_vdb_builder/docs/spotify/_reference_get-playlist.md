# Get Playlist

OAuth 2.0

Get a playlist owned by a Spotify user.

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
* Spotify content may not be used to train machine learning or AI model

  Please note that you can not use the Spotify Platform or any Spotify Content to train a machine learning or AI model or otherwise ingesting Spotify Content into a machine learning or AI model.

  [More information](/terms#section-iv-restrictions:~:text=Misuse%20of%20the,or%20AI%20model%3B)

## Request

GET/playlists/{playlist\_id}

* playlist\_idstring

  Required

  The [Spotify ID](/documentation/web-api/concepts/spotify-uris-ids) of the playlist.

  Example: `3cEYpjA9oz9GiPac4AsH4n`
* marketstring

  An [ISO 3166-1 alpha-2 country code](https://en.wikipedia.org/wiki/ISO_3166-1_alpha-2).
  If a country code is specified, only content that is available in that market will be returned.
  If a valid user access token is specified in the request header, the country associated with
  the user account will take priority over this parameter.
  ***Note**: If neither market or user country are provided, the content is considered unavailable for the client.*
  Users can view the country that is associated with their account in the [account settings](https://www.spotify.com/account/overview/).

  Example: `market=ES`
* fieldsstring

  Filters for the query: a comma-separated list of the
  fields to return. If omitted, all fields are returned. For example, to get
  just the playlist''s description and URI: `fields=description,uri`. A dot
  separator can be used to specify non-reoccurring fields, while parentheses
  can be used to specify reoccurring fields within objects. For example, to
  get just the added date and user ID of the adder: `fields=tracks.items(added_at,added_by.id)`.
  Use multiple parentheses to drill down into nested objects, for example: `fields=tracks.items(track(name,href,album(name,href)))`.
  Fields can be excluded by prefixing them with an exclamation mark, for example:
  `fields=tracks.items(track(name,href,album(!name,href)))`

  Example: `fields=items(added_by.id,track(name,href,album(name,href)))`
* additional\_typesstring

  A comma-separated list of item types that your client supports besides the default `track` type. Valid types are: `track` and `episode`.
  ***Note**: This parameter was introduced to allow existing clients to maintain their current behaviour and might be deprecated in the future.*
  In addition to providing this parameter, make sure that your client properly handles cases of new types in the future by checking against the `type` field of each object.

## Response

* 200
* 401
* 403
* 429

A playlist

* collaborativeboolean

  `true` if the owner allows other users to modify the playlist.
* descriptionstring

  Nullable

  The playlist description. *Only returned for modified, verified playlists, otherwise* `null`.
* external\_urlsobject

  Known external URLs for this playlist.

  + spotifystring

    The [Spotify URL](/documentation/web-api/concepts/spotify-uris-ids) for the object.
* hrefstring

  A link to the Web API endpoint providing full details of the playlist.
* idstring

  The [Spotify ID](/documentation/web-api/concepts/spotify-uris-ids) for the playlist.
* imagesarray of ImageObject

  Images for the playlist. The array may be empty or contain up to three images. The images are returned by size in descending order. See [Working with Playlists](/documentation/web-api/concepts/playlists). ***Note**: If returned, the source URL for the image (`url`) is temporary and will expire in less than a day.*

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
* namestring

  The name of the playlist.
* ownerobject

  The user who owns the playlist

  + external\_urlsobject

    Known public external URLs for this user.

    - spotifystring

      The [Spotify URL](/documentation/web-api/concepts/spotify-uris-ids) for the object.
  + hrefstring

    A link to the Web API endpoint for this user.
  + idstring

    The [Spotify user ID](/documentation/web-api/concepts/spotify-uris-ids) for this user.
  + typestring

    The object type.

    Allowed values: `"user"`
  + uristring

    The [Spotify URI](/documentation/web-api/concepts/spotify-uris-ids) for this user.
  + display\_namestring

    Nullable

    The name displayed on the user's profile. `null` if not available.
* publicboolean

  The playlist's public/private status (if it is added to the user's profile): `true` the playlist is public, `false` the playlist is private, `null` the playlist status is not relevant. For more about public/private status, see [Working with Playlists](/documentation/web-api/concepts/playlists)
* snapshot\_idstring

  The version identifier for the current playlist. Can be supplied in other requests to target a specific playlist version
* itemsobject

  The items of the playlist. ***Note**: This field is only available for playlists owned by the current user or playlists the user is a collaborator of.*

  + hrefstring

    Required

    A link to the Web API endpoint returning the full result of the request

    Example: `"https://api.spotify.com/v1/me/shows?offset=0&limit=20"`
  + limitinteger

    Required

    The maximum number of items in the response (as set in the query or by default).

    Example: `20`
  + nextstring

    Required

    Nullable

    URL to the next page of items. ( `null` if none)

    Example: `"https://api.spotify.com/v1/me/shows?offset=1&limit=1"`
  + offsetinteger

    Required

    The offset of the items returned (as set in the query or by default)

    Example: `0`
  + previousstring

    Required

    Nullable

    URL to the previous page of items. ( `null` if none)

    Example: `"https://api.spotify.com/v1/me/shows?offset=1&limit=1"`
  + totalinteger

    Required

    The total number of items available to return.

    Example: `4`
  + itemsarray of PlaylistTrackObject

    Required

    - added\_atstring [date-time]

      The date and time the track or episode was added. ***Note**: some very old playlists may return `null` in this field.*
    - added\_byobject

      The Spotify user who added the track or episode. ***Note**: some very old playlists may return `null` in this field.*

      * external\_urlsobject

        Known public external URLs for this user.

        + spotifystring

          The [Spotify URL](/documentation/web-api/concepts/spotify-uris-ids) for the object.
      * hrefstring

        A link to the Web API endpoint for this user.
      * idstring

        The [Spotify user ID](/documentation/web-api/concepts/spotify-uris-ids) for this user.
      * typestring

        The object type.

        Allowed values: `"user"`
      * uristring

        The [Spotify URI](/documentation/web-api/concepts/spotify-uris-ids) for this user.
    - is\_localboolean

      Whether this track or episode is a [local file](/documentation/web-api/concepts/playlists#local-files) or not.
    - itemoneOf

      Information about the track or episode.

      Will be one of the following:

      * TrackObjectobject

        + albumobject

          The album on which the track appears. The album object includes a link in `href` to full information about the album.

          - album\_typestring

            Required

            The type of the album.

            Allowed values: `"album"`, `"single"`, `"compilation"`Example: `"compilation"`
          - total\_tracksinteger

            Required

            The number of tracks in the album.

            Example: `9`
          - available\_marketsarray of strings

            Required

            Deprecated

            The markets in which the album is available: [ISO 3166-1 alpha-2 country codes](http://en.wikipedia.org/wiki/ISO_3166-1_alpha-2). ***NOTE**: an album is considered available in a market when at least 1 of its tracks is available in that market.*

            Example: `["CA","BR","IT"]`
          - external\_urlsobject

            Required

            Known external URLs for this album.

            * spotifystring

              The [Spotify URL](/documentation/web-api/concepts/spotify-uris-ids) for the object.
          - hrefstring

            Required

            A link to the Web API endpoint providing full details of the album.
          - idstring

            Required

            The [Spotify ID](/documentation/web-api/concepts/spotify-uris-ids) for the album.

            Example: `"2up3OPMp9Tb4dAKM2erWXQ"`
          - imagesarray of ImageObject

            Required

            The cover art for the album in various sizes, widest first.

            * urlstring

              Required

              The source URL of the image.

              Example: `"https://i.scdn.co/image/ab67616d00001e02ff9ca10b55ce82ae553c8228"`
            * heightinteger

              Required

              Nullable

              The image height in pixels.

              Example: `300`
            * widthinteger

              Required

              Nullable

              The image width in pixels.

              Example: `300`
          - namestring

            Required

            The name of the album. In case of an album takedown, the value may be an empty string.
          - release\_datestring

            Required

            The date the album was first released.

            Example: `"1981-12"`
          - release\_date\_precisionstring

            Required

            The precision with which `release_date` value is known.

            Allowed values: `"year"`, `"month"`, `"day"`Example: `"year"`
          - restrictionsobject

            Included in the response when a content restriction is applied.

            * reasonstring

              The reason for the restriction. Albums may be restricted if the content is not available in a given market, to the user's subscription type, or when the user's account is set to not play explicit content.
              Additional reasons may be added in the future.

              Allowed values: `"market"`, `"product"`, `"explicit"`
          - typestring

            Required

            The object type.

            Allowed values: `"album"`
          - uristring

            Required

            The [Spotify URI](/documentation/web-api/concepts/spotify-uris-ids) for the album.

            Example: `"spotify:album:2up3OPMp9Tb4dAKM2erWXQ"`
          - artistsarray of SimplifiedArtistObject

            Required

            The artists of the album. Each artist object includes a link in `href` to more detailed information about the artist.

            * external\_urlsobject

              Known external URLs for this artist.

              + spotifystring

                The [Spotify URL](/documentation/web-api/concepts/spotify-uris-ids) for the object.
            * hrefstring

              A link to the Web API endpoint providing full details of the artist.
            * idstring

              The [Spotify ID](/documentation/web-api/concepts/spotify-uris-ids) for the artist.
            * namestring

              The name of the artist.
            * typestring

              The object type.

              Allowed values: `"artist"`
            * uristring

              The [Spotify URI](/documentation/web-api/concepts/spotify-uris-ids) for the artist.
        + artistsarray of SimplifiedArtistObject

          The artists who performed the track. Each artist object includes a link in `href` to more detailed information about the artist.

          - external\_urlsobject

            Known external URLs for this artist.

            * spotifystring

              The [Spotify URL](/documentation/web-api/concepts/spotify-uris-ids) for the object.
          - hrefstring

            A link to the Web API endpoint providing full details of the artist.
          - idstring

            The [Spotify ID](/documentation/web-api/concepts/spotify-uris-ids) for the artist.
          - namestring

            The name of the artist.
          - typestring

            The object type.

            Allowed values: `"artist"`
          - uristring

            The [Spotify URI](/documentation/web-api/concepts/spotify-uris-ids) for the artist.
        + available\_marketsarray of strings

          Deprecated

          A list of the countries in which the track can be played, identified by their [ISO 3166-1 alpha-2](http://en.wikipedia.org/wiki/ISO_3166-1_alpha-2) code.
        + disc\_numberinteger

          The disc number (usually `1` unless the album consists of more than one disc).
        + duration\_msinteger

          The track length in milliseconds.
        + explicitboolean

          Whether or not the track has explicit lyrics ( `true` = yes it does; `false` = no it does not OR unknown).
        + external\_idsobject

          Known external IDs for the track.

          - isrcstring

            [International Standard Recording Code](http://en.wikipedia.org/wiki/International_Standard_Recording_Code)
          - eanstring

            [International Article Number](http://en.wikipedia.org/wiki/International_Article_Number_%28EAN%29)
          - upcstring

            [Universal Product Code](http://en.wikipedia.org/wiki/Universal_Product_Code)
        + external\_urlsobject

          Known external URLs for this track.

          - spotifystring

            The [Spotify URL](/documentation/web-api/concepts/spotify-uris-ids) for the object.
        + hrefstring

          A link to the Web API endpoint providing full details of the track.
        + idstring

          The [Spotify ID](/documentation/web-api/concepts/spotify-uris-ids) for the track.
        + is\_playableboolean

          Part of the response when [Track Relinking](/documentation/web-api/concepts/track-relinking) is applied. If `true`, the track is playable in the given market. Otherwise `false`.
        + linked\_fromobject

          Deprecated

          Part of the response when [Track Relinking](/documentation/web-api/concepts/track-relinking) is applied, and the requested track has been replaced with different track. The track in the `linked_from` object contains information about the originally requested track.
        + restrictionsobject

          Included in the response when a content restriction is applied.

          - reasonstring

            The reason for the restriction. Supported values:

            * `market` - The content item is not available in the given market.
            * `product` - The content item is not available for the user's subscription type.
            * `explicit` - The content item is explicit and the user's account is set to not play explicit content.

            Additional reasons may be added in the future.
            **Note**: If you use this field, make sure that your application safely handles unknown values.
        + namestring

          The name of the track.
        + popularityinteger

          Deprecated

          The popularity of the track. The value will be between 0 and 100, with 100 being the most popular.
          The popularity of a track is a value between 0 and 100, with 100 being the most popular. The popularity is calculated by algorithm and is based, in the most part, on the total number of plays the track has had and how recent those plays are.
          Generally speaking, songs that are being played a lot now will have a higher popularity than songs that were played a lot in the past. Duplicate tracks (e.g. the same track from a single and an album) are rated independently. Artist and album popularity is derived mathematically from track popularity. ***Note**: the popularity value may lag actual popularity by a few days: the value is not updated in real time.*
        + preview\_urlstring

          Nullable

          Deprecated

          A link to a 30 second preview (MP3 format) of the track. Can be `null`

          Important policy note

          - Spotify Audio preview clips can not be a standalone service

            Audio Preview Clips may not be offered as a standalone service or product.

            [More information](/policy/#ii-respect-content-and-creators:~:text=You must not offer metadata,as a standalone service or product.)
        + track\_numberinteger

          The number of the track. If an album has several discs, the track number is the number on the specified disc.
        + typestring

          The object type: "track".

          Allowed values: `"track"`
        + uristring

          The [Spotify URI](/documentation/web-api/concepts/spotify-uris-ids) for the track.
        + is\_localboolean

          Whether or not the track is from a local file.
      * EpisodeObjectobject

        + audio\_preview\_urlstring

          Required

          Nullable

          Deprecated

          A URL to a 30 second preview (MP3 format) of the episode. `null` if not available.

          Important policy note

          - Spotify Audio preview clips can not be a standalone service

            Audio Preview Clips may not be offered as a standalone service or product.

            [More information](/policy/#ii-respect-content-and-creators:~:text=You must not offer metadata,as a standalone service or product.)

          Example: `"https://p.scdn.co/mp3-preview/2f37da1d4221f40b9d1a98cd191f4d6f1646ad17"`
        + descriptionstring

          Required

          A description of the episode. HTML tags are stripped away from this field, use `html_description` field in case HTML tags are needed.

          Example: `"A Spotify podcast sharing fresh insights on important topics of the moment—in a way only Spotify can. You’ll hear from experts in the music, podcast and tech industries as we discover and uncover stories about our work and the world around us."`
        + html\_descriptionstring

          Required

          A description of the episode. This field may contain HTML tags.

          Example: `"<p>A Spotify podcast sharing fresh insights on important topics of the moment—in a way only Spotify can. You’ll hear from experts in the music, podcast and tech industries as we discover and uncover stories about our work and the world around us.</p>"`
        + duration\_msinteger

          Required

          The episode length in milliseconds.

          Example: `1686230`
        + explicitboolean

          Required

          Whether or not the episode has explicit content (true = yes it does; false = no it does not OR unknown).
        + external\_urlsobject

          Required

          External URLs for this episode.

          - spotifystring

            The [Spotify URL](/documentation/web-api/concepts/spotify-uris-ids) for the object.
        + hrefstring

          Required

          A link to the Web API endpoint providing full details of the episode.

          Example: `"https://api.spotify.com/v1/episodes/5Xt5DXGzch68nYYamXrNxZ"`
        + idstring

          Required

          The [Spotify ID](/documentation/web-api/concepts/spotify-uris-ids) for the episode.

          Example: `"5Xt5DXGzch68nYYamXrNxZ"`
        + imagesarray of ImageObject

          Required

          The cover art for the episode in various sizes, widest first.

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
        + is\_externally\_hostedboolean

          Required

          True if the episode is hosted outside of Spotify's CDN.
        + is\_playableboolean

          Required

          True if the episode is playable in the given market. Otherwise false.
        + languagestring

          Deprecated

          The language used in the episode, identified by a [ISO 639](https://en.wikipedia.org/wiki/ISO_639) code. This field is deprecated and might be removed in the future. Please use the `languages` field instead.

          Example: `"en"`
        + languagesarray of strings

          Required

          A list of the languages used in the episode, identified by their [ISO 639-1](https://en.wikipedia.org/wiki/ISO_639) code.

          Example: `["fr","en"]`
        + namestring

          Required

          The name of the episode.

          Example: `"Starting Your Own Podcast: Tips, Tricks, and Advice From Anchor Creators"`
        + release\_datestring

          Required

          The date the episode was first released, for example `"1981-12-15"`. Depending on the precision, it might be shown as `"1981"` or `"1981-12"`.

          Example: `"1981-12-15"`
        + release\_date\_precisionstring

          Required

          The precision with which `release_date` value is known.

          Allowed values: `"year"`, `"month"`, `"day"`Example: `"day"`
        + resume\_pointobject

          The user's most recent position in the episode. Set if the supplied access token is a user token and has the scope 'user-read-playback-position'.

          - fully\_playedboolean

            Whether or not the episode has been fully played by the user.
          - resume\_position\_msinteger

            The user's most recent position in the episode in milliseconds.
        + typestring

          Required

          The object type.

          Allowed values: `"episode"`
        + uristring

          Required

          The [Spotify URI](/documentation/web-api/concepts/spotify-uris-ids) for the episode.

          Example: `"spotify:episode:0zLhl3WsOCQHbe1BPTiHgr"`
        + restrictionsobject

          Included in the response when a content restriction is applied.

          - reasonstring

            The reason for the restriction. Supported values:

            * `market` - The content item is not available in the given market.
            * `product` - The content item is not available for the user's subscription type.
            * `explicit` - The content item is explicit and the user's account is set to not play explicit content.

            Additional reasons may be added in the future.
            **Note**: If you use this field, make sure that your application safely handles unknown values.
        + showobject

          Required

          The show on which the episode belongs.

          - available\_marketsarray of strings

            Required

            Deprecated

            A list of the countries in which the show can be played, identified by their [ISO 3166-1 alpha-2](http://en.wikipedia.org/wiki/ISO_3166-1_alpha-2) code.
          - copyrightsarray of CopyrightObject

            Required

            The copyright statements of the show.

            * textstring

              The copyright text for this content.
            * typestring

              The type of copyright: `C` = the copyright, `P` = the sound recording (performance) copyright.
          - descriptionstring

            Required

            A description of the show. HTML tags are stripped away from this field, use `html_description` field in case HTML tags are needed.
          - html\_descriptionstring

            Required

            A description of the show. This field may contain HTML tags.
          - explicitboolean

            Required

            Whether or not the show has explicit content (true = yes it does; false = no it does not OR unknown).
          - external\_urlsobject

            Required

            External URLs for this show.

            * spotifystring

              The [Spotify URL](/documentation/web-api/concepts/spotify-uris-ids) for the object.
          - hrefstring

            Required

            A link to the Web API endpoint providing full details of the show.
          - idstring

            Required

            The [Spotify ID](/documentation/web-api/concepts/spotify-uris-ids) for the show.
          - imagesarray of ImageObject

            Required

            The cover art for the show in various sizes, widest first.

            * urlstring

              Required

              The source URL of the image.

              Example: `"https://i.scdn.co/image/ab67616d00001e02ff9ca10b55ce82ae553c8228"`
            * heightinteger

              Required

              Nullable

              The image height in pixels.

              Example: `300`
            * widthinteger

              Required

              Nullable

              The image width in pixels.

              Example: `300`
          - is\_externally\_hostedboolean

            Required

            True if all of the shows episodes are hosted outside of Spotify's CDN. This field might be `null` in some cases.
          - languagesarray of strings

            Required

            A list of the languages used in the show, identified by their [ISO 639](https://en.wikipedia.org/wiki/ISO_639) code.
          - media\_typestring

            Required

            The media type of the show.
          - namestring

            Required

            The name of the episode.
          - publisherstring

            Required

            Deprecated

            The publisher of the show.
          - typestring

            Required

            The object type.

            Allowed values: `"show"`
          - uristring

            Required

            The [Spotify URI](/documentation/web-api/concepts/spotify-uris-ids) for the show.
          - total\_episodesinteger

            Required

            The total number of episodes in the show.
    - trackoneOf

      Deprecated

      **Deprecated:** Use `item` instead. Information about the track or episode.

      Will be one of the following:

      * TrackObjectobject

        + albumobject

          The album on which the track appears. The album object includes a link in `href` to full information about the album.

          - album\_typestring

            Required

            The type of the album.

            Allowed values: `"album"`, `"single"`, `"compilation"`Example: `"compilation"`
          - total\_tracksinteger

            Required

            The number of tracks in the album.

            Example: `9`
          - available\_marketsarray of strings

            Required

            Deprecated

            The markets in which the album is available: [ISO 3166-1 alpha-2 country codes](http://en.wikipedia.org/wiki/ISO_3166-1_alpha-2). ***NOTE**: an album is considered available in a market when at least 1 of its tracks is available in that market.*

            Example: `["CA","BR","IT"]`
          - external\_urlsobject

            Required

            Known external URLs for this album.

            * spotifystring

              The [Spotify URL](/documentation/web-api/concepts/spotify-uris-ids) for the object.
          - hrefstring

            Required

            A link to the Web API endpoint providing full details of the album.
          - idstring

            Required

            The [Spotify ID](/documentation/web-api/concepts/spotify-uris-ids) for the album.

            Example: `"2up3OPMp9Tb4dAKM2erWXQ"`
          - imagesarray of ImageObject

            Required

            The cover art for the album in various sizes, widest first.

            * urlstring

              Required

              The source URL of the image.

              Example: `"https://i.scdn.co/image/ab67616d00001e02ff9ca10b55ce82ae553c8228"`
            * heightinteger

              Required

              Nullable

              The image height in pixels.

              Example: `300`
            * widthinteger

              Required

              Nullable

              The image width in pixels.

              Example: `300`
          - namestring

            Required

            The name of the album. In case of an album takedown, the value may be an empty string.
          - release\_datestring

            Required

            The date the album was first released.

            Example: `"1981-12"`
          - release\_date\_precisionstring

            Required

            The precision with which `release_date` value is known.

            Allowed values: `"year"`, `"month"`, `"day"`Example: `"year"`
          - restrictionsobject

            Included in the response when a content restriction is applied.

            * reasonstring

              The reason for the restriction. Albums may be restricted if the content is not available in a given market, to the user's subscription type, or when the user's account is set to not play explicit content.
              Additional reasons may be added in the future.

              Allowed values: `"market"`, `"product"`, `"explicit"`
          - typestring

            Required

            The object type.

            Allowed values: `"album"`
          - uristring

            Required

            The [Spotify URI](/documentation/web-api/concepts/spotify-uris-ids) for the album.

            Example: `"spotify:album:2up3OPMp9Tb4dAKM2erWXQ"`
          - artistsarray of SimplifiedArtistObject

            Required

            The artists of the album. Each artist object includes a link in `href` to more detailed information about the artist.

            * external\_urlsobject

              Known external URLs for this artist.

              + spotifystring

                The [Spotify URL](/documentation/web-api/concepts/spotify-uris-ids) for the object.
            * hrefstring

              A link to the Web API endpoint providing full details of the artist.
            * idstring

              The [Spotify ID](/documentation/web-api/concepts/spotify-uris-ids) for the artist.
            * namestring

              The name of the artist.
            * typestring

              The object type.

              Allowed values: `"artist"`
            * uristring

              The [Spotify URI](/documentation/web-api/concepts/spotify-uris-ids) for the artist.
        + artistsarray of SimplifiedArtistObject

          The artists who performed the track. Each artist object includes a link in `href` to more detailed information about the artist.

          - external\_urlsobject

            Known external URLs for this artist.

            * spotifystring

              The [Spotify URL](/documentation/web-api/concepts/spotify-uris-ids) for the object.
          - hrefstring

            A link to the Web API endpoint providing full details of the artist.
          - idstring

            The [Spotify ID](/documentation/web-api/concepts/spotify-uris-ids) for the artist.
          - namestring

            The name of the artist.
          - typestring

            The object type.

            Allowed values: `"artist"`
          - uristring

            The [Spotify URI](/documentation/web-api/concepts/spotify-uris-ids) for the artist.
        + available\_marketsarray of strings

          Deprecated

          A list of the countries in which the track can be played, identified by their [ISO 3166-1 alpha-2](http://en.wikipedia.org/wiki/ISO_3166-1_alpha-2) code.
        + disc\_numberinteger

          The disc number (usually `1` unless the album consists of more than one disc).
        + duration\_msinteger

          The track length in milliseconds.
        + explicitboolean

          Whether or not the track has explicit lyrics ( `true` = yes it does; `false` = no it does not OR unknown).
        + external\_idsobject

          Known external IDs for the track.

          - isrcstring

            [International Standard Recording Code](http://en.wikipedia.org/wiki/International_Standard_Recording_Code)
          - eanstring

            [International Article Number](http://en.wikipedia.org/wiki/International_Article_Number_%28EAN%29)
          - upcstring

            [Universal Product Code](http://en.wikipedia.org/wiki/Universal_Product_Code)
        + external\_urlsobject

          Known external URLs for this track.

          - spotifystring

            The [Spotify URL](/documentation/web-api/concepts/spotify-uris-ids) for the object.
        + hrefstring

          A link to the Web API endpoint providing full details of the track.
        + idstring

          The [Spotify ID](/documentation/web-api/concepts/spotify-uris-ids) for the track.
        + is\_playableboolean

          Part of the response when [Track Relinking](/documentation/web-api/concepts/track-relinking) is applied. If `true`, the track is playable in the given market. Otherwise `false`.
        + linked\_fromobject

          Deprecated

          Part of the response when [Track Relinking](/documentation/web-api/concepts/track-relinking) is applied, and the requested track has been replaced with different track. The track in the `linked_from` object contains information about the originally requested track.
        + restrictionsobject

          Included in the response when a content restriction is applied.

          - reasonstring

            The reason for the restriction. Supported values:

            * `market` - The content item is not available in the given market.
            * `product` - The content item is not available for the user's subscription type.
            * `explicit` - The content item is explicit and the user's account is set to not play explicit content.

            Additional reasons may be added in the future.
            **Note**: If you use this field, make sure that your application safely handles unknown values.
        + namestring

          The name of the track.
        + popularityinteger

          Deprecated

          The popularity of the track. The value will be between 0 and 100, with 100 being the most popular.
          The popularity of a track is a value between 0 and 100, with 100 being the most popular. The popularity is calculated by algorithm and is based, in the most part, on the total number of plays the track has had and how recent those plays are.
          Generally speaking, songs that are being played a lot now will have a higher popularity than songs that were played a lot in the past. Duplicate tracks (e.g. the same track from a single and an album) are rated independently. Artist and album popularity is derived mathematically from track popularity. ***Note**: the popularity value may lag actual popularity by a few days: the value is not updated in real time.*
        + preview\_urlstring

          Nullable

          Deprecated

          A link to a 30 second preview (MP3 format) of the track. Can be `null`

          Important policy note

          - Spotify Audio preview clips can not be a standalone service

            Audio Preview Clips may not be offered as a standalone service or product.

            [More information](/policy/#ii-respect-content-and-creators:~:text=You must not offer metadata,as a standalone service or product.)
        + track\_numberinteger

          The number of the track. If an album has several discs, the track number is the number on the specified disc.
        + typestring

          The object type: "track".

          Allowed values: `"track"`
        + uristring

          The [Spotify URI](/documentation/web-api/concepts/spotify-uris-ids) for the track.
        + is\_localboolean

          Whether or not the track is from a local file.
      * EpisodeObjectobject

        + audio\_preview\_urlstring

          Required

          Nullable

          Deprecated

          A URL to a 30 second preview (MP3 format) of the episode. `null` if not available.

          Important policy note

          - Spotify Audio preview clips can not be a standalone service

            Audio Preview Clips may not be offered as a standalone service or product.

            [More information](/policy/#ii-respect-content-and-creators:~:text=You must not offer metadata,as a standalone service or product.)

          Example: `"https://p.scdn.co/mp3-preview/2f37da1d4221f40b9d1a98cd191f4d6f1646ad17"`
        + descriptionstring

          Required

          A description of the episode. HTML tags are stripped away from this field, use `html_description` field in case HTML tags are needed.

          Example: `"A Spotify podcast sharing fresh insights on important topics of the moment—in a way only Spotify can. You’ll hear from experts in the music, podcast and tech industries as we discover and uncover stories about our work and the world around us."`
        + html\_descriptionstring

          Required

          A description of the episode. This field may contain HTML tags.

          Example: `"<p>A Spotify podcast sharing fresh insights on important topics of the moment—in a way only Spotify can. You’ll hear from experts in the music, podcast and tech industries as we discover and uncover stories about our work and the world around us.</p>"`
        + duration\_msinteger

          Required

          The episode length in milliseconds.

          Example: `1686230`
        + explicitboolean

          Required

          Whether or not the episode has explicit content (true = yes it does; false = no it does not OR unknown).
        + external\_urlsobject

          Required

          External URLs for this episode.

          - spotifystring

            The [Spotify URL](/documentation/web-api/concepts/spotify-uris-ids) for the object.
        + hrefstring

          Required

          A link to the Web API endpoint providing full details of the episode.

          Example: `"https://api.spotify.com/v1/episodes/5Xt5DXGzch68nYYamXrNxZ"`
        + idstring

          Required

          The [Spotify ID](/documentation/web-api/concepts/spotify-uris-ids) for the episode.

          Example: `"5Xt5DXGzch68nYYamXrNxZ"`
        + imagesarray of ImageObject

          Required

          The cover art for the episode in various sizes, widest first.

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
        + is\_externally\_hostedboolean

          Required

          True if the episode is hosted outside of Spotify's CDN.
        + is\_playableboolean

          Required

          True if the episode is playable in the given market. Otherwise false.
        + languagestring

          Deprecated

          The language used in the episode, identified by a [ISO 639](https://en.wikipedia.org/wiki/ISO_639) code. This field is deprecated and might be removed in the future. Please use the `languages` field instead.

          Example: `"en"`
        + languagesarray of strings

          Required

          A list of the languages used in the episode, identified by their [ISO 639-1](https://en.wikipedia.org/wiki/ISO_639) code.

          Example: `["fr","en"]`
        + namestring

          Required

          The name of the episode.

          Example: `"Starting Your Own Podcast: Tips, Tricks, and Advice From Anchor Creators"`
        + release\_datestring

          Required

          The date the episode was first released, for example `"1981-12-15"`. Depending on the precision, it might be shown as `"1981"` or `"1981-12"`.

          Example: `"1981-12-15"`
        + release\_date\_precisionstring

          Required

          The precision with which `release_date` value is known.

          Allowed values: `"year"`, `"month"`, `"day"`Example: `"day"`
        + resume\_pointobject

          The user's most recent position in the episode. Set if the supplied access token is a user token and has the scope 'user-read-playback-position'.

          - fully\_playedboolean

            Whether or not the episode has been fully played by the user.
          - resume\_position\_msinteger

            The user's most recent position in the episode in milliseconds.
        + typestring

          Required

          The object type.

          Allowed values: `"episode"`
        + uristring

          Required

          The [Spotify URI](/documentation/web-api/concepts/spotify-uris-ids) for the episode.

          Example: `"spotify:episode:0zLhl3WsOCQHbe1BPTiHgr"`
        + restrictionsobject

          Included in the response when a content restriction is applied.

          - reasonstring

            The reason for the restriction. Supported values:

            * `market` - The content item is not available in the given market.
            * `product` - The content item is not available for the user's subscription type.
            * `explicit` - The content item is explicit and the user's account is set to not play explicit content.

            Additional reasons may be added in the future.
            **Note**: If you use this field, make sure that your application safely handles unknown values.
        + showobject

          Required

          The show on which the episode belongs.

          - available\_marketsarray of strings

            Required

            Deprecated

            A list of the countries in which the show can be played, identified by their [ISO 3166-1 alpha-2](http://en.wikipedia.org/wiki/ISO_3166-1_alpha-2) code.
          - copyrightsarray of CopyrightObject

            Required

            The copyright statements of the show.

            * textstring

              The copyright text for this content.
            * typestring

              The type of copyright: `C` = the copyright, `P` = the sound recording (performance) copyright.
          - descriptionstring

            Required

            A description of the show. HTML tags are stripped away from this field, use `html_description` field in case HTML tags are needed.
          - html\_descriptionstring

            Required

            A description of the show. This field may contain HTML tags.
          - explicitboolean

            Required

            Whether or not the show has explicit content (true = yes it does; false = no it does not OR unknown).
          - external\_urlsobject

            Required

            External URLs for this show.

            * spotifystring

              The [Spotify URL](/documentation/web-api/concepts/spotify-uris-ids) for the object.
          - hrefstring

            Required

            A link to the Web API endpoint providing full details of the show.
          - idstring

            Required

            The [Spotify ID](/documentation/web-api/concepts/spotify-uris-ids) for the show.
          - imagesarray of ImageObject

            Required

            The cover art for the show in various sizes, widest first.

            * urlstring

              Required

              The source URL of the image.

              Example: `"https://i.scdn.co/image/ab67616d00001e02ff9ca10b55ce82ae553c8228"`
            * heightinteger

              Required

              Nullable

              The image height in pixels.

              Example: `300`
            * widthinteger

              Required

              Nullable

              The image width in pixels.

              Example: `300`
          - is\_externally\_hostedboolean

            Required

            True if all of the shows episodes are hosted outside of Spotify's CDN. This field might be `null` in some cases.
          - languagesarray of strings

            Required

            A list of the languages used in the show, identified by their [ISO 639](https://en.wikipedia.org/wiki/ISO_639) code.
          - media\_typestring

            Required

            The media type of the show.
          - namestring

            Required

            The name of the episode.
          - publisherstring

            Required

            Deprecated

            The publisher of the show.
          - typestring

            Required

            The object type.

            Allowed values: `"show"`
          - uristring

            Required

            The [Spotify URI](/documentation/web-api/concepts/spotify-uris-ids) for the show.
          - total\_episodesinteger

            Required

            The total number of episodes in the show.
* tracksobject

  Deprecated

  **Deprecated:** Use `items` instead. The tracks of the playlist.

  + hrefstring

    Required

    A link to the Web API endpoint returning the full result of the request

    Example: `"https://api.spotify.com/v1/me/shows?offset=0&limit=20"`
  + limitinteger

    Required

    The maximum number of items in the response (as set in the query or by default).

    Example: `20`
  + nextstring

    Required

    Nullable

    URL to the next page of items. ( `null` if none)

    Example: `"https://api.spotify.com/v1/me/shows?offset=1&limit=1"`
  + offsetinteger

    Required

    The offset of the items returned (as set in the query or by default)

    Example: `0`
  + previousstring

    Required

    Nullable

    URL to the previous page of items. ( `null` if none)

    Example: `"https://api.spotify.com/v1/me/shows?offset=1&limit=1"`
  + totalinteger

    Required

    The total number of items available to return.

    Example: `4`
  + itemsarray of PlaylistTrackObject

    Required

    - added\_atstring [date-time]

      The date and time the track or episode was added. ***Note**: some very old playlists may return `null` in this field.*
    - added\_byobject

      The Spotify user who added the track or episode. ***Note**: some very old playlists may return `null` in this field.*

      * external\_urlsobject

        Known public external URLs for this user.

        + spotifystring

          The [Spotify URL](/documentation/web-api/concepts/spotify-uris-ids) for the object.
      * hrefstring

        A link to the Web API endpoint for this user.
      * idstring

        The [Spotify user ID](/documentation/web-api/concepts/spotify-uris-ids) for this user.
      * typestring

        The object type.

        Allowed values: `"user"`
      * uristring

        The [Spotify URI](/documentation/web-api/concepts/spotify-uris-ids) for this user.
    - is\_localboolean

      Whether this track or episode is a [local file](/documentation/web-api/concepts/playlists#local-files) or not.
    - itemoneOf

      Information about the track or episode.

      Will be one of the following:

      * TrackObjectobject

        + albumobject

          The album on which the track appears. The album object includes a link in `href` to full information about the album.

          - album\_typestring

            Required

            The type of the album.

            Allowed values: `"album"`, `"single"`, `"compilation"`Example: `"compilation"`
          - total\_tracksinteger

            Required

            The number of tracks in the album.

            Example: `9`
          - available\_marketsarray of strings

            Required

            Deprecated

            The markets in which the album is available: [ISO 3166-1 alpha-2 country codes](http://en.wikipedia.org/wiki/ISO_3166-1_alpha-2). ***NOTE**: an album is considered available in a market when at least 1 of its tracks is available in that market.*

            Example: `["CA","BR","IT"]`
          - external\_urlsobject

            Required

            Known external URLs for this album.

            * spotifystring

              The [Spotify URL](/documentation/web-api/concepts/spotify-uris-ids) for the object.
          - hrefstring

            Required

            A link to the Web API endpoint providing full details of the album.
          - idstring

            Required

            The [Spotify ID](/documentation/web-api/concepts/spotify-uris-ids) for the album.

            Example: `"2up3OPMp9Tb4dAKM2erWXQ"`
          - imagesarray of ImageObject

            Required

            The cover art for the album in various sizes, widest first.

            * urlstring

              Required

              The source URL of the image.

              Example: `"https://i.scdn.co/image/ab67616d00001e02ff9ca10b55ce82ae553c8228"`
            * heightinteger

              Required

              Nullable

              The image height in pixels.

              Example: `300`
            * widthinteger

              Required

              Nullable

              The image width in pixels.

              Example: `300`
          - namestring

            Required

            The name of the album. In case of an album takedown, the value may be an empty string.
          - release\_datestring

            Required

            The date the album was first released.

            Example: `"1981-12"`
          - release\_date\_precisionstring

            Required

            The precision with which `release_date` value is known.

            Allowed values: `"year"`, `"month"`, `"day"`Example: `"year"`
          - restrictionsobject

            Included in the response when a content restriction is applied.

            * reasonstring

              The reason for the restriction. Albums may be restricted if the content is not available in a given market, to the user's subscription type, or when the user's account is set to not play explicit content.
              Additional reasons may be added in the future.

              Allowed values: `"market"`, `"product"`, `"explicit"`
          - typestring

            Required

            The object type.

            Allowed values: `"album"`
          - uristring

            Required

            The [Spotify URI](/documentation/web-api/concepts/spotify-uris-ids) for the album.

            Example: `"spotify:album:2up3OPMp9Tb4dAKM2erWXQ"`
          - artistsarray of SimplifiedArtistObject

            Required

            The artists of the album. Each artist object includes a link in `href` to more detailed information about the artist.

            * external\_urlsobject

              Known external URLs for this artist.

              + spotifystring

                The [Spotify URL](/documentation/web-api/concepts/spotify-uris-ids) for the object.
            * hrefstring

              A link to the Web API endpoint providing full details of the artist.
            * idstring

              The [Spotify ID](/documentation/web-api/concepts/spotify-uris-ids) for the artist.
            * namestring

              The name of the artist.
            * typestring

              The object type.

              Allowed values: `"artist"`
            * uristring

              The [Spotify URI](/documentation/web-api/concepts/spotify-uris-ids) for the artist.
        + artistsarray of SimplifiedArtistObject

          The artists who performed the track. Each artist object includes a link in `href` to more detailed information about the artist.

          - external\_urlsobject

            Known external URLs for this artist.

            * spotifystring

              The [Spotify URL](/documentation/web-api/concepts/spotify-uris-ids) for the object.
          - hrefstring

            A link to the Web API endpoint providing full details of the artist.
          - idstring

            The [Spotify ID](/documentation/web-api/concepts/spotify-uris-ids) for the artist.
          - namestring

            The name of the artist.
          - typestring

            The object type.

            Allowed values: `"artist"`
          - uristring

            The [Spotify URI](/documentation/web-api/concepts/spotify-uris-ids) for the artist.
        + available\_marketsarray of strings

          Deprecated

          A list of the countries in which the track can be played, identified by their [ISO 3166-1 alpha-2](http://en.wikipedia.org/wiki/ISO_3166-1_alpha-2) code.
        + disc\_numberinteger

          The disc number (usually `1` unless the album consists of more than one disc).
        + duration\_msinteger

          The track length in milliseconds.
        + explicitboolean

          Whether or not the track has explicit lyrics ( `true` = yes it does; `false` = no it does not OR unknown).
        + external\_idsobject

          Known external IDs for the track.

          - isrcstring

            [International Standard Recording Code](http://en.wikipedia.org/wiki/International_Standard_Recording_Code)
          - eanstring

            [International Article Number](http://en.wikipedia.org/wiki/International_Article_Number_%28EAN%29)
          - upcstring

            [Universal Product Code](http://en.wikipedia.org/wiki/Universal_Product_Code)
        + external\_urlsobject

          Known external URLs for this track.

          - spotifystring

            The [Spotify URL](/documentation/web-api/concepts/spotify-uris-ids) for the object.
        + hrefstring

          A link to the Web API endpoint providing full details of the track.
        + idstring

          The [Spotify ID](/documentation/web-api/concepts/spotify-uris-ids) for the track.
        + is\_playableboolean

          Part of the response when [Track Relinking](/documentation/web-api/concepts/track-relinking) is applied. If `true`, the track is playable in the given market. Otherwise `false`.
        + linked\_fromobject

          Deprecated

          Part of the response when [Track Relinking](/documentation/web-api/concepts/track-relinking) is applied, and the requested track has been replaced with different track. The track in the `linked_from` object contains information about the originally requested track.
        + restrictionsobject

          Included in the response when a content restriction is applied.

          - reasonstring

            The reason for the restriction. Supported values:

            * `market` - The content item is not available in the given market.
            * `product` - The content item is not available for the user's subscription type.
            * `explicit` - The content item is explicit and the user's account is set to not play explicit content.

            Additional reasons may be added in the future.
            **Note**: If you use this field, make sure that your application safely handles unknown values.
        + namestring

          The name of the track.
        + popularityinteger

          Deprecated

          The popularity of the track. The value will be between 0 and 100, with 100 being the most popular.
          The popularity of a track is a value between 0 and 100, with 100 being the most popular. The popularity is calculated by algorithm and is based, in the most part, on the total number of plays the track has had and how recent those plays are.
          Generally speaking, songs that are being played a lot now will have a higher popularity than songs that were played a lot in the past. Duplicate tracks (e.g. the same track from a single and an album) are rated independently. Artist and album popularity is derived mathematically from track popularity. ***Note**: the popularity value may lag actual popularity by a few days: the value is not updated in real time.*
        + preview\_urlstring

          Nullable

          Deprecated

          A link to a 30 second preview (MP3 format) of the track. Can be `null`

          Important policy note

          - Spotify Audio preview clips can not be a standalone service

            Audio Preview Clips may not be offered as a standalone service or product.

            [More information](/policy/#ii-respect-content-and-creators:~:text=You must not offer metadata,as a standalone service or product.)
        + track\_numberinteger

          The number of the track. If an album has several discs, the track number is the number on the specified disc.
        + typestring

          The object type: "track".

          Allowed values: `"track"`
        + uristring

          The [Spotify URI](/documentation/web-api/concepts/spotify-uris-ids) for the track.
        + is\_localboolean

          Whether or not the track is from a local file.
      * EpisodeObjectobject

        + audio\_preview\_urlstring

          Required

          Nullable

          Deprecated

          A URL to a 30 second preview (MP3 format) of the episode. `null` if not available.

          Important policy note

          - Spotify Audio preview clips can not be a standalone service

            Audio Preview Clips may not be offered as a standalone service or product.

            [More information](/policy/#ii-respect-content-and-creators:~:text=You must not offer metadata,as a standalone service or product.)

          Example: `"https://p.scdn.co/mp3-preview/2f37da1d4221f40b9d1a98cd191f4d6f1646ad17"`
        + descriptionstring

          Required

          A description of the episode. HTML tags are stripped away from this field, use `html_description` field in case HTML tags are needed.

          Example: `"A Spotify podcast sharing fresh insights on important topics of the moment—in a way only Spotify can. You’ll hear from experts in the music, podcast and tech industries as we discover and uncover stories about our work and the world around us."`
        + html\_descriptionstring

          Required

          A description of the episode. This field may contain HTML tags.

          Example: `"<p>A Spotify podcast sharing fresh insights on important topics of the moment—in a way only Spotify can. You’ll hear from experts in the music, podcast and tech industries as we discover and uncover stories about our work and the world around us.</p>"`
        + duration\_msinteger

          Required

          The episode length in milliseconds.

          Example: `1686230`
        + explicitboolean

          Required

          Whether or not the episode has explicit content (true = yes it does; false = no it does not OR unknown).
        + external\_urlsobject

          Required

          External URLs for this episode.

          - spotifystring

            The [Spotify URL](/documentation/web-api/concepts/spotify-uris-ids) for the object.
        + hrefstring

          Required

          A link to the Web API endpoint providing full details of the episode.

          Example: `"https://api.spotify.com/v1/episodes/5Xt5DXGzch68nYYamXrNxZ"`
        + idstring

          Required

          The [Spotify ID](/documentation/web-api/concepts/spotify-uris-ids) for the episode.

          Example: `"5Xt5DXGzch68nYYamXrNxZ"`
        + imagesarray of ImageObject

          Required

          The cover art for the episode in various sizes, widest first.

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
        + is\_externally\_hostedboolean

          Required

          True if the episode is hosted outside of Spotify's CDN.
        + is\_playableboolean

          Required

          True if the episode is playable in the given market. Otherwise false.
        + languagestring

          Deprecated

          The language used in the episode, identified by a [ISO 639](https://en.wikipedia.org/wiki/ISO_639) code. This field is deprecated and might be removed in the future. Please use the `languages` field instead.

          Example: `"en"`
        + languagesarray of strings

          Required

          A list of the languages used in the episode, identified by their [ISO 639-1](https://en.wikipedia.org/wiki/ISO_639) code.

          Example: `["fr","en"]`
        + namestring

          Required

          The name of the episode.

          Example: `"Starting Your Own Podcast: Tips, Tricks, and Advice From Anchor Creators"`
        + release\_datestring

          Required

          The date the episode was first released, for example `"1981-12-15"`. Depending on the precision, it might be shown as `"1981"` or `"1981-12"`.

          Example: `"1981-12-15"`
        + release\_date\_precisionstring

          Required

          The precision with which `release_date` value is known.

          Allowed values: `"year"`, `"month"`, `"day"`Example: `"day"`
        + resume\_pointobject

          The user's most recent position in the episode. Set if the supplied access token is a user token and has the scope 'user-read-playback-position'.

          - fully\_playedboolean

            Whether or not the episode has been fully played by the user.
          - resume\_position\_msinteger

            The user's most recent position in the episode in milliseconds.
        + typestring

          Required

          The object type.

          Allowed values: `"episode"`
        + uristring

          Required

          The [Spotify URI](/documentation/web-api/concepts/spotify-uris-ids) for the episode.

          Example: `"spotify:episode:0zLhl3WsOCQHbe1BPTiHgr"`
        + restrictionsobject

          Included in the response when a content restriction is applied.

          - reasonstring

            The reason for the restriction. Supported values:

            * `market` - The content item is not available in the given market.
            * `product` - The content item is not available for the user's subscription type.
            * `explicit` - The content item is explicit and the user's account is set to not play explicit content.

            Additional reasons may be added in the future.
            **Note**: If you use this field, make sure that your application safely handles unknown values.
        + showobject

          Required

          The show on which the episode belongs.

          - available\_marketsarray of strings

            Required

            Deprecated

            A list of the countries in which the show can be played, identified by their [ISO 3166-1 alpha-2](http://en.wikipedia.org/wiki/ISO_3166-1_alpha-2) code.
          - copyrightsarray of CopyrightObject

            Required

            The copyright statements of the show.

            * textstring

              The copyright text for this content.
            * typestring

              The type of copyright: `C` = the copyright, `P` = the sound recording (performance) copyright.
          - descriptionstring

            Required

            A description of the show. HTML tags are stripped away from this field, use `html_description` field in case HTML tags are needed.
          - html\_descriptionstring

            Required

            A description of the show. This field may contain HTML tags.
          - explicitboolean

            Required

            Whether or not the show has explicit content (true = yes it does; false = no it does not OR unknown).
          - external\_urlsobject

            Required

            External URLs for this show.

            * spotifystring

              The [Spotify URL](/documentation/web-api/concepts/spotify-uris-ids) for the object.
          - hrefstring

            Required

            A link to the Web API endpoint providing full details of the show.
          - idstring

            Required

            The [Spotify ID](/documentation/web-api/concepts/spotify-uris-ids) for the show.
          - imagesarray of ImageObject

            Required

            The cover art for the show in various sizes, widest first.

            * urlstring

              Required

              The source URL of the image.

              Example: `"https://i.scdn.co/image/ab67616d00001e02ff9ca10b55ce82ae553c8228"`
            * heightinteger

              Required

              Nullable

              The image height in pixels.

              Example: `300`
            * widthinteger

              Required

              Nullable

              The image width in pixels.

              Example: `300`
          - is\_externally\_hostedboolean

            Required

            True if all of the shows episodes are hosted outside of Spotify's CDN. This field might be `null` in some cases.
          - languagesarray of strings

            Required

            A list of the languages used in the show, identified by their [ISO 639](https://en.wikipedia.org/wiki/ISO_639) code.
          - media\_typestring

            Required

            The media type of the show.
          - namestring

            Required

            The name of the episode.
          - publisherstring

            Required

            Deprecated

            The publisher of the show.
          - typestring

            Required

            The object type.

            Allowed values: `"show"`
          - uristring

            Required

            The [Spotify URI](/documentation/web-api/concepts/spotify-uris-ids) for the show.
          - total\_episodesinteger

            Required

            The total number of episodes in the show.
    - trackoneOf

      Deprecated

      **Deprecated:** Use `item` instead. Information about the track or episode.

      Will be one of the following:

      * TrackObjectobject

        + albumobject

          The album on which the track appears. The album object includes a link in `href` to full information about the album.

          - album\_typestring

            Required

            The type of the album.

            Allowed values: `"album"`, `"single"`, `"compilation"`Example: `"compilation"`
          - total\_tracksinteger

            Required

            The number of tracks in the album.

            Example: `9`
          - available\_marketsarray of strings

            Required

            Deprecated

            The markets in which the album is available: [ISO 3166-1 alpha-2 country codes](http://en.wikipedia.org/wiki/ISO_3166-1_alpha-2). ***NOTE**: an album is considered available in a market when at least 1 of its tracks is available in that market.*

            Example: `["CA","BR","IT"]`
          - external\_urlsobject

            Required

            Known external URLs for this album.

            * spotifystring

              The [Spotify URL](/documentation/web-api/concepts/spotify-uris-ids) for the object.
          - hrefstring

            Required

            A link to the Web API endpoint providing full details of the album.
          - idstring

            Required

            The [Spotify ID](/documentation/web-api/concepts/spotify-uris-ids) for the album.

            Example: `"2up3OPMp9Tb4dAKM2erWXQ"`
          - imagesarray of ImageObject

            Required

            The cover art for the album in various sizes, widest first.

            * urlstring

              Required

              The source URL of the image.

              Example: `"https://i.scdn.co/image/ab67616d00001e02ff9ca10b55ce82ae553c8228"`
            * heightinteger

              Required

              Nullable

              The image height in pixels.

              Example: `300`
            * widthinteger

              Required

              Nullable

              The image width in pixels.

              Example: `300`
          - namestring

            Required

            The name of the album. In case of an album takedown, the value may be an empty string.
          - release\_datestring

            Required

            The date the album was first released.

            Example: `"1981-12"`
          - release\_date\_precisionstring

            Required

            The precision with which `release_date` value is known.

            Allowed values: `"year"`, `"month"`, `"day"`Example: `"year"`
          - restrictionsobject

            Included in the response when a content restriction is applied.

            * reasonstring

              The reason for the restriction. Albums may be restricted if the content is not available in a given market, to the user's subscription type, or when the user's account is set to not play explicit content.
              Additional reasons may be added in the future.

              Allowed values: `"market"`, `"product"`, `"explicit"`
          - typestring

            Required

            The object type.

            Allowed values: `"album"`
          - uristring

            Required

            The [Spotify URI](/documentation/web-api/concepts/spotify-uris-ids) for the album.

            Example: `"spotify:album:2up3OPMp9Tb4dAKM2erWXQ"`
          - artistsarray of SimplifiedArtistObject

            Required

            The artists of the album. Each artist object includes a link in `href` to more detailed information about the artist.

            * external\_urlsobject

              Known external URLs for this artist.

              + spotifystring

                The [Spotify URL](/documentation/web-api/concepts/spotify-uris-ids) for the object.
            * hrefstring

              A link to the Web API endpoint providing full details of the artist.
            * idstring

              The [Spotify ID](/documentation/web-api/concepts/spotify-uris-ids) for the artist.
            * namestring

              The name of the artist.
            * typestring

              The object type.

              Allowed values: `"artist"`
            * uristring

              The [Spotify URI](/documentation/web-api/concepts/spotify-uris-ids) for the artist.
        + artistsarray of SimplifiedArtistObject

          The artists who performed the track. Each artist object includes a link in `href` to more detailed information about the artist.

          - external\_urlsobject

            Known external URLs for this artist.

            * spotifystring

              The [Spotify URL](/documentation/web-api/concepts/spotify-uris-ids) for the object.
          - hrefstring

            A link to the Web API endpoint providing full details of the artist.
          - idstring

            The [Spotify ID](/documentation/web-api/concepts/spotify-uris-ids) for the artist.
          - namestring

            The name of the artist.
          - typestring

            The object type.

            Allowed values: `"artist"`
          - uristring

            The [Spotify URI](/documentation/web-api/concepts/spotify-uris-ids) for the artist.
        + available\_marketsarray of strings

          Deprecated

          A list of the countries in which the track can be played, identified by their [ISO 3166-1 alpha-2](http://en.wikipedia.org/wiki/ISO_3166-1_alpha-2) code.
        + disc\_numberinteger

          The disc number (usually `1` unless the album consists of more than one disc).
        + duration\_msinteger

          The track length in milliseconds.
        + explicitboolean

          Whether or not the track has explicit lyrics ( `true` = yes it does; `false` = no it does not OR unknown).
        + external\_idsobject

          Known external IDs for the track.

          - isrcstring

            [International Standard Recording Code](http://en.wikipedia.org/wiki/International_Standard_Recording_Code)
          - eanstring

            [International Article Number](http://en.wikipedia.org/wiki/International_Article_Number_%28EAN%29)
          - upcstring

            [Universal Product Code](http://en.wikipedia.org/wiki/Universal_Product_Code)
        + external\_urlsobject

          Known external URLs for this track.

          - spotifystring

            The [Spotify URL](/documentation/web-api/concepts/spotify-uris-ids) for the object.
        + hrefstring

          A link to the Web API endpoint providing full details of the track.
        + idstring

          The [Spotify ID](/documentation/web-api/concepts/spotify-uris-ids) for the track.
        + is\_playableboolean

          Part of the response when [Track Relinking](/documentation/web-api/concepts/track-relinking) is applied. If `true`, the track is playable in the given market. Otherwise `false`.
        + linked\_fromobject

          Deprecated

          Part of the response when [Track Relinking](/documentation/web-api/concepts/track-relinking) is applied, and the requested track has been replaced with different track. The track in the `linked_from` object contains information about the originally requested track.
        + restrictionsobject

          Included in the response when a content restriction is applied.

          - reasonstring

            The reason for the restriction. Supported values:

            * `market` - The content item is not available in the given market.
            * `product` - The content item is not available for the user's subscription type.
            * `explicit` - The content item is explicit and the user's account is set to not play explicit content.

            Additional reasons may be added in the future.
            **Note**: If you use this field, make sure that your application safely handles unknown values.
        + namestring

          The name of the track.
        + popularityinteger

          Deprecated

          The popularity of the track. The value will be between 0 and 100, with 100 being the most popular.
          The popularity of a track is a value between 0 and 100, with 100 being the most popular. The popularity is calculated by algorithm and is based, in the most part, on the total number of plays the track has had and how recent those plays are.
          Generally speaking, songs that are being played a lot now will have a higher popularity than songs that were played a lot in the past. Duplicate tracks (e.g. the same track from a single and an album) are rated independently. Artist and album popularity is derived mathematically from track popularity. ***Note**: the popularity value may lag actual popularity by a few days: the value is not updated in real time.*
        + preview\_urlstring

          Nullable

          Deprecated

          A link to a 30 second preview (MP3 format) of the track. Can be `null`

          Important policy note

          - Spotify Audio preview clips can not be a standalone service

            Audio Preview Clips may not be offered as a standalone service or product.

            [More information](/policy/#ii-respect-content-and-creators:~:text=You must not offer metadata,as a standalone service or product.)
        + track\_numberinteger

          The number of the track. If an album has several discs, the track number is the number on the specified disc.
        + typestring

          The object type: "track".

          Allowed values: `"track"`
        + uristring

          The [Spotify URI](/documentation/web-api/concepts/spotify-uris-ids) for the track.
        + is\_localboolean

          Whether or not the track is from a local file.
      * EpisodeObjectobject

        + audio\_preview\_urlstring

          Required

          Nullable

          Deprecated

          A URL to a 30 second preview (MP3 format) of the episode. `null` if not available.

          Important policy note

          - Spotify Audio preview clips can not be a standalone service

            Audio Preview Clips may not be offered as a standalone service or product.

            [More information](/policy/#ii-respect-content-and-creators:~:text=You must not offer metadata,as a standalone service or product.)

          Example: `"https://p.scdn.co/mp3-preview/2f37da1d4221f40b9d1a98cd191f4d6f1646ad17"`
        + descriptionstring

          Required

          A description of the episode. HTML tags are stripped away from this field, use `html_description` field in case HTML tags are needed.

          Example: `"A Spotify podcast sharing fresh insights on important topics of the moment—in a way only Spotify can. You’ll hear from experts in the music, podcast and tech industries as we discover and uncover stories about our work and the world around us."`
        + html\_descriptionstring

          Required

          A description of the episode. This field may contain HTML tags.

          Example: `"<p>A Spotify podcast sharing fresh insights on important topics of the moment—in a way only Spotify can. You’ll hear from experts in the music, podcast and tech industries as we discover and uncover stories about our work and the world around us.</p>"`
        + duration\_msinteger

          Required

          The episode length in milliseconds.

          Example: `1686230`
        + explicitboolean

          Required

          Whether or not the episode has explicit content (true = yes it does; false = no it does not OR unknown).
        + external\_urlsobject

          Required

          External URLs for this episode.

          - spotifystring

            The [Spotify URL](/documentation/web-api/concepts/spotify-uris-ids) for the object.
        + hrefstring

          Required

          A link to the Web API endpoint providing full details of the episode.

          Example: `"https://api.spotify.com/v1/episodes/5Xt5DXGzch68nYYamXrNxZ"`
        + idstring

          Required

          The [Spotify ID](/documentation/web-api/concepts/spotify-uris-ids) for the episode.

          Example: `"5Xt5DXGzch68nYYamXrNxZ"`
        + imagesarray of ImageObject

          Required

          The cover art for the episode in various sizes, widest first.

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
        + is\_externally\_hostedboolean

          Required

          True if the episode is hosted outside of Spotify's CDN.
        + is\_playableboolean

          Required

          True if the episode is playable in the given market. Otherwise false.
        + languagestring

          Deprecated

          The language used in the episode, identified by a [ISO 639](https://en.wikipedia.org/wiki/ISO_639) code. This field is deprecated and might be removed in the future. Please use the `languages` field instead.

          Example: `"en"`
        + languagesarray of strings

          Required

          A list of the languages used in the episode, identified by their [ISO 639-1](https://en.wikipedia.org/wiki/ISO_639) code.

          Example: `["fr","en"]`
        + namestring

          Required

          The name of the episode.

          Example: `"Starting Your Own Podcast: Tips, Tricks, and Advice From Anchor Creators"`
        + release\_datestring

          Required

          The date the episode was first released, for example `"1981-12-15"`. Depending on the precision, it might be shown as `"1981"` or `"1981-12"`.

          Example: `"1981-12-15"`
        + release\_date\_precisionstring

          Required

          The precision with which `release_date` value is known.

          Allowed values: `"year"`, `"month"`, `"day"`Example: `"day"`
        + resume\_pointobject

          The user's most recent position in the episode. Set if the supplied access token is a user token and has the scope 'user-read-playback-position'.

          - fully\_playedboolean

            Whether or not the episode has been fully played by the user.
          - resume\_position\_msinteger

            The user's most recent position in the episode in milliseconds.
        + typestring

          Required

          The object type.

          Allowed values: `"episode"`
        + uristring

          Required

          The [Spotify URI](/documentation/web-api/concepts/spotify-uris-ids) for the episode.

          Example: `"spotify:episode:0zLhl3WsOCQHbe1BPTiHgr"`
        + restrictionsobject

          Included in the response when a content restriction is applied.

          - reasonstring

            The reason for the restriction. Supported values:

            * `market` - The content item is not available in the given market.
            * `product` - The content item is not available for the user's subscription type.
            * `explicit` - The content item is explicit and the user's account is set to not play explicit content.

            Additional reasons may be added in the future.
            **Note**: If you use this field, make sure that your application safely handles unknown values.
        + showobject

          Required

          The show on which the episode belongs.

          - available\_marketsarray of strings

            Required

            Deprecated

            A list of the countries in which the show can be played, identified by their [ISO 3166-1 alpha-2](http://en.wikipedia.org/wiki/ISO_3166-1_alpha-2) code.
          - copyrightsarray of CopyrightObject

            Required

            The copyright statements of the show.

            * textstring

              The copyright text for this content.
            * typestring

              The type of copyright: `C` = the copyright, `P` = the sound recording (performance) copyright.
          - descriptionstring

            Required

            A description of the show. HTML tags are stripped away from this field, use `html_description` field in case HTML tags are needed.
          - html\_descriptionstring

            Required

            A description of the show. This field may contain HTML tags.
          - explicitboolean

            Required

            Whether or not the show has explicit content (true = yes it does; false = no it does not OR unknown).
          - external\_urlsobject

            Required

            External URLs for this show.

            * spotifystring

              The [Spotify URL](/documentation/web-api/concepts/spotify-uris-ids) for the object.
          - hrefstring

            Required

            A link to the Web API endpoint providing full details of the show.
          - idstring

            Required

            The [Spotify ID](/documentation/web-api/concepts/spotify-uris-ids) for the show.
          - imagesarray of ImageObject

            Required

            The cover art for the show in various sizes, widest first.

            * urlstring

              Required

              The source URL of the image.

              Example: `"https://i.scdn.co/image/ab67616d00001e02ff9ca10b55ce82ae553c8228"`
            * heightinteger

              Required

              Nullable

              The image height in pixels.

              Example: `300`
            * widthinteger

              Required

              Nullable

              The image width in pixels.

              Example: `300`
          - is\_externally\_hostedboolean

            Required

            True if all of the shows episodes are hosted outside of Spotify's CDN. This field might be `null` in some cases.
          - languagesarray of strings

            Required

            A list of the languages used in the show, identified by their [ISO 639](https://en.wikipedia.org/wiki/ISO_639) code.
          - media\_typestring

            Required

            The media type of the show.
          - namestring

            Required

            The name of the episode.
          - publisherstring

            Required

            Deprecated

            The publisher of the show.
          - typestring

            Required

            The object type.

            Allowed values: `"show"`
          - uristring

            Required

            The [Spotify URI](/documentation/web-api/concepts/spotify-uris-ids) for the show.
          - total\_episodesinteger

            Required

            The total number of episodes in the show.
* typestring

  The object type: "playlist"
* uristring

  The [Spotify URI](/documentation/web-api/concepts/spotify-uris-ids) for the playlist.

endpointhttps://api.spotify.com/v1/playlists/{playlist\_id}playlist\_idmarketfieldsadditional\_types

Try it

---

## Request sample

cURLWgetHTTPie

```
curl --request GET \
  --url https://api.spotify.com/v1/playlists/3cEYpjA9oz9GiPac4AsH4n \
  --header 'Authorization: Bearer 1POdFZRZbvb...qqillRxMr2z'
```

---

## Response sample

```
{  "collaborative": false,  "description": "string",  "external_urls": {    "spotify": "string"  },  "href": "string",  "id": "string",  "images": [    {      "url": "https://i.scdn.co/image/ab67616d00001e02ff9ca10b55ce82ae553c8228",      "height": 300,      "width": 300    }  ],  "name": "string",  "owner": {    "external_urls": {      "spotify": "string"    },    "href": "string",    "id": "string",    "type": "user",    "uri": "string",    "display_name": "string"  },  "public": false,  "snapshot_id": "string",  "items": {    "href": "https://api.spotify.com/v1/me/shows?offset=0&limit=20",    "limit": 20,    "next": "https://api.spotify.com/v1/me/shows?offset=1&limit=1",    "offset": 0,    "previous": "https://api.spotify.com/v1/me/shows?offset=1&limit=1",    "total": 4,    "items": [      {        "added_at": "string",        "added_by": {          "external_urls": {            "spotify": "string"          },          "href": "string",          "id": "string",          "type": "user",          "uri": "string"        },        "is_local": false,        "item": {          "album": {            "album_type": "compilation",            "total_tracks": 9,            "available_markets": ["CA", "BR", "IT"],            "external_urls": {              "spotify": "string"            },            "href": "string",            "id": "2up3OPMp9Tb4dAKM2erWXQ",            "images": [              {                "url": "https://i.scdn.co/image/ab67616d00001e02ff9ca10b55ce82ae553c8228",                "height": 300,                "width": 300              }            ],            "name": "string",            "release_date": "1981-12",            "release_date_precision": "year",            "restrictions": {              "reason": "market"            },            "type": "album",            "uri": "spotify:album:2up3OPMp9Tb4dAKM2erWXQ",            "artists": [              {                "external_urls": {                  "spotify": "string"                },                "href": "string",                "id": "string",                "name": "string",                "type": "artist",                "uri": "string"              }            ]          },          "artists": [            {              "external_urls": {                "spotify": "string"              },              "href": "string",              "id": "string",              "name": "string",              "type": "artist",              "uri": "string"            }          ],          "available_markets": ["string"],          "disc_number": 0,          "duration_ms": 0,          "explicit": false,          "external_ids": {            "isrc": "string",            "ean": "string",            "upc": "string"          },          "external_urls": {            "spotify": "string"          },          "href": "string",          "id": "string",          "is_playable": false,          "linked_from": {          },          "restrictions": {            "reason": "string"          },          "name": "string",          "popularity": 0,          "preview_url": "string",          "track_number": 0,          "type": "track",          "uri": "string",          "is_local": false        },        "track": {          "album": {            "album_type": "compilation",            "total_tracks": 9,            "available_markets": ["CA", "BR", "IT"],            "external_urls": {              "spotify": "string"            },            "href": "string",            "id": "2up3OPMp9Tb4dAKM2erWXQ",            "images": [              {                "url": "https://i.scdn.co/image/ab67616d00001e02ff9ca10b55ce82ae553c8228",                "height": 300,                "width": 300              }            ],            "name": "string",            "release_date": "1981-12",            "release_date_precision": "year",            "restrictions": {              "reason": "market"            },            "type": "album",            "uri": "spotify:album:2up3OPMp9Tb4dAKM2erWXQ",            "artists": [              {                "external_urls": {                  "spotify": "string"                },                "href": "string",                "id": "string",                "name": "string",                "type": "artist",                "uri": "string"              }            ]          },          "artists": [            {              "external_urls": {                "spotify": "string"              },              "href": "string",              "id": "string",              "name": "string",              "type": "artist",              "uri": "string"            }          ],          "available_markets": ["string"],          "disc_number": 0,          "duration_ms": 0,          "explicit": false,          "external_ids": {            "isrc": "string",            "ean": "string",            "upc": "string"          },          "external_urls": {            "spotify": "string"          },          "href": "string",          "id": "string",          "is_playable": false,          "linked_from": {          },          "restrictions": {            "reason": "string"          },          "name": "string",          "popularity": 0,          "preview_url": "string",          "track_number": 0,          "type": "track",          "uri": "string",          "is_local": false        }      }    ]  },  "tracks": {    "href": "https://api.spotify.com/v1/me/shows?offset=0&limit=20",    "limit": 20,    "next": "https://api.spotify.com/v1/me/shows?offset=1&limit=1",    "offset": 0,    "previous": "https://api.spotify.com/v1/me/shows?offset=1&limit=1",    "total": 4,    "items": [      {        "added_at": "string",        "added_by": {          "external_urls": {            "spotify": "string"          },          "href": "string",          "id": "string",          "type": "user",          "uri": "string"        },        "is_local": false,        "item": {          "album": {            "album_type": "compilation",            "total_tracks": 9,            "available_markets": ["CA", "BR", "IT"],            "external_urls": {              "spotify": "string"            },            "href": "string",            "id": "2up3OPMp9Tb4dAKM2erWXQ",            "images": [              {                "url": "https://i.scdn.co/image/ab67616d00001e02ff9ca10b55ce82ae553c8228",                "height": 300,                "width": 300              }            ],            "name": "string",            "release_date": "1981-12",            "release_date_precision": "year",            "restrictions": {              "reason": "market"            },            "type": "album",            "uri": "spotify:album:2up3OPMp9Tb4dAKM2erWXQ",            "artists": [              {                "external_urls": {                  "spotify": "string"                },                "href": "string",                "id": "string",                "name": "string",                "type": "artist",                "uri": "string"              }            ]          },          "artists": [            {              "external_urls": {                "spotify": "string"              },              "href": "string",              "id": "string",              "name": "string",              "type": "artist",              "uri": "string"            }          ],          "available_markets": ["string"],          "disc_number": 0,          "duration_ms": 0,          "explicit": false,          "external_ids": {            "isrc": "string",            "ean": "string",            "upc": "string"          },          "external_urls": {            "spotify": "string"          },          "href": "string",          "id": "string",          "is_playable": false,          "linked_from": {          },          "restrictions": {            "reason": "string"          },          "name": "string",          "popularity": 0,          "preview_url": "string",          "track_number": 0,          "type": "track",          "uri": "string",          "is_local": false        },        "track": {          "album": {            "album_type": "compilation",            "total_tracks": 9,            "available_markets": ["CA", "BR", "IT"],            "external_urls": {              "spotify": "string"            },            "href": "string",            "id": "2up3OPMp9Tb4dAKM2erWXQ",            "images": [              {                "url": "https://i.scdn.co/image/ab67616d00001e02ff9ca10b55ce82ae553c8228",                "height": 300,                "width": 300              }            ],            "name": "string",            "release_date": "1981-12",            "release_date_precision": "year",            "restrictions": {              "reason": "market"            },            "type": "album",            "uri": "spotify:album:2up3OPMp9Tb4dAKM2erWXQ",            "artists": [              {                "external_urls": {                  "spotify": "string"                },                "href": "string",                "id": "string",                "name": "string",                "type": "artist",                "uri": "string"              }            ]          },          "artists": [            {              "external_urls": {                "spotify": "string"              },              "href": "string",              "id": "string",              "name": "string",              "type": "artist",              "uri": "string"            }          ],          "available_markets": ["string"],          "disc_number": 0,          "duration_ms": 0,          "explicit": false,          "external_ids": {            "isrc": "string",            "ean": "string",            "upc": "string"          },          "external_urls": {            "spotify": "string"          },          "href": "string",          "id": "string",          "is_playable": false,          "linked_from": {          },          "restrictions": {            "reason": "string"          },          "name": "string",          "popularity": 0,          "preview_url": "string",          "track_number": 0,          "type": "track",          "uri": "string",          "is_local": false        }      }    ]  },  "type": "string",  "uri": "string"}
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