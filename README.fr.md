# workspace

[Español](README.md) · [English](README.en.md) · **Français**

> Traduction du [README en espagnol](README.md), qui fait foi en cas de différence.

Des espaces de travail pour les projets menés avec des modèles d'IA. Les dossiers conservent le contexte partagé : n'importe quel modèle, dans n'importe quelle session, peut reprendre là où le précédent s'est arrêté et garder la même direction. Il s'installe comme un skill [Claude Code](https://claude.com/claude-code), qui ajoute des protections automatiques ; sans lui, restent le script et les règles écrites.

- **L'idée d'abord.** Vous et le modèle écrivez ce que vous allez construire, et vous l'approuvez, avant de commencer la recherche ou le code.
- **Des contrats avec leurs sources.** Chaque énoncé des documents de l'idée doit avoir une source : une citation exacte de vos documents, ou vous-même. Un script le vérifie ; aucun modèle ne participe au verdict.
- **Des approbations qui viennent de vous.** Dans Claude Code, répondez `approuvé` ou `approve`, et un hook enregistre l'approbation à partir de votre propre message, liée à cette version exacte. Toute modification ultérieure l'annule.
- **Des décisions signées.** On note qui a décidé quoi et pourquoi, et avant d'approuver vous voyez ce que le modèle a décidé sans vous consulter.
- **Des documents à jour.** Dans Claude Code, les hooks rappellent au modèle de proposer une mise à jour quand votre demande, ou un fichier modifié, touche à la portée, à l'architecture ou à la sécurité.
- **Le travail est privé ; le produit se partage.** L'espace de travail va dans un dépôt privé. `publish` n'envoie que les versions approuvées vers un autre dépôt, qui a son propre historique.
- **Une sécurité adaptée au projet.** Six questions déterminent si le projet peut se passer de document de sécurité, s'il lui en faut un court, ou s'il lui faut un modèle de menaces et une politique.
- **L'un planifie et relit, l'autre construit.** Le planificateur définit chaque bloc de travail par écrit, le constructeur le construit à partir de ce plan, puis le planificateur vérifie le résultat avant de demander votre approbation. Vous choisissez les modèles, et un seul peut tenir les deux rôles ; dans Claude Code, par exemple, Opus planifie et un sous-agent Sonnet construit. Le modèle le plus cher sert là où il est le plus utile.
- **Tout garder, charger peu.** Rien n'est supprimé de l'historique, mais chaque session ne lit que ce qui est actuel et en attente. Elle remonte plus loin quand vous ou la tâche en avez besoin. `status` estime combien de tokens il faut pour reprendre.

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
    output -->|publish,<br/>vous confirmez| public["dépôt public<br/>le produit seul"]
```

Chaque énoncé des documents de l'idée a un identifiant et une source :

```
- [REQ-004] Les rapports sont exportés en CSV
  - source: stages/10_context/raw_inputs/brief.md "les exportations doivent être en CSV"
- [REQ-005] Les rapports sont générés chaque semaine
  - source: user
```

Si la citation ne figure pas mot pour mot dans ce fichier, la vérification échoue. Les énoncés marqués `source: user` sont présentés à part avant votre approbation, pour que vous puissiez confirmer que vous les avez vraiment dits. Une exigence déduite n'a pas de source : le modèle doit donc en trouver une ou vous poser la question.

Au moment de demander votre approbation, `request` montre la phrase complète autour de chaque citation, avec son titre et l'introduction de sa liste. Vous voyez ainsi si l'original disait « jamais », ou s'il était classé hors de la portée. Pour un document déjà approuvé, il ne montre que ce qui est nouveau, modifié ou supprimé ; `--full` montre tout.

Chaque étape a un court contrat qui indique quoi lire, quoi ne pas charger et comment vérifier le résultat. Chaque bloc de travail part d'un plan avec les fichiers exacts, ce qui est exclu et les vérifications qui prouvent qu'il est terminé.

### Journal des décisions

Ce qui change la portée, la conception ou le comportement, ou coûte cher à annuler, est noté dans `stages/10_context/decisions.md` :

```
- [DEC-014] 2026-12-30: les batteries sont enregistrées dans un fichier à part
  - by: Sonnet, not asked
  - why: le fichier principal était déjà trop long
  - rejected: les laisser dans le fichier principal
  - affects: REQ-087
