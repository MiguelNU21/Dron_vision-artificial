import cv2
import math
import mediapipe as mp
import numpy as np
from mediapipe.tasks import python
from mediapipe.tasks.python import vision
import os
import queue
import socket
import threading  # <-- Librería para manejar hilos en paralelo
import time

# Configuración de red del dron
DRON_IP = "192.168.1.1"
PUERTO_CONTROL = 7099
RTSP_URL = "rtsp://192.168.1.1:7070/webcam"
CONTROL_IP =   "192.168.1.1:7099"
# CÓDIGOS HEXADECIMALES
HEX_NEUTRAL = "03 66 14 80 80 80 80 00 00 00 00 00 00 00 00 00 00 00 00 00 99"
HEX_DESPEGUE_ATERRIZAJE = "03 66 14 80 80 80 80 01 02 00 00 00 00 00 00 00 00 00 00 03 99"
HEX_MANTENER_VUELO = "03 66 14 80 80 80 80 00 02 00 00 00 00 00 00 00 00 00 00 02 99"
HEX_ASCENDER = "03 66 14 80 BF 80 80 00 00 00 00 00 00 00 00 00 00 00 00 BF 99"
HEX_DESCENDER = "03 66 14 80 40 80 80 00 00 00 00 00 00 00 00 00 00 00 00 40 99"
HEX_ROTAR_UN_LADO = "03 66 14 BF 80 80 80 00 02 00 00 00 00 00 00 00 00 00 00 3D 99"
HEX_ROTAR_OTRO_LADO = "03 66 14 40 80 80 80 00 02 00 00 00 00 00 00 00 00 00 00 C2 99"
HEX_AVANZAR = "03 66 14 80 80 80 BF 00 02 00 00 00 00 00 00 00 00 00 00 3D 99"
HEX_RETROCEDER = "03 66 14 80 80 80 40 00 02 00 00 00 00 00 00 00 00 00 00 C2 99"
HEX_MOVER_LADO = "03 66 14 80 80 BF 80 00 02 00 00 00 00 00 00 00 00 00 3D 99"
HEX_MOVER_OTRO_LADO = "03 66 14 80 80 40 80 00 02 00 00 00 00 00 00 00 00 00 00 C2 99"
VOLANDO = False

# VARIABLES DE CONTROL GLOBAL
comando_activo = "MANTENERSE EN ESPERA"
corriendo = True
intervalo_heart = 1.0


def procesar_eventos_vuelo(sock, eventos_vuelo):
    global VOLANDO

    while True:
        try:
            eventos_vuelo.get_nowait()
        except queue.Empty:
            return

        try:
            if not VOLANDO:
                sock.sendto(
                    bytes.fromhex(HEX_NEUTRAL), (DRON_IP, PUERTO_CONTROL)
                )
            sock.sendto(
                bytes.fromhex(HEX_DESPEGUE_ATERRIZAJE),
                (DRON_IP, PUERTO_CONTROL),
            )
        except OSError as error:
            print(f"Error al cambiar el estado de vuelo: {error}")
            continue

        VOLANDO = not VOLANDO


def hilo_keep_alive(eventos_vuelo):
    """Envía los eventos de vuelo y mantiene el dron mientras está activo."""
    global corriendo, VOLANDO

           
    # Crear el socket UDP una sola vez
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    print("[HILO RED] Canal Keep-Alive activado.")
    
    while corriendo:
        procesar_eventos_vuelo(sock, eventos_vuelo)
        try:
            if VOLANDO:
                hexadecimal = hex_movimiento_para_gesto(comando_activo)
                if hexadecimal is None:
                    hexadecimal = HEX_MANTENER_VUELO
                datos_bytes = bytes.fromhex(hexadecimal)
            else:
                datos_bytes = bytes([1, 1])
            sock.sendto(datos_bytes, (DRON_IP, PUERTO_CONTROL))
        except (OSError, ValueError) as error:
            print(f"Error en envío Keep-Alive: {error}")
        time.sleep(0.50)
        
    sock.close()
    print("[HILO RED] Canal Keep-Alive cerrado.")

def ajustar_imagen_a_marco(imagen, ancho_marco, alto_marco):
    alto, ancho = imagen.shape[:2]
    escala = min(ancho_marco / ancho, alto_marco / alto)
    ancho_ajustado = max(1, int(ancho * escala))
    alto_ajustado = max(1, int(alto * escala))
    imagen_ajustada = cv2.resize(
        imagen, (ancho_ajustado, alto_ajustado)
    )
    marco = np.zeros((alto_marco, ancho_marco, 3), dtype=imagen.dtype)
    x = (ancho_marco - ancho_ajustado) // 2
    y = (alto_marco - alto_ajustado) // 2
    marco[y:y + alto_ajustado, x:x + ancho_ajustado] = imagen_ajustada
    return marco


