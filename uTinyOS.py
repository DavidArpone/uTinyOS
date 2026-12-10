#!/usr/bin/env python3
"""
configurar_placa.py  -  Configurador y flasheador para proyectos ESP-IDF (v5.x)

Colocar en la RAIZ del proyecto (junto a CMakeLists.txt y a la carpeta uTinyOS_UI)
y abrir con DOBLE CLICK (renombrar a .pyw para que no aparezca la consola negra).
No hace falta abrir la terminal de ESP-IDF: el script busca la instalacion solo
(ESP-IDF Installation Manager / instalador clasico) y activa su entorno. Si no la
encuentra, pide elegir el script de activacion y lo recuerda en .configurar_placa.json.
Tambien funciona si se lo lanza desde una terminal de ESP-IDF ya activada.

Que hace al presionar OK:
  1. Calcula cuanto ocupa la carpeta uTinyOS_UI y arma partitions.csv:
        nvs | otadata | phy_init | ota_0 | ota_1 | uTinyOS_UI (spiffs)
  2. Si el chip de la placa cambio, ejecuta  idf.py set-target <chip>
  3. Ajusta sdkconfig: frecuencia de CPU, tamano de flash y tabla de
     particiones custom (partitions.csv)
  4. Ejecuta  idf.py reconfigure
  5. Ejecuta  idf.py -p <puerto> flash   (compila y flashea)
Todo lo que se hace se muestra en el cuadro de log.
"""

import glob
import json
import os
import queue
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import threading
import traceback
from pathlib import Path


def _fatal(title, text):
    """Muestra el error aunque se haya abierto con doble click (si no, la consola se cierra sola)
    y lo guarda en configurar_placa_error.log junto al script."""
    try:
        (Path(__file__).resolve().parent / "configurar_placa_error.log").write_text(text, encoding="utf-8")
    except Exception:
        pass
    try:
        import ctypes
        ctypes.windll.user32.MessageBoxW(0, text[-1500:], title, 0x10)
    except Exception:
        try:
            print(text)
            input("\nPresiona Enter para cerrar...")
        except Exception:
            pass


sys.excepthook = lambda et, ev, tb: _fatal(
    "configurar_placa - error", "".join(traceback.format_exception(et, ev, tb)))

try:
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk
    from tkinter.scrolledtext import ScrolledText
except ImportError as _exc:
    _fatal("configurar_placa - falta tkinter",
           f"No se pudo cargar tkinter ({_exc}).\n\n"
           f"Este Python no lo incluye: {sys.executable}\n"
           "Instala Python desde python.org (opcion 'tcl/tk and IDLE') o abri el script con "
           "el Python de ESP-IDF.")
    sys.exit(1)

# --------------------------------------------------------------------------
# Rutas
# --------------------------------------------------------------------------
ROOT = Path(__file__).resolve().parent
UI_DIR = ROOT / "uTinyOS_UI"          # carpeta que se monta en SPIFFS
CSV_NAME = "partitions.csv"
CSV_PATH = ROOT / CSV_NAME
SDKCONFIG = ROOT / "sdkconfig"
SPIFFS_LABEL = "uTinyOS_UI"           # nombre de la particion (max. 16 caracteres)

# --------------------------------------------------------------------------
# Parametros de la tabla de particiones (ajustables)
# --------------------------------------------------------------------------
NVS_KB = 24            # tamano minimo pedido para NVS (se agranda si sobra hueco de alineacion)
SPIFFS_GROWTH = 1.25   # margen de crecimiento sobre lo que ocupa uTinyOS_UI
SPIFFS_GC_BLOCKS = 5   # bloques de 4 KB reservados para el garbage collector de SPIFFS
SPIFFS_MIN = 0x10000   # tamano minimo de la particion SPIFFS (64 KB)
SPIFFS_PAGE = 256      # CONFIG_SPIFFS_PAGE_SIZE por defecto

FIRST_OFFSET = 0x9000  # la tabla de particiones esta en 0x8000 y ocupa 0x1000
OTADATA_SIZE = 0x2000
PHY_SIZE = 0x1000
APP_ALIGN = 0x10000    # las particiones app deben estar alineadas a 64 KB
SECTOR = 0x1000        # alineacion de las particiones data

