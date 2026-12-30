# workspace

**Español** · [English](README.en.md) · [Français](README.fr.md)

Espacios de trabajo para proyectos hechos con modelos de IA. Las carpetas guardan el contexto compartido, así que cualquier modelo, en cualquier sesión, puede retomar donde quedó el anterior y mantener la misma dirección. Se instala como skill de [Claude Code](https://claude.com/claude-code), que agrega protecciones automáticas; sin él quedan el script y las reglas escritas.

- **Primero la idea.** Tú y el modelo escriben qué van a construir, y tú lo apruebas, antes de empezar a investigar o programar.
- **Contratos con fuentes.** Cada afirmación de los documentos de la idea necesita una fuente: una cita exacta de tu material, o tú. Lo comprueba un script; ningún modelo participa en el veredicto.
- **Aprobaciones tuyas.** En Claude Code respondes `approve` o `aprobado`, y un hook lo registra a partir de tu propio mensaje, ligado a esa versión exacta. Cualquier cambio posterior la anula.
- **Decisiones con autor.** Queda anotado quién decidió qué y por qué, y antes de aprobar ves lo que el modelo decidió sin consultarte.
- **Documentos al día.** En Claude Code, los hooks le recuerdan al modelo que proponga una actualización cuando lo que pides, o un archivo modificado, afecta el alcance, la arquitectura o la seguridad.
- **El trabajo es privado; el producto se comparte.** El workspace va en un repositorio privado. `publish` lleva solo las versiones aprobadas a otro repositorio, con su propio historial.
- **Seguridad a la medida del proyecto.** Seis preguntas deciden si no hace falta un documento de seguridad, si basta con uno breve o si se necesitan un modelo de amenazas y una política.
- **Uno planifica y revisa, otro construye.** El planificador define cada bloque de trabajo por escrito, el constructor lo construye con ese plan y el planificador comprueba el resultado antes de pedirte aprobación. Tú eliges los modelos, y puede ser el mismo para ambos; en Claude Code, por ejemplo, Opus planifica y un subagente Sonnet construye. Así el modelo más caro se usa donde más aporta.
- **Guardar todo, cargar poco.** No se borra nada del historial, pero cada sesión lee solo lo vigente y lo pendiente. Va más atrás cuando tú o la tarea lo necesitan. `status` estima cuántos tokens cuesta retomar.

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
    output -->|publish,<br/>tú confirmas| public["repositorio público<br/>solo el producto"]
```

Cada afirmación de los documentos de la idea tiene un identificador y una fuente:

```
- [REQ-004] Los informes se exportan a CSV
  - source: stages/10_context/raw_inputs/brief.md "las exportaciones deben ser CSV"
- [REQ-005] Los informes se generan cada semana
  - source: user
```

Si la cita no está en ese archivo, palabra por palabra, la comprobación falla. Las afirmaciones marcadas con `source: user` se muestran aparte antes de que apruebes, para que confirmes que de verdad las dijiste. Un requisito inferido no tiene fuente, así que el modelo tiene que encontrar una o preguntarte.

Al pedir tu aprobación, `request` muestra la oración completa de cada cita, con su título y la introducción de su lista. Así se ve si el original decía "nunca" o si estaba bajo "fuera de alcance". Si el documento ya se había aprobado, muestra solo lo nuevo, lo modificado y lo eliminado; con `--full` muestra todo.

Cada etapa tiene un contrato breve que dice qué leer, qué no cargar y cómo se verifica el resultado. Cada bloque de trabajo parte de un plan con los archivos exactos, lo que queda fuera y las pruebas que demuestran que está terminado.

### Registro de decisiones

Lo que cambia el alcance, el diseño o el comportamiento, o cuesta revertir, se anota en `stages/10_context/decisions.md`:

```
- [DEC-014] 2026-12-30: las baterías se guardan en un archivo aparte
  - by: Sonnet, not asked
  - why: el archivo principal ya era muy largo
  - rejected: dejarlas en el archivo principal
  - affects: REQ-087
```

`by` es `user` (lo definiste tú), `<modelo>, asked` (lo propuso el modelo y aceptaste) o `<modelo>, not asked` (lo decidió solo). `validate` te muestra las decisiones `not asked` pendientes, con su motivo, y tu `approve` las acepta junto con la versión. También muestra, para que las confirmes, las que se te atribuyen (`user` o `asked`) sin una cita tuya. Si quieres cambiar una, no apruebes todavía. Las líneas antiguas sin identificador siguen siendo válidas.

### Ver qué afecta un cambio

Antes de cambiar un requisito, `python workspace.py impact REQ-004` muestra dónde se define y quién lo cita: otros requisitos, decisiones, planes, investigación y mensajes originales. Solo lee. No revisa el código ni detecta rangos como «REQ-001 to REQ-004», y los planes sin línea `Covers:` pueden faltar en el resultado.

## Requisitos

- Python 3, solo con la biblioteca estándar. Probado con Python 3.14 en Windows 11; todavía no en macOS ni Linux.
- En Windows, Git Bash, que viene con [Git for Windows](https://git-scm.com/downloads/win). Los hooks lo necesitan.
- Git, solo para `publish`.
- Claude Code, para el skill y sus hooks. Sin él, el script funciona desde la terminal, pero no hay hooks. No se ha probado con ninguna otra herramienta.

## Instalación

Para Claude Code:

```
git clone https://github.com/alvaroencina/workspace.git ~/.claude/skills/workspace
```

Abre una sesión nueva de Claude Code y listo. La carpeta también es un plugin, así que los hooks se activan solos, sin editar `settings.json`. Para comprobarlo, ejecuta `claude plugin details workspace@skills-dir`: debe mostrar cuatro hooks.

Si registraste los hooks a mano en una versión anterior, quita esas cuatro entradas de `~/.claude/settings.json`. Si no, cada uno se ejecutará dos veces.

Los hooks son globales para que también funcionen cuando una sesión empieza en una carpeta superior. Fuera de los proyectos de workspace no tienen casi nada que hacer, pero en Windows cada uno agrega unos 0,3 segundos por llamada.

### Actualizar

```
git -C ~/.claude/skills/workspace pull
```

Los proyectos que ya tienes conservan su copia de `workspace.py` y su `AGENTS.md`. Para usar los comandos nuevos, como `impact`, copia tú el script desde `scripts/workspace.py`; las aprobaciones se mantienen y las decisiones antiguas no necesitan cambios.

Desde la versión 2.8 ya no se reconocen los nombres antiguos: `mwp.json`, `mwp.py`, `.mwp-delete` y `stages/20_stages/`. Antes de actualizar, cámbialos por `workspace.json`, `workspace.py`, `.workspace-delete` y `stages/20_build/`, y corrige las rutas que los mencionan. Los documentos que cambien de nombre, de ruta o de texto se aprueban de nuevo. La versión 2.7 todavía lee ambos nombres.

## Uso

En Claude Code:

```
/workspace mi-proyecto Una descripción breve
```

1. **Construye la idea.** El modelo hace una pregunta a la vez y completa `stages/00_idea/`.
2. **Apruébala.** Responde `approve` o `aprobado` cuando un documento esté listo. «Se ve bien» no cuenta. Las etapas de investigación, laboratorio, validación y salida se abren cuando todos los documentos de la idea están aprobados.
3. **Investiga y luego construye.** Cada funcionalidad tiene su propia carpeta en el laboratorio. Cada bloque de trabajo parte de un plan escrito por el planificador, y lo construye el constructor.
4. **Valida e instala.** El script comprueba los contratos, las decisiones, la política, los datos y las pruebas. Si todo pasa, tu `approve` autoriza esa versión exacta y acepta las decisiones que te muestra. Al instalarla en `30_output/`, la anterior queda archivada.
5. **Publica, si quieres.** Ver la sección siguiente.

Para retomar más adelante, abre una sesión en el proyecto. El modelo recibe un resumen breve con la fase, las preguntas abiertas y el próximo paso.

Los documentos de la idea crecen, y buena parte son fuentes. Por eso el modelo retoma con `workspace.py idea`, que los muestra sin ellas, y abre el documento completo solo para editarlo o comprobar algo. Las decisiones anotadas quedan con su fecha en `decisions.md`, que no se lee al empezar.

### Desde una terminal

El script también funciona sin Claude Code. Clona el repositorio donde quieras y crea el proyecto (en Windows, usa `py` en lugar de `python`):

```
python workspace/scripts/workspace.py init mi-proyecto --name "Mi proyecto"
```

Pide a tu modelo que lea `AGENTS.md` en el proyecto y `SKILL.md` en el repositorio, y construyan la idea. Desde la carpeta del proyecto, los comandos son los mismos, y para aprobar ejecutas tú:

```
python workspace.py approve
```

### Traer un proyecto que ya existe

Pídelo con tus palabras: «trae `mi-carpeta` a un workspace». El modelo hace un inventario, te propone un mapa de qué va a cada etapa y espera tu aprobación. Luego copia el material y compara cada copia con su original, que nunca se modifica. Lo que ya funciona pasa a ser la primera versión aprobada. Las credenciales, los datos personales y los que genera el programa se quedan donde están.

### Comprobar que se puede retomar

Pide «haz la prueba de arranque en frío». Un agente sin memoria lee solo los archivos del proyecto y dice qué es, en qué fase está, qué sigue y cómo se comprueba que ese paso terminó. Si tiene que adivinar, se corrige el archivo responsable. Conviene hacerla después de traer un proyecto o de un cambio grande, no en cada sesión.

### Dónde guardar los proyectos

Ponlos uno al lado del otro en una carpeta común, cada uno con su propio repositorio:

| En tu equipo | En GitHub | Visibilidad |
|---|---|---|
| `workspaces/mi-proyecto/` | `mi-proyecto-workspace` | Privado |
| Su `stages/30_output/`, con `publish` | `mi-proyecto` | Público, solo si quieres |

La carpeta `workspaces/` no es un repositorio. Si varios proyectos compartieran uno, también compartirían las ramas y los cambios preparados para el commit, y el trabajo de uno podría terminar en el commit de otro.

Puedes abrir la sesión en el proyecto o en una carpeta superior. Los hooks reconocen a qué proyecto pertenece cada ruta. Si usas una carpeta superior, el skill te propone dos agregados para ella: una nota en `CLAUDE.md` que explica dónde están los proyectos y el ajuste que evita los worktrees.

### Publicar sin mostrar el workspace

El workspace guarda investigación, borradores, versiones antiguas y tus propias notas. Si lo subes a GitHub, usa un repositorio privado. Para compartir el producto, crea otro repositorio vacío e indícalo en `workspace.json`:

```json
"publish": { "repository": "https://github.com/tu-usuario/tu-producto", "branch": "main" }
```

Ese archivo es un contrato, así que apruebas el destino como cualquier otra decisión. Después pide «publica la v1.0». Primero verás qué va a salir, sin que se suba nada:

```
Version:     v1.0
Destination: https://github.com/tu-usuario/tu-producto (main)
Author:      tu-usuario <tu-usuario@users.noreply.github.com>, visible in the commit
3 added, 0 changed, 0 removed
  added    README.md
  added    index.html
  added    src/app.js
Warning: there is no LICENSE at the top of the output
```

Cuando respondes `publicar`, se sube un solo commit con el tag `v1.0`. Si algo cambió desde la vista previa, verás una nueva en vez de publicar. Responder `approve` en el chat nunca publica. Sin hooks, `python workspace.py approve` pregunta en tu terminal por cada cosa pendiente, publicación incluida; después se repite `publish`.

Si en una misma sesión esperan respuesta varios proyectos, nombra la carpeta: `approve mi-proyecto` o `publicar mi-proyecto`.

El script solo sube lo que `promote` instaló y se niega si el destino es el repositorio del propio workspace. El README y la licencia del producto pasan por el laboratorio y tu aprobación, como cualquier otro archivo.

### Niveles de seguridad

Eliges el nivel con el modelo mientras construyen la idea, y lo apruebas como cualquier otra decisión.

| Nivel | Cuándo | Qué agrega |
|---|---|---|
| `none` | Sin datos sensibles, credenciales, entradas no confiables ni otros usuarios | El motivo, en `workspace.json` |
| `baseline` | Se cumple cualquiera de esas condiciones | Un documento de diseño seguro |
| `elevated` | Datos personales expuestos, uso regulado o financiero, o un LLM que puede actuar | Diseño seguro, modelo de amenazas y una política que el script comprueba |

## Qué es automático

| | En Claude Code | Sin Claude Code |
|---|---|---|
| Aprobar | Respondes `approve` en el chat y un hook lo registra | Ejecutas `python workspace.py approve` en tu terminal |
| Que el modelo no apruebe por ti | Los hooks bloquean que ejecute `approve` | Regla escrita |
| Archivos protegidos (aprobaciones, informes, script, salida) y etapas sin abrir | Los hooks bloquean los cambios | Regla escrita |
| Recordar actualizar documentos y el registro de sesiones | Los hooks se lo recuerdan al modelo | Regla escrita |
| Comprobar fuentes, decisiones y pruebas | El script, al ejecutar sus comandos | El script, igual |
| Publicar | Vista previa; confirmas con `publicar` | Vista previa; confirmas con `approve` en tu terminal |

## Estructura del proyecto

```
<proyecto>/
├── .claude/settings.json     solo Claude Code: mantiene las sesiones en segundo plano en esta carpeta
├── AGENTS.md, CLAUDE.md      identidad y cómo retomar (CLAUDE.md, solo Claude Code)
├── context.md                fase actual, decisiones vigentes, próximos pasos
├── workspace.json            pruebas, nivel de seguridad, disparadores, destino de publicación
├── workspace.py              el script de comprobación
└── stages/
    ├── 00_idea/              entendimiento común, se aprueba primero
    ├── 10_context/           registro de sesiones, decisiones, planes, pendientes, material original
    ├── 20_build/             investigación, laboratorio, validación
    ├── 30_output/            última versión aprobada que funciona
    └── 90_archive/           versiones aprobadas anteriores
```

Cada proyecto recibe su propia copia de `workspace.py`, así que las comprobaciones no dependen del skill una vez creado el proyecto. Solo lo necesitas para agregar documentos opcionales.

La especificación completa está en [`SKILL.md`](SKILL.md). Las guías están en `references/`: [niveles de seguridad](references/security.md), [traer un proyecto existente](references/adopt.md) y [prueba de arranque en frío](references/cold-start.md). Todo eso está en inglés.

## Límites

- El script demuestra que una cita existe, no que respalde la afirmación. De eso se encarga tu aprobación. El sentido también puede depender de un texto más lejano que el que muestra `request`.
- El tamaño que muestra `status` es una estimación. Avisa por encima de 8000 tokens, pero no bloquea nada.
- En los contratos de las etapas se comprueban el formato y la aprobación, no las fuentes.
- `publish` se ha probado con repositorios Git locales, todavía no con GitHub. Haz la primera prueba con un repositorio privado.
- Antes de publicar se buscan secretos, pero solo con formatos de clave comunes. El script tampoco puede saber si un repositorio es público o privado.
- El registro de aprobaciones protege contra errores del modelo, no contra una falsificación deliberada.
- Trabaja con una sola sesión a la vez en cada proyecto. Claude Code puede darle a cada sesión en segundo plano su propia copia (un worktree), y el contexto nuevo se quedaría ahí. Los proyectos nuevos lo desactivan, así que dos sesiones simultáneas podrían pisarse los cambios. Claude Code lee ese ajuste de la carpeta donde abres la sesión: si trabajas en segundo plano, ábrela dentro del proyecto o agrega el ajuste a la carpeta superior.
- Un modelo puede no declarar una decisión, y el revisor puede no verla. El script comprueba que los campos existan, no que el motivo sea cierto ni quién decidió de verdad.
- No se ha probado con ninguna otra herramienta que Claude Code. Sin sus hooks, solo una regla escrita impide que un modelo con una terminal interactiva ejecute `approve`.
- Los hooks reconocen los comandos de terminal por su texto. Uno poco común puede pasar sin que lo detecten. Ahora hay menos falsas alarmas (guardar un documento que menciona el comando de aprobar, o un script de Python que lee un archivo protegido y escribe en otra ruta literal, ya no se bloquean), pero ante la duda siguen bloqueando. Tampoco ven todo lo que hace por dentro un script que el modelo ejecuta.
- La guía para traer un proyecto se ensayó con uno pequeño, hasta antes de las aprobaciones. Todavía no se ha usado de principio a fin.

## Pruebas

```
python -m pip install pytest
python -m pytest scripts/test_workspace.py
```

## Créditos

La idea central, usar la estructura de carpetas para darles contexto a los agentes, con etapas numeradas y contratos en Markdown, viene de:

> Jake Van Clief y David McDermott. *Interpretable Context Methodology: Folder Structure as Agentic Architecture*. 2026. [arXiv:2603.16021](https://arxiv.org/abs/2603.16021). Publicado con licencia [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

Este skill es una adaptación independiente para proyectos de software. La comprobación de fuentes, el registro de aprobaciones, los hooks, los niveles de seguridad y la publicación en un repositorio aparte son agregados propios, y los autores no lo han revisado ni avalado.

La prueba de arranque en frío y el aviso sobre 8000 tokens vienen de [icm-architect](https://github.com/RinDig/icm-architect), el skill de Jake Van Clief para aplicar esa metodología.

## Licencia

[MIT](LICENSE). El paper tiene su propia licencia, indicada arriba.
