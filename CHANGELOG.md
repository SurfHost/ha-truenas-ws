# Changelog

## [1.0.0] - 2026-12-16

### Added
- **TrueNAS systems are discovered automatically.** Home Assistant now finds TrueNAS on the network with mDNS (the `_device-info._tcp` record TrueNAS publishes, or an `_http._tcp` service named `truenas…`) and offers it under Discovered; you only enter an API key. Before offering a device, the integration checks that it answers the TrueNAS API at `/api/versions`, so other Samba servers that publish the same mDNS model are skipped. Systems already set up, by hostname or address, and ignored discoveries are not offered again. Certificate verification starts off for a discovered system, because it is connected by IP address and the default TrueNAS certificate does not cover that.

## [0.8.1] - 2026-12-02

### Fixed
- **Two device registry deprecation warnings on Home Assistant 2026.12.** Since 2026.11, `DeviceInfo` is a dataclass, and since 2026.12 using it as a dict is reported as deprecated; it stops working in Home Assistant 2027.12. The NAS device was registered by unpacking a `DeviceInfo` with `**`, and the Storage, Apps, Services, VMs, Tasks, Network and UPS devices got their parent by setting `info["via_device_id"]`. The NAS device is now registered with its fields passed by name, and the parent goes into the `DeviceInfo` constructor. This works on every supported version, so the minimum stays Home Assistant 2026.8. All devices still sit under the NAS device.

## [0.8.0] - 2026-11-24

### Added

- **Network traffic per interface.** A new **Network** device has received and
  sent sensors (in Mbit/s) and a link binary sensor for every interface.
  Interfaces without a link when the integration starts get their traffic
  sensors disabled by default. Traffic comes from TrueNAS's reporting data
  every cycle, in the same request as the UPS readings.
- **Scrub status and control per pool.** Each pool gets a scrub sensor (`none`,
  `scrubbing`, `resilvering`, `paused`, `finished` or `canceled`, with the start
  and end time as attributes), scrub progress, the time of the last finished
  scrub and the number of scrub errors. Data pools also get **start**, **pause**
  and **stop** scrub buttons; start resumes a paused scrub. The boot pool gets
  the sensors but no buttons. The last scrub time is kept while a new scrub
  runs; after a Home Assistant restart it is unknown until a scrub finishes
  while a scrub is running.
- **Reboot required** binary sensor, on when TrueNAS says it needs a reboot,
  with the reasons as an attribute.
- **Critical alerts** binary sensor, on for an active alert of level CRITICAL,
  ALERT or EMERGENCY, with up to five messages as an attribute.
- **UPS readings.** When the TrueNAS UPS service runs, a new **UPS** device
  shows battery charge, battery runtime and load, plus input voltage and
  frequency if the UPS reports them.

### Changed

- The **Active alerts** sensor's attributes now cover all seven TrueNAS alert
  levels and include `highest_level`, the most severe active level.
- The README describes installing through the Marketplace, which replaced
  HACS in Home Assistant 2026.11. The repository already meets what the
  Marketplace needs (`hacs.json` and GitHub releases); nothing changes for an
  existing installation.

## [0.7.2] - 2026-11-24

### Fixed

- **An app upgrade that hit a registry pull rate limit left the app stopped.**
  When `app.upgrade` fails halfway through pulling images (ghcr.io answers
  `toomanyrequests`, TrueNAS reports "you have reached your pull rate limit"),
  TrueNAS has already switched the app to the new version but leaves it
  stopped, and Home Assistant never noticed. The app update entity now waits
  for the upgrade job to finish. On a rate limit it retries in the background
  after 5, 10 and 20 minutes: it pulls the images of the new version with
  `app.pull_images` and then starts the app. The entity shows the update as in
  progress meanwhile. If every attempt fails, a persistent notification says
  the app is stopped.

### Changed

- **Installing an app update now waits for the TrueNAS job and raises when it
  fails** (other than on a rate limit). It used to return as soon as TrueNAS
  accepted the request, so failures were invisible. An automation that
  installs several app updates in a row now runs them one after the other, and
  stops at a failed upgrade unless the step has `continue_on_error: true`.

