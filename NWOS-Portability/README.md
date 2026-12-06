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

On Windows, `NWOS-Setup.bat` or `Setup.exe` installs the full WPF desktop shell
and its taskbar by default. The package includes its .NET runtime, so end users
do not need a separate .NET installation. The setup build still requires the
.NET SDK. Use `Setup.exe --portable` to explicitly install the smaller
Python-only core to `%LOCALAPPDATA%\Programs\NWOS-Portable`.

The portable service accepts authenticated loopback IPC and exposes its
responsive, German-language interface locally on `http://127.0.0.1:47632/`
(Cardinal IPC remains on `127.0.0.1:47631`). The portable service is available for mobile browsers and independent Python
clients. Its optional `NWOS-Portable-Desktop.exe` is only a compact status
window; it is not the full NWOS taskbar. The default Setup package instead
bundles the full Windows Cardinal core and WPF taskbar in `Setup.exe`.
Alice can now reversibly quarantine or restore files only inside its explicitly
configured watched directory. These operations are available through the
browser only after a same-origin request and a separate user confirmation;
restore never overwrites an existing file. They are never performed
automatically by a scan. Cardinal IPC continues to hold quarantine and restore
messages for user confirmation rather than executing them directly.
The Python core does not yet start the WPF interface or host Alya, Marc, and
Widgets.

On Windows, the Python host can expose an opt-in compatibility endpoint for the
existing `NWOS.Cardinal` named pipe by setting
`NWOS_ENABLE_WINDOWS_NAMED_PIPE=1` before starting it. It uses the shared
length-prefixed JSON contract, replaces caller-supplied module identities, and
keeps the normal permission checks. This is an integration path for migration
work only: the Python host has not replaced the full Cardinal module set, and
the default installer must continue to start the tested .NET host and taskbar.
Do not run both hosts at once; they intentionally compete for the same pipe.

An Android application is defined under `android/`. The installable debug APK
embeds the portable Python/Cardinal host and opens its local responsive
dashboard. Build it with `Build-Mobile.ps1` after installing JDK 17+, Python
3.13, and Android SDK platform 35/build-tools 35.0.0; set `ANDROID_HOME` or
`ANDROID_SDK_ROOT`. The Gradle 8.13 wrapper is included, and the script writes
`setup.apk` to the repository root.
The mobile app targets Android 7.0+ (API 24+) and currently supports arm64
phones and x86_64 emulators. The APK is debug-signed, so configure a release
signing key before public distribution. It does not replace Android or provide
an iOS app.

The Python host supports Alice's read-only `alice.systemCheck`,
`alice.getRecentEvents`, and `alice.listQuarantined` messages. Set
`NWOS_ALICE_WATCHED_DIRECTORY` to the directory Alice may inspect; new findings
are appended in the compatible JSON Lines format to
`%LOCALAPPDATA%\NWOS\alice-audit-log.jsonl` on Windows. The scan does not modify
or quarantine files. CPU utilization and detailed process entries are not yet
provided by this portable implementation. Quarantine, restore, and manual scan
operations are not triggered automatically; quarantine and restore are
available in the local browser UI with explicit confirmation.

The portable Python core does not use .NET. The full Windows taskbar and
Cardinal still use .NET internally, but their runtime is bundled with Setup so
the target PC needs no separate .NET installation. This is a compatibility
step, not completion of the .NET migration. The device classifier accepts the
available display width and device capabilities from its caller, keeping
platform-specific APIs outside shared logic. The checked-in Java source targets
Java 8; compiling it requires a JDK. A Java runtime alone is not sufficient.

The Python IPC transport uses loopback TCP and must not be exposed on a network
interface. Clients and server authenticate with a random, per-user secret:
Windows stores it DPAPI-protected under `%LOCALAPPDATA%\NWOS`, while POSIX
systems restrict the secret file to owner read/write. This prevents other
local user accounts from connecting; processes running as the same user remain
inside the same trust boundary.
