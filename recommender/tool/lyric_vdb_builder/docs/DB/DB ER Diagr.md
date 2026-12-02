# Music Recommendation Platform ER Diagram

```mermaid
erDiagram

    INGEST_RUNS {
        bigint id PK
        text source
        text market
        int playlist_limit
        timestamptz started_at
        timestamptz finished_at
        run_status status
    }

    SPOTIFY_USERS {
        text spotify_user_id PK
        text display_name
        text uri
        text external_url
    }

    PLAYLISTS {
        text spotify_playlist_id PK
        text name
        text description
        text owner_user_id FK
        bigint last_synced_run_id FK
        text snapshot_id
    }

    PLAYLIST_ITEMS {
        bigint id PK
        bigint run_id FK
        text spotify_playlist_id FK
        text spotify_track_id FK
        text added_by_user_id FK
        int item_position
        media_item_type item_type
    }

    SONGS {
        bigint id PK
        text canonical_key UK
        text title
        text normalized_title
        text primary_artist_text
        text isrc
    }

    TRACKS {
        text spotify_track_id PK
        bigint song_id FK
        text spotify_album_id FK
        text name
        text isrc
        int duration_ms
        int popularity
    }

    ALBUMS {
        text spotify_album_id PK
        text name
        text album_type
        text release_date
    }

    ARTISTS {
        text spotify_artist_id PK
        text name
        text normalized_name
    }

    TRACK_ARTISTS {
        text spotify_track_id FK
        text spotify_artist_id FK
        smallint artist_order
        boolean is_primary
    }

    LYRICS {
        bigint id PK
        bigint song_id FK
        text source
        text language_code
        lyrics_status status
        text lyrics_hash
    }

    LYRICS_CHUNKS {
        bigint id PK
        bigint lyrics_id FK
        int chunk_index
        int token_count
        text chunk_hash
    }

    EMBEDDINGS {
        bigint id PK
        bigint chunk_id FK
        text vector_store
        text vector_namespace
        text vector_id
        text model_name
        int dimensions
        embedding_status status
    }

    ENRICHMENT_JOBS {
        bigint id PK
        job_type job_type
        job_status status
        bigint song_id FK
        bigint lyrics_id FK
        bigint chunk_id FK
        text spotify_track_id FK
        text dedupe_key
    }

    INGEST_RUNS ||--o{ PLAYLISTS : syncs

    SPOTIFY_USERS ||--o{ PLAYLISTS : owns

    INGEST_RUNS ||--o{ PLAYLIST_ITEMS : creates

    PLAYLISTS ||--o{ PLAYLIST_ITEMS : contains

    SPOTIFY_USERS ||--o{ PLAYLIST_ITEMS : added_by

    SONGS ||--o{ TRACKS : canonical_song

    ALBUMS ||--o{ TRACKS : contains

    TRACKS ||--o{ PLAYLIST_ITEMS : appears_in

    TRACKS ||--o{ TRACK_ARTISTS : has

    ARTISTS ||--o{ TRACK_ARTISTS : performs

    SONGS ||--o{ LYRICS : has

    LYRICS ||--o{ LYRICS_CHUNKS : split_into

    LYRICS_CHUNKS ||--o{ EMBEDDINGS : embedded_as

    SONGS ||--o{ ENRICHMENT_JOBS : job_target

    LYRICS ||--o{ ENRICHMENT_JOBS : job_target

    LYRICS_CHUNKS ||--o{ ENRICHMENT_JOBS : job_target

    TRACKS ||--o{ ENRICHMENT_JOBS : job_target
```

## Data Flow

```text
Spotify API
    │
    ▼
ingest_runs
    │
    ▼
playlists
    │
    ▼
playlist_items
    │
    ▼
tracks
    │
    ▼
songs
    │
    ▼
lyrics
    │
    ▼
lyrics_chunks
    │
    ▼
embeddings
```

## Artist Relationship

```text
tracks
   │
   ▼
track_artists
   ▲
   │
artists
```

## Album Relationship

```text
albums
   │
   ▼
tracks
```

## NLP Pipeline

```text
lyrics_fetch
      │
      ▼
    lyrics

lyrics_nlp
      │
      ▼
 lyrics_chunks

lyrics_embed
      │
      ▼
  embeddings
```

## Recommendation Pipeline

```text
Playlist
    ▼
Track
    ▼
Song
    ▼
Lyrics
    ▼
Chunk
    ▼
Embedding
    ▼
Vector Database
    ▼
Semantic Search
    ▼
Music Recommendation
```
