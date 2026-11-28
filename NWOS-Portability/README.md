# NWOS portability boundary

This directory is the language-neutral starting point for the Java/Python
migration. `protocol/module-message.schema.json` defines the version-1 contract
shared with the current .NET host. The Python package mirrors the .NET property
names, numeric permission flags, result values, and four-byte little-endian IPC frame so implementations can be
checked against the same wire format. It also provides OS-independent device
profile classification for PC, laptop, tablet, and phone layouts. The Java
source provides the same classifier without platform APIs or third-party
dependencies. The Python package also contains the first migrated Cardinal
core: a module registry, scope policy, and asynchronous message router.
The router can now be reached over an asynchronous loopback-only IPC client
and server using the existing four-byte little-endian length-prefixed JSON
contract. The server replaces client-supplied source identities with the
configured external-caller identity.

Run the portable contract tests from the repository root:

```powershell
python -m unittest discover -s NWOS-Portability\python
```

From `NWOS-Portability\python`, start the standalone Python core with:

```powershell
python -m nwos_portable
```

For a per-user Windows installation that does not invoke .NET, run
`NWOS-Portable-Setup.bat`. It requires Python 3.10 or newer, copies the
standard-library-only Python core to `%LOCALAPPDATA%\Programs\NWOS-Portable`,
and offers explicit `--autostart`, `--launch`, and `--uninstall` options.
`NWOS-Setup.bat` requests immediate launch by default. Python itself must
already be installed; this installer does not install a Python distribution.
Uninstall preserves Alice's audit log and authentication data under
`%LOCALAPPDATA%\NWOS`.

The portable service accepts authenticated loopback IPC and hosts a responsive,
German-language browser interface on `http://127.0.0.1:47632/` (Cardinal IPC
remains on `127.0.0.1:47631`). `NWOS-Setup.bat` and the explicit `--launch`
option open the interface in the default browser. A hidden `--autostart`
launch starts the service without opening a browser. The interface displays
portable status and the read-only Alice system check, events, and quarantine
overview. It adapts to PC, laptop, tablet, and narrow touch-screen layouts.
Alice can now reversibly quarantine or restore files only inside its explicitly
configured watched directory. These operations are available through the
browser only after a same-origin request and a separate user confirmation;
restore never overwrites an existing file. They are never performed
automatically by a scan. Cardinal IPC continues to hold quarantine and restore
messages for user confirmation rather than executing them directly.
The Python core does not yet start the WPF interface or host Alya, Marc, and
Widgets.

The Python host supports Alice's read-only `alice.systemCheck`,
`alice.getRecentEvents`, and `alice.listQuarantined` messages. Set
`NWOS_ALICE_WATCHED_DIRECTORY` to the directory Alice may inspect; new findings
are appended in the compatible JSON Lines format to
`%LOCALAPPDATA%\NWOS\alice-audit-log.jsonl` on Windows. The scan does not modify
or quarantine files. CPU utilization and detailed process entries are not yet
provided by this portable implementation. Quarantine, restore, and manual scan
operations are not triggered automatically; quarantine and restore are
available in the local browser UI with explicit confirmation.

The new portable installer and service do not use .NET, but install only the
migrated Python core. The existing full-featured installer, Windows shell,
updater, and remaining module implementations still use .NET; they must not be
removed until their replacements preserve their behavior. Migration proceeds
by replacing and testing core components before switching installation and
startup to the new runtime. The device classifier accepts the available
display width and device capabilities from its caller, keeping platform-
specific APIs outside shared logic. The checked-in Java source targets Java 8;
compiling it requires a JDK. A Java runtime alone is not sufficient.

The Python IPC transport uses loopback TCP and must not be exposed on a network
interface. Clients and server authenticate with a random, per-user secret:
Windows stores it DPAPI-protected under `%LOCALAPPDATA%\NWOS`, while POSIX
systems restrict the secret file to owner read/write. This prevents other
local user accounts from connecting; processes running as the same user remain
inside the same trust boundary.
