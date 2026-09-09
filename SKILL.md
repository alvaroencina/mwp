---
name: mwp
description: Arma el scaffolding de contexto por capas para un proyecto nuevo (Workspace Context Framework — 5 capas, etapas research/lab/validation con gate de validación). Úsalo cuando el usuario invoque /mwp <nombre-proyecto> [descripción breve], o pida explícitamente "arma el mwp para X" / "scaffoldea un proyecto nuevo con contexto".
---

# MWP — Workspace Context Framework

Crea, para un proyecto nuevo, una estructura de contexto persistente de 5 capas (identidad → routing → contexto de etapa → material de referencia → artefactos de trabajo) con un pipeline de etapas explícito (research → lab → validation → output), en vez de depender solo del historial de chat. Estructura fija — no condicional — documentada en detalle en `references/framework.md` (léelo antes de scaffoldear si necesitas el árbol completo o los contratos textuales).

Principio central: el filesystem es el estado, con contratos explícitos de input/proceso/output en cada `context.md`, y un gate de validación obligatorio antes de que cualquier artefacto llegue a `30_output/`.

## Regla de revisión operativa

Al invocarse, recorre carpeta por carpeta en modo peer-review con el usuario hasta llegar a un entendimiento acordado del intent del proyecto y del contenido de cada archivo, **especialmente** los contratos iniciales de `00_meta/` (son la constitución del proyecto — reglas inmutables, read-only para el LLM una vez cerradas). No generes contenido de `00_meta/` sin validarlo con el usuario primero.

## Pasos al invocarse

### 1. Resolver nombre y descripción

- `$1` = nombre del proyecto (requerido). Si falta, pregúntalo.
- `$2...` = descripción breve (opcional). Si falta, pregunta en una línea de qué trata el proyecto — la necesitas para redactar `product_requirement.md` y `system_architecture.md` en el paso 4.

### 2. Resolver directorio destino

- Si ya estás dentro de una carpeta que corresponde al proyecto (existe, coincide con el nombre, está vacía o casi vacía), scaffoldea ahí mismo como `workspace/` implícito (la carpeta del proyecto ES `workspace/`).
- Si no, crea una carpeta nueva con el nombre en kebab-case en el directorio actual.
- Si el directorio destino ya tiene archivos que el scaffold pisaría (`instructions.md`, `context.md`, `stages/`), avisa y pide confirmación antes de sobrescribir. Nunca sobrescribas silenciosamente.

### 3. Crear estructura completa

La estructura es **fija**, no condicional — se crea siempre completa, sin importar tamaño o tipo de proyecto:

```
<proyecto>/                  (= workspace/)
├── instructions.md
├── context.md
└── stages/
    ├── 00_meta/
    │   ├── context.md
    │   ├── product_requirement.md
    │   ├── system_architecture.md
    │   ├── domain_dictionary.md
    │   └── coding_standards.md
    ├── 10_context/
    │   ├── context.md
    │   ├── session_log.md
    │   ├── todo.md
    │   └── raw_inputs/
    ├── 20_stages/
    │   ├── context.md
    │   ├── 21_research/
    │   │   ├── context.md
    │   │   ├── references/
    │   │   └── outputs/
    │   ├── 22_lab/
    │   │   ├── context.md
    │   │   ├── prompt_testing.md
    │   │   └── refactoring_notes.md
    │   └── 23_validation/
    │       ├── context.md
    │       ├── validation_rules.md
    │       ├── validation_report.json
    │       ├── references/
    │       │   ├── tests/
    │       │   └── contracts/
    │       ├── failed_artifacts/
    │       └── passed_artifacts/
    ├── 30_output/
    │   ├── context.md
    │   ├── src/
    │   ├── dist/
    │   ├── documentation.md
    │   └── pull_request_template.md
    └── 90_archive/
        ├── v0.1_legacy/
        └── old_session_logs/
```

### 4. Redactar `instructions.md` (raíz)

Responde **"¿dónde estoy?"**: persona, comandos del sistema, mapa de routing del workspace. Objetivo ~800 tokens, siempre cargado. Plantilla:

