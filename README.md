<p align="center">
  <img src="web/audio-metadati-manager-logo.png" alt="Audio Metadata Manager" width="180">
</p>

# Audio Metadata Manager

Audio Metadata Manager is a web-based application for managing your music library's metadata and album artwork. Python (via [mutagen](https://mutagen.readthedocs.io/)) performs all the audio operations, while PHP provides the web/API layer and a modern responsive interface built with HTML5, Bootstrap 5 and vanilla JavaScript.

A command-line interface (CLI) for the same Python core is also included.

## Version

**1.3.0** — Added FFmpeg audio conversion (MP3, FLAC, M4A/AAC, OPUS, WAV) with metadata and cover transfer, plus definitive single and bulk deletion of audio files.

## Changelog

### 1.3.0
- **Audio conversion**: convert single or multiple tracks to MP3, FLAC, M4A/AAC, OPUS or WAV via FFmpeg, with configurable bitrate and MP3 VBR quality
- **Metadata transfer**: original tags (title, artist, album, album artist, year, track, total, genre) are carried over to the converted file
- **Cover transfer**: embedded cover art is transferred to the converted file (except WAV)
- **Collision avoidance**: converted files are saved as `stem_converted_N.ext` when the target name already exists; originals are never overwritten
- **Atomic publishing**: converted output is published atomically; temporary files are cleaned up on failure
- **Definitive deletion**: delete a single track from the details panel or multiple selected tracks, with confirmation dialog and partial-failure reporting
- **Library auto-refresh**: the track list updates automatically after conversion or deletion without reloading the page

### 1.2.0
- **Audio player**: global HTML5 player with play/pause, next/previous, seek bar, current time/duration, volume/mute
- **Per-track play button**: dedicated always-visible column with Play/Pause button for each track
- **Single-track playback**: only one track plays at a time; starting a new track stops the previous one
- **Range request support**: audio endpoint serves MP3, FLAC, M4A with HTTP Range for seeking

## Features

- Web-based audio metadata management
- Command-line interface (CLI) included
- Supported formats: MP3, FLAC, M4A/AAC, OPUS, WAV
- Edit metadata: title, artist, album, album artist, track number, total tracks, genre, year
- Bulk editing of multiple tracks at once
- Search across title, artist, album, genre and filename
- Filter by format and status (unsaved/saved)
- **Built-in audio player**: play tracks directly from the library with a global HTML5 player (play/pause, next/previous, seek/progress bar, current time/duration, volume/mute); per-track Play/Pause button; single-track playback
- **Audio conversion** (FFmpeg): single-track conversion from the details panel and bulk conversion of selected tracks; output formats MP3, FLAC, M4A/AAC, OPUS, WAV; bitrate and MP3 VBR quality options; metadata and embedded cover transfer; lossy-to-lossy quality warning; collision avoidance; atomic publishing
- **Definitive deletion**: single-track deletion from the details panel and bulk deletion of selected tracks; confirmation dialog; partial-failure reporting; library auto-refresh after deletion
- Album-level cover management:
  - A **Scegli copertina** button in every album header in the Artists view
  - The cover selector lists JPEG/JPG images from the folders of the album tracks; **Upload Cover** adds a new JPEG with a free name and never overwrites existing images
  - Confirming the selection applies it to the whole album in one operation: the image is written as the external `cover.jpeg` in every album folder and embedded in the metadata of every album track
  - Previous `cover.*` / `cpver.*` variants are preserved: before installing the new cover, each old variant is renamed to a unique five-letter name with the original extension
  - Cover selection, upload and removal are no longer available in Track Details or Bulk Edit; all other metadata editing in those windows is unchanged
  - No automatic cover downloads from the Internet
- Clear unsaved/saved status indicators
- Elegant, responsive dark UI (desktop, notebook, tablet)
- Usable over a local network (LAN)

## Screenshots

### Main interface

![alt text](screenshots/preview.png)

## Architecture

```
Browser
   |
   v
HTML + Bootstrap + JavaScript
   |
   v
PHP API
   |
   v
Python audio core (mutagen + FFmpeg)
   |
   v
Audio files
```