def clasificar_gesto(mano_landmarks):
    indice_arriba = mano_landmarks[8].y < mano_landmarks[6].y - 0.02
    medio_arriba = mano_landmarks[12].y < mano_landmarks[10].y - 0.02
    anular_arriba = mano_landmarks[16].y < mano_landmarks[14].y - 0.02
    menique_arriba = mano_landmarks[20].y < mano_landmarks[18].y - 0.02

    ancho_palma = math.hypot(
        mano_landmarks[5].x - mano_landmarks[17].x,
        mano_landmarks[5].y - mano_landmarks[17].y,
    )
    distancia_pulgar_punta = math.hypot(
        mano_landmarks[4].x - mano_landmarks[5].x,
        mano_landmarks[4].y - mano_landmarks[5].y,
    )
    distancia_pulgar_articulacion = math.hypot(
        mano_landmarks[3].x - mano_landmarks[5].x,
        mano_landmarks[3].y - mano_landmarks[5].y,
    )
    pulgar_arriba = (
        distancia_pulgar_punta
        > distancia_pulgar_articulacion + 0.15 * ancho_palma
    )

    if pulgar_arriba and not any((
        indice_arriba, medio_arriba, anular_arriba, menique_arriba
    )):
        return "GESTO: PULGAR SOLO"
    if (
        menique_arriba
        and not indice_arriba
        and not medio_arriba
        and not anular_arriba
        and not pulgar_arriba
    ):
        return "GESTO: MEÑIQUE SOLO"

    if (
        indice_arriba
        and medio_arriba
        and anular_arriba
        and menique_arriba
        and pulgar_arriba
    ):
        return "GESTO: 5 DEDOS"
    if (
        indice_arriba
        and medio_arriba
        and anular_arriba
        and menique_arriba
        and not pulgar_arriba
    ):
        return "GESTO: 4 DEDOS"
    if (
        indice_arriba
        and medio_arriba
        and anular_arriba
        and not menique_arriba
        and not pulgar_arriba
    ):
        return "GESTO: 3 DEDOS"
    if (
        indice_arriba
        and medio_arriba
        and not anular_arriba
        and not menique_arriba
        and not pulgar_arriba
    ):
        return "GESTO: 2 DEDOS"

    if (
        indice_arriba
        and not medio_arriba
        and not anular_arriba
        and not menique_arriba
        and not pulgar_arriba
    ):
        return "GESTO: 1 DEDO (VUELO)"

    return "Mano detectada - Sin comando"


def hex_movimiento_para_gesto(comando):
    match comando:
        case "GESTO: 2 DEDOS":
            return HEX_ASCENDER
        case "GESTO: 3 DEDOS":
            return HEX_DESCENDER
        case "GESTO: 4 DEDOS":
            return HEX_ROTAR_UN_LADO
        case "GESTO: 5 DEDOS":
            return HEX_ROTAR_OTRO_LADO
        case "GESTO: PULGAR SOLO":
            return HEX_AVANZAR
        case "GESTO: MEÑIQUE SOLO":
            return HEX_RETROCEDER
        case _:
            return None


