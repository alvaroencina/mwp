# workspace

**Español** · [English](README.en.md) · [Français](README.fr.md)

Un skill de [Claude Code](https://claude.com/claude-code) para organizar proyectos en espacios de trabajo. Las carpetas guardan el contexto compartido, así que cualquier modelo, en cualquier sesión, puede retomar donde quedó el anterior y mantener la misma dirección.

- **Primero la idea.** Tú y el modelo escriben qué van a construir, y tú lo apruebas, antes de empezar a investigar o programar.
- **Contratos con fuentes.** Cada afirmación de los documentos de la idea necesita una fuente: una cita exacta de tu material, o tú. Lo comprueba un script; ningún modelo participa en el veredicto.
- **Aprobaciones tuyas.** Respondes `approve` o `aprobado`, y un hook lo registra a partir de tu propio mensaje, ligado a esa versión exacta. Cualquier cambio posterior la anula.
- **Documentos al día.** Los hooks le recuerdan al modelo que proponga una actualización cuando lo que pides, o un archivo modificado, afecta el alcance, la arquitectura o la seguridad.
- **Seguridad a la medida del proyecto.** Seis preguntas deciden si no hace falta un documento de seguridad, si basta con uno breve o si se necesitan un modelo de amenazas y una política.

Se basa en la Metodología de Contexto Interpretable (Interpretable Context Methodology) de Jake Van Clief y David McDermott. El clásico sistema de archivos y carpetas. Básicamente, archivos y carpetas que guían al modelo y lo mantienen actualizado, junto con algunas mejoras que le he puesto basadas en mi trabajo con el modelo. Consulta los [créditos](#créditos).

## Por qué

Los proyectos largos con un asistente de IA suelen fallar de las mismas formas: una sesión nueva olvida lo que se decidió, el documento de arquitectura describe un proyecto que ya no existe y el modelo llena un vacío con algo verosímil que nadie pidió. Este skill guarda las decisiones en archivos, comprueba de dónde salió cada una y te consulta antes de cambiarlas.

Está pensado para proyectos que duran más de una sesión. Para una tarea puntual, es más estructura de la que necesitas.

Hasta el momento lo he usado para diseñar workflows de agentes, y crear jueguitos y aplicaciones para uso personal.

## Cómo funciona

```mermaid
flowchart LR
    idea["00_idea<br/>entendimiento común"] -->|tú apruebas| research["21_research<br/>investigación"]
    research --> lab["22_lab<br/>una carpeta por funcionalidad"]
    lab --> validation["23_validation<br/>contratos y pruebas"]
    validation -->|algo falla| lab
    validation -->|todo pasa,<br/>tú apruebas| output["30_output<br/>versión aprobada"]
    output -->|versión anterior| archive["90_archive<br/>archivo"]
```

Cada afirmación de los documentos de la idea tiene un identificador y una fuente:

```
- [REQ-004] Los informes se exportan a CSV
  - source: stages/10_context/raw_inputs/brief.md "las exportaciones deben ser CSV"
- [REQ-005] Los informes se generan cada semana
  - source: user
```

Si la cita no está en ese archivo, palabra por palabra, la comprobación falla. Las afirmaciones marcadas con `source: user` se muestran aparte antes de que apruebes, para que confirmes que de verdad las dijiste. Un requisito inferido no tiene fuente, así que el modelo tiene que encontrar una o preguntarte.

## Requisitos

- Python 3, solo con la biblioteca estándar. Probado con Python 3.14 en Windows 11.
- Claude Code, para el skill y sus hooks. En otras herramientas, las comprobaciones funcionan desde la terminal, pero los hooks no se ejecutan.

## Instalación

### 1. Clónalo en tu carpeta de skills

```
git clone https://github.com/alvaroencina/workspace.git ~/.claude/skills/workspace
```

### 2. Registra los hooks

Sin ellos no funcionan la aprobación por respuesta, los bloqueos ni los recordatorios.

Agrega estas entradas dentro de `hooks` en `~/.claude/settings.json`. Si un evento ya tiene entradas, suma esta a su lista en vez de reemplazarlas. Cambia las dos rutas en los cuatro lugares:

- `/path/to/python3`: la ruta completa de tu Python. En Windows, escríbela como `C:\\Path\\to\\python.exe`. Evita usar solo `python`, porque puede abrir la Microsoft Store.
- `/path/to/.claude`: la ruta completa de tu carpeta `.claude`.

```json
{
  "hooks": {
    "UserPromptSubmit": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "/path/to/python3",
            "args": ["-E", "-S", "/path/to/.claude/skills/workspace/scripts/hook.py"],
            "timeout": 15
          }
        ]
      }
    ],
    "PreToolUse": [
      {
        "matcher": "Edit|Write|NotebookEdit|Bash|PowerShell|CronCreate|ScheduleWakeup",
        "hooks": [
          {
            "type": "command",
            "command": "/path/to/python3",
            "args": ["-E", "-S", "/path/to/.claude/skills/workspace/scripts/hook.py"],
            "timeout": 15
          }
        ]
      }
    ],
    "PostToolUse": [
      {
        "matcher": "Read|Edit|Write|NotebookEdit|Bash|PowerShell",
        "hooks": [
          {
            "type": "command",
            "command": "/path/to/python3",
            "args": ["-E", "-S", "/path/to/.claude/skills/workspace/scripts/hook.py"],
            "timeout": 15
          }
        ]
      }
    ],
    "Stop": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "/path/to/python3",
            "args": ["-E", "-S", "/path/to/.claude/skills/workspace/scripts/hook.py"],
            "timeout": 15
          }
        ]
      }
    ]
  }
}
```

Los hooks son globales para que también funcionen cuando una sesión empieza en una carpeta superior. Fuera de los proyectos de workspace no tienen casi nada que hacer, pero cada uno agrega unos 0,15 segundos por llamada.

## Uso

En Claude Code:

```
/workspace mi-proyecto Una descripción breve
```

1. **Construye la idea.** El modelo hace una pregunta a la vez y completa `stages/00_idea/`.
2. **Apruébala.** Responde `approve` o `aprobado` cuando un documento esté listo. «Se ve bien» no cuenta. Las etapas de investigación, laboratorio, validación y salida se abren cuando todos los documentos de la idea están aprobados.
3. **Investiga y luego construye.** Cada funcionalidad tiene su propia carpeta en el laboratorio.
4. **Valida y publica.** El script comprueba los contratos, la política, los datos y las pruebas. Si todo pasa, tu `approve` autoriza esa versión exacta. Al publicarla, la anterior queda archivada.

Para retomar más adelante, abre una sesión en el proyecto. El modelo recibe un resumen breve con la fase, las preguntas abiertas y el próximo paso.

### Niveles de seguridad

Eliges el nivel con el modelo mientras construyen la idea, y lo apruebas como cualquier otra decisión.

| Nivel | Cuándo | Qué agrega |
|---|---|---|
| `none` | Sin datos sensibles, credenciales, entradas no confiables ni otros usuarios | El motivo, en `workspace.json` |
| `baseline` | Se cumple cualquiera de esas condiciones | Un documento de diseño seguro |
| `elevated` | Datos personales expuestos, uso regulado o financiero, o un LLM que puede actuar | Diseño seguro, modelo de amenazas y una política que el script comprueba |

## Estructura del proyecto

```
<proyecto>/
├── AGENTS.md, CLAUDE.md      identidad y cómo retomar
├── context.md                fase actual, decisiones, próximos pasos
├── workspace.json            pruebas, nivel de seguridad, disparadores
├── workspace.py              el script de comprobación
└── stages/
    ├── 00_idea/              entendimiento común, se aprueba primero
    ├── 10_context/           registro de sesiones, pendientes, material original
    ├── 20_stages/            investigación, laboratorio, validación
    ├── 30_output/            última versión aprobada que funciona
    └── 90_archive/           versiones aprobadas anteriores
```

Cada proyecto recibe su propia copia de `workspace.py`, así que las comprobaciones no dependen del skill una vez creado el proyecto. Solo lo necesitas para agregar documentos opcionales. Fuera de Claude Code, ejecuta `python workspace.py status` para ver en qué está el proyecto y `python workspace.py approve` para aprobar desde una terminal.

La especificación completa está en [`SKILL.md`](SKILL.md) y los niveles de seguridad en [`references/security.md`](references/security.md), ambos en inglés.

## Límites

- El script demuestra que una cita existe, no que respalde la afirmación. De eso se encarga tu aprobación.
- En los contratos de las etapas se comprueban el formato y la aprobación, no las fuentes.
- El registro de aprobaciones protege contra errores del modelo, no contra una falsificación deliberada.
- Los hooks reconocen los comandos de terminal por su texto. Uno poco común puede pasar sin que lo detecten, y uno inofensivo que mencione un comando bloqueado puede quedar detenido.

## Actualizar o desinstalar

- **Actualizar:** ejecuta `git pull` en `~/.claude/skills/workspace`. Los proyectos existentes conservan la copia de `workspace.py` con la que se crearon.
- **Desinstalar:** quita las cuatro entradas de hooks de `settings.json` y luego borra `~/.claude/skills/workspace` y `~/.claude/mwp-state`. Tus proyectos no se ven afectados.

## Pruebas

```
python -m pip install pytest
python -m pytest scripts/test_workspace.py
```

## Créditos

La idea central, usar la estructura de carpetas para darles contexto a los agentes, con etapas numeradas y contratos en Markdown, viene de:

> Jake Van Clief y David McDermott. *Interpretable Context Methodology: Folder Structure as Agentic Architecture*. 2026. [arXiv:2603.16021](https://arxiv.org/abs/2603.16021). Publicado con licencia [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

Este skill es una adaptación independiente para proyectos de software. La comprobación de fuentes, el registro de aprobaciones, los hooks y los niveles de seguridad son agregados propios, y los autores no lo han revisado ni avalado.

## Licencia

[MIT](LICENSE). El paper tiene su propia licencia, indicada arriba.
