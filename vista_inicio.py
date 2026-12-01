import socket
import tkinter as tk
import threading
from tkinter import messagebox, ttk
from urllib.parse import urlparse

import cv2

from configDron import DRON_IP, PUERTO_CONTROL, RTSP_URL, procesar_ia

TIEMPO_ESPERA_CONEXION = 2.0


def listar_camaras():
    """Devuelve los índices de las cámaras disponibles en Windows."""
    camaras = []
    for indice in range(10):
        captura = cv2.VideoCapture(indice, cv2.CAP_DSHOW)
        if captura.isOpened():
            camaras.append((indice, f"Cámara {indice}"))
        captura.release()
    return camaras


def comprobar_dron():
    """Comprueba la red antes de intentar abrir el flujo RTSP."""
    datos_rtsp = urlparse(RTSP_URL)
    puerto_rtsp = datos_rtsp.port or 554

    try:
        with socket.create_connection(
            (DRON_IP, puerto_rtsp), timeout=TIEMPO_ESPERA_CONEXION
        ):
            pass
    except ConnectionRefusedError:
        return False, (
            f"Conexión rechazada en {DRON_IP}:{puerto_rtsp}; "
            "enciende el dron y verifica su red Wi-Fi"
        )
    except TimeoutError:
        return False, (
            f"Tiempo de espera agotado al conectar con {DRON_IP}:"
            f"{puerto_rtsp}"
        )
    except OSError as error:
        return False, f"No se pudo alcanzar el dron ({DRON_IP}): {error}"

    flujo_rtsp = cv2.VideoCapture(RTSP_URL)
    rtsp_disponible = flujo_rtsp.isOpened()
    flujo_rtsp.release()

    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.settimeout(TIEMPO_ESPERA_CONEXION)
            sock.sendto(bytes([1, 1]), (DRON_IP, PUERTO_CONTROL))
    except OSError as error:
        return False, f"Error UDP: {error}"

    if rtsp_disponible:
        return True, "Conectado: video RTSP disponible y paquete UDP enviado"
    return False, "UDP disponible, pero no se pudo abrir el video RTSP"


