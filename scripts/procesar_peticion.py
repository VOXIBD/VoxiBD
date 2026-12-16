#!/usr/bin/env python3
"""Prueba local del flujo Whisper -> Regex -> Qwen (si hace falta) -> SQL.

IMPORTANTE: las consultas SQL se generan y se muestran; nunca se ejecutan.
No requiere PostgreSQL ni ninguna base de datos.
"""

import argparse
import os
import re
import shlex
import subprocess
import sys
import time
import unicodedata
from pathlib import Path

# Permite importar config/qwen/asistente.py ejecutando este script desde
# cualquier directorio, sin instalar el proyecto.
RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

# Whisper.cpp deja los TXT junto a los WAV en esta carpeta.
DIRECTORIO_TRANSCRIPCIONES = Path("/var/spool/asterisk/monitor")
# Entorno virtual utilizado por el asistente de Qwen en la instalación del proyecto.
PYTHON_QWEN_PREDETERMINADO = Path("/etc/QwenMain/venv/bin/python")


def localizar_python_qwen(configurado: str | None = None) -> Path:
    """Localiza el Python que tiene instalada la librería ollama.

    Prioridad: argumento --python-qwen, variable de entorno,
    /etc/QwenMain/venv, venv local del repositorio y Python actual.
    """
    candidatos = []
    if configurado:
        candidatos.append(Path(configurado).expanduser())
    if os.environ.get("VOXIBD_QWEN_PYTHON"):
        candidatos.append(Path(os.environ["VOXIBD_QWEN_PYTHON"]).expanduser())
    candidatos.extend([
        PYTHON_QWEN_PREDETERMINADO,
        RAIZ / "venv" / "bin" / "python",
        RAIZ / ".venv" / "bin" / "python",
    ])

    for candidato in candidatos:
        if candidato.is_file() and os.access(candidato, os.X_OK):
            return candidato

    # Último recurso: el intérprete actual, si tiene instalado ollama.
    comprobacion = subprocess.run(
        [sys.executable, "-c", "import ollama"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )
    if comprobacion.returncode == 0:
        return Path(sys.executable)

    raise FileNotFoundError(
        "No encuentro el Python del entorno virtual de Qwen. "
        "Se esperaba /etc/QwenMain/venv/bin/python. "
        "Indica la ruta con --python-qwen o VOXIBD_QWEN_PYTHON."
    )


def reestructurar_con_qwen(frase: str, python_qwen: Path) -> str:
    """Ejecuta asistente.py con el Python del venv y devuelve solo su resultado."""
    # La salida de depuración del asistente se redirige a stderr para no
    # mezclarla con el resultado que recoge este procesador.
    codigo = "\n".join([
        "import contextlib, io, sys",
        "sys.path.insert(0, sys.argv[1])",
        "from config.qwen.asistente import reestructurar_frase",
        "buf = io.StringIO()",
        "with contextlib.redirect_stdout(buf):",
        "    resultado = reestructurar_frase(sys.stdin.read())",
        "print(resultado)",
    ])
    resultado = subprocess.run(
        [str(python_qwen), "-c", codigo, str(RAIZ)],
        input=frase, text=True, capture_output=True, timeout=180
    )
    if resultado.returncode != 0:
        detalle = resultado.stderr.strip() or resultado.stdout.strip()
        raise RuntimeError(detalle or f"El asistente terminó con código {resultado.returncode}")
    return resultado.stdout.strip()


def normalizar(texto: str) -> str:
    texto = unicodedata.normalize("NFD", texto.lower())
    texto = "".join(c for c in texto if unicodedata.category(c) != "Mn")
    texto = re.sub(r"[^a-z0-9\s]", " ", texto)
    return re.sub(r"\s+", " ", texto).strip()


def extraer_plan(texto: str) -> str | None:
    """Extrae el nombre indicado después de 'plan' o 'al'."""
    patrones = (
        r"\bplan\s+([a-z0-9][a-z0-9_-]*)",
        r"\b(?:al|a)\s+(?:plan\s+)?([a-z0-9][a-z0-9_-]*)\s*$",
    )
    for patron in patrones:
        m = re.search(patron, texto)
        if m:
            nombre = m.group(1).strip()
            if nombre not in {"actual", "actualmente", "disponible", "disponibles"}:
                return nombre
    return None


def detectar_intencion(frase: str):
    """Devuelve (intención, plan) o None si ningún patrón coincide."""
    t = normalizar(frase)

    # Consultas: se comprueban antes que otras intenciones para evitar
    # interpretar "quiero consultar" como una contratación.
    if re.search(r"\b(que planes|planes disponibles|conocer las tarifas|ver las tarifas|opciones de suscripcion|que tarifas|consultar planes)\b", t):
        return "CONSULTAR_PLANES", None

    if re.search(r"\b(que suscripcion tengo|a que plan estoy suscrito|mi suscripcion actual|consultar suscripcion actual|que plan tengo|consultar mi plan)\b", t):
        return "CONSULTAR_SUSCRIPCION", None

    if re.search(r"\b(cancelar|darme de baja|dar de baja|anular|dejar de|no quiero seguir|terminar)\b", t):
        return "CANCELAR", extraer_plan(t)

    if re.search(r"\b(cambiar|cambiarme|pasarme|actualizar|modificar|subir|bajar)\b", t):
        return "MODIFICAR", extraer_plan(t)

    if re.search(r"\b(contratar|suscribirme|darme de alta|alta|adquirir)\b", t):
        return "SUSCRIBIR", extraer_plan(t)

    # También reconoce las frases canónicas que devuelve Qwen.
    if re.search(r"\bsuscribir usuario al plan\b", t):
        return "SUSCRIBIR", extraer_plan(t)
    if re.search(r"\bmodificar suscripcion al plan\b", t):
        return "MODIFICAR", extraer_plan(t)
    if re.search(r"\bcancelar suscripcion(?: del plan)?\b", t):
        return "CANCELAR", extraer_plan(t)
    if t == "consultar planes disponibles":
        return "CONSULTAR_PLANES", None
    if t == "consultar suscripcion actual":
        return "CONSULTAR_SUSCRIPCION", None

    return None


def generar_sql(intencion: str, plan: str | None):
    """Genera SQL de ejemplo con parámetros; no conecta ni ejecuta nada."""
    if intencion in {"SUSCRIBIR", "MODIFICAR"} and not plan:
        return (
            "No se puede generar una consulta completa: no se ha identificado "
            "el nombre del plan."
        ), None

    if intencion == "SUSCRIBIR":
        sql = (
            "INSERT INTO suscripciones (cliente_id, plan_id, estado)\n"
            "SELECT :cliente_id, id, 'activa'\n"
            "FROM planes\n"
            "WHERE LOWER(nombre) = LOWER(:nombre_plan);"
        )
        return sql, {"cliente_id": "<ID_CLIENTE>", "nombre_plan": plan}

    if intencion == "MODIFICAR":
        sql = (
            "UPDATE suscripciones\n"
            "SET plan_id = (\n"
            "    SELECT id FROM planes WHERE LOWER(nombre) = LOWER(:nombre_plan)\n"
            ")\n"
            "WHERE cliente_id = :cliente_id AND estado = 'activa';"
        )
        return sql, {"cliente_id": "<ID_CLIENTE>", "nombre_plan": plan}

    if intencion == "CANCELAR":
        sql = (
            "UPDATE suscripciones\n"
            "SET estado = 'cancelada'\n"
            "WHERE cliente_id = :cliente_id AND estado = 'activa';"
        )
        return sql, {"cliente_id": "<ID_CLIENTE>"}

    if intencion == "CONSULTAR_PLANES":
        return "SELECT id, nombre, precio FROM planes WHERE activo = TRUE;", {}

    if intencion == "CONSULTAR_SUSCRIPCION":
        sql = (
            "SELECT s.id, p.nombre, s.estado\n"
            "FROM suscripciones AS s\n"
            "JOIN planes AS p ON p.id = s.plan_id\n"
            "WHERE s.cliente_id = :cliente_id AND s.estado = 'activa';"
        )
        return sql, {"cliente_id": "<ID_CLIENTE>"}

    return None, None


def procesar(frase: str, usar_ia: bool = True, python_qwen: Path | None = None) -> bool:
    print("\n" + "=" * 65)
    print("TRANSCRIPCIÓN ORIGINAL:", frase)

    resultado_regex = detectar_intencion(frase)
    frase_final = frase

    if resultado_regex:
        print("[REGEX] Coincidencia directa. No se necesita IA.")
    elif usar_ia:
        print("[REGEX] Sin coincidencia. Enviando transcripción a Qwen3...")
        try:
            interprete = python_qwen or localizar_python_qwen()
            print(f"[QWEN] Utilizando entorno: {interprete}")
            frase_final = reestructurar_con_qwen(frase, interprete)
        except Exception as error:
            print(f"[ERROR QWEN] No se pudo consultar Ollama: {error}")
            return False
        print("[QWEN] Frase reestructurada:", frase_final)
        if normalizar(frase_final) == "no reconocida":
            print("[RESULTADO] No se ha reconocido ninguna intención.")
            return True
        resultado_regex = detectar_intencion(frase_final)
    else:
        print("[REGEX] Sin coincidencia y la IA está desactivada.")
        print("[RESULTADO] No se ha generado SQL.")
        return True

    if not resultado_regex:
        print("[RESULTADO] Regex tampoco reconoce la frase reformulada.")
        return True

    intencion, plan = resultado_regex
    sql, parametros = generar_sql(intencion, plan)
    print("INTENCIÓN:", intencion)
    if plan:
        print("PLAN:", plan)
    print("\nCONSULTA SQL GENERADA:\n")
    print(sql)
    if parametros is not None:
        print("\nPARÁMETROS:", parametros)
    print("\n[SEGURIDAD] Consulta mostrada únicamente. NO se ha ejecutado.")
    return True


def marca_procesada(txt: Path) -> Path:
    """Ruta de la marca que impide volver a procesar esta transcripción."""
    return txt.with_name(txt.name + ".voxibd_procesado")


def procesar_txt(txt: Path, usar_ia: bool = True, python_qwen: Path | None = None) -> bool:
    """Lee y procesa un TXT generado por Whisper.cpp."""
    try:
        frase = txt.read_text(encoding="utf-8", errors="replace").strip()
    except OSError as error:
        print(f"[ERROR] No se puede leer {txt}: {error}", file=sys.stderr, flush=True)
        return False

    if not frase:
        print(f"[AVISO] Transcripción vacía: {txt.name}", flush=True)
        return True

    print(f"\n[WHISPER] Archivo detectado: {txt}", flush=True)
    return procesar(frase, usar_ia=usar_ia, python_qwen=python_qwen)


def procesar_pendientes(directorio: Path, espera: int, usar_ia: bool, python_qwen: Path | None = None) -> int:
    """Procesa una vez cada TXT estable que todavía no tenga marca."""
    total = 0
    ahora = time.time()

    try:
        archivos = sorted(directorio.glob("*.txt"), key=lambda p: p.stat().st_mtime)
    except OSError as error:
        print(f"[ERROR] No se puede explorar {directorio}: {error}", file=sys.stderr)
        return total

    for txt in archivos:
        try:
            if not txt.is_file() or marca_procesada(txt).exists():
                continue
            # Evita leer un TXT mientras Whispercpp todavía lo está escribiendo.
            if ahora - txt.stat().st_mtime < espera:
                continue

            terminado = procesar_txt(txt, usar_ia=usar_ia, python_qwen=python_qwen)
            if terminado:
                marca_procesada(txt).touch()
                total += 1
                print(f"[CONTROL] Marcada como procesada: {txt.name}", flush=True)
        except OSError as error:
            print(f"[ERROR] Problema con {txt}: {error}", file=sys.stderr, flush=True)

    return total


def main():
    parser = argparse.ArgumentParser(
        description="Vigila los TXT de Whisper.cpp y muestra SQL generado por Regex (sin ejecutarlo)"
    )
    parser.add_argument("--sin-ia", action="store_true", help="no llamar a Qwen3 si Regex falla")
    parser.add_argument("--python-qwen", type=Path, default=None,
                        help="ruta al Python del entorno virtual que tiene instalada la librería ollama")
    parser.add_argument("--directorio", type=Path, default=DIRECTORIO_TRANSCRIPCIONES,
                        help=f"carpeta de transcripciones (por defecto: {DIRECTORIO_TRANSCRIPCIONES})")
    parser.add_argument("--intervalo", type=int, default=3,
                        help="segundos entre revisiones en modo vigilancia (por defecto: 3)")
    parser.add_argument("--espera", type=int, default=2,
                        help="edad mínima del TXT antes de leerlo (por defecto: 2 segundos)")
    parser.add_argument("--una-vez", action="store_true",
                        help="procesa los TXT pendientes una vez y termina")
    parser.add_argument("--interactivo", action="store_true",
                        help="introducir frases manualmente en lugar de vigilar la carpeta")
    parser.add_argument("frase", nargs="?", help="procesar una frase concreta desde la terminal")
    args = parser.parse_args()

    print("VOXIBD - REGEX + QWEN3 + WHISPERCPP")
    print("Modo seguro: las consultas SQL se muestran, pero NUNCA se ejecutan.\n")

    try:
        python_qwen = localizar_python_qwen(str(args.python_qwen) if args.python_qwen else None) if not args.sin_ia else None
    except FileNotFoundError as error:
        print(f"[AVISO] {error}", file=sys.stderr)
        print("Regex seguirá funcionando; Qwen fallará solo si hace falta.", file=sys.stderr)
        python_qwen = None

    if args.frase:
        procesar(args.frase, usar_ia=not args.sin_ia, python_qwen=python_qwen)
        return 0

    if args.interactivo:
        print("Escribe una frase (o 'salir' para terminar).")
        while True:
            try:
                frase = input("\nTranscripción: ").strip()
                if frase.lower() in {"salir", "exit", "quit"}:
                    break
                if frase:
                    procesar(frase, usar_ia=not args.sin_ia, python_qwen=python_qwen)
            except (KeyboardInterrupt, EOFError):
                print("\nSaliendo.")
                break
        return 0

    if not args.directorio.is_dir():
        print(f"[ERROR] No existe la carpeta de transcripciones: {args.directorio}", file=sys.stderr)
        return 1

    if args.una_vez:
        total = procesar_pendientes(args.directorio, args.espera, not args.sin_ia, python_qwen)
        print(f"\nTranscripciones procesadas: {total}")
        return 0

    print(f"Vigilando {args.directorio} cada {args.intervalo} segundos.", flush=True)
    print("Los TXT ya procesados se omiten. Pulsa Ctrl+C para salir.\n", flush=True)
    try:
        while True:
            procesar_pendientes(args.directorio, args.espera, not args.sin_ia, python_qwen)
            time.sleep(max(1, args.intervalo))
    except KeyboardInterrupt:
        print("\nVigilancia detenida.")
        return 0


if __name__ == "__main__":
    main()