```

`by` vaut `user` (vous l'avez défini), `<modèle>, asked` (le modèle l'a proposé et vous avez accepté) ou `<modèle>, not asked` (il a décidé seul). `validate` vous montre les décisions `not asked` en attente, avec leur raison, et votre `approve` les accepte avec la version. Il montre aussi, pour que vous les confirmiez, celles qui vous sont attribuées (`user` ou `asked`) sans citation de votre part. Si vous voulez en changer une, n'approuvez pas encore. Les anciennes lignes sans identifiant restent valides.

### Voir ce qu'un changement touche

Avant de modifier une exigence, `python workspace.py impact REQ-004` montre où elle est définie et ce qui la cite : autres exigences, décisions, plans, recherche et messages d'origine. La commande ne fait que lire. Elle ne regarde pas le code, ne détecte pas les intervalles comme « REQ-001 to REQ-004 », et les plans sans ligne `Covers:` peuvent manquer dans le résultat.

## Prérequis

- Python 3, avec la bibliothèque standard uniquement. Testé avec Python 3.14 sous Windows 11, pas encore sous macOS ni Linux.
- Sous Windows, Git Bash, fourni avec [Git for Windows](https://git-scm.com/downloads/win). Les hooks en ont besoin.
- Git, uniquement pour `publish`.
- Claude Code, pour le skill et ses hooks. Sans lui, le script fonctionne depuis le terminal, mais il n'y a pas de hooks. Aucun autre outil n'a été testé.

## Installation

Pour Claude Code :

```
git clone https://github.com/alvaroencina/workspace.git ~/.claude/skills/workspace
```

Ouvrez une nouvelle session Claude Code, et c'est tout. Le dossier est aussi un plugin : les hooks s'activent donc tout seuls, sans modifier `settings.json`. Pour le vérifier, exécutez `claude plugin details workspace@skills-dir`, qui doit afficher quatre hooks.

Si vous aviez enregistré les hooks à la main dans une version antérieure, retirez ces quatre entrées de `~/.claude/settings.json`. Sinon, chacun s'exécutera deux fois.

Les hooks sont globaux pour fonctionner aussi quand une session démarre dans un dossier parent. En dehors des projets workspace, ils n'ont presque rien à faire, mais sous Windows chacun ajoute environ 0,3 seconde par appel.

### Mettre à jour

```
git -C ~/.claude/skills/workspace pull
```

Vos projets existants gardent leur copie de `workspace.py` et leur `AGENTS.md`. Pour utiliser les nouvelles commandes, comme `impact`, copiez vous-même le script depuis `scripts/workspace.py` ; les approbations restent valides et les anciennes décisions ne demandent aucun changement.

Depuis la version 2.8, les anciens noms ne sont plus reconnus : `mwp.json`, `mwp.py`, `.mwp-delete` et `stages/20_stages/`. Avant la mise à jour, remplacez-les par `workspace.json`, `workspace.py`, `.workspace-delete` et `stages/20_build/`, et corrigez les chemins qui les mentionnent. Les documents dont le nom, le chemin ou le texte change doivent être approuvés de nouveau. La version 2.7 lit encore les deux séries de noms.

## Utilisation

Dans Claude Code :

```
/workspace mon-projet Une courte description
```

1. **Construisez l'idée.** Le modèle pose une question à la fois et remplit `stages/00_idea/`.
2. **Approuvez-la.** Répondez `approuvé` ou `approve` quand un document est prêt. « Ça me va » ne compte pas. Les étapes de recherche, de laboratoire, de validation et de sortie s'ouvrent une fois que tous les documents de l'idée sont approuvés.
3. **Faites la recherche, puis construisez.** Chaque fonctionnalité a son propre dossier dans le laboratoire. Chaque bloc de travail part d'un plan écrit par le planificateur, et le constructeur le construit.
4. **Validez et installez.** Le script vérifie les contrats, les décisions, la politique, les données et les tests. Si tout passe, votre `approuvé` autorise cette version exacte et accepte les décisions qu'il vous montre. Son installation dans `30_output/` archive la précédente.
5. **Publiez, si vous le souhaitez.** Voir la section suivante.

Pour reprendre plus tard, ouvrez une session dans le projet. Le modèle reçoit un court résumé avec la phase, les questions ouvertes et la prochaine étape.

Les documents de l'idée grandissent, et les sources y prennent beaucoup de place. Le modèle reprend donc avec `workspace.py idea`, qui les affiche sans leurs sources, et n'ouvre le document complet que pour le modifier ou vérifier un point. Les décisions notées sont conservées avec leur date dans `decisions.md`, qui n'est pas lu au départ.

### Depuis un terminal

Le script fonctionne aussi sans Claude Code. Clonez le dépôt où vous voulez et créez le projet (sous Windows, utilisez `py` au lieu de `python`) :

```
python workspace/scripts/workspace.py init mon-projet --name "Mon projet"
```

Demandez à votre modèle de lire `AGENTS.md` dans le projet et `SKILL.md` dans le dépôt, puis construisez l'idée ensemble. Depuis le dossier du projet, les commandes sont les mêmes, et pour approuver vous exécutez :

```
python workspace.py approve
```

### Intégrer un projet existant

Demandez-le avec vos mots : « intègre `mon-dossier` dans un workspace ». Le modèle dresse un inventaire, propose un plan de ce qui va dans chaque étape et attend votre approbation. Il copie ensuite le matériel et compare chaque copie avec son original, qui n'est jamais modifié. Ce qui fonctionne déjà devient la première version approuvée. Les identifiants, les données personnelles et celles que le programme génère restent où ils sont.

### Vérifier que le travail peut être repris

Demandez « fais le test de démarrage à froid ». Un agent sans mémoire lit uniquement les fichiers du projet et dit ce qu'est le projet, dans quelle phase il se trouve, quelle est la prochaine étape et comment vérifier qu'elle est terminée. S'il doit deviner, on corrige le fichier en cause. Faites ce test après avoir intégré un projet ou après un grand changement, pas à chaque session.

### Où ranger vos projets

Placez-les côte à côte dans un dossier commun, chacun avec son propre dépôt :

| Sur votre ordinateur | Sur GitHub | Visibilité |
|---|---|---|
| `workspaces/mon-projet/` | `mon-projet-workspace` | Privé |
| Son `stages/30_output/`, avec `publish` | `mon-projet` | Public, seulement si vous le voulez |

Le dossier `workspaces/` n'est pas un dépôt. Des projets qui en partageraient un partageraient aussi les branches et les changements prêts à être validés, et le travail de l'un pourrait finir dans le commit de l'autre.

Vous pouvez ouvrir la session dans le projet ou dans un dossier parent. Les hooks déterminent à quel projet appartient chaque chemin. Si vous utilisez un dossier parent, le skill vous propose d'y ajouter deux éléments : une note dans `CLAUDE.md` qui indique où se trouvent les projets, et le réglage qui évite les worktrees.

### Publier sans montrer l'espace de travail

L'espace de travail contient la recherche, les brouillons, les anciennes versions et vos propres notes. Si vous le mettez sur GitHub, utilisez un dépôt privé. Pour partager le produit, créez un autre dépôt, vide, et indiquez-le dans `workspace.json` :

```json
"publish": { "repository": "https://github.com/votre-compte/votre-produit", "branch": "main" }
```

Ce fichier est un contrat : vous approuvez donc la destination comme toute autre décision. Demandez ensuite « publie la v1.0 ». Vous voyez d'abord ce qui va sortir, sans que rien ne soit envoyé :

```
Version:     v1.0
Destination: https://github.com/votre-compte/votre-produit (main)
Author:      votre-compte <votre-compte@users.noreply.github.com>, visible in the commit
3 added, 0 changed, 0 removed
  added    README.md
  added    index.html
  added    src/app.js
