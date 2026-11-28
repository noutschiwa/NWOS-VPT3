# NWOS portability boundary

This directory is the language-neutral starting point for the Java/Python
migration. `protocol/module-message.schema.json` defines the version-1 contract
shared with the current .NET host. The Python package mirrors the .NET property
names, numeric permission flags, result values, and four-byte little-endian
IPC frame so implementations can be checked against the same wire format.

Run the portable contract tests from the repository root:

```powershell
python -m unittest discover -s NWOS-Portability\python
```

This is a compatibility layer, not a replacement for the existing NWOS host.
The host, Windows shell, installer, updater, and module implementations remain
.NET until their replacements have equivalent behavior and passing tests.
Java clients can consume the JSON schema; the current repository has no JDK
compiler, Android SDK, or iOS build environment, so Java/mobile builds cannot
yet be verified here.
