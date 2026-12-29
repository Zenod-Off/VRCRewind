import ctypes
from ctypes import wintypes
import os
import socket
import subprocess
import sys
import threading
import time
import webbrowser

from storage import DOSSIER_RESSOURCES, DOSSIER_SCRIPT, FICHIER_CONFIG, charger_json

PORT_UI_DEFAUT = 8765
NOM_EXE_UI = "VRCRewind_UI.exe"
NOM_ICONE = "vrcrewind.ico"
MUTEX_TRACKER = "Local\\VRCRewind_Tracker_Instance"

ID_MENU_AFFICHER = 1001
ID_MENU_SCANNER = 1002
ID_MENU_QUITTER = 1003

_TEXTES_TRAY = {
    "fr": {
        "afficher": "Afficher",
        "scanner": "Rattraper les logs",
        "scanner_en_cours": "Rattrapage en cours…",
        "quitter": "Quitter",
        "scan_ajouts": "Rattrapage terminé : +{ajouts} entrée(s) ({logs} log(s)).",
        "scan_aucun_ajout": "Rattrapage terminé : aucune nouvelle entrée ({logs} log(s)).",
        "scan_a_jour": "Logs déjà à jour ({ignores} log(s)).",
        "scan_aucun_log": "Aucun log VRChat local trouvé.",
        "scan_occupe": "Verrou de données occupé, réessaie dans un instant.",
        "scan_deja_en_cours": "Un rattrapage des logs est déjà en cours.",
        "scan_err": "Erreur pendant le rattrapage des logs.",
        "tooltip": "VRCRewind Tracker — Suivi automatique",
    },
    "en": {
        "afficher": "Show",
        "scanner": "Catch up logs",
        "scanner_en_cours": "Catching up…",
        "quitter": "Quit",
        "scan_ajouts": "Catch-up complete: +{ajouts} new entry/entries ({logs} log(s)).",
        "scan_aucun_ajout": "Catch-up complete: no new entries ({logs} log(s)).",
        "scan_a_jour": "Logs already up to date ({ignores} log(s)).",
        "scan_aucun_log": "No local VRChat logs found.",
        "scan_occupe": "Data lock is busy, please try again shortly.",
        "scan_deja_en_cours": "Log catch-up is already running.",
        "scan_err": "Error while catching up logs.",
        "tooltip": "VRCRewind Tracker — Automatic tracking",
    },
}


def textes_tray_actuels(chemin_config=None):
    cible = chemin_config or FICHIER_CONFIG
    try:
        cfg = charger_json(cible, {})
    except OSError:
        cfg = {}
    langue = str(cfg.get("langue", "fr")).strip().lower() if isinstance(cfg, dict) else "fr"
    return _TEXTES_TRAY["en"] if langue.startswith("en") else _TEXTES_TRAY["fr"]


def resoudre_chemin_icone():
    for base in (DOSSIER_RESSOURCES, DOSSIER_SCRIPT):
        if not base:
            continue
        candidat = os.path.join(base, NOM_ICONE)
        if os.path.isfile(candidat):
            return candidat
    return None


def _serveur_ui_actif(port=PORT_UI_DEFAUT, timeout=0.35):
    try:
        with socket.create_connection(("127.0.0.1", int(port)), timeout=timeout):
            return True
    except OSError:
        return False


def _restaurer_fenetre_ui_native():
    if os.name != "nt":
        return False
    try:
        user32 = ctypes.windll.user32
        user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
        user32.FindWindowW.restype = wintypes.HWND
        user32.IsIconic.argtypes = [wintypes.HWND]
        user32.IsIconic.restype = wintypes.BOOL
        user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
        user32.ShowWindow.restype = wintypes.BOOL
        user32.SetForegroundWindow.argtypes = [wintypes.HWND]
        user32.SetForegroundWindow.restype = wintypes.BOOL
        hwnd = user32.FindWindowW(None, "VRCRewind")
        if not hwnd:
            return False
        user32.ShowWindow(hwnd, 9 if user32.IsIconic(hwnd) else 5)
        user32.SetForegroundWindow(hwnd)
        return True
    except (OSError, AttributeError):
        return False