## [0.7.1] - 2026-11-05

### Fixed

- **Device registry deprecations that break in Home Assistant 2027.8.0.**
  HA 2026.11.0 logged two warnings at startup. The version sync looked up the
  NAS device with `async_get_device`, which is deprecated because device
  identifiers are no longer unique across config entries; it now uses
  `async_get_device_by_identifier` scoped to this config entry. The Storage,
  Apps, Services, VMs and Tasks devices linked to the NAS with the deprecated
  `via_device` identifier tuple; they now pass `via_device_id`, the registry id
  of the NAS device. That device is now registered right after the first
  refresh and before the platforms load, because the registry only accepts a
  `via_device_id` it already knows. Device identifiers, names and entity unique
  IDs are unchanged, so existing devices, entities and the device hierarchy
  carry over as they are.
- **CPU temperature dropped to 0 °C for hours at a time.** When TrueNAS stops
  collecting its `cputemp` chart (happening on 25.10 since late October),
  `reporting.get_data` keeps answering with rows of zeros and empty
  aggregations instead of nulls, and those zeros were averaged into a reading
  of 0.0. Zeros now count as "no reading": the sensor shows unknown during such
  a gap and the real value as soon as TrueNAS collects again.

### Changed

- **Home Assistant 2026.8.0 or newer is now required** (was 2024.6.0), since
  the replacement registry APIs first shipped in 2026.8.0. That release also
  requires Python 3.14.2, so the development Python floor moved with it.
- **First test suite, now run in CI.** It covers the device registry wiring:
  the NAS device is registered before the platforms load, every grouped device
  links to it by registry id, and a TrueNAS upgrade still updates the device's
  software version.
- The config flow imports `probatio` when HA ships it (HA uses it in place of
  voluptuous from 2026.9 on) and falls back to voluptuous on 2026.8. Behaviour
  is unchanged; this only keeps the type checker aligned with current HA.

## [0.7.0] - 2026-09-02

### Fixed

- **The uptime sensor never reported the real boot time.** It computed
  `datetime.now() - uptime_seconds` every time Home Assistant read the state,
  but `system.info` (which carries `uptime_seconds`) was only refreshed once
  every 12 hours. The subtraction therefore used a frozen uptime against a
  moving clock, so the reported boot time crawled forward in lockstep with the
  wall clock and the sensor was stuck at "N minutes ago" forever, where N was
  whatever the uptime happened to be when Home Assistant last connected. A NAS
  up for 2 hours 57 minutes showed as booted 10 minutes ago, on every single
  poll. Boot time is now resolved once, when the response arrives, from the
  `boottime` field TrueNAS actually provides (falling back to a one-off
  `uptime_seconds` subtraction), and the sensor simply reports it.
- **The uptime sensor wrote a new state on every poll.** Being a timestamp
  that changed every 2 minutes, it filled the recorder and turned its own
  history graph into noise. The reported boot time is now held still unless it
  moves by more than 60 seconds, which only a real reboot does.
- **TrueNAS timestamps were stored as strings but held raw API payloads.**
  `last_run` on replication, snapshot, cloud sync and rsync tasks was typed
  `str | None` while actually receiving TrueNAS's `{"$date": <epoch millis>}`
  dict, so those attributes showed a raw dict or a bare millisecond number
  instead of a time. All of them are parsed into real datetimes now and
  published as ISO 8601. The same applied to the alert timestamp, which was
  parsed into a mistyped field that nothing ever read.
- **A failing update check retried every 2 minutes.** It is a 30-second
  blocking call, so a TrueNAS that cannot reach the update server stalled
  every refresh. It keeps to its 12-hour tier now whether it succeeds or not.
- **Forcing a refresh after a reconnect did nothing.** The reconnect handler
  set the tier timer to `0` and relied on `now - 0 > 12h`, but `now` is
  `time.monotonic()`, which only exceeds 12 hours once the Home Assistant host
  itself has been up that long. On a freshly started Home Assistant the forced
  refresh silently no-opped. It uses an explicit flag now.
- **The system device kept advertising the TrueNAS version it was set up
  with.** `device_info` is only read when entities are added, so a version
  change after an upgrade never reached the device page until the config entry
  was reloaded. A changed version is now pushed to the device registry.

