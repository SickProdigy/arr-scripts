# README

## Requirements

Container: <https://docs.linuxserver.io/images/docker-lidarr>  

## Installation/setup

Open a linked script and save its **raw contents**, rather than the HTML page,
when downloading it. Relative links use whichever checkout or mirror you are
viewing; the [public GitHub mirror](https://github.com/SickProdigy/arr-scripts)
is available for public downloads.

1. Add 2 volumes to your container
   `/custom-services.d` and `/custom-cont-init.d` (do not map to the same local folder...)
   Docker Run Example:<br>
   `-v /path/to/preferred/local/folder-01:/custom-services.d`<br>
   `-v /path/to/preferred/local/folder-02:/custom-cont-init.d`
2. Download [scripts_init.bash](scripts_init.bash) and place it into the following folder:
   `/custom-cont-init.d`
3. Start your container and wait for the application to load
4. Optional: Customize the configuration by modifying the following file `/config/extended.conf`
5. Restart the container
  
## Standard download paths

Mount your download directory at `/downloads` inside Lidarr, with read/write
access for the container user. New configurations and blank-setting fallbacks use:

```bash
downloadPath="/downloads/lidarr/downloads"
importPath="/downloads/lidarr/import"
```

These are the Deezer/TIDAL working and blackhole import folders. Existing
explicit paths remain valid; updating does not relocate files or overwrite your
configuration. If you change `importPath`, keep Lidarr's blackhole download
client folder aligned with it. Soulseek uses `/downloads/soulseek` as described
in the [Soulseek setup below](#optional-soulseek-downloads).

### Optional web dashboard

The shared [arr-scripts dashboard](../universal/readme.md#optional-web-dashboard)
can run ReplayGain, lyrics, ratings, release-group, and library-audit tasks while
showing their status and logs. It is disabled by default and uses container port
`8687` when enabled; Lidarr continues using `8686`.

On the MusicBrainz tab, paste an Apple Music artist URL and choose **Find or add artist**. A matching Apple Music relationship opens the existing artist. If the lookup succeeds without a match, the dashboard opens the prefilled artist editor. **Compare releases** uses the linked artist when available. Review possible duplicates before saving in MusicBrainz.

The missing-catalog worker checks a small batch hourly. To prioritize a monitored artist with an Apple Music link, search for them in **Monitored artist catalog** and select **Scan now** or **Rescan**. Failed artists retry automatically, oldest failure first. Interrupted comparisons reuse successful lookups for up to 30 days. Two consecutive MusicBrainz rate-limit or availability failures pause comparisons for one hour.

### Optional Soulseek downloads

To download missing albums through Soulseek, run slskd or Nicotine+ with its
[API plugin](../universal/readme.md#nicotine-plugin-settings). Share its completed-download
folder with Lidarr at `/downloads/soulseek`, then add to `/config/extended.conf`:

```bash
enableSoulseek="true"
soulseekClient="nicotine"
soulseekUrl="http://nicotineplus:12339"
soulseekApiKey="YOUR_API_KEY"
soulseekDownloadPath="/downloads/soulseek"
dlClientSource="all" # Deezer/TIDAL with Soulseek fallback
```

For slskd, change the client to `slskd` and URL to `http://slskd:5030`, using its
read/write API key. Keep both containers on the same network and restart Lidarr.
Lidarr's Usenet Blackhole client must watch `importPath`; use `dlClientSource="soulseek"` for Soulseek only.

See the [shared client setup](../universal/readme.md) for client installation and mount examples.

### Ratings automation

SonicRatings fills unrated imported songs in Navidrome/Subsonic. Both rating tools
are installed automatically. Add these settings to `/config/extended.conf`:

```bash
enableRatings="true"
subsonicUrl="http://navidrome:4533"
subsonicUsername="your_subsonic_user"
subsonicPassword="your_subsonic_password"
ratingsProvider="musicbrainz"
```

For Last.fm, use `ratingsProvider="lastfm"` and set `lastfmApiKey`. Other supported
providers are `spotify` (`spotifyClientId`, `spotifyClientSecret`), `tidal`
(`tidalClientId`, `tidalClientSecret`), and `discogs` (optional `discogsToken`;
`discogsInheritAlbumRating="true"` allows album ratings to be applied to tracks).

To contribute eligible ratings and genres to MusicBrainz too, enable the
MusicBrainz helper and add your account credentials:

```bash
enableMusicBrainzHelper="true"
musicBrainzUsername="your_musicbrainz_user"
musicBrainzPassword="your_digest_token"
```

Generate the Digest token under MusicBrainz **Account > Applications** and use it
as the password. OAuth remains optional; when configured, Lidarr logs provide the
approval URL and completion command. Either tool can be enabled independently.

Preview a backfill of your existing library, then apply it:

```bash
bash /config/extended/Ratings.bash --library --preview
bash /config/extended/Ratings.bash --library
```

The background service keeps processing new imports while a manual preview runs.

### Preserve download-source names

arr-scripts stores `Deezer`, `Tidal`, `Soulseek`, or `Deemix` in Lidarr's release-group field so **Organize & Rename** keeps that source at the end of the filename. To preview repairs for existing files whose trusted source is already present in the filename:

```bash
python3 /config/extended/python/ReleaseGroups.py
```

Review the output, then apply the metadata repairs with `--apply`. This changes Lidarr's stored release group; it does not rename files.

## Updating

Updating is a bit more cumbersome. To update, do the following:

1. Review the latest [extended.conf](extended.conf) options and merge the ones you need into your local `/config/extended.conf`, preserving credentials and custom settings.
2. Restart the container, wait for it to fully load the application.
3. Restart the container again, for the new scripts to activate.

This configuration does its best to update everything automatically, but with how the core system is designed, the new scripts will not take affect until a second restart is completed because the container copies/uses the previous versions of the script for execution on the first restart.

## Uninstallation/Removal  

1. Remove the 2 added volumes and delete the contents<br>
   `/custom-services.d` and `/custom-cont-init.d`
1. Delete the `/config/extended.conf` file
1. Delete the `/config/extended` folder and it's contents
1. Remove any Arr app customizations manually.

## Support
[Issues](https://github.com/SickProdigy/arr-scripts/issues)

## Troubleshooting

### Prowlarr indexer TLS failures

An HTTP 500 from a Lidarr indexer URL such as `http://prowlarr:9696/<id>/api` does not necessarily mean Lidarr cannot reach Prowlarr. Check the response body. Messages such as `The SSL connection could not be established` or `The remote certificate was rejected` mean Prowlarr reached the upstream indexer but rejected its certificate.

Open Prowlarr, locate the indexer matching the numeric `<id>` in the proxy URL, and test it there. Correct the indexer URL or certificate problem, or disable that indexer. Do not publish the `apikey` query value when sharing logs.

### Spotify import-list failures

Spotify import-list failures have two common causes:

* A timeout while contacting `spotify.lidarr.audio` indicates that the renewal service or network path did not respond. Retry later and verify DNS, proxy, and firewall access.
* HTTP 400 with `Invalid token` means the stored refresh token is invalid or revoked. Reauthenticate the Spotify import list, or disable it until authentication is restored.

Saved Albums, Followed Artists, and Playlist imports may each repeat the same underlying authentication error. Diagnose the first renewal response rather than treating every import-list error as a separate failure. Keep refresh tokens and renewal URLs containing tokens out of logs and issue reports. An `Invalid token` response alone does not establish that the Spotify account tier is the cause.

### ReplayGain

ReplayGain support is handled by the standalone `ReplayGainTagger.bash` Lidarr custom script, not by Beets. When `enableReplaygainTags="true"`, AutoConfig registers it for Lidarr release-import and upgrade events, so it runs after the album is in its final Lidarr library path. This covers arr-scripts audio downloads, ordinary Lidarr imports, manual imports, and upgrades/replacements whether Beets is enabled or disabled.

ReplayGain writes loudness metadata tags only. It does not normalize, transcode, or modify audio samples. Players that support ReplayGain use those tags during playback. Partial library coverage can cause large volume jumps: tagged modern albums may be attenuated by 8-10 dB while untagged tracks play at full volume, which is especially noticeable during shuffle and CarPlay playback.

Configuration options in `/config/extended.conf`:

* `enableReplaygainTags`: enables post-import ReplayGain tagging.
* `replaygainTargetLoudness`: target loudness in LUFS. The default is `-18`, the ReplayGain 2.0 standard. This may sound quieter than untagged files; use a higher player preamp/amplifier setting if desired rather than silently changing the scanner target.
* `replaygainThreads`: positive integer or `MAX`, controls parallel album jobs for explicit backfill workflows. Normal Lidarr events process one imported album folder.
* `replaygainPreserveMtime`: preserves file modified times while writing metadata tags.
* `replaygainClipMode`: `n` disables clipping protection, `p` protects positive gain values, and `a` protects all gain values.
* `replaygainTruePeak`: enables inter-sample true-peak measurement when set to `true`.
* `replaygainMaxPeak`: maximum playback peak in dB when clipping protection is applied. For example, `-1` provides 1 dB of true-peak headroom.

Use track gain for shuffle, playlists, and mixed playback. Use album gain when listening to full albums so intentional track-to-track dynamics are preserved. The script writes both track and album tags for supported formats. Some clients, including current Amperfy releases, always use track gain even though they import album-gain metadata.

Existing libraries are not backfilled automatically during updates. To inspect current coverage without writing tags:

```bash
/config/extended/ReplayGainTagger.bash --audit --path /music
```

To perform a dry-run backfill audit:

```bash
/config/extended/ReplayGainTagger.bash --backfill --dry-run --path /music
```

To explicitly backfill `/music`, writing ReplayGain metadata tags:

```bash
/config/extended/ReplayGainTagger.bash --backfill --path /music
```

The audit reports complete track+album tag coverage, partial tags, untagged files, unreadable or unsupported files, and albums with mixed tag coverage.

To repair missing or partial tags from a saved audit:

```bash
/config/extended/ReplayGainTagger.bash --repair-audit /config/logs/replaygain-audit.log --dry-run --path /music
```

Remove `--dry-run` to apply. This processes affected albums together, checks the resulting tags, and skips albums already complete when resumed. Loose files outside album folders are reported for review.


Set `enableReplaygainMaintenance="true"` (default `false`) for automatic audit and repair every `replaygainMaintenanceDays` days (default `30`). ReplayGain tagging must also be enabled. The first run starts when enabled. Logs: `/config/logs/replaygain-maintenance.log`; latest audit: `/config/extended/replaygain/maintenance-audit.log`. Audits record start/end times and elapsed seconds.

## Features

<table>
  <tr>
    <td><img src="https://github.com/RandomNinjaAtk/docker-lidarr-extended/raw/main/.github/lidarr.png" width="150"></td>
    <td><img src="https://github.com/RandomNinjaAtk/docker-lidarr-extended/raw/main/.github/plus.png" width="75"></td>
    <td><img src="https://github.com/RandomNinjaAtk/docker-lidarr-extended/raw/main/.github/music.png" width="150"></td>
    <td><img src="https://github.com/RandomNinjaAtk/docker-lidarr-extended/raw/main/.github/plus.png" width="75"></td>
    <td><img src="https://github.com/RandomNinjaAtk/docker-lidarr-extended/raw/main/.github/video.png" width="150"></td>
  </tr>
 </table>

* Downloading **Music** using online sources for use in popular applications (Plex/Kodi/Emby/Jellyfin):
  * Completely automated
  * Searches for downloads based on Lidarr's album missing & cutoff list
  * Downloads using a third party download client automatically
  * FLAC (lossless) / MP3 (320/128) / AAC (320/96) Download Quality
  * Can convert Downloaded FLAC files to preferred audio format and bitrate before import into Lidarr
  * Notifies Lidarr to automatically import downloaded files
  * Music is properly tagged and includes coverart before Lidarr Receives them
  * Can pre-match and tag files using Beets
  * Can add ReplayGain 2.0 track and album metadata tags after Lidarr import
  * Can add top artists from online services
  * Can add artists related to your artists in your existing Library
  * Can notify Plex application to scan the individual artist folder after successful import, thus increasing the speed of Plex scanning and reducing overhead
* Downloading **Music Videos** using online sources for use in popular applications (Plex/Kodi/Emby/Jellyfin):
  * Completely automated
  * Searches Lidarr Artists (musicbrainz) video recordings for videos to download
  * Saves videos in MKV format by default
  * Downloads using Highest available quality for both audio and video
  * Saves thumbnail of video locally for Plex/Kodi/Jellyfin/Emby usage
  * Embed subtitles if available matching desired language
  * Automatically Add Featured Music Video Artists to Lidarr
  * Writes metadata into Kodi/Jellyfin/Emby compliant NFO file
    * Tagged Data includes
      * Title (musicbrainz)
      * Year (upload year/release year)
      * Artist (Lidarr)
      * Thumbnail Image (service thumbnail image)
      * Artist Genere Tags (Lidarr)
  * Embeds metadata into Music Video file
    * Tagged Data includes
      * Title (musicbrainz)
      * Year (upload year/release year)
      * Artist (Lidarr)
      * Thumbnail Image (service thumbnail image)
      * Artist Genere Tags (Lidarr)
* Queue Cleaner Script
  * Automatically removes downloads that have a "warning" or "failed" status that will not auto-import into Lidarr, which enables Lidarr to automatically re-search for the album
* Unmapped Folder Cleaner Script
  * Automatically deletes folders that are not mapped in Lidarr
* ARLChecker Script
  * Checks Deezer ARL set in extended.conf at set interval for validity
  * Reports ARL status in text file
  * Optional Telegram bot with ability to set token from the chat
  * Optional Pushover and ntfy notification upon ARL token expiration

For source and updates, visit the [repository overview](../README.md).

### Audio & Video (Plex Example)

![plex](https://github.com/RandomNinjaAtk/docker-lidarr-extended/raw/main/.github/plex.png)

### Video Example (Kodi)

![kodi](https://github.com/RandomNinjaAtk/docker-lidarr-extended/raw/main/.github/kodi-music-videos.png)

## Credits

* [LinuxServer.io Team](https://github.com/linuxserver/docker-lidarr)
* [Lidarr](https://lidarr.audio/)
* [Beets](https://beets.io/)
* [Deemix download client](https://deemix.app/)
* [Tidal-Media-Downloader client](https://github.com/yaronzz/Tidal-Media-Downloader)
* [rsgain](https://github.com/complexlogic/rsgain)
* [Algorithm Implementation/Strings/Levenshtein distance](https://en.wikibooks.org/wiki/Algorithm_Implementation/Strings/Levenshtein_distance)
* [ffmpeg](https://ffmpeg.org/)
* [yt-dlp](https://github.com/yt-dlp/yt-dlp)
* [SMA Conversion/Tagging Automation Script](https://github.com/mdhiggins/sickbeard_mp4_automator)
* [Freyr](https://github.com/miraclx/freyr-js)
## MusicBrainz helper

See [MusicBrainz helper setup](musicbrainz-genres.md) to contribute genres
from imported Tidal/Deezer files or Beets to release groups, release editions and
recordings. Set `enableMusicBrainzHelper="true"` and your MusicBrainz credentials
in `extended.conf`; the normal installer includes the helper and background worker.

## Optional background lyrics

Successful metadata tagging queues lyrics locally. The independent worker calls
LRCMux directly, embeds results, and preserves existing lyrics without delaying
downloads/imports. See [configuration and behavior](lyrics.md).
Set `enableLyricsMaintenance="true"` for a periodic scan of existing songs missing
lyrics. Scan and worker logs are `lyrics-maintenance.log` and `lyrics.log` in
`/config/logs`.

## Optional library maintenance

Set `enableLibraryMaintenance="true"` to use the pinned `navidrome-scripts` package
(currently `0.14.0`), then restart for setup.
The default is disabled. This adds weekly read-only unmapped-file reports and a
worker for explicitly approved metadata jobs; optional full date audits stay off.
See [review, import and approval commands](https://gitea.rcs1.top/sickprodigy/navidrome-scripts#optional-maintenance-with-arr-scripts).
Logs are in `/config/logs/library-maintenance.log`, with reports and job status under
`/config/extended/library-maintenance/`. Beets previews do not write tags; ReplayGain
is verified and lyrics are queued separately. No files are automatically moved or deleted.

Reviewed album renames use separate `--rename-plan ALBUM_ID OUTPUT`,
`--rename-apply PLAN JOURNAL` and `--rename-verify PLAN JOURNAL` actions on
`LibraryMaintenance.bash`. Set `libraryMaintenanceNavidromePrefix` to the path prefix
shown by Navidrome (for example `Music-Library`) and use your configured Subsonic
credentials. Complete a full Navidrome scan between tag repairs and renaming, then
another full scan before verification. See the helper's [rename instructions](https://gitea.rcs1.top/sickprodigy/navidrome-scripts#album-folder-and-filename-repairs).
To undo a rename, use `--rename-rollback-plan PLAN JOURNAL OUTPUT`, review the output,
then `--rename-rollback PLAN JOURNAL`. After a new full Navidrome scan, run
`--rename-rollback-verify PLAN JOURNAL` with the rollback plan and journal.

Missing core metadata can be reviewed with `LibraryMaintenance.bash --tags-plan ALBUM_ID OUTPUT`,
then explicitly applied with `--tags-apply PLAN JOURNAL` or restored with
`--tags-rollback JOURNAL`. See the helper's [metadata instructions](https://gitea.rcs1.top/sickprodigy/navidrome-scripts#missing-metadata).

## Existing album artwork


Preview converting older album artwork names to `cover.jpg`:

```bash
docker exec -u 1000:1006 lidarr python3 /config/extended/python/ArtworkMigration.py --path /music
```

Add `--apply` to migrate. Only byte-identical artwork duplicates are removed;
different images, artist artwork, NFO files and audio files are preserved.