def ouvrir_ou_afficher_ui(port=PORT_UI_DEFAUT):
    if _restaurer_fenetre_ui_native():
        return "window_restored"

    if _serveur_ui_actif(port=port):
        webbrowser.open(f"http://127.0.0.1:{int(port)}/rewind_rapport.html")
        return "browser_opened"

    candidats_exe = [
        os.path.join(DOSSIER_SCRIPT, NOM_EXE_UI),
        os.path.join(DOSSIER_SCRIPT, "dist", NOM_EXE_UI),
    ]
    for exe_ui in candidats_exe:
        if os.path.isfile(exe_ui):
            subprocess.Popen([exe_ui], cwd=os.path.dirname(exe_ui))
            return "exe_launched"

    script_ui = os.path.join(DOSSIER_SCRIPT, "serveur_ui.py")
    if not getattr(sys, "frozen", False) and os.path.isfile(script_ui):
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        subprocess.Popen([sys.executable, script_ui], cwd=DOSSIER_SCRIPT, creationflags=flags)
        return "script_launched"

    return "unavailable"


def acquerir_mutex_tracker():
    if os.name != "nt":
        return None, True
    try:
        kernel32 = ctypes.windll.kernel32
        kernel32.CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR]
        kernel32.CreateMutexW.restype = wintypes.HANDLE
        kernel32.GetLastError.argtypes = []
        kernel32.GetLastError.restype = wintypes.DWORD
        handle = kernel32.CreateMutexW(None, False, MUTEX_TRACKER)
        if not handle:
            return None, True
        deja_existant = kernel32.GetLastError() == 183
        if deja_existant:
            kernel32.CloseHandle(handle)
            return None, False
        return handle, True
    except (OSError, AttributeError):
        return None, True


def liberer_mutex_tracker(handle):
    if handle and os.name == "nt":
        try:
            ctypes.windll.kernel32.CloseHandle(handle)
        except (OSError, AttributeError):
            pass