- **Browser** – the responsive interface built with HTML5, Bootstrap 5 and vanilla JavaScript.
- **PHP API** – validates input, secures paths, and executes the Python core as a subprocess. It is the only web-facing layer.
- **Python core** – `python/core.py` reads and writes audio metadata and embedded covers using mutagen; `python/convert.py` drives FFmpeg for audio conversion. The `python/comm.py` module exposes a JSON command-line interface that PHP calls.
- **Audio files** – never re-encoded for metadata/cover edits; only metadata tags and embedded artwork are modified, and only when you explicitly save. Conversion creates a new file next to the original and never modifies the source.

## Requirements

| Component | Requirement |
|-----------|-------------|
| Python | 3.8 or newer |
| PHP | 8.0 or newer |
| Python package | `mutagen` (see `requirements.txt`) |
| FFmpeg / FFprobe | required for audio conversion |
| Browser | A modern browser (Chrome, Firefox, Safari, Edge) |
| OS | Linux, macOS, or Windows (PHP and Python must be installed) |

No PHP extensions or Composer are required. The application uses only the PHP built-in web server.

## Installation

### Docker (Recommended)

The easiest way to run the application is using Docker Compose. The `Dockerfile` installs PHP, Python, pip, venv and FFmpeg.

#### Quick Start (uses default `./music` folder in the project)

```bash
git clone <repository-url>
cd audio-metadati-manager
mkdir -p music          # create a music folder in the project (or use your own)
docker compose up -d --build
```

