# VoxiBD

VoxiBD es un sistema de atención telefónica automatizada diseñado para interpretar solicitudes realizadas por voz y ejecutar operaciones autorizadas sobre una base de datos.

El proyecto combina Asterisk, reconocimiento de voz con Whisper.cpp, procesamiento mediante expresiones regulares e inteligencia artificial para ofrecer una alternativa a la atención manual de consultas y gestiones repetitivas.

**Estado del proyecto:** MVP en desarrollo.

## Índice

- [Descripción general](#descripción-general)
- [Arquitectura del MVP](#arquitectura-del-mvp)
- [Funcionamiento](#funcionamiento)
- [Tecnologías](#tecnologías)
- [Estructura del repositorio](#estructura-del-repositorio)
- [Requisitos](#requisitos)
- [Instalación](#instalación)
- [Uso](#uso)
- [Limitaciones conocidas](#limitaciones-conocidas)
- [Hoja de ruta](#hoja-de-ruta)
- [Equipo](#equipo)

## Descripción general

VoxiBD recibe llamadas gestionadas por Asterisk, registra la conversación y convierte el audio grabado en texto mediante Whisper.cpp. A partir de la transcripción, el sistema identifica la intención del cliente y determina la operación que debe realizarse.

El procesamiento sigue una estrategia híbrida:

- Las solicitudes conocidas se procesan mediante expresiones regulares, lo que permite resolverlas sin utilizar el modelo de inteligencia artificial.
- Las solicitudes no reconocidas se envían a un modelo de lenguaje que interpreta y normaliza el contenido.
- La frase normalizada vuelve a pasar por el procesador Regex para identificar la operación correspondiente.
- La operación autorizada se ejecuta sobre PostgreSQL y el resultado se utiliza para generar la respuesta dirigida al cliente.

El objetivo del proyecto es reducir la carga de trabajo asociada a consultas frecuentes y facilitar la realización de operaciones mediante instrucciones habladas.

## Arquitectura del MVP

```mermaid
flowchart LR
    A[Cliente] --> B[Asterisk]
    B --> C[Grabación de audio]
    C --> D[Servicio Python]
    D --> E[Whisper.cpp]
    E --> F[Transcripción]
    F --> G{Regex}
    G -->|Intención reconocida| H[Operación autorizada]
    G -->|Intención no reconocida| I[Modelo de IA]
    I --> J[Texto normalizado]
    J --> G
    H --> K[(PostgreSQL)]
    K --> L[Preparación de respuesta]
    L --> B
    B --> A
```

La solución separa cada etapa del flujo para facilitar el mantenimiento, la sustitución de componentes y la incorporación futura de nuevas operaciones.

## Funcionamiento

1. Asterisk recibe la llamada y realiza la grabación.
2. El archivo de audio se almacena en el directorio de grabaciones configurado.
3. El servicio de Python detecta los archivos nuevos pendientes de procesar.
4. Whisper.cpp transforma el audio en una transcripción de texto.
5. Python analiza la transcripción mediante expresiones regulares.
6. Si no existe un patrón compatible, el mensaje se interpreta con Qwen3 8B a través de Ollama.
7. El modelo normaliza la solicitud sin inventar datos ausentes en la transcripción.
8. El texto normalizado vuelve a procesarse mediante Regex.
9. Cuando se identifica una operación válida, se ejecuta sobre PostgreSQL.
10. Asterisk devuelve al cliente el resultado o una respuesta de error.

## Tecnologías

| Tecnología | Función dentro del proyecto |
| --- | --- |
| [Asterisk](https://www.asterisk.org/) | Recepción y gestión de llamadas, grabación y respuesta telefónica |
| Python 3 | Coordinación de archivos, transcripciones y procesamiento de mensajes |
| Whisper.cpp | Conversión de voz a texto |
| FFmpeg | Conversión de las grabaciones a formato mono PCM de 16 kHz |
| Expresiones regulares | Identificación rápida de intenciones conocidas |
| [Qwen3 8B](https://ollama.com/library/qwen3) | Interpretación semántica y normalización de solicitudes |
| [Ollama](https://ollama.com/) | Ejecución local del modelo de lenguaje |
| PostgreSQL | Almacenamiento y ejecución de operaciones |
| Bash | Instalación y despliegue de componentes |
| Ubuntu | Sistema operativo previsto para el entorno de ejecución |

## Estructura del repositorio

```text
.
├── config/
│   ├── asterisk/                          Configuración de Asterisk
│   ├── qwen/                              Modelo de normalización semántica
│   └── service/                           Unidad systemd del servicio de transcripción
├── scripts/
│   ├── install.sh                         Instalación inicial del entorno
│   ├── transcribir_grabaciones.py         Script para realizar transcripciones
│   ├── deploy-asterisk-config.sh          Script para desplegar la configuración del proyecto a Asterisk
│   ├── deploy-qwen-config.sh              Script para desplegar la configuración del proyecto a Qwen3 8B
│   └── install_service.sh                 Instalación del servicio de transcripción
└── tests/
    └── mensaje.wav                        Archivo de ejemplo para pruebas
```

## Requisitos

- Ubuntu compatible con los paquetes utilizados por los scripts.
- Permisos de administrador o `sudo`.
- Python 3 y entorno virtual de Python.
- Asterisk.
- PostgreSQL.
- Whisper.cpp compilado con el modelo `ggml-small.bin`.
- FFmpeg.
- Ollama y el modelo `qwen3:8b`.
- Recursos suficientes de CPU, memoria y almacenamiento para ejecutar los servicios.

Las versiones concretas de los componentes deben comprobarse antes de desplegar el sistema en producción.

## Instalación

Los scripts incluidos automatizan parte del despliegue. Deben revisarse las rutas y parámetros antes de ejecutarlos, ya que algunas rutas están definidas para un entorno específico.

Clonar el repositorio:

```bash
git clone https://github.com/VOXIBD/VoxiBD.git
cd VoxiBD
```

Instalar las dependencias principales:

```bash
sudo ./scripts/install.sh
```

Aplicar la configuración de Asterisk:

```bash
sudo ./scripts/deploy-asterisk-config.sh
```

Instalar el servicio de transcripción:

```bash
sudo ./scripts/install_service.sh
```

El script de instalación principal puede crear servicios, copiar archivos y descargar modelos. Se recomienda ejecutarlo únicamente en una máquina de laboratorio o con una configuración de pruebas hasta validar cada etapa.

## Uso

El servicio de transcripción puede ejecutarse en modo continuo:

```bash
sudo python3 scripts/transcribir_grabaciones.py
```

Para procesar una sola vez las grabaciones pendientes:

```bash
sudo python3 scripts/transcribir_grabaciones.py --once
```

También es posible modificar el directorio monitorizado, el intervalo de revisión y las rutas de Whisper:

```bash
sudo python3 scripts/transcribir_grabaciones.py \
  --directorio /var/spool/asterisk/monitor \
  --intervalo 10 \
  --espera 3 \
  --idioma es
```

Las transcripciones se generan junto al archivo de audio, salvo que se indique un directorio de salida mediante `--salida`.

## Limitaciones conocidas

- El procesamiento local de IA requiere recursos que pueden limitar el número de llamadas simultáneas.
- La calidad de la transcripción depende del ruido ambiental, la pronunciación y la calidad del audio.
- Las expresiones regulares tienen alcance limitado y no pueden cubrir todas las formas de expresar una solicitud.
- El proyecto se encuentra en desarrollo y varias capacidades previstas todavía requieren integración y pruebas.
- Las rutas utilizadas por los scripts deben adaptarse al usuario y al directorio real de instalación.

## Hoja de ruta

- [ ] Completar la integración entre transcripción, identificación de intención y base de datos.
- [ ] Incorporar validación y control de permisos para las operaciones SQL.
- [ ] Añadir registro de llamadas y resultados.
- [ ] Desarrollar una interfaz web para consultar el historial de operaciones.
- [ ] Crear un panel de administración para gestionar configuración y guiones.
- [ ] Implementar autenticación mediante número de teléfono y código temporal.
- [ ] Incorporar sesiones basadas en tokens.
- [ ] Añadir pruebas unitarias, funcionales, de carga y seguridad.
- [ ] Documentar un procedimiento de despliegue reproducible.

Las funciones de autenticación y gestión de sesiones no forman parte del MVP inicial.

## Equipo

- **Derickson A. Mendez**
- **Eric Martín**

Proyecto desarrollado como parte del Crèdit de síntesi del ciclo ASIX2A en l’Institut Puig Castellar.