if os.name == "nt":
    LRESULT = ctypes.c_ssize_t
    WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)

    WM_DESTROY = 0x0002
    WM_USER = 0x0400
    WM_TRAY = WM_USER + 20
    WM_LBUTTONUP = 0x0202
    WM_LBUTTONDBLCLK = 0x0203
    WM_RBUTTONUP = 0x0205
    WM_CONTEXTMENU = 0x007B

    NIM_ADD = 0x00000000
    NIM_MODIFY = 0x00000001
    NIM_DELETE = 0x00000002
    NIF_MESSAGE = 0x00000001
    NIF_ICON = 0x00000002
    NIF_TIP = 0x00000004
    NIF_INFO = 0x00000010
    NIIF_INFO = 0x00000001

    IMAGE_ICON = 1
    LR_LOADFROMFILE = 0x0010
    LR_DEFAULTSIZE = 0x0040
    IDI_APPLICATION = 32512

    MF_STRING = 0x0000
    MF_GRAYED = 0x0001
    MF_DISABLED = 0x0002
    MF_SEPARATOR = 0x0800
    TPM_LEFTALIGN = 0x0000
    TPM_BOTTOMALIGN = 0x0020
    TPM_RIGHTBUTTON = 0x0002
    TPM_RETURNCMD = 0x0100

    class _WNDCLASSEXW(ctypes.Structure):
        _fields_ = [
            ("cbSize", wintypes.UINT),
            ("style", wintypes.UINT),
            ("lpfnWndProc", WNDPROC),
            ("cbClsExtra", ctypes.c_int),
            ("cbWndExtra", ctypes.c_int),
            ("hInstance", wintypes.HINSTANCE),
            ("hIcon", wintypes.HICON),
            ("hCursor", wintypes.HICON),
            ("hbrBackground", wintypes.HBRUSH),
            ("lpszMenuName", wintypes.LPCWSTR),
            ("lpszClassName", wintypes.LPCWSTR),
            ("hIconSm", wintypes.HICON),
        ]

    class _NOTIFYICONDATAW(ctypes.Structure):
        _fields_ = [
            ("cbSize", wintypes.DWORD),
            ("hWnd", wintypes.HWND),
            ("uID", wintypes.UINT),
            ("uFlags", wintypes.UINT),
            ("uCallbackMessage", wintypes.UINT),
            ("hIcon", wintypes.HICON),
            ("szTip", ctypes.c_wchar * 128),
            ("dwState", wintypes.DWORD),
            ("dwStateMask", wintypes.DWORD),
            ("szInfo", ctypes.c_wchar * 256),
            ("uTimeoutOrVersion", wintypes.UINT),
            ("szInfoTitle", ctypes.c_wchar * 64),
            ("dwInfoFlags", wintypes.DWORD),
            ("guidItem", ctypes.c_byte * 16),
            ("hBalloonIcon", wintypes.HICON),
        ]

    def _configurer_api_win32():
        user32 = ctypes.windll.user32
        shell32 = ctypes.windll.shell32
        kernel32 = ctypes.windll.kernel32

        kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
        kernel32.GetModuleHandleW.restype = wintypes.HMODULE

        user32.RegisterWindowMessageW.argtypes = [wintypes.LPCWSTR]
        user32.RegisterWindowMessageW.restype = wintypes.UINT
        user32.RegisterClassExW.argtypes = [ctypes.POINTER(_WNDCLASSEXW)]
        user32.RegisterClassExW.restype = wintypes.ATOM
        user32.UnregisterClassW.argtypes = [wintypes.LPCWSTR, wintypes.HINSTANCE]
        user32.UnregisterClassW.restype = wintypes.BOOL
        user32.CreateWindowExW.argtypes = [
            wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
            ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
            wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID,
        ]
        user32.CreateWindowExW.restype = wintypes.HWND
        user32.DestroyWindow.argtypes = [wintypes.HWND]
        user32.DestroyWindow.restype = wintypes.BOOL
        user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
        user32.DefWindowProcW.restype = LRESULT
        user32.LoadImageW.argtypes = [
            wintypes.HINSTANCE, wintypes.LPCWSTR, wintypes.UINT,
            ctypes.c_int, ctypes.c_int, wintypes.UINT,
        ]
        user32.LoadImageW.restype = wintypes.HANDLE
        user32.LoadIconW.argtypes = [wintypes.HINSTANCE, wintypes.LPCWSTR]
        user32.LoadIconW.restype = wintypes.HICON
        user32.DestroyIcon.argtypes = [wintypes.HICON]
        user32.DestroyIcon.restype = wintypes.BOOL
        user32.CreatePopupMenu.argtypes = []
        user32.CreatePopupMenu.restype = wintypes.HMENU
        user32.AppendMenuW.argtypes = [wintypes.HMENU, wintypes.UINT, ctypes.c_size_t, wintypes.LPCWSTR]
        user32.AppendMenuW.restype = wintypes.BOOL
        user32.DestroyMenu.argtypes = [wintypes.HMENU]
        user32.DestroyMenu.restype = wintypes.BOOL
        user32.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
        user32.GetCursorPos.restype = wintypes.BOOL
        user32.SetForegroundWindow.argtypes = [wintypes.HWND]
        user32.SetForegroundWindow.restype = wintypes.BOOL
        user32.TrackPopupMenu.argtypes = [
            wintypes.HMENU, wintypes.UINT, ctypes.c_int, ctypes.c_int,
            ctypes.c_int, wintypes.HWND, wintypes.LPVOID,
        ]
        user32.TrackPopupMenu.restype = wintypes.BOOL
        user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
        user32.PostMessageW.restype = wintypes.BOOL
        user32.PostQuitMessage.argtypes = [ctypes.c_int]
        user32.PostQuitMessage.restype = None
        user32.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
        user32.GetMessageW.restype = wintypes.BOOL
        user32.TranslateMessage.argtypes = [ctypes.POINTER(wintypes.MSG)]
        user32.TranslateMessage.restype = wintypes.BOOL
        user32.DispatchMessageW.argtypes = [ctypes.POINTER(wintypes.MSG)]
        user32.DispatchMessageW.restype = LRESULT

        shell32.Shell_NotifyIconW.argtypes = [wintypes.DWORD, ctypes.POINTER(_NOTIFYICONDATAW)]
        shell32.Shell_NotifyIconW.restype = wintypes.BOOL

        return user32, shell32, kernel32


