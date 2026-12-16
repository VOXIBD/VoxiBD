from pathlib import Path
from ollama import chat
import re
import unicodedata


# ==========================================
# CONFIGURACIÓN
# ==========================================

MODELO = "qwen3:8b"

MEMORIA = Path(
    "/etc/QwenMain/Security/INSTRUCCIONES2.md"
)

# Si se ejecuta desde el repositorio, utilizar las instrucciones locales.
if not MEMORIA.exists():
    MEMORIA = Path(__file__).with_name("INSTRUCCIONES2.md")

TEMPERATURA = 0
MAX_TOKENS = 200


# ==========================================
# NORMALIZACIÓN DE TEXTO
# ==========================================

def normalizar_texto(texto):

    texto = texto.lower().strip()

    texto = unicodedata.normalize("NFD", texto)

    texto = "".join(
        caracter
        for caracter in texto
        if unicodedata.category(caracter) != "Mn"
    )

    texto = re.sub(r"[¿?¡!.,;:]", "", texto)

    texto = re.sub(r"\s+", " ", texto)

    return texto.strip()


# ==========================================
# DETECCIÓN DE SALUDOS Y DESPEDIDAS
# ==========================================

def es_solo_saludo(frase):

    texto = normalizar_texto(frase)

    saludos = [
        "hola",
        "hola hola",
        "buenos dias",
        "buenas tardes",
        "buenas noches",
        "buenas",
        "muy buenas",
        "hey",
        "ey",
        "buen dia",
        "que tal",
        "como estas",
        "hasta luego",
        "hasta pronto",
        "adios",
        "chao",
        "muchas gracias",
        "gracias",
        "vale gracias"
    ]

    return texto in saludos


# ==========================================
# CARGAR INSTRUCCIONES
# ==========================================

def cargar_instrucciones():

    if not MEMORIA.exists():

        raise FileNotFoundError(
            f"No se encuentra el documento: {MEMORIA}"
        )

    return MEMORIA.read_text(
        encoding="utf-8"
    )


# ==========================================
# REESTRUCTURACIÓN SEMÁNTICA
# ==========================================

def reestructurar_frase(frase):

    # Comprobar entrada vacía

    if not frase or not frase.strip():

        return "NO_RECONOCIDA"

    # Detectar saludos sin intención comercial

    if es_solo_saludo(frase):

        print("[INFO] Saludo sin intención comercial.")

        return "NO_RECONOCIDA"

    # Cargar instrucciones

    instrucciones = cargar_instrucciones()

    # Consultar Qwen

    respuesta = chat(

        model=MODELO,

        messages=[

            {
                "role": "system",
                "content": instrucciones
            },

            {
                "role": "user",
                "content": (
                    "Reestructura semánticamente la siguiente "
                    "transcripción telefónica.\n\n"

                    "Identifica la intención principal del interlocutor. "

                    "Ignora saludos, despedidas, muletillas y expresiones "
                    "de cortesía cuando no aporten información relevante. "

                    "Corrige errores evidentes de transcripción "
                    "sin inventar información. "

                    "Devuelve exclusivamente la frase normalizada.\n\n"

                    "<TRANSCRIPCION>\n"
                    + frase.strip()
                    + "\n</TRANSCRIPCION>"
                )
            }

        ],

        think=False,

        stream=False,

        options={

            "temperature": TEMPERATURA,

            "num_predict": MAX_TOKENS

        }

    )

    # Recuperar respuesta

    resultado = respuesta.message.content

    # Depuración

    print("\nDEBUG QWEN:", repr(resultado))

    # Comprobar respuesta vacía

    if not resultado or not resultado.strip():

        print("[ERROR] Qwen ha devuelto una respuesta vacía.")

        return "NO_RECONOCIDA"

    # Devolver resultado normalizado

    return resultado.strip()


# ==========================================
# PROGRAMA PRINCIPAL
# ==========================================

if __name__ == "__main__":

    print("=" * 50)

    print("ASISTENTE DE REESTRUCTURACIÓN SEMÁNTICA")

    print("=" * 50)

    print(f"Modelo: {MODELO}")

    print("Escribe 'salir' para terminar.")

    print("-" * 50)

    while True:

        try:

            frase = input("\nTranscripción: ").strip()

            if frase.lower() == "salir":

                print("\nCerrando asistente...")

                break

            resultado = reestructurar_frase(frase)

            print("\nFrase reestructurada:", resultado)

        except KeyboardInterrupt:

            print("\nCerrando asistente...")

            break

        except Exception as error:

            print("\n[ERROR]", error)