# --------------------------------------------------------------------------
# Placas: nombre -> (chip para idf.py, frecuencia CPU en MHz, flash por defecto)
# Si tu modulo tiene otro tamano de flash, cambialo en el desplegable "Flash".
# --------------------------------------------------------------------------
BOARDS = {
    "ESP32 DevKitC / DevKit V1 / NodeMCU-32S (4 MB)": ("esp32",   240, "4MB"),
    "ESP32-WROVER-KIT (4 MB + PSRAM)":                ("esp32",   240, "4MB"),
    "ESP32-CAM AI-Thinker (4 MB)":                    ("esp32",   240, "4MB"),
    "ESP32-S2-Saola-1 (4 MB)":                        ("esp32s2", 240, "4MB"),
    "ESP32-S3-DevKitC-1 N8 (8 MB)":                   ("esp32s3", 240, "8MB"),
    "ESP32-S3-DevKitC-1 N16R8 (16 MB)":               ("esp32s3", 240, "16MB"),
    "ESP32-C3-DevKitM-1 / SuperMini (4 MB)":          ("esp32c3", 160, "4MB"),
    "ESP32-C6-DevKitC-1 (8 MB)":                      ("esp32c6", 160, "8MB"),
    "ESP32-C2 / ESP8684-DevKitM-1 (4 MB)":            ("esp32c2", 120, "4MB"),
    "ESP32-H2-DevKitM-1 (4 MB)":                      ("esp32h2",  96, "4MB"),
}
FLASH_SIZES = ["1MB", "2MB", "4MB", "8MB", "16MB", "32MB"]

CFG_PATH = ROOT / ".configurar_placa.json"   # script de activacion elegido por el usuario
ENV_MARK = "@@ENV@@"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
IDF_ENV = dict(os.environ)                   # se reemplaza al activar ESP-IDF

ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")

# Opciones de sdkconfig que se reescriben (grupos "choice" + valores derivados)
CHOICE_RE = re.compile(
    r"^(?:# )?CONFIG_(?:"
    r"ESP_DEFAULT_CPU_FREQ_MHZ_\d+"
    r"|ESPTOOLPY_FLASHSIZE_\d+MB"
    r"|PARTITION_TABLE_(?:SINGLE_APP\w*|TWO_OTA\w*|CUSTOM)"
    r")(?:=y| is not set)\s*$"
)
VALUE_RE = re.compile(
    r"^CONFIG_(?:ESP_DEFAULT_CPU_FREQ_MHZ=\d+"
    r"|ESPTOOLPY_FLASHSIZE=\".*\""
    r"|PARTITION_TABLE_(?:CUSTOM_)?FILENAME=\".*\")\s*$"
)


# --------------------------------------------------------------------------
# Utilidades
# --------------------------------------------------------------------------
def align_up(value, align):
    return (value + align - 1) // align * align


def flash_bytes(flash):
    return int(flash.replace("MB", "")) * 1024 * 1024


def _norm_env(pairs):
    return {(k.upper() if os.name == "nt" else k): v for k, v in pairs}


def _env_get(name):
    return IDF_ENV.get(name.upper() if os.name == "nt" else name)


def idf_active():
    """True si el script se lanzo desde una terminal con ESP-IDF ya activado."""
    return bool(os.environ.get("IDF_PATH")) and bool(os.environ.get("IDF_PYTHON_ENV_PATH"))


def capture_env(script, extra_env=None):
    """Ejecuta un script de activacion de ESP-IDF y devuelve el entorno resultante."""
    script = str(script)
    low = script.lower()
    base = dict(os.environ)
    base.update(extra_env or {})

    if low.endswith(".ps1"):
        q = script.replace("'", "''")
        cmd = ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command",
               "[Console]::OutputEncoding = [Text.Encoding]::UTF8; "
               f". '{q}' *> $null; Write-Output '{ENV_MARK}'; "
               "Get-ChildItem Env: | ForEach-Object { '{0}={1}' -f $_.Name, $_.Value }"]
    elif low.endswith((".bat", ".cmd")):
        tmp = Path(tempfile.gettempdir()) / "configurar_placa_env.bat"
        tmp.write_text(
            f'@echo off\r\nchcp 65001 >nul\r\ncall "{script}" >nul 2>&1\r\necho {ENV_MARK}\r\nset\r\n',
            encoding="utf-8",
        )
        cmd = ["cmd.exe", "/d", "/c", str(tmp)]
    elif low.endswith(".sh"):
        cmd = ["bash", "-c", f'. "{script}" >/dev/null 2>&1; echo {ENV_MARK}; env']
    else:
        raise RuntimeError(f"Tipo de script no soportado: {script}")

    res = subprocess.run(
        cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
        env=base, timeout=180, stdin=subprocess.DEVNULL, creationflags=NO_WINDOW,
    )
    if ENV_MARK not in res.stdout:
        detail = (res.stderr or res.stdout or "sin salida").strip()[-600:]
        raise RuntimeError(f"El script de activacion no devolvio el entorno:\n{detail}")
    text = res.stdout.split(ENV_MARK, 1)[1]
    pairs = [ln.split("=", 1) for ln in text.splitlines() if "=" in ln and not ln.startswith("=")]
    return _norm_env(pairs)