def procesar_ia(indice_camara=0, ancho_pantalla=1280, alto_pantalla=720):
    global comando_activo, corriendo

    comando_activo = "MANTENERSE EN ESPERA"
    corriendo = True
    ruta_script = os.path.dirname(os.path.abspath(__file__))
    ruta_modelo = os.path.join(ruta_script, 'hand_landmarker.task')
    if not os.path.isfile(ruta_modelo):
        raise FileNotFoundError(
            f"No se encontró el modelo de reconocimiento: {ruta_modelo}"
        )
    
    base_options = python.BaseOptions(model_asset_path=ruta_modelo)
    options = vision.HandLandmarkerOptions(
        base_options=base_options,
        num_hands=1,
        min_hand_detection_confidence=0.7,
        min_hand_presence_confidence=0.7
    )
    
    try:
        detector = vision.HandLandmarker.create_from_options(options)
    except Exception as e:
        raise RuntimeError(f"No se pudo cargar el modelo de reconocimiento: {e}") from e

    cap_laptop = cv2.VideoCapture(indice_camara, cv2.CAP_DSHOW)
    cap_rtsp = cv2.VideoCapture(RTSP_URL)
    if not cap_laptop.isOpened():
        cap_laptop.release()
        cap_rtsp.release()
        detector.close()
        raise RuntimeError("No se pudo abrir la cámara seleccionada.")
    if not cap_rtsp.isOpened():
        cap_laptop.release()
        cap_rtsp.release()
        detector.close()
        raise RuntimeError(
            f"No se pudo abrir el flujo de video del dron: {RTSP_URL}"
        )

    eventos_vuelo = queue.Queue()
    hilo_red = threading.Thread(
        target=hilo_keep_alive, args=(eventos_vuelo,)
    )
    hilo_red.start()

    nombre_ventana = "Cerebro del Dron - Control Keep-Alive Multi-Hilo"
    cv2.namedWindow(nombre_ventana, cv2.WINDOW_NORMAL)
    cv2.setWindowProperty(
        nombre_ventana, cv2.WND_PROP_FULLSCREEN, cv2.WINDOW_FULLSCREEN
    )

    gesto_en_curso_desde = None
    gesto_activado = False
    while True:
        ret_laptop, frame_laptop = cap_laptop.read()
        ret_rtsp, frame_rtsp = cap_rtsp.read()
        if not ret_laptop:
            print("Error al leer un fotograma de la cámara de la laptop.")
            break
        if not ret_rtsp:
            print("Error al leer un fotograma del flujo RTSP.")
            break

        # Los gestos se detectan en la cámara de la laptop.
        frame = frame_laptop
        frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=frame_rgb)
        resultado = detector.detect(mp_image)

        # Estado por defecto si no hay mano
        comando_actual = "BUSCANDO MANO..."

        if resultado.hand_landmarks:
            mano_landmarks = resultado.hand_landmarks[0]
            comando_actual = clasificar_gesto(mano_landmarks)

            h, w, _ = frame.shape
            for landmark in mano_landmarks:
                cx, cy = int(landmark.x * w), int(landmark.y * h)
                cv2.circle(frame, (cx, cy), 5, (0, 255, 0), -1)

        es_gesto_vuelo = comando_actual == "GESTO: 1 DEDO (VUELO)"
        if es_gesto_vuelo:
            if gesto_en_curso_desde is None:
                gesto_en_curso_desde = time.monotonic()
            elif (
                not gesto_activado
                and time.monotonic() - gesto_en_curso_desde >= 0.4
            ):
                eventos_vuelo.put(None)
                gesto_activado = True
        else:
            gesto_en_curso_desde = None
            gesto_activado = False

        

        comando_activo = comando_actual

        cv2.putText(frame, "Camara laptop", (10, frame.shape[0] - 15), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
        cv2.putText(frame_rtsp, "Camara RTSP", (10, frame_rtsp.shape[0] - 15), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)

        margen = 32
        ancho_util = max(2, ancho_pantalla - margen * 2)
        alto_util = max(2, alto_pantalla - margen * 2)
        ancho_camara = ancho_util // 2
        alto_camara = alto_util
        vista_combinada = np.zeros(
            (alto_pantalla, ancho_pantalla, 3), dtype=np.uint8
        )
        vista_combinada[
            margen:margen + alto_camara,
            margen:margen + ancho_camara,
        ] = ajustar_imagen_a_marco(frame, ancho_camara, alto_camara)
        x_camara_dron = margen + ancho_camara
        vista_combinada[
            margen:margen + alto_camara,
            x_camara_dron:x_camara_dron + ancho_camara,
        ] = ajustar_imagen_a_marco(
            frame_rtsp, ancho_camara, alto_camara
        )

        escala_texto = 0.8
        texto_size, _ = cv2.getTextSize(
            comando_activo, cv2.FONT_HERSHEY_SIMPLEX, escala_texto, 2
        )
        ancho_texto_maximo = ancho_camara - 32
        if texto_size[0] > ancho_texto_maximo:
            escala_texto *= ancho_texto_maximo / texto_size[0]
            texto_size, _ = cv2.getTextSize(
                comando_activo, cv2.FONT_HERSHEY_SIMPLEX, escala_texto, 2
            )
        x_texto = margen + 16
        y_texto = margen + 16
        cv2.rectangle(
            vista_combinada,
            (x_texto, y_texto),
            (x_texto + texto_size[0] + 16, y_texto + texto_size[1] + 16),
            (255, 255, 255),
            cv2.FILLED,
        )
        cv2.putText(
            vista_combinada,
            comando_activo,
            (x_texto + 8, y_texto + texto_size[1] + 8),
            cv2.FONT_HERSHEY_SIMPLEX,
            escala_texto,
            (0, 0, 0),
            2,
        )

        cv2.imshow(nombre_ventana, vista_combinada)

        if (cv2.waitKey(1) & 0xFF) in (ord('q'), 27):
            break

    # Finalización limpia de hilos y recursos
    corriendo = False
    hilo_red.join()  # Esperar a que el hilo de red termine de cerrar su socket
    detector.close()
    cap_laptop.release()
    cap_rtsp.release()
    cv2.destroyAllWindows()
