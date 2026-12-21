# Privacy Policy — Eterland TikTok connector

Last updated: 21 December 2026

Eterland is open-source software that each person installs and runs on their own server. There is no central Eterland service: **no data is sent to the authors of Eterland**.

## Data the connector handles
- **TikTok access and refresh tokens**, obtained when the user connects their TikTok account (Login Kit). They are stored only on the user's own server, are never displayed, and are used only to upload drafts and read the status and statistics of the user's own videos.
- **Basic profile information** (`user.info.basic`: display name, avatar, open ID), used only to show which account is connected.
- **Video statistics** of the user's own videos (`video.list`, if enabled): views, likes, comments, shares, stored on the user's server to help them choose publishing times.
- **The video files** the user chose to upload.

## What the connector does not do
- It does not sell, share or send any data to third parties other than TikTok itself.
- It does not access other users' data.
- It does not publish or schedule content.

## Retention and deletion
Data stays on the user's server until the user deletes it. Disconnecting TikTok in Eterland deletes the stored tokens. Access can also be revoked from the TikTok app (Settings and privacy > Security > Apps and services).

Contact: open an issue on [github.com/corentinfaivre/eterland](https://github.com/corentinfaivre/eterland/issues).
