# VoxIBD

**Sistema de atención al cliente por llamadas con Inteligencia Artificial.**

VoxIBD es un callbot que atiende llamadas telefónicas (VoIP), entiende lo que pide el cliente en lenguaje natural y ejecuta de forma automática operaciones sencillas sobre una base de datos, sin intervención de un agente humano. Cuando una petición no se puede resolver sola, se deriva a una persona.

> Proyecto de **Crèdit de síntesi** · Institut Puig Castellar · ASIX2A
> Estado: 🚧 en desarrollo

---

## Índice

- [¿Qué problema resuelve?](#qué-problema-resuelve)
- [Cómo funciona](#cómo-funciona)
- [Funcionalidades](#funcionalidades)
- [Roles de usuario](#roles-de-usuario)
- [Tecnologías](#tecnologías)
- [Requisitos](#requisitos)
- [Instalación](#instalación)
- [Limitaciones conocidas](#limitaciones-conocidas)
- [Hoja de ruta](#hoja-de-ruta)
- [Autores](#autores)

---

## ¿Qué problema resuelve?

Las empresas con mucho volumen de llamadas dedican a sus agentes un gran número de gestiones simples y repetitivas. VoxIBD las automatiza para:

- Reducir los tiempos de espera de los clientes.
- Liberar a los agentes para que se centren en consultas e incidencias que requieren atención especializada.
- Mantener un historial trazable de todas las operaciones realizadas.

## Cómo funciona

```mermaid
flowchart LR
    A[Asterisk<br/>Audio → WAV] --> B[Whisper.cpp<br/>Voz → texto]
    B --> C{Filtro Regex<br/>¿patrón conocido?}
    C -- Sí --> D[Generar SQL mediante Regex]
    C -- No --> E[Qwen3 8B<br/>reestructura la frase]
    E --> F[Regex vuelve a analizar]
    F --> D
    D --> G[Mostrar consulta SQL]
```

1. **Recepción:** Asterisk recibe la llamada y obtiene el audio en formato WAV.
2. **Transcripción:** Whisper.cpp convierte el audio en texto.
3. **Filtro Regex:** intenta identificar una de las intenciones conocidas y genera una consulta SQL parametrizada.
4. **Reestructuración con IA:** si Regex no reconoce la frase, Qwen3 8B (vía Ollama) la reformula. La IA no genera SQL.
5. **Segundo análisis Regex:** la frase reformulada vuelve a pasar por los patrones Regex.
6. **Salida de prueba:** la consulta SQL y sus parámetros se muestran por pantalla. En esta fase no se conecta a PostgreSQL ni se ejecuta ninguna consulta.

## Funcionalidades

- Consultas y modificaciones **limitadas** en la base de datos mediante llamada y lenguaje natural.
- Menú por teclado (DTMF), p. ej. «Pulsa 1 para aplicar el idioma inglés».
- Atención en varios idiomas.
- Validación de las consultas SQL antes de ejecutarlas.
- Los usuarios no tienen acceso completo a la base de datos; solo a operaciones autorizadas.
- Web de historial de operaciones (compatible con móvil y ordenador).
- Panel de administración para configurar tono, idioma, flujos, guiones y reglas de escalado.
- Derivación a agentes humanos con el contexto de lo que el cliente intentó hacer.

## Roles de usuario

| Rol | Qué puede hacer |
|---|---|
| **Administrador** | Accede al panel de gestión: parámetros, guiones, perfiles, etc. |
| **Trabajador / Agente** | Revisa las consultas realizadas y atiende las solicitudes no resueltas automáticamente. |
| **Cliente** | Hace solicitudes por llamada y consulta su propio historial en la web. |

## Tecnologías

| Componente | Uso |
|---|---|
| [Asterisk](https://www.asterisk.org/) | Centralita VoIP y gestión de llamadas |
| Python | Lógica del bot y opciones del menú |
| Bash | Scripts de envío de transcripciones y automatización |
| [Whisper.cpp](https://github.com/ggml-org/whisper.cpp) | Reconocimiento de voz (voz a texto) |
| [Qwen3 8B](https://ollama.com/library/qwen3) + [Ollama](https://ollama.com/) | Reestructuración semántica de transcripciones, en local |
| PostgreSQL | Base de datos |
| InfinityFree | Hosting gratuito de la página web |

## Requisitos

- Servidor/máquina virtual con Asterisk.
- Python 3, Bash y PostgreSQL.
- Ollama con el modelo Qwen3 8B descargado.
- Whisper.cpp compilado y un modelo de transcripción.
- Hardware con recursos suficientes para ejecutar los modelos de IA (ver [limitaciones](#limitaciones-conocidas)).

> Las versiones de Asterisk, Python, PostgreSQL, Ollama y Whisper.cpp deben ser compatibles entre sí.


## Prueba automática de transcripciones (Whisper.cpp → Regex → Qwen3 → SQL)

El procesador puede vigilar directamente los archivos `.txt` que genera `scripts/transcribir_grabaciones.py`. Por defecto busca las transcripciones en `/var/spool/asterisk/monitor/`, que es también el directorio configurado en el transcriptor.

El asistente de Qwen utiliza el entorno virtual creado por la instalación en `/etc/QwenMain/venv/`. No hace falta instalar `ollama` con el `pip` del sistema. El procesador invoca `asistente.py` usando `/etc/QwenMain/venv/bin/python` cuando Regex necesita la IA.

Ejecuta el procesador en una terminal:

```bash
cd /ruta/a/VoxiBD
python3 scripts/procesar_peticion.py
```

Si vuestro entorno virtual está en otra ubicación, indícala explícitamente:

```bash
python3 scripts/procesar_peticion.py --python-qwen /ruta/a/venv/bin/python
```

También se puede configurar mediante la variable `VOXIBD_QWEN_PYTHON`. El procesador puede ejecutarse con el Python del sistema; únicamente `asistente.py` se ejecutará dentro del entorno virtual que contiene la librería `ollama`.

El programa permanecerá vigilando la carpeta. Cuando aparezca un `.txt` nuevo y lleve al menos dos segundos sin modificarse, leerá su contenido y ejecutará el flujo Regex → Qwen3 (solo si Regex no reconoce la frase) → segundo Regex. La consulta SQL se imprime en pantalla, pero **no se conecta a ninguna base de datos ni ejecuta SQL**.

Cada transcripción procesada recibe una marca junto al archivo, con el nombre `<transcripcion>.txt.voxibd_procesado`. Así no vuelve a procesarse en los siguientes ciclos. Si se quiere repetir una prueba, basta con borrar esa marca. Si Qwen3 falla por un problema de conexión, no se crea la marca y el archivo queda pendiente para volver a intentarlo.

Opciones útiles:

```bash
# Procesar una sola vez todos los TXT pendientes y salir
python3 scripts/procesar_peticion.py --una-vez

# Usar otra carpeta de transcripciones
python3 scripts/procesar_peticion.py --directorio /ruta/a/transcripciones

# No llamar a Qwen3 si Regex no reconoce la frase
python3 scripts/procesar_peticion.py --sin-ia

# Introducir frases manualmente (modo anterior)
python3 scripts/procesar_peticion.py --interactivo
```

El directorio debe ser legible por el usuario que ejecuta el procesador. Si las grabaciones pertenecen a Asterisk, ejecútalo con un usuario que tenga permisos de lectura sobre `/var/spool/asterisk/monitor/`.

## Instalación

> 🚧 Sección pendiente de completar a medida que avance el desarrollo.

```bash
# 1. Clonar el repositorio
git clone https://github.com/<usuario>/voxibd.git
cd voxibd

# 2. Preparar el entorno (Asterisk, FreePBX, PostgreSQL, Ollama, Whisper.cpp)
# 3. Crear la base de datos
# 4. Configurar variables y parámetros
# 5. Arrancar los servicios
```

## Limitaciones conocidas

- **Recursos de hardware:** ejecutar IA en local consume mucho; con los equipos actuales el sistema aguanta 1–2 usuarios simultáneos, no ~20.
- **Calidad del audio:** ruido, interferencias o mala pronunciación pueden causar errores de transcripción.
- **Hosting gratuito:** puede limitar recursos, rendimiento y disponibilidad de la web.
- **Dependencia de los modelos de IA:** cambios de modelo o de configuración pueden alterar el rendimiento.

## Hoja de ruta

- [ ] Preparar el entorno de desarrollo
- [ ] Estructura inicial del repositorio y de la base de datos
- [ ] Sistema de llamadas (Asterisk + FreePBX)
- [ ] Transcripción de voz (Whisper.cpp)
- [ ] Procesamiento de peticiones (Regex + Qwen3 8B) y validación SQL
- [ ] Gestión de operaciones en la base de datos
- [ ] Web de historial y panel de administración
- [ ] Pruebas funcionales, de carga y de seguridad
- [ ] Extras: gestión del bot desde la web, selección de idiomas, portabilidad

## Autores

- **Derickson A. Mendez**
- **Eric Martín**

ASIX2A · Institut Puig Castellar