Then open [http://localhost:8000](http://localhost:8000) in your browser.

#### Using Your Own Music Folder (Recommended)

For a persistent library outside the project, configure an absolute path on your host:

1. **Create your local configuration**

   ```bash
   cp .env.example .env
   ```

2. **Edit `.env` and set `MUSIC_PATH` to the absolute path of your music folder**

   ```bash
   # macOS / Linux
   MUSIC_PATH=/home/yourname/audio-metadati-manager/music

   # Windows (use forward slashes)
   MUSIC_PATH=C:/Users/yourname/audio-metadati-manager/music

   # Linux server
   MUSIC_PATH=/srv/audio-metadati-manager/music
   ```

   > **Important:** Use an **absolute path** on the host. Docker Compose does **not** expand `~` (tilde).
   > The folder **must already exist** on the host. If it doesn't exist, Docker will create an empty one.

3. **Start the application**

   ```bash
   docker compose up -d --build
   ```

4. **Access the application**

   Open your browser and go to: [http://localhost:8000](http://localhost:8000)

#### Portainer Deployment

The application works with Portainer. Since Portainer manages Docker Compose stacks, you have two options:

**Option A: Stack from Repository (Recommended)**

1. In Portainer, go to **Stacks** → **Add stack**
2. Set **Name**: `audio-metadati-manager`
3. Set **Build method** to **Repository**
4. Enter your repository URL and branch
5. In **Environment variables**, add:
   - `MUSIC_PATH=/path/to/your/music` (absolute path on the **Portainer host**)
   - `PORT=8000` (optional, defaults to 8000)
6. Click **Deploy the stack**

> **Important for Portainer:** The `MUSIC_PATH` must be an **absolute path on the Portainer host** (the machine where Docker runs). Portainer does **not** expand `~` (tilde). The folder must exist on the Portainer host and be accessible to Docker.

**Option B: Stack from Local Compose File**

1. In Portainer, go to **Stacks** → **Add stack**
2. Set **Build method** to **Web editor**
3. Copy the contents of `docker-compose.yml` into the editor
4. In **Environment variables**, add:
   - `MUSIC_PATH=/path/to/your/music` (absolute path on the Portainer host)
   - `PORT=8000` (optional)
5. Click **Deploy the stack**

> **Note:** In Portainer, the "Build method: Web editor" uses the Compose file you paste. The `.env` file is **not** automatically read from the repository — you must add environment variables in the Portainer UI.

#### Default `./music` Folder (No Configuration)

If you don't create a `.env` file, the application falls back to a `music` folder in the project root:

```bash
git clone <repository-url>
cd audio-metadati-manager
mkdir music
docker compose up -d --build
```

This is convenient for quick testing but **not recommended for persistent libraries**.

#### Common Docker Commands

- View logs: `docker compose logs -f`
- Stop application: `docker compose down`
- Change host port: set `PORT=8080` in your `.env` (or in your shell) — `docker-compose.yml` already reads `${PORT:-8000}`.

#### Multiple Music Folders

By default the application reads a single music root (`MUSIC_PATH` → `/music`). If your music is spread over several disks, add the extra paths to `.env`:

```bash
MUSIC_PATH=/mnt/primary-disk/music
MUSIC_PATH_2=/mnt/secondary-disk/albums
MUSIC_PATH_3=/mnt/third-disk/field-recordings
```

| `.env` variable | inside the container |
|-----------------|----------------------|
| `MUSIC_PATH`    | `/music`             |
| `MUSIC_PATH_2`  | `/music-roots/music2`|
| `MUSIC_PATH_3`  | `/music-roots/music3`|

`MUSIC_PATH_2` and `MUSIC_PATH_3` are optional. After adding or changing a host path in `.env`, recreate the container:

```bash
docker compose up -d --build
```

Open the application and press **Cartelle musicali** in the toolbar to browse the mounted roots and register the folders you want in the library. The selected folders are stored in the `audio-data` Docker volume, so they survive container restarts and image rebuilds.

### Manual Installation (Non-Docker)

1. Create a Python virtual environment and install the dependency:

   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```

2. Install PHP 8.0+ (see below).

3. Install FFmpeg and FFprobe so audio conversion works:
   - Debian/Ubuntu: `sudo apt-get install ffmpeg`
   - macOS: `brew install ffmpeg`
   - Windows: download from [ffmpeg.org](https://ffmpeg.org/download.html)

### PHP Installation

- **Debian / Ubuntu**

  ```bash
  sudo apt-get update
  sudo apt-get install php python3 python3-venv python3-pip
  ```

- **macOS**

  ```bash
  brew install php python3
  ```

- **Windows**

  Download and install PHP from [php.net](https://www.php.net/downloads) and Python from [python.org](https://www.python.org/downloads/), then make sure both are available on your `PATH`.

Alternatively, use the provided `install.sh` script which checks PHP/Python, creates the virtual environment, installs `mutagen` and prepares the local configuration:

```bash
./install.sh
```

## Configuration

> **With Docker**, set `MUSIC_PATH` in `.env` (see [Docker setup](#docker-recommended)) and your host folder is mounted as `/music`, which the application reads automatically.

The application needs to know where your music library is. There are three ways to configure it, in order of precedence:

1. **Local configuration file** – copy the example and edit it:

   ```bash
   cp web/config.example.php web/config.local.php
   ```

   Then set your path in `web/config.local.php`:

   ```php
   define('AUDIO_LIBRARY_PATH', '/path/to/your/music');
   ```

   `web/config.local.php` is ignored by Git and never committed.

2. **Environment variable**

   ```bash
   export AUDIO_LIBRARY_OVERRIDE=/path/to/your/music
   ```

3. **No configuration** – if neither of the above is set, the application starts with an empty library and you can type a path directly in the web interface.

> Replace `/path/to/your/music` with the actual path of your music folder.

**Additional roots without Docker.** The same multi-root logic used in Docker can be enabled by hand with `AUDIO_MUSIC_ROOTS`, a comma separated list of `id:path` pairs. `AUDIO_LIBRARY_OVERRIDE` (or `AUDIO_LIBRARY_PATH`) stays the first root and keeps the identifier `music`:

```bash
export AUDIO_LIBRARY_OVERRIDE=/srv/music
export AUDIO_MUSIC_ROOTS=music2:/mnt/second-disk,music3:/mnt/third-disk
```

Where the registered folders are stored: in `AUDIO_DATA_DIR` when it is set, otherwise in the `data/` folder of the project. Set it to a persistent location if you run the application without Docker.

## Starting the Application

### Using the script

```bash
./start.sh
```

The server listens on `http://localhost:8000`. To use a different port:

```bash
./start.sh 8080
# or
PORT=8080 ./start.sh
```

### Manually

From the project root:

```bash
php -S 0.0.0.0:8000 -t web
```

- **Local access:** open `http://localhost:8000`
- **LAN access:** open `http://<your-ip>:8000` from another device on the same network (make sure your firewall allows the port)

The document root is the `web/` folder.

## Using the Web Interface

1. **Open the application** at `http://localhost:8000`.
2. **Configure the library** – the path is shown in the top bar. If it is empty, type your music path and press **SCAN**.
3. **Scan the directory** – click **SCAN** (or press Enter in the path box) to load the tracks.
4. **Browse tracks** – the table shows cover, track number, title, artist, album, genre, year, duration, filename and status.
5. **Search and filter** – type in the search box (title, artist, album, genre, filename) or use the format/status filters.
6. **Select the music folders** (optional, once) – click **Cartelle musicali** in the toolbar to browse the mounted roots and register the folders you want in the library.
7. **Play** – press the **Play** button of a track (artist/album tree or flat list) or of an album card. The header mini player takes over: it shows the title, and *Next* / *Previous* walk through the album (or through the visible list, when the playback was started from a single track of the flat list).
8. **Select a track** – click a row to open the details panel (side panel on desktop, off-canvas on mobile).
9. **Edit metadata** – change any field in the details panel. The row is highlighted and marked **UNSAVED**.
10. **Save changes** – click **Save** in the details panel, or use **Save** in the toolbar to save all pending changes at once.
11. **Bulk changes** – tick the checkboxes of several tracks, click **Edit Selected**, fill the metadata fields you want to change and press **Salva modifiche**. The fields are applied and saved in one operation. Cover selection is not part of Bulk Edit.
12. **Manage album covers** – in the Artists view, click **Scegli copertina** in an album header, choose an image (or upload a new one) and press **Apply**; no additional save is required.

## Audio Conversion (FFmpeg)

Conversion creates a new file next to the original and never modifies or overwrites the source file.

### Single-track conversion

1. Open the details panel of a track (click a row in the library).
2. Click **Converti** (Convert).
3. Choose the destination format (MP3, FLAC, M4A/AAC, OPUS, WAV).
4. Adjust bitrate (MP3, M4A, OPUS) or MP3 VBR quality (MP3 only) if shown.
5. Toggle **Embed cover** (enabled by default; not available for WAV).
6. Press **Convert**.

The converted file appears in the same folder as the original. A lossy-to-lossy warning is shown when both source and destination are lossy formats.

### Bulk conversion

1. Tick the checkboxes of the tracks you want to convert.
2. Click **Converti selezionati** (Convert selected) in the toolbar.
3. Choose format and options as above.
4. Press **Convert**.

Each track is converted independently. Results are reported per track (success, warnings, metadata transferred, cover transferred). The library refreshes automatically when conversion finishes.

### Supported output formats

| Format | Encoder | Bitrate | Quality (VBR) | Cover embed |
|--------|---------|---------|---------------|-------------|
| MP3 | libmp3lame | yes | yes (0-9) | yes |
| FLAC | flac | no | no | yes |
| M4A/AAC | aac | yes | no | yes |
| OPUS | libopus | yes | no | yes |
| WAV | pcm_s16le | no | no | no |

## Definitive Deletion

Deletion removes audio files permanently from disk. There is no undo.

### Single-track deletion

1. Open the details panel of a track.
2. Click **Elimina** (Delete).
3. Confirm in the dialog.

### Bulk deletion

1. Tick the checkboxes of the tracks you want to delete.
2. Click **Elimina selezionati** (Delete selected) in the toolbar.
3. Confirm in the dialog.

The dialog lists the tracks that will be deleted. If one of them is currently playing, a warning is shown. After confirmation, the files are deleted and the library refreshes automatically. Partial failures are reported: tracks that could not be deleted are listed with their error, while successfully deleted tracks are removed from the view.

## Cover Management

Cover management is centralized at album level in the Artists view.

- Each album card has a **Scegli copertina** button. It opens the shared cover selector and does not expand or collapse the album.
- The selector lists JPEG/JPG images (`.jpg`, `.jpeg`, `.JPG`, `.JPEG`, etc.) detected in the folders of the album tracks. **Upload Cover** adds a new JPEG to the album folder with a free name; existing images are never overwritten, and the upload is not applied automatically.
- Pressing **Apply** performs the only save operation for the cover: the selected image is written as `cover.jpeg` in every folder represented by the album and is embedded in the metadata of every track of that album. No additional single-track save is required.
- Existing `cover.*` / `cpver.*` images (`.jpg`, `.jpeg`, `.png`, `.webp`, case-insensitive) are preserved. Before installing the new external cover, every existing variant is renamed to a unique five-letter name with its original extension, except a `cover.jpeg` that already contains exactly the selected bytes: that file is left in place, other variants are still preserved, and no duplicate backup is created. `cover.jpeg` is the standard external cover filename.
- External updates are transactional: if a folder update fails, the previous covers are restored. If a track cannot be embedded, the operation reports a partial result while the successfully updated tracks keep the new cover.
- Track Details still shows the current cover preview, but it no longer offers cover selection, upload or removal. Bulk Edit has no cover controls; its metadata fields continue to work as before.
- The album selector offers selection and upload, not cover removal. The application never downloads covers from the Internet.

## Command-line Interface

The original CLI is still available and uses the same Python core:

```bash
source .venv/bin/activate
python3 metadati.py
```

It asks for a music folder, a global artist/album/year, and then the title and track number for every file, saving the tags directly.

To test the Python core directly:

```bash
.venv/bin/python python/comm.py list_tracks /path/to/your/music
```

## Project Structure

```
.
├── install.sh              # One-shot installation script
├── start.sh                # Web server startup script
├── Dockerfile              # Docker image (PHP, Python, FFmpeg)
├── docker-compose.yml      # Docker Compose configuration (reads MUSIC_PATH*)
├── .dockerignore           # Docker ignore rules
├── .env.example            # Template for .env — committed, no secrets
├── .env                    # Local Docker settings (ignored by Git)
├── requirements.txt        # Python dependencies (mutagen)
├── metadati.py             # Command-line interface
├── python/
│   ├── core.py             # Python audio core (metadata + covers, mutagen)
│   ├── comm.py             # JSON command-line bridge used by PHP
│   └── convert.py          # FFmpeg audio conversion engine
├── tests/
│   ├── test_scan.py        # Python pipeline tests (mutagen)
│   ├── test_convert.py     # FFmpeg conversion tests
│   └── test_delete.py      # delete.php endpoint tests
└── web/
    ├── index.php           # Main entry point (HTML + Bootstrap UI)
    ├── config.php          # Configuration loader (portable)
    ├── config.example.php  # Template for the local configuration
    ├── assets/
    │   ├── css/style.css   # Custom dark theme
    │   └── js/app.js       # Vanilla JavaScript + Fetch API
    └── api/
        ├── bootstrap.php       # Shared helpers (Python bridge, path checks, JSON)
        ├── library-roots.php   # Authorized music roots + safe relative paths
        ├── library-folders.php # Persistent list of registered folders
        ├── config.php          # GET  - application configuration (root + roots[])
        ├── browse.php          # GET  - list ONE directory level of a root
        ├── folders.php         # GET/POST - list / add / remove registered folders
        ├── library.php         # GET  - scan every registered folder and merge
        ├── tracks.php          # GET  - list tracks
        ├── metadata.php        # GET  - track metadata
        ├── save.php            # POST - save a track's metadata + optional cover
        ├── scan.php            # POST - scan a folder
        ├── bulk-update.php     # POST - bulk metadata / album cover / remove-cover
        ├── convert.php         # POST - convert one audio file via FFmpeg
        ├── delete.php          # POST - definitively delete one or more audio files
        ├── audio.php           # GET  - stream audio with Range support
        ├── cover.php           # GET  - serve cover images
        ├── upload-cover.php    # POST - upload a cover image for an album
        └── upload-album-cover.php # POST - store a new JPEG in the album folder
```

## API

All endpoints return JSON. Success responses use `"success": true`, errors use `"success": false` with an `"error"` message.

| Method | Endpoint | Purpose |
|--------|----------|---------|
| `GET` | `/api/config.php` | Return the application configuration (`library_path`, `roots[]`) |
| `GET` | `/api/browse.php?root=music2&path=Rock` | List one directory level inside an authorized root |
| `GET` | `/api/folders.php` | List the registered music folders |
| `POST` | `/api/folders.php` | `{"action":"add","root":"music2","path":"Rock"}` / `{"action":"remove","id":"f_..."}` |
| `GET` | `/api/library.php` | Scan every registered folder and return the merged, de-duplicated track list |
| `GET` | `/api/tracks.php?path=/folder` | Return the list of tracks in a folder |
| `GET` | `/api/metadata.php?path=/file` | Return the metadata of a single track |
| `POST` | `/api/save.php` | Save metadata (and cover) of a track |
| `POST` | `/api/scan.php` | Scan a folder and return its tracks |
| `POST` | `/api/bulk-update.php` | Bulk metadata save, album cover (`action:"cover"`), remove-cover (`action:"remove_cover"`) |
| `POST` | `/api/convert.php` | Convert one audio file via FFmpeg (`path`, `format`, `bitrate`, `quality`, `embed_cover`) |
| `POST` | `/api/delete.php` | Definitively delete one or more audio files (`paths` array) |
| `GET` | `/api/cover.php?path=/file` | Serve a cover image (folder JPEG or embedded) |
| `POST` | `/api/upload-album-cover.php` | Store a new JPEG in the album folder (`path`, `cover`); does not embed it |
| `GET` | `/api/audio.php?path=/file` | Stream audio with Range support |

The web interface applies covers only from the album header. The single-track `save.php` cover field and the `bulk-update.php` `remove_cover` action remain available at API level.

## Tests

Three test suites are provided:

- `tests/test_scan.py` — Python pipeline tests (mutagen): music file discovery, nested folders, folder covers, cover backup/preservation, album cover operations, Opus support, CLI de-duplication.
- `tests/test_convert.py` — FFmpeg conversion tests: probe, conversion to all formats, metadata/cover preservation, collision avoidance, temp cleanup, timeout and error handling, process group / signal handling.
- `tests/test_delete.py` — `delete.php` endpoint tests: single/multiple deletion, non-existent files, path outside library, path traversal, symlinks, unsupported extensions, duplicates, partial failures, JSON structure, no absolute paths exposed.

Run the Python tests:

```bash
python3 -m pytest tests/test_scan.py tests/test_convert.py tests/test_delete.py -q
```

`test_scan.py` runs without Docker and without FFmpeg. `test_convert.py` and `test_delete.py` require FFmpeg/FFprobe and a PHP server; they are skipped when those are unavailable. In the Docker container, run them with:

```bash
docker run --rm -v "$(pwd)/python:/app/python:ro" \
    -v "$(pwd)/tests:/app/tests:ro" \
    audio-metadati-manager:ffmpeg-test \
    /app/.venv/bin/python /app/tests/test_delete.py
```

JavaScript syntax can be checked with:

```bash
node --check web/assets/js/app.js
```

## Troubleshooting

- **`php: command not found`** – PHP 8.0+ is not installed or not on your `PATH`. See the PHP installation section.
- **`python3: command not found`** – Python 3.8+ is not installed or not on your `PATH`.
- **`No module named 'mutagen'`** – the virtual environment is missing the dependency. Run `./install.sh` or `pip install -r requirements.txt`.
- **`ffmpeg: command not found`** – FFmpeg is not installed. Audio conversion requires FFmpeg and FFprobe. Install them per your OS (see Manual Installation).
- **`Permission denied` on install/start** – the scripts must be executable: `chmod +x install.sh start.sh`.
- **Music directory inaccessible** – make sure the web server process can read the folder and that the path exists.
- **`Invalid library folder` / empty library** – check the path in `web/config.local.php`, the `AUDIO_LIBRARY_OVERRIDE` environment variable, or the path typed in the interface.
- **Port already in use** – start on another port: `./start.sh 8080`.
- **Browser cannot connect** – make sure the server is running and check the URL/port.
- **LAN access blocked** – allow the port in your firewall, and use your machine's LAN IP address.

## Contributing

The Python core lives in `python/core.py` (metadata and cover logic), `python/comm.py` (JSON bridge for PHP) and `python/convert.py` (FFmpeg conversion). The PHP API is in `web/api/`, and the frontend is in `web/index.php` plus `web/assets/`.

To test a change, start the server with `./start.sh` and exercise the interface, or call the Python core directly:

```bash
.venv/bin/python python/comm.py list_tracks /path/to/your/music
```

Please open an issue or a pull request on GitHub for bugs, improvements and documentation fixes.

## License

This project does not currently include a LICENSE file. Before publishing, choose an appropriate open-source license and add it, or contact the author to clarify the licensing terms.