def validate_env(env):
    if not env.get("IDF_PATH"):
        raise RuntimeError("Tras activar el script no quedo definido IDF_PATH.")
    if shutil.which("cmake", path=env.get("PATH")) is None:
        raise RuntimeError("El entorno activado no incluye cmake: el script de activacion no "
                           "es el correcto o IDF_TOOLS_PATH apunta a otra carpeta.")


def find_activation():
    """Busca como activar ESP-IDF. Devuelve (script, extra_env, descripcion) o None."""
    # 1) el que el usuario eligio antes
    if CFG_PATH.exists():
        try:
            cfg = json.loads(CFG_PATH.read_text(encoding="utf-8"))
            if Path(cfg.get("script", "")).exists():
                return Path(cfg["script"]), cfg.get("extra_env", {}), "elegido anteriormente"
        except Exception:
            pass

    # 2) ESP-IDF Installation Manager (eim_idf.json)
    home = Path.home()
    cands = [Path(r"C:\Espressif\tools\eim_idf.json"),
             home / ".espressif" / "tools" / "eim_idf.json",
             home / ".espressif" / "eim_idf.json"]
    for jp in cands:
        if not jp.exists():
            continue
        try:
            data = json.loads(jp.read_text(encoding="utf-8-sig"))
        except Exception:
            continue
        installs = data.get("idfInstalled") or []
        if not installs:
            continue
        inst = next((i for i in installs if i.get("id") == data.get("idfSelectedId")), installs[0])
        extra = {"IDF_TOOLS_PATH": inst["idfToolsPath"]} if inst.get("idfToolsPath") else {}
        desc = f"ESP-IDF {inst.get('name', '')}".strip()
        act = inst.get("activationScript")
        if act and Path(act).exists():
            return Path(act), extra, desc
        if inst.get("path"):
            exp = Path(inst["path"]) / ("export.ps1" if os.name == "nt" else "export.sh")
            if exp.exists():
                return exp, extra, desc

    # 3) instalador clasico de Windows
    classic = sorted(glob.glob(r"C:\Espressif\frameworks\*\export.ps1"))
    if classic:
        return Path(classic[-1]), {"IDF_TOOLS_PATH": r"C:\Espressif"}, "instalador clasico"
    return None


def idf_python():
    """Python del entorno de ESP-IDF (el que tiene las dependencias de idf.py)."""
    env_path = _env_get("IDF_PYTHON_ENV_PATH")
    if env_path:
        for rel in ("Scripts/python.exe", "bin/python"):
            cand = Path(env_path) / rel
            if cand.exists():
                return str(cand)
    return shutil.which("python", path=_env_get("PATH")) or sys.executable


def find_idf_cmd():
    # idf.py es un script .py: se lanza siempre con el python del entorno de IDF
    idf_path = _env_get("IDF_PATH")
    if idf_path and (Path(idf_path) / "tools" / "idf.py").exists():
        return [idf_python(), str(Path(idf_path) / "tools" / "idf.py")]
    found = shutil.which("idf.py", path=_env_get("PATH"))
    if found:
        return [idf_python(), found] if found.lower().endswith(".py") else [found]
    raise RuntimeError(
        "No encuentro ESP-IDF. Usa el boton 'Elegir ESP-IDF...' y selecciona su "
        "script de activacion (activate_idf*.ps1, export.ps1 o export.bat)."
    )