### Changed

- `system.info` is fetched once per 2-minute cycle instead of once per 12
  hours. It was already being requested every cycle inside `get_system_stats`
  and thrown away, so this costs nothing: the payload is now fetched once and
  shared, which is one fewer request per cycle than before. Load averages,
  the installed version and the update entity's progress tracking are live as
  a result, instead of up to 12 hours stale.
- The `latest` active-alert attribute is now genuinely the five most recent
  alerts rather than the first five the API happened to return, and each
  carries the time it was raised.
- `system.info` is parsed defensively now that it runs on every cycle: a
  missing, short or non-numeric `loadavg`, an out-of-range number, or a reply
  that is not a dict at all can no longer raise out of the refresh and take
  every entity unavailable.
- The coordinator is handed its config entry explicitly instead of picking it
  up from Home Assistant's ambient setup context.

### Removed

- `_previous_network`, coordinator state for a throughput calculation that was
  never written and never read.

## [0.6.2] - 2026-07-25

### Fixed
- **The declared Home Assistant minimum was impossible.** `hacs.json`, `pyproject.toml` and the README claimed 2024.3.0, but this integration uses PEP 695 `type` statements and generic method syntax, which need Python 3.12, and `entry.runtime_data`, which did not exist until HA 2024.6. hassfest only checks that the value parses, not that it is true, so nothing caught it. Now declared consistently across all three files.
- **`iot_class` corrected from `local_push` to `local_polling`.** The coordinator polls the JSON-RPC websocket on a timer rather than receiving pushed state.
- `pyproject.toml` said `0.1.0` while `manifest.json` said `0.6.1`. The two are synced, and the release gate now compares the tag against both.

### Added
- MIT `LICENSE`, which the repository had never shipped.
- CI now runs `ruff check`, `ruff format --check` and strict `mypy`. Previously the workflow validated HACS and hassfest metadata only, so no line of Python was ever executed by CI.

## [0.6.1] - 2026-06-10

### Fixed

- **Disk problem sensors no longer stuck on Unknown with TrueNAS 25.10+.**
  TrueNAS 25.10 (Goldeye) removed the entire `smart.*` API namespace, so
  the SMART self-test query added in 0.6.0 can never return data there.
  The sensors now fall back to active TrueNAS alerts that reference the
  disk: OK means TrueNAS reports no issue for that disk. On systems that
  still expose `smart.test.results` (≤ 25.04), real self-test verdicts
  are used first. The unsupported endpoint is only probed once per
  session instead of every refresh cycle.

## [0.6.0] - 2026-06-10

### Security

- `verify_ssl` now defaults to **enabled** everywhere. Previously the config
  schema defaulted to verify, but every runtime read fell back to *disabled*
  when the key was missing.

### Added

- **Real disk SMART health.** The per-disk problem sensors were placeholders
  that always reported healthy. They now reflect the most recent finished
  SMART self-test result (`smart.test.results`), fetched on the same 5-minute
  tier as disk data. If the endpoint is unavailable the sensors show unknown.

### Fixed

- A timeout or connection error during WebSocket **authentication** no longer
  leaks the connection and listener task; it is now cleaned up and surfaced
  as a connection error (with `ws://` fallback still attempted).
- Concurrent `connect()` calls are serialized with a lock, preventing
  duplicate listener tasks.
- The re-authentication dialog showed a literal `{title}` instead of the
  system name.
- Snapshot names from the snapshot button now use the Home Assistant
  timezone utilities instead of a naive `datetime.now()`.
- Reboot/Shutdown buttons use their translation keys instead of hardcoded
  English name overrides.

### Changed

- The **Active alerts** sensor no longer stores the full alert list in its
  attributes (unbounded recorder growth). Attributes now hold per-level
  counts plus the 5 most recent alerts, truncated to 200 characters.

### Removed

- Dead `arc_hit_ratio` field from `SystemStats` (entities were already
  removed in an earlier release; registry cleanup is retained).

### Development

