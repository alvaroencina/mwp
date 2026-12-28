# workspace

[Español](README.md) · [English](README.en.md) · **Français**

> Traduction du [README en espagnol](README.md), qui fait foi en cas de différence.

Un skill [Claude Code](https://claude.com/claude-code) pour organiser vos projets en espaces de travail. Les dossiers conservent le contexte partagé : n'importe quel modèle, dans n'importe quelle session, peut reprendre là où le précédent s'est arrêté et garder la même direction.

- **L'idée d'abord.** Vous et le modèle écrivez ce que vous allez construire, et vous l'approuvez, avant de commencer la recherche ou le code.
- **Des contrats avec leurs sources.** Chaque énoncé des documents de l'idée doit avoir une source : une citation exacte de vos documents, ou vous-même. Un script le vérifie ; aucun modèle ne participe au verdict.
- **Des approbations qui viennent de vous.** Répondez `approuvé` ou `approve`, et un hook enregistre l'approbation à partir de votre propre message, liée à cette version exacte. Toute modification ultérieure l'annule.
- **Des documents à jour.** Les hooks rappellent au modèle de proposer une mise à jour quand votre demande, ou un fichier modifié, touche à la portée, à l'architecture ou à la sécurité.
- **Une sécurité adaptée au projet.** Six questions déterminent si le projet peut se passer de document de sécurité, s'il lui en faut un court, ou s'il lui faut un modèle de menaces et une politique.

Il s'appuie sur la Méthodologie de contexte interprétable (Interpretable Context Methodology) de Jake Van Clief et David McDermott. Le classique système de fichiers et de dossiers. En gros, des fichiers et des dossiers qui guident le modèle et le tiennent à jour, avec quelques améliorations que j'y ai apportées à partir de mon travail avec le modèle. Voir les [crédits](#crédits).

## Pourquoi

Les longs projets menés avec un assistant IA échouent souvent de la même façon : une nouvelle session oublie ce qui a été décidé, le document d'architecture décrit un projet qui n'existe plus, et le modèle comble un vide avec quelque chose de plausible que personne n'a demandé. Ce skill conserve les décisions dans des fichiers, vérifie d'où vient chacune d'elles et vous consulte avant de les modifier.

Il est conçu pour les projets qui durent plus d'une session. Pour une tâche ponctuelle, c'est plus de structure qu'il n'en faut.

Jusqu'à présent, je l'ai utilisé pour concevoir des workflows d'agents et pour créer de petits jeux et des applications à usage personnel.

## Fonctionnement

```mermaid
flowchart LR
    idea["00_idea<br/>compréhension commune"] -->|vous approuvez| research["21_research<br/>recherche"]
    research --> lab["22_lab<br/>un dossier par fonctionnalité"]
    lab --> validation["23_validation<br/>contrats et tests"]
    validation -->|échec| lab
    validation -->|tout passe,<br/>vous approuvez| output["30_output<br/>version approuvée"]
    output -->|version précédente| archive["90_archive<br/>archives"]
```

Chaque énoncé des documents de l'idée a un identifiant et une source :

```
- [REQ-004] Les rapports sont exportés en CSV
  - source: stages/10_context/raw_inputs/brief.md "les exportations doivent être en CSV"
- [REQ-005] Les rapports sont générés chaque semaine
  - source: user
```

Si la citation ne figure pas mot pour mot dans ce fichier, la vérification échoue. Les énoncés marqués `source: user` sont présentés à part avant votre approbation, pour que vous puissiez confirmer que vous les avez vraiment dits. Une exigence déduite n'a pas de source : le modèle doit donc en trouver une ou vous poser la question.

## Prérequis

- Python 3, avec la bibliothèque standard uniquement. Testé avec Python 3.14 sous Windows 11.
- Claude Code, pour le skill et ses hooks. Dans d'autres outils, les vérifications fonctionnent depuis le terminal, mais les hooks ne s'exécutent pas.

## Installation

### 1. Clonez-le dans votre dossier de skills

```
git clone https://github.com/alvaroencina/workspace.git ~/.claude/skills/workspace
```

### 2. Enregistrez les hooks

Sans eux, l'approbation par réponse, les blocages et les rappels ne fonctionnent pas.

Ajoutez ces entrées dans `hooks`, dans `~/.claude/settings.json`. Si un événement a déjà des entrées, ajoutez celle-ci à sa liste au lieu de les remplacer. Modifiez les deux chemins aux quatre endroits :

- `/path/to/python3` : le chemin complet de votre Python. Sous Windows, écrivez-le sous la forme `C:\\Path\\to\\python.exe`. Évitez `python` seul, qui peut ouvrir le Microsoft Store.
- `/path/to/.claude` : le chemin complet de votre dossier `.claude`.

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

Les hooks sont globaux pour fonctionner aussi quand une session démarre dans un dossier parent. En dehors des projets workspace, ils n'ont presque rien à faire, mais chacun ajoute environ 0,15 seconde par appel.

## Utilisation

Dans Claude Code :

```
/workspace mon-projet Une courte description
```

1. **Construisez l'idée.** Le modèle pose une question à la fois et remplit `stages/00_idea/`.
2. **Approuvez-la.** Répondez `approuvé` ou `approve` quand un document est prêt. « Ça me va » ne compte pas. Les étapes de recherche, de laboratoire, de validation et de sortie s'ouvrent une fois que tous les documents de l'idée sont approuvés.
3. **Faites la recherche, puis construisez.** Chaque fonctionnalité a son propre dossier dans le laboratoire.
4. **Validez et publiez.** Le script vérifie les contrats, la politique, les données et les tests. Si tout passe, votre `approuvé` autorise cette version exacte. Sa publication archive la précédente.

Pour reprendre plus tard, ouvrez une session dans le projet. Le modèle reçoit un court résumé avec la phase, les questions ouvertes et la prochaine étape.

### Niveaux de sécurité

Vous choisissez le niveau avec le modèle pendant la construction de l'idée, et vous l'approuvez comme toute autre décision.

| Niveau | Quand | Ce qu'il ajoute |
|---|---|---|
| `none` | Pas de données sensibles, d'identifiants, d'entrées non fiables ni d'autres utilisateurs | La raison, dans `workspace.json` |
| `baseline` | Au moins une de ces conditions s'applique | Un document de conception sécurisée |
| `elevated` | Données personnelles exposées, usage réglementé ou financier, ou un LLM capable d'agir | Conception sécurisée, modèle de menaces et une politique que le script vérifie |

## Structure du projet

```
<projet>/
├── AGENTS.md, CLAUDE.md      identité et comment reprendre
├── context.md                phase actuelle, décisions, prochaines étapes
├── workspace.json            tests, niveau de sécurité, déclencheurs
├── workspace.py              le script de vérification
└── stages/
    ├── 00_idea/              compréhension commune, approuvée en premier
    ├── 10_context/           journal des sessions, tâches, documents d'origine
    ├── 20_stages/            recherche, laboratoire, validation
    ├── 30_output/            dernière version approuvée qui fonctionne
    └── 90_archive/           versions approuvées précédentes
```

Chaque projet reçoit sa propre copie de `workspace.py` : une fois le projet créé, les vérifications ne dépendent plus du skill. Seul l'ajout de documents facultatifs en a besoin. En dehors de Claude Code, exécutez `python workspace.py status` pour voir où en est le projet et `python workspace.py approve` pour approuver depuis un terminal.

La spécification complète se trouve dans [`SKILL.md`](SKILL.md) et les niveaux de sécurité dans [`references/security.md`](references/security.md), tous deux en anglais.

## Limites

- Le script prouve qu'une citation existe, pas qu'elle appuie l'énoncé. C'est le rôle de votre approbation.
- Pour les contrats des étapes, le format et l'approbation sont vérifiés, mais pas les sources.
- Le registre des approbations protège contre les erreurs du modèle, pas contre une falsification délibérée.
- Les hooks reconnaissent les commandes du terminal d'après leur texte. Une commande inhabituelle peut leur échapper, et une commande inoffensive qui mentionne une commande bloquée peut être arrêtée.

## Mettre à jour ou désinstaller

- **Mettre à jour :** exécutez `git pull` dans `~/.claude/skills/workspace`. Les projets existants gardent la copie de `workspace.py` avec laquelle ils ont été créés.
- **Désinstaller :** retirez les quatre entrées de hooks de `settings.json`, puis supprimez `~/.claude/skills/workspace` et `~/.claude/mwp-state`. Vos projets ne sont pas touchés.

## Tests

```
python -m pip install pytest
python -m pytest scripts/test_workspace.py
```

## Crédits

L'idée centrale, utiliser la structure des dossiers pour donner leur contexte aux agents, avec des étapes numérotées et des contrats en Markdown, vient de :

> Jake Van Clief et David McDermott. *Interpretable Context Methodology: Folder Structure as Agentic Architecture*. 2026. [arXiv:2603.16021](https://arxiv.org/abs/2603.16021). Publié sous licence [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

Ce skill est une adaptation indépendante pour les projets logiciels. La vérification des sources, l'enregistrement des approbations, les hooks et les niveaux de sécurité sont des ajouts, et les auteurs ne l'ont ni révisé ni approuvé.

## Licence

[MIT](LICENSE). L'article a sa propre licence, indiquée ci-dessus.
