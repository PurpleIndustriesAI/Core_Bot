# Remote Basalt over Remote Access Core: security

Remote mode is off by default. It runs only when `CORE_BOT_BASALT_MODE=rac_remote` is set. The same machine mode (`basalt_connection.py`) is unchanged.

## Path

Core Bot on the client PC, then the RAC Client connector on `127.0.0.1:18080` (client PC), then mutual TLS to the RAC AI relay on the Host (TCP 18443), then Basalt on `127.0.0.1:8080` on the AI Host. Basalt is never bound to the LAN. The relay and connector are the reviewed `Remote_Access_Core` package `windows-host/Add_Paired_AI_Access` 0.1.0.

## Checks (all fail closed)

| Check | Where |
|---|---|
| Opt in switch set | `basalt_remote.connect` |
| Host certificate SHA256 in the session equals the owner pin (`pin.json`) | `check_peer` |
| The connector itself pins the Host certificate on every TLS connection | RAC `host_client.PinnedConnection` |
| Exactly one IPv4 loopback listener on 18080, no IPv6 listener, owned by this user, program equals the pinned connector program | `check_connector`, `basalt_connection.windows_listener` |
| The listener is the same process (pid, program, start time) before and after every request | `LocalModel` guard |
| Session model is `qwen4-35b-a3b` and the live catalog lists exactly that model | `load_remote_session`, `connect` |
| Pin, session and key files are regular, single link, not redirected, under `%LOCALAPPDATA%`, owned by this user with a private ACL | `basalt_connection.read_private`, `local_only` |

Errors never include the key, file contents or paths of keys.

## Key handling

1. `Native\Deliver_Remote_Basalt_Key.py start` asks the pinned Host, over the RAC mutual TLS channel, to regenerate this device's key. One fresh key per Basalt session. The relay binds the key to this device's paired certificate, so a copied key does not work elsewhere.
2. The key is stored DPAPI protected in the RAC Client store and written once to `%LOCALAPPDATA%\PurpleIndustries\CoreBot\RemoteBasalt\session.key` with inheritance removed and only the current user granted. Never on an external or exFAT drive.
3. `... end` deletes the key file and session file. Unpairing on the Host revokes the key at once.
4. The key is never printed, logged, committed or returned to the web UI.

## Residual risks

* The connector program is `pythonw.exe` of the RAC runtime. Pin a dedicated runtime folder so no other script shares that program path.
* Any process of the same Windows user can read the key file. That is the same trust level as the existing same machine mode.
* The relay needs an inbound firewall rule for TCP 18443 on the Host, limited to LocalSubnet and the relay program. The owner must approve this rule, more so on a Public network profile.
