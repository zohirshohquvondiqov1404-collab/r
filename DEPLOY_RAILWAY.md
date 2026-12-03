# Deploying to Railway

## 1. Publish the project to GitHub

In VS Code, open **Source Control**, initialize a Git repository, then use
**Publish to GitHub**. Check that `users.sqlite3` is not included: it contains
local account data and is excluded by `.gitignore`.

## 2. Create the Railway service

1. Sign in to Railway and choose **New Project → Deploy from GitHub repo**.
2. Select the repository containing `server.py`. Railway detects the Python
   app automatically from that file.
3. In the service's **Settings → Deploy**, check that the start command is
   `python server.py`; set it manually if Railway did not detect it.
4. Set the healthcheck path to `/health`.

## 3. Add persistent storage

Create a Railway Volume, connect it to the app service, and set its mount path
to `/data`. Railway sets `RAILWAY_VOLUME_MOUNT_PATH` automatically; the server
stores `users.sqlite3` there. Do not run multiple app replicas with this SQLite
database.

## 4. Enable HTTPS and get a public URL

In the service's **Variables**, set `COOKIE_SECURE=true`. Then open
**Settings → Networking → Generate Domain** and use the resulting `https://`
URL to test registration, sign-in, the daily question, and moments.

## Existing local users

Deploying does not copy local users or posts to Railway. Keep `users.sqlite3`
private; do not commit it to GitHub or upload it as a website file. If you need
to preserve existing accounts, back up the database and migrate it to the
Railway Volume using a private transfer before inviting users.

The current app is a small prototype, not a fully production-hardened social
network. Add moderation/reporting, backups, and abuse protection before opening
it to a large public audience. Never publish payment card numbers on the site.