- The codebase now passes `ruff check` and strict `mypy` with zero issues
  (typed `_safe_fetch`, typed `self.coordinator` on the base entity,
  removed redundant lambda default-arg tricks, fixed `in_progress` return
  types, defensive numeric parsing in the API client).
- `pyproject.toml`: marked the project as non-packaged (`tool.uv.package =
  false`) so `uv sync`/`uv run` no longer try to build a wheel.

## [0.5.5] - 2026-04-21

### Added

- **Install progress indicator** for both system and app updates. HA now shows a spinner while the update is in progress, matching the ESPHome-style UX.
  - **System update:** spinner appears on press, clears automatically when the coordinator reconnects after the post-install reboot and the installed version matches the target.
  - **App update:** spinner appears on press, clears when `app.query` reports `upgrade_available = false` on the next coordinator refresh.
  - On error, the spinner clears immediately.

## [0.5.4] - 2026-04-15

### Fixed

- System update entity now clears after the install completes. The coordinator resets the `system.info` cache on every WebSocket reconnect, so the new installed version is picked up immediately after the post-install reboot. Added a safety check that suppresses `latest_version` when it equals the installed version.

### Added

- Update profile and train are exposed as attributes on the System update entity (`profile`, `train`). Use these to verify which TrueNAS update track is active before pressing Install.

### Documentation

- README calls out that TrueNAS 26 removes the REST API; this integration uses the WebSocket API and is compatible with TrueNAS 26.
- README describes how the system update profile controls whether beta versions are offered.

## [0.5.3] - 2026-04-15

### Changed

- App update entities are back under the shared **Apps** device. The per-app update devices introduced in v0.5.1 are removed.
- App update entity uses `has_entity_name = False` with an explicit name (`<app> update`), so the HA Updates dashboard shows the app name without the `Apps` device prefix.
- Stale per-app update devices from v0.5.1 are auto-removed on startup.

## [0.5.2] - 2026-04-15

### Fixed

- CPU usage and memory usage now populate on SCALE builds where `reporting.realtime` doesn't expose `cpu.usage` or memory fields.
  - `system.info` is fetched every poll cycle and used to fill total memory and a loadavg-derived CPU usage.
  - `reporting.get_data(memory)` fills `mem_used` when realtime doesn't provide it.

### Removed

- One-shot `reporting.realtime` diagnostic log.

## [0.5.1] - 2026-04-15

### Changed

