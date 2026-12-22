<!-- SPDX-FileCopyrightText: 2026 WebDAV Backup contributors -->

<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->

# Synology local deployment (issue #32)

Self-contained single-container variants of the test instance for the Synology Container Manager GUI. These are the local-deployment counterparts of the
pipeline harness in the parent directory. The pipeline compose files there stay named as they are on purpose: CI copies them from the pinned harness revision
(`PINNED_HARNESS_SHA`), so renaming them requires a coordinated pin bump and is a separate decision.

## Files

| File | Nextcloud | HTTP port | HTTPS port | | --- | --- | --- | --- | | `docker-compose.nc34.yml` | 34 | 34080 | 34443 | | `docker-compose.nc35.yml` | 35 |
35080 | 35443 |

Both variants run one `nextcloud` container with a SQLite database (`SQLITE_DATABASE`) and one volume (`nc-data`). `NEXTCLOUD_UPDATE=1` opens the image
entrypoint's initialization gate, which otherwise only runs when the first command argument starts with `apache` (the reset wrapper execs the entrypoint with
`/bin/bash`).

## Deploy

1. Copy the variant for your Nextcloud version into the project folder as `docker-compose.yml` (no copy-paste into the GUI editor needed).
1. Set `GITHUB_TOKEN` to a fine-grained PAT with Contents: Read on `johkoenig/nextcloud-webdavbackup` (the app is cloned from this private repository at every
   start). Optionally adjust `BACKUP_PASSWORD`, `APP_BRANCH`, or `NC_ENCRYPTION_MODE`.
1. Create the project in Container Manager with that folder as path and start it.
1. Watch the container log (Container → name → Protokoll): `[wdb-reset]` markers, then the image installation (`Installing with SQLite database`), then
   `[wdb-setup]` markers, ending with `Starting Apache now`.

Every start resets the instance completely: the wrapper wipes `/var/www/html` (config, data including the SQLite file, apps), the image entrypoint reinstalls,
and the app is cloned fresh from `APP_BRANCH`. Each start therefore takes several minutes until the server responds. `WDB_NO_RESET=1` keeps the existing state
for troubleshooting.

All values are synthetic; the self-signed certificate uses the fixed test name `example.com`; no personal infrastructure data (hostname, domain, IP) is stored
in these files. Endpoints after start:

- Web UI: `http://<nas>:34080` / `https://<nas>:34443` (admin / admin)
- Backup endpoint: `https://<nas>:34443/remote.php/webdavbackup/` (handle `backup`, password from `BACKUP_PASSWORD`)
- Test users: `testuser1` .. `testuser3` (password `testuserN-pass`), each with `data/documents/readme.txt`

Note: a browser GET on the backup root collection answers 501/412 by SabreDAV design (GET is only defined for files; conditional headers can fail the
precondition check). Use PROPFIND or a WebDAV client, not a browser GET. Windows Explorer WebDAV additionally blocks Basic Auth over self-signed HTTPS by
default; prefer curl or rclone.

## Read-only check script

`check-endpoint.sh` runs read-only PROPFIND/GET probes and prints a status table. It requires `curl` on the machine running the script (not inside the
container) and makes no changes:

```sh
./check-endpoint.sh https://<nas>:34443
# defaults can be overridden:
HANDLE=backup PASSWORD=secret TIMEOUT=30 USER=testuser1 ./check-endpoint.sh https://<nas>:34443
```

Exit code 0 means every probe returned its expected status; timeouts are reported as WARN and count as deviations. A FAIL on `data/documents/readme.txt` means
the dummy files are missing (known until a redeploy with the OCP-based file creation, commit 07336c7 or later). WARN/FAIL on the `files/<user>/` probes
localizes a storage-level hang (getMTime vs. directory listing vs. manifest generation).

## Check prompt for a local AI

```text
Check the running Nextcloud test instance at https://<nas>:34443 strictly read-only (PROPFIND/GET, curl -k, login
backup/<password from BACKUP_PASSWORD>). No changes, no redeploy, no repo access.
1) Root /remote.php/webdavbackup/ Depth 0 and 1, manifest.json, files/ Depth 1 - record status codes.
2) files/testuser1/ Depth 0 and Depth 1, files/testuser1/data/ Depth 0 and 1, GET
   files/testuser1/manifest.json (max-time 120) - record status code and duration; mark timeouts as such.
3) Core comparison: PROPFIND /remote.php/dav/files/testuser1/ Depth 0 with testuser1/testuser1-pass, max-time 60.
Report a table (probe | status | duration) and derive which operation hangs (getMTime, directory listing, hashing,
user Basic Auth) and whether the problem sits in the app or in the Nextcloud core. Propose no fix without my
explicit approval.
```
