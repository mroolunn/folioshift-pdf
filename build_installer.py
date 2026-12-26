"""Build a per-user Windows x64 installer from the PyInstaller folder.

Use 64-bit CPython 3.12 on Windows. All files travel in a single embedded
cabinet. Only standard Windows Installer actions run on the user's machine.
"""

from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import UUID, uuid5

import msilib as m
from msilib import add_data as rows, schema, sequence, text

from app_version import VERSION

PROJECT = Path(__file__).resolve().parent
OUTPUT = PROJECT / "dist" / "windows"
PAYLOAD = OUTPUT / "FolioShift PDF"
MSI = OUTPUT / "FolioShift-PDF-Setup-x64.msi"
UPGRADE = "{1C0407DB-81CD-47CF-B140-AB74E74A382E}"
PROJECT_URL = "https://github.com/mroolunn/folioshift-pdf"


def guid(name):
    return "{" + str(uuid5(UUID(UPGRADE), name)).upper() + "}"


def configure(db):
    summary = db.GetSummaryInformation(4)
    summary.SetProperty(m.PID_PAGECOUNT, 500)
    summary.SetProperty(m.PID_WORDCOUNT, 10)  # compressed, no elevation
    summary.SetProperty(m.PID_TEMPLATE, "x64;1033")
    summary.Persist()
    rows(
        db,
        "Property",
        [
            ("UpgradeCode", UPGRADE),
            ("INSTALLLEVEL", "1"),
            ("ARPPRODUCTICON", "FolioShift.ico"),
            ("ARPURLINFOABOUT", PROJECT_URL),
            ("ARPHELPLINK", PROJECT_URL + "/issues"),
            ("ARPNOMODIFY", "1"),
            ("SecureCustomProperties", "EARLIER;NEWER"),
            ("DefaultUIFont", "Body"),
        ],
    )
    rows(
        db,
        "Upgrade",
        [
            (UPGRADE, None, VERSION, None, 0, None, "EARLIER"),
            (UPGRADE, VERSION, None, None, 2, None, "NEWER"),
        ],
    )
    rows(
        db,
        "LaunchCondition",
        [
            ("Installed OR VersionNT64", "FolioShift PDF requires 64-bit Windows."),
            ("Installed OR NOT NEWER", "A newer FolioShift PDF is already installed."),
            (
                "Installed OR NOT ALLUSERS",
                "Install FolioShift PDF for the current user only.",
            ),
        ],
    )
    # Run the version check before launch conditions. Keep previous-version
    # removal inside the install transaction so a failed upgrade can roll back.
    for name in ("InstallExecuteSequence", "InstallUISequence"):
        actions = []
        for action, condition, order in getattr(sequence, name):
            if action == "LaunchConditions":
                order = 300
            if action == "RemoveExistingProducts":
                order = 1510
            actions.append((action, condition, order))
        rows(db, name, actions)
    # Silent administrative extractions also enable testing the final payload.
    for name in ("AdminExecuteSequence", "AdminUISequence"):
        rows(
            db,
            name,
            [
                (action, cond, order)
                for action, cond, order in getattr(sequence, name)
                if order > 0
            ],
        )
    m.add_tables(db, text)
    icon = m.Binary(str(PROJECT / "folioshift.ico"))
    rows(db, "Icon", [("FolioShift.ico", icon)])
    rows(db, "Binary", [("Logo", icon)])


def dialogs(db):
    rows(
        db,
        "TextStyle",
        [
            ("Body", "Segoe UI", 9, 0x422814, 0),
            ("Heading", "Segoe UI", 15, 0x422814, 1),
            ("Accent", "Segoe UI", 9, 0x5F6908, 1),
        ],
    )

    def panel(name, heading, body, action=None, remove=False):
        cancel = "Cancel" if action else "OK"
        dialog = m.Dialog(
            db, name, 50, 50, 360, 185, 3, "[ProductName] Setup", "OK", "OK", cancel
        )
        dialog.control("Logo", "Icon", 17, 15, 28, 28, 1, None, "Logo", None, None)
        dialog.text("Heading", 53, 16, 292, 24, 3, "{\\Heading}" + heading)
        dialog.text(
            "Version",
            54,
            42,
            278,
            15,
            3,
            "{\\Accent}FolioShift PDF   [ProductVersion]    /    Windows x64",
        )
        dialog.line("Top", 15, 65, 330, 1)
        dialog.text("Message", 18, 77, 325, 59, 3, body)
        dialog.line("Bottom", 15, 141, 330, 1)
        primary = dialog.pushbutton(
            "OK", 184 if action else 271, 152, 74, 20, 3, action or "&Close", cancel
        )
        if remove:
            primary.event("[REMOVE]", "ALL", "1", 1)
        primary.event("EndDialog", "Return", "1", 2)
        if action:
            dialog.pushbutton("Cancel", 265, 152, 80, 20, 3, "&Cancel", "OK").event(
                "EndDialog", "Exit"
            )

    panel(
        "Welcome",
        "Install FolioShift PDF",
        "Install for your Windows account and add FolioShift PDF to the Start menu. Your default PDF viewer stays the same.\n\n[APPDIR]",
        "&Install",
    )
    panel(
        "Maintenance",
        "Remove FolioShift PDF?",
        "Remove the app and its Start menu shortcut from this account. Your PDF documents will stay in place.",
        "&Remove",
        True,
    )
    panel(
        "ExitDialog",
        "Setup complete",
        "FolioShift PDF setup completed successfully. You can close this window.",
    )
    panel("UserExit", "Setup cancelled", "You cancelled setup before it finished.")
    panel(
        "FatalError",
        "Setup could not finish",
        "Close FolioShift PDF, check that you have enough disk space and try again.",
    )
    progress = m.Dialog(
        db,
        "Progress",
        50,
        50,
        360,
        146,
        1,
        "[ProductName] Setup",
        "Cancel",
        None,
        "Cancel",
    )
    progress.pushbutton("Cancel", 270, 112, 72, 20, 3, "&Cancel", "Cancel").event(
        "EndDialog", "Exit"
    )
    progress.text("Title", 16, 16, 325, 26, 3, "{\\Heading}FolioShift PDF")
    progress.text(
        "Status", 16, 55, 325, 23, 3, "Please wait while Windows finishes setup."
    ).mapping("ActionText", "Text")
    progress.control(
        "Meter", "ProgressBar", 16, 86, 325, 13, 1, None, None, None, None
    ).mapping("SetProgress", "Progress")
    rows(
        db,
        "InstallUISequence",
        [
            ("Welcome", "NOT Installed AND NOT REMOVE", 1230),
            (
                "Maintenance",
                "Installed AND NOT REMOVE AND NOT REINSTALL AND NOT RESUME",
                1240,
            ),
            ("Progress", None, 1250),
        ],
    )