Warning: there is no LICENSE at the top of the output
```

Quand vous répondez `publier`, un seul commit est envoyé, avec le tag `v1.0`. Si quelque chose a changé depuis l'aperçu, vous en voyez un nouveau et rien n'est publié. Répondre `approve` dans la conversation ne publie jamais rien. Sans les hooks, `python workspace.py approve` vous interroge dans votre terminal sur chaque élément en attente, publication comprise ; on relance ensuite `publish`.

Si plusieurs projets attendent une réponse dans la même session, nommez le dossier : `approve mon-projet` ou `publier mon-projet`.

Le script n'envoie que ce que `promote` a installé, et refuse si la destination est le dépôt de l'espace de travail lui-même. Le README et la licence du produit passent par le laboratoire et votre approbation, comme tout autre fichier.

### Niveaux de sécurité

Vous choisissez le niveau avec le modèle pendant la construction de l'idée, et vous l'approuvez comme toute autre décision.

| Niveau | Quand | Ce qu'il ajoute |
|---|---|---|
| `none` | Pas de données sensibles, d'identifiants, d'entrées non fiables ni d'autres utilisateurs | La raison, dans `workspace.json` |
| `baseline` | Au moins une de ces conditions s'applique | Un document de conception sécurisée |
| `elevated` | Données personnelles exposées, usage réglementé ou financier, ou un LLM capable d'agir | Conception sécurisée, modèle de menaces et une politique que le script vérifie |

## Ce qui est automatique

| | Dans Claude Code | Sans Claude Code |
|---|---|---|
| Approuver | Vous répondez `approve` dans la conversation et un hook l'enregistre | Vous exécutez `python workspace.py approve` dans votre terminal |
| Le modèle n'approuve pas à votre place | Les hooks l'empêchent d'exécuter `approve` | Règle écrite |
| Fichiers protégés (approbations, rapports, script, sortie) et étapes non ouvertes | Les hooks bloquent les modifications | Règle écrite |
| Rappels de mettre à jour les documents et le journal des sessions | Les hooks le rappellent au modèle | Règle écrite |
| Vérifier les sources, les décisions et les tests | Le script, quand ses commandes sont exécutées | Le script, de même |
| Publier | Aperçu ; vous confirmez avec `publier` | Aperçu ; vous confirmez avec `approve` dans votre terminal |

## Structure du projet

```
<projet>/
├── .claude/settings.json     Claude Code seulement : garde les sessions en arrière-plan dans ce dossier
├── AGENTS.md, CLAUDE.md      identité et comment reprendre (CLAUDE.md : Claude Code seulement)
├── context.md                phase actuelle, décisions en vigueur, prochaines étapes
├── workspace.json            tests, niveau de sécurité, déclencheurs, destination de publication
├── workspace.py              le script de vérification
└── stages/
    ├── 00_idea/              compréhension commune, approuvée en premier
    ├── 10_context/           journal des sessions, décisions, plans, tâches, documents d'origine
    ├── 20_build/             recherche, laboratoire, validation
    ├── 30_output/            dernière version approuvée qui fonctionne
    └── 90_archive/           versions approuvées précédentes