def list_ports():
    ports = []
    try:
        from serial.tools import list_ports as lp
        ports = [p.device for p in lp.comports()]
    except Exception:
        # pyserial no esta en este python: se lo pido al python de ESP-IDF
        try:
            out = subprocess.run(
                [idf_python(), "-m", "serial.tools.list_ports"],
                capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=15,
                env=IDF_ENV, stdin=subprocess.DEVNULL, creationflags=NO_WINDOW,
            ).stdout
            ports = re.findall(r"^(COM\d+|/dev/\S+)", out, re.M)
        except Exception:
            ports = []
    if sys.platform.startswith("linux"):
        ports = [p for p in ports if "ttyUSB" in p or "ttyACM" in p]
        if not ports:
            ports = glob.glob("/dev/ttyUSB*") + glob.glob("/dev/ttyACM*")
    # orden natural: COM3 antes que COM10
    return sorted(set(ports), key=lambda x: [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", x)])


USB_UART_VIDS = (0x303A, 0x10C4, 0x1A86, 0x0403, 0x067B)  # Espressif, CP210x, CH340, FTDI, Prolific


def _natural_key(text):
    return [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", text)]


def usb_ports():
    """Puertos USB-serie [(dispositivo, descripcion)]. Se le pregunta a pyserial del Python de
    ESP-IDF, asi se descartan los COM de Bluetooth y los puertos legacy (COM1, etc.)."""
    code = ("import json, serial.tools.list_ports as lp;"
            "print(json.dumps([[p.device, p.vid, p.pid, p.description] for p in lp.comports()]))")
    try:
        out = subprocess.run(
            [idf_python(), "-c", code], capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=20, env=IDF_ENV, stdin=subprocess.DEVNULL,
            creationflags=NO_WINDOW,
        ).stdout
        rows = json.loads(out.strip().splitlines()[-1])
    except Exception:
        return [(p, "") for p in list_ports()]
    rows = [r for r in rows if r[1] is not None]          # solo dispositivos USB
    rows.sort(key=lambda r: (r[1] not in USB_UART_VIDS, _natural_key(r[0])))
    return [(r[0], r[3] or "") for r in rows]


def chip_to_target(name):
    n = name.upper()
    if n.startswith("ESP8684"):
        return "esp32c2"
    m = re.match(r"ESP32-(S2|S3|C2|C3|C5|C61|C6|H2|P4)", n)
    if m:
        return "esp32" + m.group(1).lower()
    return "esp32" if n.startswith("ESP32") else None


def parse_flash_id(text):
    """Interpreta la salida de 'esptool flash-id'. Devuelve dict o None si no hay chip."""
    text = ANSI_RE.sub("", text)
    m = re.search(r"(?:Chip type:|Chip is|Connected to)\s+(ESP\S+)", text)
    if not m:
        return None
    chip = m.group(1).rstrip(":,")
    fl = re.search(r"(?:Detected )?[Ff]lash size:\s*(\d+)\s*([KM])B", text)
    flash = f"{fl.group(1)}MB" if fl and fl.group(2) == "M" else None
    ps = re.search(r"PSRAM\s+(\d+\s*MB)", text)
    return {
        "chip": chip,
        "target": chip_to_target(chip),
        "flash": flash,
        "psram": ps.group(1).replace(" ", "") if ps else None,
    }


def probe_port(port):
    """Conecta con esptool al puerto y lee chip y flash. None si no responde."""
    for sub in ("flash-id", "flash_id"):
        cmd = [idf_python(), "-m", "esptool", "-p", port, "--connect-attempts", "2", sub]
        try:
            res = subprocess.run(
                cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                timeout=40, env=dict(IDF_ENV, PYTHONIOENCODING="utf-8"),
                stdin=subprocess.DEVNULL, creationflags=NO_WINDOW,
            )
        except subprocess.TimeoutExpired:
            return None
        text = (res.stdout or "") + (res.stderr or "")
        info = parse_flash_id(text)
        if info:
            return info
        low = text.lower()
        if "invalid choice" not in low and "unrecognized" not in low:
            break          # el comando existe pero no hubo conexion: no tiene sentido reintentar
    return None


def current_target():
    if not SDKCONFIG.exists():
        return None
    m = re.search(r'^CONFIG_IDF_TARGET="(\w+)"', SDKCONFIG.read_text(encoding="utf-8", errors="replace"), re.M)
    return m.group(1) if m else None


def has_spiffs_image_call():
    candidates = [ROOT / "CMakeLists.txt", ROOT / "main" / "CMakeLists.txt"]
    candidates += list(ROOT.glob("components/*/CMakeLists.txt"))
    for cm in candidates:
        if cm.exists() and "spiffs_create_partition_image" in cm.read_text(encoding="utf-8", errors="replace"):
            return True
    return False


# --------------------------------------------------------------------------
# Tabla de particiones
# --------------------------------------------------------------------------
def estimate_spiffs_usage(folder):
    """Estima los bytes que ocuparan los archivos dentro de SPIFFS
    (1 pagina de indice + paginas de datos por archivo)."""
    total, nfiles, raw = 0, 0, 0
    for dirpath, _, files in os.walk(folder):
        for name in files:
            size = (Path(dirpath) / name).stat().st_size
            raw += size
            data_pages = max(1, -(-size // (SPIFFS_PAGE - 5)))
            total += (1 + data_pages) * SPIFFS_PAGE
            nfiles += 1
    return total, raw, nfiles


def build_layout(flash, spiffs_used):
    total_flash = flash_bytes(flash)
    spiffs_need = max(
        SPIFFS_MIN,
        align_up(int(spiffs_used * SPIFFS_GROWTH) + SPIFFS_GC_BLOCKS * SECTOR, SECTOR),
    )

    nvs_req = max(0x3000, align_up(NVS_KB * 1024, SECTOR))
    ota0_off = align_up(FIRST_OFFSET + nvs_req + OTADATA_SIZE + PHY_SIZE, APP_ALIGN)
    # NVS ocupa el hueco que quedaria vacio por la alineacion de ota_0
    nvs_size = ota0_off - FIRST_OFFSET - OTADATA_SIZE - PHY_SIZE
    otadata_off = FIRST_OFFSET + nvs_size
    phy_off = otadata_off + OTADATA_SIZE

    free = total_flash - ota0_off
    ota_size = ((free - spiffs_need) // 2) // APP_ALIGN * APP_ALIGN
    if ota_size < APP_ALIGN:
        raise ValueError(
            f"No hay espacio: con {flash} de flash, SPIFFS necesita {spiffs_need // 1024} KB "
            f"y no quedan dos slots OTA. Elegi una flash mas grande o reduci uTinyOS_UI."
        )
    ota1_off = ota0_off + ota_size
    spiffs_off = ota1_off + ota_size
    spiffs_size = total_flash - spiffs_off

    layout = [
        ("nvs",         "data", "nvs",    FIRST_OFFSET, nvs_size),
        ("otadata",     "data", "ota",    otadata_off,  OTADATA_SIZE),
        ("phy_init",    "data", "phy",    phy_off,      PHY_SIZE),
        ("ota_0",       "app",  "ota_0",  ota0_off,     ota_size),
        ("ota_1",       "app",  "ota_1",  ota1_off,     ota_size),
        (SPIFFS_LABEL,  "data", "spiffs", spiffs_off,   spiffs_size),
    ]
    return layout, nvs_req, spiffs_need


def write_csv(layout):
    lines = [
        "# ESP-IDF Partition Table (generado por configurar_placa.py)",
        "# Name,       Type, SubType, Offset,   Size,     Flags",
    ]
    for name, typ, sub, off, size in layout:
        lines.append(f"{name}, {typ}, {sub}, 0x{off:x}, 0x{size:x},")
    text = "\n".join(lines) + "\n"
    with open(CSV_PATH, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    return text


# --------------------------------------------------------------------------
# sdkconfig
# --------------------------------------------------------------------------
def patch_sdkconfig(cpu_mhz, flash):
    shutil.copy(SDKCONFIG, ROOT / "sdkconfig.bak")
    kept = []
    for line in SDKCONFIG.read_text(encoding="utf-8", errors="replace").splitlines():
        if CHOICE_RE.match(line) or VALUE_RE.match(line):
            continue
        kept.append(line)
    kept += [
        "",
        "# --- configurar_placa.py ---",
        "CONFIG_PARTITION_TABLE_CUSTOM=y",
        f'CONFIG_PARTITION_TABLE_CUSTOM_FILENAME="{CSV_NAME}"',
        f"CONFIG_ESPTOOLPY_FLASHSIZE_{flash}=y",
        f"CONFIG_ESP_DEFAULT_CPU_FREQ_MHZ_{cpu_mhz}=y",
        "",
    ]
    with open(SDKCONFIG, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(kept))


# --------------------------------------------------------------------------
# Interfaz
# --------------------------------------------------------------------------
class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("uTinyOS - Configurar placa y flashear")
        self.geometry("880x620")
        self.q = queue.Queue()

        frm = ttk.Frame(self, padding=10)
        frm.pack(fill="x")
        frm.columnconfigure(1, weight=1)

        ttk.Label(frm, text="Placa:").grid(row=0, column=0, sticky="w")
        self.board_var = tk.StringVar()
        cb = ttk.Combobox(frm, textvariable=self.board_var, values=list(BOARDS), state="readonly")
        cb.grid(row=0, column=1, columnspan=2, sticky="we", padx=6, pady=3)
        cb.bind("<<ComboboxSelected>>", self.on_board)

        ttk.Label(frm, text="Flash:").grid(row=1, column=0, sticky="w")
        self.flash_var = tk.StringVar(value="4MB")
        ttk.Combobox(frm, textvariable=self.flash_var, values=FLASH_SIZES,
                     state="readonly", width=8).grid(row=1, column=1, sticky="w", padx=6, pady=3)
        self.info_var = tk.StringVar()
        ttk.Label(frm, textvariable=self.info_var).grid(row=1, column=2, sticky="w")

        ttk.Label(frm, text="Puerto:").grid(row=2, column=0, sticky="w")
        self.port_var = tk.StringVar()
        self.port_cb = ttk.Combobox(frm, textvariable=self.port_var, width=26)
        self.port_cb.grid(row=2, column=1, sticky="w", padx=6, pady=3)
        self.detect_btn = ttk.Button(frm, text="Detectar placa", command=self.detect_board)
        self.detect_btn.grid(row=2, column=2, sticky="w")

        btns = ttk.Frame(frm)
        btns.grid(row=3, column=0, columnspan=3, pady=8)
        self.ok_btn = ttk.Button(btns, text="OK", command=self.on_ok)
        self.ok_btn.pack(side="left", padx=6)
        ttk.Button(btns, text="Elegir ESP-IDF...", command=self.ask_env).pack(side="left", padx=6)

        self.log_box = ScrolledText(self, state="disabled", font=("monospace", 9))
        self.log_box.pack(fill="both", expand=True, padx=10, pady=(0, 10))

        self.env_ready = False
        self.after(50, self.poll)
        self.log("Buscando ESP-IDF...")
        self.start_env_detection()

    def report_callback_exception(self, exc, val, tb):
        self.log("[ERROR] " + "".join(traceback.format_exception(exc, val, tb)))

    # ---- eventos de la UI ----
    def on_board(self, _event=None):
        chip, mhz, flash = BOARDS[self.board_var.get()]
        self.flash_var.set(flash)
        self.info_var.set(f"chip: {chip}  |  CPU: {mhz} MHz")

    def refresh_ports(self):
        ports = list_ports()
        self.port_cb["values"] = ports
        if ports and not self.port_var.get():
            self.port_var.set(ports[0])

    def on_ok(self):
        if not self.env_ready:
            messagebox.showwarning("ESP-IDF", "Todavia no active ESP-IDF. Espera unos segundos o "
                                   "usa 'Elegir ESP-IDF...'.")
            return
        board = self.board_var.get()
        if not board:
            messagebox.showwarning("Falta la placa", "Selecciona una placa del desplegable.")
            return
        port = self.port_var.get().strip()
        if not port and not messagebox.askyesno(
            "Sin puerto", "No hay puerto seleccionado.\nGenero y configuro todo pero sin flashear?"
        ):
            return
        self.set_busy(True)
        threading.Thread(
            target=self.worker, args=(board, self.flash_var.get(), port), daemon=True
        ).start()

    # ---- log thread-safe ----
    def log(self, text=""):
        self.q.put(("log", text + "\n"))

    def poll(self):
        try:
            for _ in range(500):
                kind, payload = self.q.get_nowait()
                if kind == "log":
                    self.log_box.configure(state="normal")
                    self.log_box.insert("end", payload)
                    self.log_box.see("end")
                    self.log_box.configure(state="disabled")
                elif kind in ("done", "detect_done"):
                    self.set_busy(False)
                elif kind == "env_ok":
                    self.env_ready = True
                    self.detect_board()
                elif kind == "ports":
                    self.port_cb["values"] = payload
                elif kind == "detected":
                    self.apply_detection(*payload)
                elif kind == "ask_env":
                    messagebox.showinfo(
                        "ESP-IDF",
                        "No pude activar ESP-IDF automaticamente.\n\n"
                        "Elegi su script de activacion (activate_idf*.ps1, export.ps1 o export.bat).")
                    self.ask_env()
        except queue.Empty:
            pass
        self.after(50, self.poll)

    # ---- deteccion de placa (puerto, chip y flash) ----
    def set_busy(self, busy):
        st = ["disabled"] if busy else ["!disabled"]
        self.ok_btn.state(st)
        self.detect_btn.state(st)

    def detect_board(self):
        if not self.env_ready:
            messagebox.showwarning("ESP-IDF", "Todavia no active ESP-IDF.")
            return
        self.set_busy(True)
        threading.Thread(target=self.detect_worker, daemon=True).start()

    def detect_worker(self):
        try:
            self.log("\nBuscando placa ESP32 en los puertos USB...")
            ports = usb_ports()
            self.q.put(("ports", [d for d, _ in ports]))
            if not ports:
                self.log("  No hay puertos USB-serie. Conecta la placa (cable de datos, driver "
                         "CP210x/CH340) y apreta 'Detectar placa'.")
                return
            for dev, desc in ports:
                self.log(f"  Probando {dev} ({desc or 'sin descripcion'})...")
                info = probe_port(dev)
                if info:
                    self.log(f"  -> {info['chip']} en {dev} | flash: {info['flash'] or 'no detectada'}"
                             + (f" | PSRAM: {info['psram']}" if info["psram"] else ""))
                    self.q.put(("detected", (dev, info)))
                    return
                self.log("     no respondio")
            self.log("  Ningun puerto respondio. Proba mantener BOOT, presionar EN/RESET y soltar "
                     "BOOT (modo descarga), y volve a apretar 'Detectar placa'.")
        except Exception as exc:  # noqa: BLE001
            self.log(f"[ERROR] Deteccion de placa: {exc}")
        finally:
            self.q.put(("detect_done", None))

    def apply_detection(self, dev, info):
        self.port_var.set(dev)
        target, flash = info["target"], info["flash"]
        cur = BOARDS.get(self.board_var.get())
        if target and (cur is None or cur[0] != target):
            same = [n for n, b in BOARDS.items() if b[0] == target]
            if same:
                best = next((n for n in same if BOARDS[n][2] == flash), same[0])
                self.board_var.set(best)
                self.on_board()
            else:
                self.log(f"  [AVISO] El chip {info['chip']} no esta en la lista de placas de este script.")
        if flash in FLASH_SIZES:
            self.flash_var.set(flash)
        extra = f", PSRAM {info['psram']}" if info.get("psram") else ""
        self.info_var.set(f"Detectado: {info['chip']}, flash {flash or '?'}{extra}")

    # ---- deteccion de ESP-IDF ----
    def ask_env(self):
        path = filedialog.askopenfilename(
            title="Script de activacion de ESP-IDF",
            filetypes=[("Scripts de activacion", "*.ps1 *.bat *.cmd *.sh"), ("Todos", "*.*")],
        )
        if path:
            self.start_env_detection(Path(path))

    def start_env_detection(self, forced=None):
        self.env_ready = False
        threading.Thread(target=self.detect_env, args=(forced,), daemon=True).start()

    def detect_env(self, forced):
        global IDF_ENV
        try:
            if forced is None and idf_active():
                IDF_ENV = _norm_env(os.environ.items())
                self.log(f"ESP-IDF ya activo en esta terminal: {_env_get('IDF_PATH')}")
            else:
                found = (forced, {}, "elegido por el usuario") if forced else find_activation()
                if not found:
                    self.log("[AVISO] No encontre ninguna instalacion de ESP-IDF.")
                    self.q.put(("ask_env", None))
                    return
                script, extra, desc = found
                self.log(f"Activando {desc}: {script}")
                env = capture_env(script, extra)
                validate_env(env)
                IDF_ENV = env
                if forced:
                    CFG_PATH.write_text(
                        json.dumps({"script": str(script), "extra_env": extra}, indent=2),
                        encoding="utf-8")
                self.log(f"ESP-IDF listo: {env.get('IDF_PATH')}")
            self.q.put(("env_ok", None))
        except Exception as exc:  # noqa: BLE001
            self.log(f"[ERROR] No pude activar ESP-IDF: {exc}")
            if forced is None:
                self.q.put(("ask_env", None))

    # ---- trabajo en segundo plano ----
    def worker(self, board, flash, port):
        try:
            self.pipeline(board, flash, port)
            self.log("\n[OK] Proceso terminado.")
        except Exception as exc:  # noqa: BLE001
            self.log(f"\n[ERROR] {exc}")
        finally:
            self.q.put(("done", None))

    def run_cmd(self, cmd):
        self.log("\n$ " + " ".join(shlex.quote(c) for c in cmd))
        env = dict(IDF_ENV, PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8")
        proc = subprocess.Popen(
            cmd, cwd=ROOT, env=env, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, encoding="utf-8", errors="replace", bufsize=1,
            creationflags=NO_WINDOW,
        )
        for line in proc.stdout:
            self.log(ANSI_RE.sub("", line.rstrip("\n")))
        rc = proc.wait()
        if rc != 0:
            raise RuntimeError(f"El comando termino con codigo {rc}")

    def pipeline(self, board, flash, port):
        chip, mhz, _ = BOARDS[board]
        self.log(f"== Placa: {board}")
        self.log(f"== Chip: {chip} | CPU: {mhz} MHz | Flash: {flash} | Puerto: {port or '(ninguno)'}")

        idf = find_idf_cmd()
        self.log(f"idf.py: {' '.join(idf)}")
        if not (ROOT / "CMakeLists.txt").exists():
            raise RuntimeError("No hay CMakeLists.txt junto al script: ponelo en la raiz del proyecto.")
        if not UI_DIR.is_dir():
            raise RuntimeError(f"No existe la carpeta {UI_DIR}")

        # 1) partitions.csv
        self.log("\n[1/5] Generando partitions.csv")
        used, raw, nfiles = estimate_spiffs_usage(UI_DIR)
        self.log(f"  uTinyOS_UI: {nfiles} archivos, {raw / 1024:.1f} KB de datos "
                 f"(~{used / 1024:.1f} KB ocupados en SPIFFS)")
        layout, nvs_req, spiffs_need = build_layout(flash, used)
        self.log(f"  SPIFFS necesaria (con margen {int((SPIFFS_GROWTH - 1) * 100)}% + GC): "
                 f"{spiffs_need // 1024} KB")
        nvs_final = layout[0][4]
        if nvs_final > nvs_req:
            self.log(f"  NVS pedida {nvs_req // 1024} KB -> ampliada a {nvs_final // 1024} KB "
                     f"para no desperdiciar el hueco de alineacion de ota_0")
        text = write_csv(layout)
        self.log(f"  Escrito {CSV_PATH}:")
        for line in text.splitlines():
            self.log("    " + line)
        ota_size = layout[3][4]
        if ota_size < 0x100000:
            self.log(f"  [AVISO] Cada slot OTA tiene {ota_size // 1024} KB: una app con WiFi/BT "
                     f"puede no entrar. Considera una flash mayor.")
        if not has_spiffs_image_call():
            self.log("  [AVISO] No encontre spiffs_create_partition_image() en ningun CMakeLists.txt.\n"
                     f"          Sin esa linea el flash NO escribe el contenido de uTinyOS_UI. Agregala en main/CMakeLists.txt:\n"
                     f"          spiffs_create_partition_image({SPIFFS_LABEL} ../{SPIFFS_LABEL} FLASH_IN_PROJECT)")

        # 2) target
        self.log("\n[2/5] Verificando chip objetivo")
        cur = current_target()
        self.log(f"  target actual: {cur}  ->  requerido: {chip}")
        if cur != chip:
            self.log("  Cambiando target (esto borra build/ y regenera sdkconfig)...")
            self.run_cmd(idf + ["set-target", chip])
        else:
            self.log("  Sin cambios.")

        # 3) sdkconfig
        self.log("\n[3/5] Ajustando sdkconfig")
        if not SDKCONFIG.exists():
            self.run_cmd(idf + ["reconfigure"])
        patch_sdkconfig(mhz, flash)
        self.log(f"  CONFIG_ESP_DEFAULT_CPU_FREQ_MHZ_{mhz}=y")
        self.log(f"  CONFIG_ESPTOOLPY_FLASHSIZE_{flash}=y")
        self.log(f'  CONFIG_PARTITION_TABLE_CUSTOM=y  ({CSV_NAME})')
        self.log("  (backup en sdkconfig.bak)")

        # 4) reconfigure
        self.log("\n[4/5] Aplicando configuracion")
        self.run_cmd(idf + ["reconfigure"])

        # 5) flash
        if not port:
            self.log("\n[5/5] Sin puerto: se omite el flasheo.")
            return
        self.log(f"\n[5/5] Compilando y flasheando en {port}")
        if sys.platform.startswith("linux") and Path(port).exists() and not os.access(port, os.R_OK | os.W_OK):
            self.log(f"  [AVISO] Sin permisos sobre {port}. Agregate al grupo dialout:\n"
                     f"          sudo usermod -a -G dialout $USER   (y reinicia la sesion)")
        self.run_cmd(idf + ["-p", port, "flash"])


if __name__ == "__main__":
    App().mainloop()   # cualquier error de arranque lo muestra sys.excepthook