```markdown
# <Nombre del proyecto> — Instructions

## Persona
<rol que asume el LLM en este proyecto>

## Comandos del sistema
<comandos relevantes: build, test, lint, run — lo mínimo operativo>

## Mapa de routing
- `stages/00_meta/` — constitución del proyecto (read-only)
- `stages/10_context/` — memoria de sesión actual
- `stages/20_stages/` — pipeline: 21_research → 22_lab → 23_validation
- `stages/30_output/` — entregables aprobados
- `stages/90_archive/` — material histórico inactivo

Antes de trabajar, lee `context.md` para saber en qué fase está el proyecto.
```

### 5. Redactar `context.md` (raíz)

Responde **"¿a dónde voy?"**: traffic controller que resume el proyecto y la fase primaria actual. Plantilla:

```markdown
# <Nombre del proyecto> — Context

## Resumen
<1-3 frases: qué es este proyecto y por qué existe>

## Fase actual
<cuál de 21_research / 22_lab / 23_validation / 30_output está activa>

## Decisiones cerradas
<lista con fecha; cada una apunta al detalle en el context.md de la etapa correspondiente>
- YYYY-MM-DD: <decisión> — detalle en `stages/<etapa>/context.md`

## Próximos pasos
<qué sigue>
```

### 6. Redactar `00_meta/` (constitución — validar con el usuario antes de cerrar)

- `context.md`: contrato — cómo esta etapa informa a todas las demás (inputs: ninguno, es la fuente; process: definición; outputs: leído por todas las demás etapas).
- `product_requirement.md`: fuente de verdad de features, personas de usuario y alcance del proyecto.
- `system_architecture.md`: stack técnico, diagramas de flujo de datos, límites del sistema.
- `domain_dictionary.md`: glosario de términos de negocio para consistencia de nombres.
- `coding_standards.md`: reglas de manejo de errores, linting, convenciones de nombres, estructura de archivos.

Redacta un primer borrador de estos 5 archivos según la descripción del proyecto (paso 1) y revísalos con el usuario uno por uno antes de darlos por cerrados — son reglas inmutables una vez aceptadas.

### 7. Crear `10_context/`, `20_stages/` y `30_output/`

- `10_context/context.md`: contrato de gestión de estado de sesión. `session_log.md` y `todo.md` se crean vacíos con un encabezado. `raw_inputs/` vacía.
- `20_stages/context.md`: contrato de routing entre research, lab y validation.
- `20_stages/21_research/context.md`: contrato de la etapa de investigación (inputs desde `references/`, outputs hacia `outputs/`).
- `20_stages/22_lab/context.md`: contrato de la etapa de experimentación (código exploratorio, no de producción).
- `20_stages/23_validation/context.md`: contrato del gate de calidad. Crea también `validation_rules.md` con un placeholder de reglas a definir con el usuario, y deja explícitas las 4 reglas de enforcement:
  1. Ningún artefacto pasa a `30_output/` sin un `validation_report.json` en passing.
  2. Los artefactos que fallan se corrigen en etapas previas y se revalidan.
  3. Los hallazgos de validación deben incluir la razón exacta a nivel de archivo.
  4. Los tests y validaciones de contrato deben ser siempre determinísticos.
- `30_output/context.md`: contrato de empaquetado y handoff — solo artefactos validados y aprobados.

### 8. Crear `90_archive/`

Vacía al inicio (`v0.1_legacy/`, `old_session_logs/`), sin contenido — es destino, no origen.

### 9. Confirmar al usuario

Reporta el árbol completo creado y en qué fase (`21_research` por defecto, salvo que el usuario indique otra) queda `context.md` raíz. Si algún archivo de `00_meta/` quedó sin cerrar por falta de información, dilo explícitamente en vez de inventar contenido.

## Actualización durante el trabajo

- Al cerrar una decisión: agregar entrada fechada en `context.md` raíz (resultado) y en el `context.md` de la etapa correspondiente (razonamiento, alternativas descartadas) — nunca reescribir el archivo entero.
- Al mover un artefacto de `22_lab/` a `23_validation/`: correr las reglas de `validation_rules.md`, escribir `validation_report.json`, y mover a `passed_artifacts/` o `failed_artifacts/` según resultado.
- Solo lo que está en `passed_artifacts/` es candidato a promoverse a `30_output/`.