```

Chaque projet reçoit sa propre copie de `workspace.py` : une fois le projet créé, les vérifications ne dépendent plus du skill. Seul l'ajout de documents facultatifs en a besoin.

La spécification complète se trouve dans [`SKILL.md`](SKILL.md). Les guides sont dans `references/` : [niveaux de sécurité](references/security.md), [intégrer un projet existant](references/adopt.md) et [test de démarrage à froid](references/cold-start.md). Tous ces documents sont en anglais.

## Limites

- Le script prouve qu'une citation existe, pas qu'elle appuie l'énoncé. C'est le rôle de votre approbation. Le sens peut aussi dépendre d'un texte plus éloigné que celui que montre `request`.
- La taille affichée par `status` est une estimation. Il avertit au-delà de 8 000 tokens, mais ne bloque rien.
- Pour les contrats des étapes, le format et l'approbation sont vérifiés, mais pas les sources.
- `publish` a été testé avec des dépôts Git locaux, pas encore avec GitHub. Faites le premier essai avec un dépôt privé.
- Avant de publier, le script cherche des secrets, mais seulement dans des formats de clé courants. Il ne peut pas non plus savoir si un dépôt est public ou privé.
- Le registre des approbations protège contre les erreurs du modèle, pas contre une falsification délibérée.
- Travaillez avec une seule session à la fois dans chaque projet. Claude Code peut donner à chaque session en arrière-plan sa propre copie (un worktree), et le nouveau contexte y resterait. Les nouveaux projets désactivent cela : deux sessions simultanées pourraient donc écraser leurs modifications. Claude Code lit ce réglage dans le dossier où vous ouvrez la session : pour travailler en arrière-plan, ouvrez-la dans le projet, ou ajoutez le réglage au dossier parent.
- Un modèle peut omettre de déclarer une décision, et le relecteur peut ne pas la voir. Le script vérifie que les champs existent, pas que la raison est vraie ni qui a réellement décidé.
- Aucun autre outil que Claude Code n'a été testé. Sans ses hooks, seule une règle écrite empêche un modèle disposant d'un terminal interactif d'exécuter `approve`.
- Les hooks reconnaissent les commandes du terminal d'après leur texte. Une commande inhabituelle peut leur échapper. Les fausses alertes sont moins nombreuses (enregistrer un document qui mentionne la commande d'approbation, ou un script Python qui lit un fichier protégé et écrit ailleurs vers un chemin littéral, n'est plus bloqué), mais dans le doute ils bloquent toujours. Ils ne voient pas non plus tout ce que fait un script que le modèle exécute.
- Le guide pour intégrer un projet a été essayé sur un petit projet, jusqu'aux approbations. Il n'a pas encore été utilisé du début à la fin.

## Tests

```
python -m pip install pytest
python -m pytest scripts/test_workspace.py
```

## Crédits

L'idée centrale, utiliser la structure des dossiers pour donner leur contexte aux agents, avec des étapes numérotées et des contrats en Markdown, vient de :

> Jake Van Clief et David McDermott. *Interpretable Context Methodology: Folder Structure as Agentic Architecture*. 2026. [arXiv:2603.16021](https://arxiv.org/abs/2603.16021). Publié sous licence [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

Ce skill est une adaptation indépendante pour les projets logiciels. La vérification des sources, l'enregistrement des approbations, les hooks, les niveaux de sécurité et la publication dans un dépôt séparé sont des ajouts, et les auteurs ne l'ont ni révisé ni approuvé.

Le test de démarrage à froid et l'avertissement à 8 000 tokens viennent de [icm-architect](https://github.com/RinDig/icm-architect), le skill de Jake Van Clief pour appliquer cette méthodologie.

## Licence

[MIT](LICENSE). L'article a sa propre licence, indiquée ci-dessus.