- **App Updates dashboard now shows app names.** Each app's Update entity lives on a per-app device (named after the app), so the HA Updates list labels each row with the app name instead of a repeated "Apps". Status sensor and Power switch still live on the shared "Apps" device.
- Load average sensors now round to 2 decimals at the value level (display precision wasn't enough).

### Fixed

- CPU usage / memory parsing supports additional `reporting.realtime` response shapes (`virtual_memory`, `cpu.average`). If realtime gives nothing for CPU, we now fall back to `loadavg[0] / cores * 100` from `system.info`.
- Added one-shot diagnostic log of the first `reporting.realtime` response at WARNING level so we can see what the NAS is actually returning.

## [0.5.0] - 2026-04-15

Big release. Every API method was verified against the official TrueNAS SCALE 25 docs — several real bugs and the wrong signatures were caught.

### Security

- **`verify_ssl` now defaults to `True`** (was `False`). Users on self-signed certs must opt out explicitly.
- **API key field is now a password input** (masked on screen).
- Verified: API key is never logged, never placed in error messages, only sent over WSS to `auth.login_with_api_key`.

### Fixed

- **`disk.temperatures` had the wrong signature.** It requires a list of disk names; we were calling it with an empty args list so no temperatures were returned at all.
- **`vm.stop` had the wrong signature.** The `force` flag goes inside an options dict (`{"force": bool}`), not as a bare positional argument.
- **Pool `fragmentation`** — API returns it as a string (possibly with `%`); we were assuming int or dict. Now parsed robustly via a shared helper.

### Changed / database

- Removed long-term statistics (`state_class`) from sensors that are redundant with counterparts or don't change often:
  - `load_avg_1/5/15` — only refresh with `system.info` (every 12h)
  - `memory_free` — redundant with `memory_used` + `memory_usage_percent`
  - `pool_{name}_free` — redundant with `used` + `usage`
  - `dataset_{id}_available` — redundant with `used` + `usage`
- Dropped unused `boottime` field from `SystemInfo`. Simplified `system.info` parsing (no more legacy `{"$date": ...}` handling).

## [0.4.1] - 2026-04-15

### Fixed

- **System update install** — called the wrong method. `update.update` is a config setter (autocheck/profile), not the install action. Now uses `update.run` which is the actual install job.
- **System update detection** — `update.status.code` values are `NORMAL`/`ERROR`, not `AVAILABLE`/`UNAVAILABLE`. Availability is now correctly derived from `status.new_version` being non-null, with proper parsing of `release_notes` and `current_version.version`.

## [0.4.0] - 2026-04-15

### Changed

- **Dropped backward compatibility with pre-SCALE-25 TrueNAS.** The integration now targets TrueNAS SCALE 25+ only.
- Removed legacy DDP WebSocket protocol handling (`/websocket` endpoint) — only `/api/current` (JSON-RPC 2.0) is used.
- Removed `chart.release.*` fallbacks — uses `app.query`, `app.start`, `app.stop`, `app.upgrade` directly.
- Removed `update.check_available` fallback — uses `update.status` only.
- Removed FreeBSD/CORE memory-reporting fallbacks.
- Simplified `UpdateInfo`, `AppInfo` parsers to the modern response shapes.
- Simplified stale-entity cleanup: compact prefix check instead of per-version patterns.
- The WebSocket client no longer carries the unused `_pending_str`, `_is_legacy`, collection-callback machinery.

## [0.3.10] - 2026-04-15

### Changed

- App update entities now display as `{app_name}` (e.g. `dozzle`) instead of `Apps {app_name} update`. The HA Updates UI and custom dashboards show the app name cleanly.

### Fixed

- System update detection: try `update.status` (TrueNAS SCALE 25+) before falling back to `update.check_available`. Raw responses are logged at WARNING level for diagnostics.

## [0.3.9] - 2026-04-15

### Changed

- Reverted per-app device split from v0.3.8. All apps are again under a single **Apps** device, with each entity named after the app (e.g. `jellyfin update`, `sonarr update`) so they're easy to identify in the update UI.
- Stale per-app device entities from v0.3.8 are auto-cleaned on startup.

## [0.3.8] - 2026-04-15

### Changed

- **Each app is now its own device** named after the app (previously all apps were grouped under a single "Apps" device, making them indistinguishable). Each app device contains its Status sensor, Power switch, and Update entity. Old shared-device entities are auto-cleaned on startup.

### Fixed

- Added diagnostic logging for `update.check_available` so we can see what the API actually returns when a system update is pending but not detected

## [0.3.7] - 2026-04-15

### Added

- **Install** button on the system update entity — applies the pending TrueNAS update via `update.update` and reboots
- **Install** button on each app update entity — triggers `app.upgrade` to upgrade the application

## [0.3.6] - 2026-04-15

### Fixed

- System update entity now correctly detects available updates (modern TrueNAS returns `status` field instead of boolean `available`)
- Added update entities per application — available app updates now show in the HA update UI

## [0.3.5] - 2026-04-13

### Changed

- Default poll interval raised from 30s to 2 minutes to reduce database growth
- Tiered polling: system stats every 2 min, disks/pools every 5 min, datasets every 15 min
- Dataset sensors now disabled by default for all nested datasets (only root pool datasets enabled)
- Removed long-term statistics tracking from pool total size and fragmentation sensors
- Options flow scan interval range updated to 30–900 seconds (was 10–300)

### Fixed

- Fixed import typo: `DEFAULT_DEFAULT_TASKS_INTERVAL` → `DEFAULT_TASKS_INTERVAL`

## [0.3.4] - 2026-04-12

### Fixed

- Reboot and Shutdown buttons now work — send reason string parameter and use short timeout (TrueNAS returns a job ID then disconnects)
- Cloud Sync and Replication tasks now appear under Tasks device — fixed overly broad entity cleanup that was deleting new task entities on startup
- Code cleanup: removed all diagnostic logging, removed unused imports

## [0.3.0] - 2026-04-12

### Added

- Rsync task monitoring via `rsynctask.query` API
- All tasks (Snapshot, Cloud Sync, Replication, Rsync) now grouped under a single **Tasks** device

### Fixed

- Reboot and Shutdown buttons now work — catch expected connection loss after sending command
- Old per-type task devices (Replication, Snapshot Tasks, Cloud Sync) auto-cleaned on startup

### Removed

- ARC hit ratio sensor (TrueNAS API does not support this graph via WebSocket)

## [0.2.9] - 2026-04-12

### Removed

- ARC hit ratio sensor — TrueNAS reporting API does not support querying this graph via WebSocket
- ARC hit ratio entity auto-cleaned on startup

### Fixed

- Code cleanup: `_pending_str` dict properly initialized in `__init__` instead of lazy hasattr pattern
- Code cleanup: removed dead arc_hit variable and API parsing code
- Code cleanup: removed translation entries for arc_hit_ratio

## [0.2.8] - 2026-04-12

### Fixed

- ARC hit ratio: try 4 different API parameter formats to find what works for demanddatahitpercentage
- ARC hit ratio: log all errors at WARNING level (were at DEBUG, invisible in default log)

## [0.2.7] - 2026-04-12

### Fixed

- ARC hit ratio: only query actual hit percentage graphs (was matching arcsize which returned bytes as %)
- ARC hit ratio: try `identifier: graph_name` format (matching the pattern from successful arcsize query)
- Simplified ARC hit code — no more broad keyword matching or graph discovery overhead

## [0.2.6] - 2026-04-12

### Fixed

- ARC hit ratio: use `reporting.graphs` to discover ARC graph definitions including required identifiers
- ARC hit ratio: log both success and failure for each attempt (was silently swallowing all errors)
- ARC hit ratio: increased time window from 120s to 300s for graph queries

## [0.2.5] - 2026-04-12

### Fixed

- ARC hit ratio: graph requires pool identifier — now fetches pool names and tries each as identifier
- Boot pool: parser now reads size/allocated/free from top-level keys (confirmed fix from diagnostic)
- Network entity cleanup: broadened matching to also match on entity_id pattern (eno + received/sent)
- Removed stale diagnostic logs

## [0.2.4] - 2026-04-11

### Fixed

- Boot pool: read size/allocated/free from top-level keys (not under `properties` which is empty)
- ARC hit ratio: log the actual error when graph query fails (was silently swallowed)
- Removed diagnostic logs for boot pool and disk temperatures (debugging complete)

## [0.2.3] - 2026-04-11

### Fixed

- Auto-cleanup stale network entities (eno received/sent) that were removed in v0.2.0
- Added diagnostic logging for boot.get_state response to debug boot-pool 0.00 GiB
- Added diagnostic logging for disk.temperatures to debug missing disk temps

## [0.2.2] - 2026-04-11

### Added

- Boot pool monitoring via `boot.get_state` API (pool.query excludes the boot pool by default)
- Boot pool shows status, used/free/total space, usage percentage, fragmentation under Storage device

## [0.2.1] - 2026-04-11

### Fixed

- ARC hit ratio: handle multi-column legend format (e.g. hits/misses columns), added `demanddatahitspersecond` to fallback list
- ARC hit ratio: fix loop logic that prevented detection of valid 0% hit ratios
- Added diagnostic log for ARC hit report response to debug remaining issue

## [0.2.0] - 2026-04-11

### Fixed

- ARC hit ratio: use correct graph name `demanddatahitpercentage` (discovered from `reporting.graphs`)
- Memory free now calculated from total - used when not provided by API

### Changed

- Removed network per-interface traffic sensors (TrueNAS API returns empty data for interface reporting)
- Removed all one-time diagnostic WARNING logs (debugging complete)

## [0.1.9] - 2026-04-11

### Fixed

- Memory stats: handle FreeBSD memory categories (active, wired, cache, arc, etc.) — sum non-free columns when no "used" column exists
- Added diagnostic logging for `reporting.get_data(memory)` response to debug memory parsing
- Added one-time `reporting.graphs` discovery to identify available graph names
- ARC hit ratio: added "arc" to graph name fallback list, added diagnostic logging

## [0.1.8] - 2026-04-11

### Fixed

- Memory stats: handle simple `[[timestamp, value]]` format from `reporting.get_data` (no legend/multi-column)
- ARC hit ratio: added separate query for ARC hit rate data
- Network interfaces: added diagnostic logging to identify data format, handle simple data format
- Memory usage, memory free, memory used should now show actual values

## [0.1.7] - 2026-04-11

### Changed

- Simplified entity names: "nvme0n1" instead of "Disk nvme0n1 temperature", "nvme status" instead of "Pool nvme status"
- Added one-time warning-level logs for memory/reporting API responses to help debug missing memory stats

## [0.1.6] - 2026-04-11

### Fixed

- Update entity crash: use `UpdateEntityDescription` instead of `EntityDescription` (fixes `display_precision` AttributeError spamming every 30s)

## [0.1.5] - 2026-04-11

### Fixed

- Network interface query: try both `interface.query` and `network.interface.query` API methods
- Network byte counters: fall back to `reporting.get_data` per interface when state doesn't include counters

## [0.1.4] - 2026-04-11

### Fixed

- Entity names now actually show resource names (removed `translation_key` from per-resource descriptions which was overriding the `name` field)
- Storage sensors show: "Pool nvme status", "Disk sda temperature", "nvme/Docker used", etc.
- App sensors show: "mealie", "sonarr", etc. instead of generic "Status"

## [0.1.3] - 2026-04-11

### Fixed

- Entity names now include the resource name (app name, disk name, dataset path, etc.) so they are identifiable within grouped devices
- Uptime sensor: return proper datetime object instead of string (fixes "niet beschikbaar" error)
- Memory/ARC stats: improved fallback chain with multiple reporting API formats (reporting.realtime, reporting.get_data, reporting.netdata_get_data)
- Memory sensors: fixed value checks that treated 0 as unavailable

### Changed

- Combined Disks, Pools, and Datasets into a single "Storage" device
- Service switch names simplified (removed "Service:" prefix since they're under the Services device)
- Added debug logging for system stats to help diagnose data fetching issues

## [0.1.2] - 2026-04-10

### Changed

- Device grouping: entities are now grouped by category (Apps, Disks, Datasets, Services, VMs, Replication, Snapshot Tasks, Cloud Sync) instead of individual devices per resource
- Apps, VMs, disks, datasets, services, and tasks all appear under their respective group device
- Pools still have their own individual device per pool
- Much cleaner device list matching the old integration layout

## [0.1.1] - 2026-04-10

### Fixed

- Connection: always try wss:// first, support both `/api/current` (JSON-RPC 2.0) and `/websocket` (legacy DDP)
- CPU/memory stats: fallback chain using system.info and reporting.get_data when reporting.realtime unavailable
- CPU temperature: fetch from reporting cputemp data
- Parse boottime as dict format from TrueNAS API

### Changed

- Snapshot buttons disabled by default (enable per dataset as needed)
- Deep dataset sensors (depth > 2) disabled by default to reduce clutter
- Top-level datasets still enabled automatically

## [0.1.0] - 2026-04-10

### Added

- Initial release using TrueNAS JSON-RPC 2.0 WebSocket API
- **System monitoring**: CPU usage, CPU temperature, memory usage, load averages, uptime, ARC stats, active alerts
- **Storage**: Pool status/health/usage/fragmentation, dataset usage, disk temperatures
- **Network**: Per-interface received/sent bytes
- **Services**: Monitor and start/stop system services via switches
- **Applications**: Status monitoring and start/stop control
- **Virtual Machines**: Status monitoring and start/stop control
- **Tasks**: Replication, snapshot, and cloud sync task status monitoring
- **System control**: Reboot and shutdown buttons
- **Snapshots**: Create ZFS snapshots via button press
- **System updates**: Update entity showing available TrueNAS updates
- **Config flow**: Setup wizard with API key authentication and SSL toggle
- **Options flow**: Configurable update interval (10-300 seconds)
- **Resilient design**: Multi-frequency polling, partial failure tolerance, cached fallback data