def file_name(path, index):
    # MSI requires a unique short form alongside long names in file tables.
    return f"FS{index:06d}|{path.name}"


def files(db, folder):
    rows(
        db,
        "Directory",
        [
            ("TARGETDIR", None, "SourceDir"),
            ("LocalAppDataFolder", "TARGETDIR", "."),
            ("UserPrograms", "LocalAppDataFolder", "Programs"),
            ("APPDIR", "UserPrograms", "FOLIOS~1|FolioShift PDF"),
            ("ProgramMenuFolder", "TARGETDIR", "."),
        ],
    )
    rows(db, "Feature", [("App", None, "FolioShift PDF", None, 1, 1, "APPDIR", 0)])
    dirs = {PAYLOAD: "APPDIR"}
    files = []
    exe = None
    for index, path in enumerate(sorted(PAYLOAD.rglob("*")), 1):
        if path.is_symlink() or path.is_junction():
            raise ValueError(f"Unexpected link in build output: {path}")
        parent = dirs[path.parent]
        if path.is_dir():
            dirs[path] = f"D{index}"
            rows(db, "Directory", [(dirs[path], parent, file_name(path, index))])
            continue
        key = f"F{index}"
        comp = f"C{index}"
        relative = path.relative_to(PAYLOAD).as_posix()
        if relative == "FolioShift PDF.exe":
            exe = key
        files.append((str(path), key))
        rows(
            db, "Component", [(comp, guid("file/" + relative), parent, 256, None, key)]
        )
        rows(db, "FeatureComponents", [("App", comp)])
        rows(
            db,
            "File",
            [
                (
                    key,
                    comp,
                    file_name(path, index),
                    path.stat().st_size,
                    None,
                    None,
                    512,
                    len(files),
                )
            ],
        )
    if not exe:
        raise FileNotFoundError("Build the Windows app before packaging it.")
    rows(
        db,
        "Component",
        [("Menu", guid("menu"), "ProgramMenuFolder", 260, None, "MenuKey")],
    )
    rows(db, "FeatureComponents", [("App", "Menu")])
    rows(
        db,
        "Registry",
        [("MenuKey", 1, r"Software\FolioShift\PDF", "Version", VERSION, "Menu")],
    )
    rows(
        db,
        "Shortcut",
        [
            (
                "StartApp",
                "ProgramMenuFolder",
                "FOLIOS~1|FolioShift PDF",
                "Menu",
                "[#" + exe + "]",
                None,
                "Open FolioShift PDF",
                None,
                "FolioShift.ico",
                0,
                1,
                "APPDIR",
            )
        ],
    )
    cabinet = folder / "files.cab"
    m.FCICreate(str(cabinet), files)
    rows(db, "Media", [(1, len(files), None, "#files.cab", None, None)])
    m.add_stream(db, "files.cab", str(cabinet))
    return len(files)


def build():
    if not m.AMD64:
        raise RuntimeError("Use Windows x64 Python 3.12.")
    if not (PAYLOAD / "_internal" / "NOTICE.md").is_file():
        raise FileNotFoundError(
            "Build FolioShift.spec with --distpath dist/windows first."
        )
    with TemporaryDirectory(dir=OUTPUT) as temp:
        folder = Path(temp)
        output = folder / MSI.name
        db = m.init_database(
            str(output),
            schema,
            "FolioShift PDF",
            guid("product/" + VERSION),
            VERSION,
            "FolioShift PDF",
        )
        configure(db)
        dialogs(db)
        count = files(db, folder)
        db.Commit()
        del db
        output.replace(MSI)
    print(
        f"Built {MSI.name} for {VERSION}, {count} files, {MSI.stat().st_size:,} bytes"
    )


if __name__ == "__main__":
    build()