class IconeTrayTracker:
    def __init__(self, on_show, on_scan, on_quit, chemin_icone=None, is_scanning=None):
        self._on_show = on_show
        self._on_scan = on_scan
        self._on_quit = on_quit
        self._is_scanning = is_scanning
        self._chemin_icone = chemin_icone or resoudre_chemin_icone()
        self._hwnd = None
        self._hicon = None
        self._icone_chargee_fichier = False
        self._hinstance = None
        self._nom_classe = f"VRCRewindTrackerTray_{os.getpid()}_{id(self)}"
        self._wm_taskbar = 0
        self._wndproc = None
        self._dernier_clic_ui = 0.0
        self._verrou_nid = threading.Lock()
        self._user32 = None
        self._shell32 = None
        self._kernel32 = None

    def _charger_icone(self):
        if self._chemin_icone and os.path.isfile(self._chemin_icone):
            hicon = self._user32.LoadImageW(
                None,
                self._chemin_icone,
                IMAGE_ICON,
                0,
                0,
                LR_LOADFROMFILE | LR_DEFAULTSIZE,
            )
            if hicon:
                self._icone_chargee_fichier = True
                return hicon
        self._icone_chargee_fichier = False
        return self._user32.LoadIconW(None, ctypes.cast(IDI_APPLICATION, wintypes.LPCWSTR))

    def _construire_nid(self, flags, tooltip=None, info_titre=None, info_texte=None):
        nid = _NOTIFYICONDATAW()
        nid.cbSize = ctypes.sizeof(_NOTIFYICONDATAW)
        nid.hWnd = self._hwnd
        nid.uID = 1
        nid.uFlags = flags
        nid.uCallbackMessage = WM_TRAY
        nid.hIcon = self._hicon
        nid.szTip = (tooltip or textes_tray_actuels()["tooltip"])[:127]
        if info_texte:
            nid.szInfoTitle = (info_titre or "VRCRewind")[:63]
            nid.szInfo = str(info_texte)[:255]
            nid.dwInfoFlags = NIIF_INFO
        return nid

    def _ajouter_icone(self):
        with self._verrou_nid:
            if not self._hwnd or not self._shell32:
                return False
            nid = self._construire_nid(NIF_MESSAGE | NIF_ICON | NIF_TIP)
            return bool(self._shell32.Shell_NotifyIconW(NIM_ADD, ctypes.byref(nid)))

    def _supprimer_icone(self):
        with self._verrou_nid:
            if not self._hwnd or not self._shell32:
                return
            nid = _NOTIFYICONDATAW()
            nid.cbSize = ctypes.sizeof(_NOTIFYICONDATAW)
            nid.hWnd = self._hwnd
            nid.uID = 1
            self._shell32.Shell_NotifyIconW(NIM_DELETE, ctypes.byref(nid))

    def maj_tooltip(self, texte):
        with self._verrou_nid:
            if not self._hwnd or not self._shell32:
                return
            nid = self._construire_nid(NIF_TIP, tooltip=texte)
            self._shell32.Shell_NotifyIconW(NIM_MODIFY, ctypes.byref(nid))

    def notifier(self, message, titre="VRCRewind"):
        with self._verrou_nid:
            if not self._hwnd or not self._shell32:
                return
            nid = self._construire_nid(NIF_INFO | NIF_TIP, tooltip=message, info_titre=titre, info_texte=message)
            self._shell32.Shell_NotifyIconW(NIM_MODIFY, ctypes.byref(nid))

    def _declencher_afficher(self):
        maintenant = time.monotonic()
        if (maintenant - self._dernier_clic_ui) < 0.6:
            return
        self._dernier_clic_ui = maintenant
        if callable(self._on_show):
            self._on_show()

    def _ouvrir_menu_contextuel(self):
        textes = textes_tray_actuels()
        en_cours = bool(callable(self._is_scanning) and self._is_scanning())
        menu = self._user32.CreatePopupMenu()
        if not menu:
            return
        try:
            self._user32.AppendMenuW(menu, MF_STRING, ID_MENU_AFFICHER, textes["afficher"])
            flags_scan = (MF_STRING | MF_GRAYED | MF_DISABLED) if en_cours else MF_STRING
            libelle_scan = textes["scanner_en_cours"] if en_cours else textes["scanner"]
            self._user32.AppendMenuW(menu, flags_scan, ID_MENU_SCANNER, libelle_scan)
            self._user32.AppendMenuW(menu, MF_SEPARATOR, 0, None)
            self._user32.AppendMenuW(menu, MF_STRING, ID_MENU_QUITTER, textes["quitter"])

            pt = wintypes.POINT()
            self._user32.GetCursorPos(ctypes.byref(pt))
            self._user32.SetForegroundWindow(self._hwnd)
            cmd = self._user32.TrackPopupMenu(
                menu,
                TPM_LEFTALIGN | TPM_BOTTOMALIGN | TPM_RIGHTBUTTON | TPM_RETURNCMD,
                pt.x,
                pt.y,
                0,
                self._hwnd,
                None,
            )
            self._user32.PostMessageW(self._hwnd, 0, 0, 0)
        finally:
            self._user32.DestroyMenu(menu)

        if cmd == ID_MENU_AFFICHER:
            self._declencher_afficher()
        elif cmd == ID_MENU_SCANNER and callable(self._on_scan):
            self._on_scan()
        elif cmd == ID_MENU_QUITTER:
            if callable(self._on_quit):
                self._on_quit()
            self.arreter()

    def _gerer_message(self, hwnd, msg, wparam, lparam):
        if self._wm_taskbar and msg == self._wm_taskbar:
            self._ajouter_icone()
            return 0
        if msg == WM_TRAY:
            evt = lparam & 0xFFFF
            if evt in (WM_LBUTTONUP, WM_LBUTTONDBLCLK):
                self._declencher_afficher()
                return 0
            if evt in (WM_RBUTTONUP, WM_CONTEXTMENU):
                self._ouvrir_menu_contextuel()
                return 0
        elif msg == WM_DESTROY:
            self._supprimer_icone()
            self._user32.PostQuitMessage(0)
            return 0
        return self._user32.DefWindowProcW(hwnd, msg, wparam, lparam)

    def arreter(self):
        if self._hwnd and self._user32:
            self._user32.PostMessageW(self._hwnd, WM_DESTROY, 0, 0)

    def executer(self, on_ready=None):
        if os.name != "nt":
            raise OSError("System Tray Win32 disponible uniquement sous Windows.")

        self._user32, self._shell32, self._kernel32 = _configurer_api_win32()
        self._hinstance = self._kernel32.GetModuleHandleW(None)
        self._wm_taskbar = self._user32.RegisterWindowMessageW("TaskbarCreated")
        self._wndproc = WNDPROC(self._gerer_message)

        wc = _WNDCLASSEXW()
        wc.cbSize = ctypes.sizeof(_WNDCLASSEXW)
        wc.lpfnWndProc = self._wndproc
        wc.hInstance = self._hinstance
        wc.lpszClassName = self._nom_classe

        if not self._user32.RegisterClassExW(ctypes.byref(wc)):
            raise OSError("Échec RegisterClassExW pour le System Tray.")

        try:
            self._hwnd = self._user32.CreateWindowExW(
                0, self._nom_classe, "VRCRewindTrackerTray", 0,
                0, 0, 0, 0, None, None, self._hinstance, None,
            )
            if not self._hwnd:
                raise OSError("Échec CreateWindowExW pour le System Tray.")

            self._hicon = self._charger_icone()
            if not self._ajouter_icone():
                raise OSError("Échec Shell_NotifyIconW(NIM_ADD).")

            if callable(on_ready):
                on_ready()

            msg = wintypes.MSG()
            while self._user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                self._user32.TranslateMessage(ctypes.byref(msg))
                self._user32.DispatchMessageW(ctypes.byref(msg))
        finally:
            self._supprimer_icone()
            with self._verrou_nid:
                hwnd_a_detruire = self._hwnd
                self._hwnd = None
            if hwnd_a_detruire:
                self._user32.DestroyWindow(hwnd_a_detruire)
            if self._hicon and self._icone_chargee_fichier:
                self._user32.DestroyIcon(self._hicon)
                self._hicon = None
            self._user32.UnregisterClassW(self._nom_classe, self._hinstance)
