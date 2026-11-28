import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import install_nwos


class PortableInstallerTests(unittest.TestCase):
    def test_installs_python_core_and_writes_standalone_launcher(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            install_dir = Path(directory) / "NWOS-Portable"

            installed = install_nwos.install(install_dir)

            self.assertEqual(install_dir.resolve(), installed)
            self.assertTrue((installed / "nwos_portable" / "__main__.py").is_file())
            self.assertTrue((installed / install_nwos.INSTALL_MARKER).is_file())
            self.assertFalse(list(installed.rglob("*.dll")))
            self.assertFalse(list(installed.rglob("*.exe")))
            launcher = (installed / "Start-NWOS.bat").read_text(encoding="ascii")
            self.assertIn("python -m nwos_portable", launcher)
            self.assertIn("NWOS_OPEN_WEB_UI=1", launcher)
            self.assertNotIn("dotnet", launcher.lower())

    def test_interactive_launch_opens_browser_but_autostart_does_not(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            install_dir = Path(directory) / "NWOS-Portable"
            with patch.object(install_nwos.subprocess, "Popen") as start:
                install_nwos.install(install_dir, launch=True)
            self.assertEqual("1", start.call_args.kwargs["env"]["NWOS_OPEN_WEB_UI"])

            if install_nwos.os.name == "nt":
                hidden_launcher = (install_dir / "Start-NWOS-Hidden.vbs").read_text(
                    encoding="utf-16"
                )
                self.assertIn('("NWOS_OPEN_WEB_UI") = "0"', hidden_launcher)

    def test_uninstaller_only_removes_a_marked_portable_install(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            install_dir = Path(directory) / "NWOS-Portable"
            install_nwos.install(install_dir)
            user_data = Path(directory) / "user-data"
            user_data.write_text("keep", encoding="utf-8")

            install_nwos.uninstall(install_dir)

            self.assertFalse(install_dir.exists())
            self.assertEqual("keep", user_data.read_text(encoding="utf-8"))

    def test_uninstaller_refuses_unmarked_directory(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            install_dir = Path(directory)
            protected_file = install_dir / "important.txt"
            protected_file.write_text("keep", encoding="utf-8")

            with self.assertRaises(RuntimeError):
                install_nwos.uninstall(install_dir)

            self.assertTrue(protected_file.exists())

    def test_install_requires_python_310_or_newer(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            with patch.object(install_nwos.sys, "version_info", (3, 9, 0)):
                with self.assertRaisesRegex(RuntimeError, "Python 3.10"):
                    install_nwos.install(Path(directory) / "install")

    def test_default_setup_routes_to_the_dotnet_free_installer(self) -> None:
        repository_root = Path(__file__).resolve().parents[3]
        setup = (repository_root / "NWOS-Setup.bat").read_text(encoding="ascii")

        self.assertIn("NWOS-Portable-Setup.bat", setup)
        self.assertIn("--launch", setup)
        self.assertNotIn("powershell", setup.lower())
        self.assertNotIn("dotnet", setup.lower())


if __name__ == "__main__":
    unittest.main()