class PantallaInicio:
    def __init__(self, ventana):
        self.ventana = ventana
        self.ventana.title("Control de gestos del dron")
        self.ventana.configure(background="#F3F6FB")
        self.ventana.attributes("-fullscreen", True)
        self.ventana.grid_rowconfigure(0, weight=1)
        self.ventana.grid_columnconfigure(0, weight=1)
        self.pantalla_completa = True
        self.camaras = []
        self.comprobacion_en_curso = False
        self.camara_seleccionada = tk.StringVar()
        self.estado_camara = tk.StringVar(value="Buscando cámaras...")
        self.estado_dron = tk.StringVar(value="Sin comprobar")
        self._configurar_estilos()
        self._crear_controles()
        self.ventana.bind("<Escape>", self._alternar_pantalla_completa)
        self.ventana.bind("<F11>", self._alternar_pantalla_completa)
        self.actualizar_camaras()

    def _configurar_estilos(self):
        estilo = ttk.Style(self.ventana)
        estilo.theme_use("clam")
        estilo.configure("Background.TFrame", background="#F3F6FB")
        estilo.configure("Panel.TFrame", background="#FFFFFF")
        estilo.configure(
            "Eyebrow.TLabel",
            background="#F3F6FB",
            foreground="#0F766E",
            font=("Segoe UI", 10, "bold"),
        )
        estilo.configure(
            "Title.TLabel",
            background="#F3F6FB",
            foreground="#172B4D",
            font=("Segoe UI", 30, "bold"),
        )
        estilo.configure(
            "Subtitle.TLabel",
            background="#F3F6FB",
            foreground="#5C6B82",
            font=("Segoe UI", 12),
        )
        estilo.configure(
            "Section.TLabel",
            background="#FFFFFF",
            foreground="#172B4D",
            font=("Segoe UI", 16, "bold"),
        )
        estilo.configure(
            "Body.TLabel",
            background="#FFFFFF",
            foreground="#394B63",
            font=("Segoe UI", 11),
        )
        estilo.configure(
            "Muted.TLabel",
            background="#FFFFFF",
            foreground="#718096",
            font=("Segoe UI", 10),
        )
        estilo.configure(
            "Status.TLabel",
            background="#F3F6FA",
            foreground="#394B63",
            font=("Segoe UI", 10),
            padding=(12, 10),
        )
        estilo.configure(
            "TButton",
            font=("Segoe UI", 10, "bold"),
            padding=(14, 10),
            background="#E8EEF5",
            foreground="#243B53",
            borderwidth=0,
        )
        estilo.map(
            "TButton",
            background=[("active", "#DCE6F0"), ("disabled", "#E8EEF5")],
            foreground=[("disabled", "#8795A8")],
        )
        estilo.configure(
            "Primary.TButton",
            font=("Segoe UI", 12, "bold"),
            padding=(20, 14),
            background="#0F766E",
            foreground="#FFFFFF",
        )
        estilo.map(
            "Primary.TButton",
            background=[
                ("active", "#0B625C"),
                ("disabled", "#A9C9C6"),
            ],
            foreground=[("disabled", "#F5FAF9")],
        )
        estilo.configure(
            "TCombobox",
            font=("Segoe UI", 11),
            padding=(8, 8),
            fieldbackground="#FFFFFF",
            background="#FFFFFF",
            foreground="#243B53",
        )

    def _crear_controles(self):
        marco = ttk.Frame(
            self.ventana, style="Background.TFrame", padding=(36, 28)
        )
        marco.grid(row=0, column=0, sticky="nsew")
        marco.grid_rowconfigure(1, weight=1)
        marco.grid_columnconfigure(0, weight=1)

        encabezado = ttk.Frame(marco, style="Background.TFrame")
        encabezado.grid(row=0, column=0, sticky="nw", pady=(0, 24))
        ttk.Label(
            encabezado, text="DRON  /  CONTROL INTELIGENTE",
            style="Eyebrow.TLabel"
        ).grid(row=0, column=0, sticky="w", pady=(0, 8))
        ttk.Label(
            encabezado, text="Controla con tus gestos",
            style="Title.TLabel"
        ).grid(row=1, column=0, sticky="w")
        ttk.Label(
            encabezado,
            text="Prepara la cámara, revisa la conexión y comienza el reconocimiento.",
            style="Subtitle.TLabel",
        ).grid(row=2, column=0, sticky="w", pady=(8, 0))

        contenido = ttk.Frame(marco, style="Background.TFrame")
        contenido.grid(row=1, column=0)
        contenido.grid_columnconfigure(0, weight=1)

        paneles = ttk.Frame(contenido, style="Background.TFrame")
        paneles.grid(row=0, column=0, sticky="ew")
        paneles.grid_columnconfigure(0, weight=1, uniform="panel")
        paneles.grid_columnconfigure(1, weight=1, uniform="panel")

        panel_camara = ttk.Frame(
            paneles, style="Panel.TFrame", padding=(28, 26)
        )
        panel_camara.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        panel_camara.grid_columnconfigure(0, weight=1)
        ttk.Label(
            panel_camara, text="01  ·  Cámara", style="Section.TLabel"
        ).grid(row=0, column=0, sticky="w")
        ttk.Label(
            panel_camara,
            text="Selecciona la cámara que utilizarás para detectar gestos.",
            style="Muted.TLabel",
            wraplength=420,
        ).grid(row=1, column=0, sticky="w", pady=(8, 18))
        self.lista_camaras = ttk.Combobox(
            panel_camara,
            textvariable=self.camara_seleccionada,
            state="readonly",
            font=("Segoe UI", 11),
        )
        self.lista_camaras.grid(row=2, column=0, sticky="ew", pady=(0, 12))
        ttk.Button(
            panel_camara,
            text="Buscar cámaras",
            command=self.actualizar_camaras,
        ).grid(row=3, column=0, sticky="ew", pady=(0, 12))
        self.etiqueta_estado_camara = ttk.Label(
            panel_camara,
            textvariable=self.estado_camara,
            style="Status.TLabel",
            wraplength=420,
        )
        self.etiqueta_estado_camara.grid(row=4, column=0, sticky="ew")

        panel_dron = ttk.Frame(
            paneles, style="Panel.TFrame", padding=(28, 26)
        )
        panel_dron.grid(row=0, column=1, sticky="nsew", padx=(10, 0))
        panel_dron.grid_columnconfigure(0, weight=1)
        ttk.Label(
            panel_dron, text="02  ·  Conexión", style="Section.TLabel"
        ).grid(row=0, column=0, sticky="w")
        ttk.Label(
            panel_dron,
            text="Comprueba que el dron esté disponible por Wi-Fi y que envíe video.",
            style="Muted.TLabel",
            wraplength=420,
        ).grid(row=1, column=0, sticky="w", pady=(8, 18))
        self.boton_actualizar_dron = ttk.Button(
            panel_dron,
            text="Comprobar conexión",
            command=self.actualizar_dron,
        )
        self.boton_actualizar_dron.grid(
            row=2, column=0, sticky="ew", pady=(0, 12)
        )
        self.etiqueta_estado_dron = ttk.Label(
            panel_dron,
            textvariable=self.estado_dron,
            style="Status.TLabel",
            wraplength=420,
        )
        self.etiqueta_estado_dron.grid(row=3, column=0, sticky="ew")

        acciones = ttk.Frame(contenido, style="Background.TFrame")
        acciones.grid(row=1, column=0, sticky="ew", pady=(24, 0))
        acciones.grid_columnconfigure(0, weight=1)
        ttk.Label(
            acciones,
            text="Pulsa Q o Esc en la ventana de video para terminar.",
            style="Subtitle.TLabel",
        ).grid(row=0, column=0, sticky="w")
        self.boton_iniciar = ttk.Button(
            acciones,
            text="Iniciar reconocimiento  →",
            style="Primary.TButton",
            command=self.iniciar_reconocimiento,
        )
        self.boton_iniciar.grid(row=0, column=1, sticky="e")
        ttk.Label(
            contenido,
            text="CONTROL DE GESTOS  ·  MODO DE PANTALLA COMPLETA",
            style="Eyebrow.TLabel",
        ).grid(row=2, column=0, sticky="w", pady=(30, 0))

    def _alternar_pantalla_completa(self, evento):
        if evento.keysym not in ("Escape", "F11"):
            return "break"
        self.pantalla_completa = not self.pantalla_completa
        self.ventana.attributes("-fullscreen", self.pantalla_completa)
        if not self.pantalla_completa:
            self.ventana.geometry("1100x720")
            self.ventana.minsize(900, 640)
            self.ventana.update_idletasks()
            x = (self.ventana.winfo_screenwidth() - 1100) // 2
            y = (self.ventana.winfo_screenheight() - 720) // 2
            self.ventana.geometry(f"1100x720+{x}+{y}")
        return "break"

    def actualizar_camaras(self):
        self.estado_camara.set("Buscando cámaras...")
        self.ventana.update_idletasks()
        self.camaras = listar_camaras()
        nombres = [nombre for _, nombre in self.camaras]
        self.lista_camaras["values"] = nombres
        if nombres:
            self.lista_camaras.current(0)
            self.estado_camara.set(f"{len(nombres)} cámara(s) disponible(s)")
        else:
            self.camara_seleccionada.set("")
            self.estado_camara.set("No se encontraron cámaras")

    def actualizar_dron(self):
        if self.comprobacion_en_curso:
            return
        self.estado_dron.set("Comprobando RTSP y UDP...")
        self.boton_actualizar_dron.state(["disabled"])
        self.comprobacion_en_curso = True
        threading.Thread(
            target=self._comprobar_dron_en_segundo_plano,
            daemon=True
        ).start()

    def _comprobar_dron_en_segundo_plano(self):
        try:
            conectado, mensaje = comprobar_dron()
        except (OSError, cv2.error) as error:
            conectado = False
            mensaje = f"Error comprobando el dron: {error}"
        self.ventana.after(
            0, self._mostrar_resultado_dron, conectado, mensaje
        )

    def _mostrar_resultado_dron(self, conectado, mensaje):
        self.comprobacion_en_curso = False
        self.boton_actualizar_dron.state(["!disabled"])
        self.estado_dron.set(("✓ " if conectado else "✗ ") + mensaje)

    def iniciar_reconocimiento(self):
        posicion = self.lista_camaras.current()
        if posicion < 0:
            self.estado_camara.set("Selecciona una cámara primero")
            return
        indice = self.camaras[posicion][0]
        self.boton_iniciar.state(["disabled"])
        self.ventana.iconify()
        self.ventana.update_idletasks()
        try:
            procesar_ia(
                indice,
                self.ventana.winfo_screenwidth(),
                self.ventana.winfo_screenheight(),
            )
        except (FileNotFoundError, RuntimeError) as error:
            messagebox.showerror(
                "No se pudo iniciar el reconocimiento",
                str(error),
                parent=self.ventana,
            )
        finally:
            self.ventana.deiconify()
            self.ventana.attributes("-fullscreen", self.pantalla_completa)
            self.ventana.lift()
            self.ventana.focus_force()
            self.boton_iniciar.state(["!disabled"])


if __name__ == "__main__":
    ventana = tk.Tk()
    PantallaInicio(ventana)
    ventana.mainloop()
