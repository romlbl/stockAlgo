# Bot d’analyse boursière : architecture et plan de mise en place

Romain Lo Bello · 27 décembre 2026

## Principes

- **Python partout**, avec crible comme service séparé, non modifié.
- **Le code calcule, le LLM interprète.** Ratios, indicateurs, performances et règles de vente sont en Python. Le LLM lit les documents et argumente.
- **Déclenché par les événements.** Le LLM n’est appelé que s’il y a du nouveau.
- **Tout est tracé et daté** : chaque fait a une source et une date de publication, chaque prédiction est enregistrée et jamais réécrite.
- **Aucun ordre automatique.** Le bot signale dans l’interface, tu passes tes ordres toi-même. Aucune connexion à ton compte de courtage.

## Vue d’ensemble

```mermaid
flowchart TD
  C[crible] --> S[Sélection : liquidité, momentum]
  S --> W[Liste de surveillance]
  W --> I[Collecte de documents]
  I --> E[Extraction : LLM peu cher]
  E --> A[Analyse : LLM fort]
  M[Contexte monde et secteur] --> A
  B[Base de cas passés] --> A
  A --> D[Avocat du diable]
  D --> T[Score et timing en Python]
  T --> J[(Base de données)]
  J --> U[Interface]
  J --> V[Évaluation à 1, 3, 6 mois]
```

Deux processus tournent : le **worker** (planification et tâches) et l’**interface**. Ils communiquent uniquement par la base.

## Choix techniques

| Besoin | Choix | Pourquoi |
| --- | --- | --- |
| Environnement | uv, Python 3.12 | Même base que crible |
| Base | SQLite (mode WAL) + SQLAlchemy | Suffit pour un utilisateur, migrable vers PostgreSQL |
| Planification | APScheduler + table `tasks` | Reprise après une panne |
| HTTP | httpx, tenacity | Limites de débit et nouvelles tentatives |
| Calculs | pandas | Indicateurs et performances |
| Sorties LLM | Pydantic | Rejette les réponses mal formées |
| Interface | Streamlit | Tout en Python, rapide à construire |
| Déploiement | Docker Compose | crible, worker et interface ensemble |

## Démarrer à 0 €

Le budget de départ est nul, hors électricité.

| Poste | Solution gratuite |
| --- | --- |
| Crible et fondamentaux | crible |
| Documents et actualités | SEC EDGAR, GDELT |
| Extraction | Modèle local avec Ollama, si l’ordinateur le permet |
| Analyse et avocat du diable | [Niveau gratuit de l’API Gemini](https://ai.google.dev/gemini-api/docs/pricing), limité en requêtes et réservé à certains modèles |
| Exécution | Ton PC sous Linux, un passage par jour planifié par le worker |

- Commence avec 15 à 20 titres et au plus 5 analyses par jour.
- Filtre en Python avant d’appeler un LLM : doublons, type de document, sections utiles seulement.
- Ne réanalyse un titre que s’il y a du nouveau.
- Si le quota est atteint, la tâche attend le lendemain.
- Garde le fournisseur de LLM remplaçable dans `config.yaml` : les offres gratuites changent.
- Les limites réelles de ta clé s’affichent dans [AI Studio](https://aistudio.google.com/rate-limit). N’active pas la facturation pour rester gratuit.

## Docker : portable et effaçable

Tout tourne dans Docker Compose, et les données restent dans le dossier du projet.

```yaml
name: stockbot

services:
  crible-ingest:
    image: ghcr.io/maxgfr/crible:latest
    command: ["crible", "ingest", "--loop"]
    init: true
    volumes: ["./data/crible:/data"]
    restart: unless-stopped

  crible-api:
    image: ghcr.io/maxgfr/crible:latest
    volumes: ["./data/crible:/data"]
    restart: unless-stopped

  worker:
    build: .
    command: ["python", "-m", "stockbot.scheduler"]
    user: "1000:1000"
    env_file: .env
    volumes: ["./data/bot:/app/data"]
    restart: unless-stopped

  ui:
    build: .
    command: ["streamlit", "run", "src/stockbot/ui/app.py", "--server.address=0.0.0.0"]
    user: "1000:1000"
    ports: ["127.0.0.1:8501:8501"]
    volumes: ["./data/bot:/app/data"]
    restart: unless-stopped

  ollama:
    profiles: ["gpu"]
    image: ollama/ollama:latest
    volumes: ["ollama-models:/root/.ollama"]
    deploy:
      resources:
        reservations:
          devices:
            - driver: nvidia
              count: all
              capabilities: [gpu]
    restart: unless-stopped

volumes:
  ollama-models:
```

| Action | Commande |
| --- | --- |
| Préparer (une fois) | `mkdir -p data/crible data/bot` puis `docker compose run --rm crible-ingest crible bootstrap` |
| Lancer avec GPU | `docker compose --profile gpu up -d` |
| Lancer sans GPU | `docker compose up -d` |
| Déménager | `docker compose down`, copier le dossier avec `.env`, relancer sur l’autre machine |
| Tout supprimer | `docker compose --profile gpu down --volumes --rmi all --remove-orphans`, puis supprimer le dossier |

- **GPU** : le PC a besoin du pilote NVIDIA et du NVIDIA Container Toolkit. Sur une machine sans GPU, `config.yaml` envoie l’extraction vers l’API.
- **RTX 5060 (8 Go)** : vise un modèle de 7 à 8 milliards de paramètres quantifié en 4 bits, avec un contexte d’environ 8 000 tokens. Découpe les documents par section et choisis le modèle après un test sur 20 documents.
- **Traces restantes** : Docker, le pilote et le toolkit restent installés, ainsi que le cache de construction (`docker builder prune`, qui touche tous tes projets). Révoque aussi la clé API et supprime tes sauvegardes.

## Arborescence

```text
stockbot/
  pyproject.toml
  docker-compose.yml
  .env                  # clés, jamais commité
  config.yaml           # seuils, budget, marchés
  src/stockbot/
    db/                 # modèles, migrations
    screening/          # client crible, filtres
    sources/            # sec.py, company_site.py, news.py, prices.py, macro.py
    ingest/             # téléchargement, nettoyage, dédoublonnage
    llm/                # client, budget, prompts, schémas
    agents/             # extract.py, analyze.py, critic.py, context.py
    cases/              # événements passés, rendements anormaux
    signals/            # score, timing, règles de sortie
    portfolio/          # positions, performance
    evaluation/         # suivi des prédictions
    scheduler.py
    ui/                 # app.py et pages/
  tests/
```

## Base de données

| Table | Contenu |
| --- | --- |
| `companies` | Ticker, ISIN, CIK, secteur, pays |
| `screen_runs` | Résultats datés de chaque crible |
| `watchlist` | Titres suivis, date d’entrée et de sortie |
| `documents` | Source, URL, date de publication, empreinte, texte |
| `facts` | Fait extrait, document d’origine, citation |
| `contexts` | Fiches monde et secteur, versionnées |
| `events` | Événements passés et rendements à 1, 3, 6 mois |
| `analyses` | Thèse, risques, modèle et version du prompt |
| `predictions` | Probabilité, échéance, invalidation, résultat réel |
| `signals` | Opportunités et statut |
| `positions` | Achats et ventes saisis, frais, devise |
| `tasks`, `llm_calls` | File de travail, erreurs, coût de chaque appel |

## Les agents

1. **Extracteur** : transforme un document en faits datés, chacun avec une citation. Le code vérifie que la citation existe bien dans le document.
2. **Contexte** : met à jour chaque semaine une fiche monde (taux, devises, matières premières, géopolitique) et une par secteur.
3. **Analyste** : reçoit les faits, les changements depuis le rapport précédent, les scores crible, le contexte et les statistiques des cas similaires.
4. **Avocat du diable** : cherche à démolir la thèse et peut bloquer le signal.

Sortie attendue de l’analyste :

```json
{
  "ticker": "XXXX",
  "thesis": "…",
  "catalysts": [{"event": "…", "expected_date": "2027-02-15"}],
  "risks": ["…"],
  "evidence_fact_ids": [12, 48],
  "horizon_months": 3,
  "prob_beat_benchmark": 0.60,
  "invalidation": ["…"],
  "verdict": "watch"
}
```

Les documents téléchargés sont des données non fiables : le prompt doit interdire de suivre les instructions qu’ils contiennent, et les agents qui les lisent n’ont accès à aucune action.

## Collecte sur les sites des entreprises

Le bot suit l’espace investisseurs de chaque titre surveillé : communiqués, présentations de résultats, rapports annuels et transcriptions.

1. Trouver la page investisseurs à partir du site officiel, puis l’enregistrer dans `companies` après vérification.
2. Chaque jour, lire le flux RSS ou le sitemap s’il existe, sinon comparer les liens de la page.
3. Télécharger seulement les nouveautés, repérées par URL et empreinte.
4. Extraire le texte avec trafilatura (pages web) ou PyMuPDF (PDF).

- Respecter `robots.txt` et les conditions du site, avec peu de requêtes et espacées.
- N’ajouter un navigateur automatisé (Playwright) que pour les sites illisibles autrement, car il alourdit le conteneur.
- Signaler dans l’interface une page qui ne donne plus rien : les sites changent.
- Marquer ces documents comme communication de l’entreprise. L’analyste confronte leurs affirmations aux chiffres audités.

## Anticiper les grandes tendances

Un second moteur part d’un changement dans le monde et remonte vers les entreprises, quel que soit le domaine.

1. **Détecter** ce qui accélère : investissements annoncés par les grands groupes, mentions de pénurie ou de délais dans les résultats, hausse des prix d’un composant, lois et budgets publics, publications sur arXiv.
2. **Dérouler la chaîne** : de quoi cette tendance a-t-elle besoin, puis de quoi ce besoin dépend-il ? Exemple : IA → calcul et stockage → mémoire, réseau, refroidissement, électricité → transformateurs, cuivre.
3. **Repérer les goulets** : demande en hausse, offre lente à augmenter, peu de fournisseurs.
4. **Associer les entreprises**, avec la part de leur chiffre d’affaires réellement exposée.
5. **Vérifier ce qui est déjà dans le cours** : hausse récente, valorisation comparée à son historique, couverture médiatique.
6. **Suivre la thèse** : indicateurs qui la confirment ou l’invalident, avec une date de revue.

- Une table `themes` garde chaque chaîne, ses preuves, sa probabilité et son historique. Une page « Tendances » les affiche.
- Chaque maillon s’appuie sur un fait sourcé, sinon il est marqué comme hypothèse.
- Les titres ainsi trouvés rejoignent la surveillance même hors du classement crible, après les filtres de santé financière et de liquidité.
- Une passe par semaine suffit. Un thème dure souvent des années, donc chaque achat exige toujours un catalyseur entre 1 et 6 mois.
- Prudence : les gagnants connus sont choisis après coup, et beaucoup de tendances n’enrichissent pas les actionnaires. Enregistre aussi les thèses ratées.
- À construire après l’étape 10.

## Signaux d’achat et de sortie

Un signal d’achat exige une thèse validée par l’avocat du diable, un catalyseur identifié dans les 6 mois, et un timing favorable (tendance, volumes, pas de surchauffe).

Un avis de vente s’affiche dans l’interface dès qu’une condition est remplie :

- la thèse est invalidée par un nouveau fait ;
- le seuil de perte fixé à l’achat est atteint ;
- le catalyseur est passé ;
- l’horizon prévu (6 mois au plus) est atteint.

## Interface

| Page | Contenu |
| --- | --- |
| Tableau de bord | Nouveaux signaux d’achat et de vente, activité du bot, dernières tâches, erreurs, coût LLM du mois |
| Opportunités | Signaux classés, avec boutons suivre, rejeter, acheté |
| Fiche entreprise | Thèse, faits sourcés, documents, graphique, historique |
| Portefeuille | Positions, gain ou perte, distance au seuil, échéances |
| Performance | Prédictions contre réalité, comparaison avec l’indice et avec crible seul |
| Réglages | Seuils, filtres, budget, pause du bot |

## Étapes de A à Z

Avance d’une étape seulement quand son critère est rempli.

| Étape | À faire | Terminé quand |
| --- | --- | --- |
| 0. Cadrage | Fixer marchés (commencer par les USA), indice de référence, budget mensuel | `config.yaml` est rempli |
| 1. Socle | Dépôt, uv, configuration, logs, base, tests | La base se crée et les tests passent |
| 2. crible | `crible bootstrap`, lancer le service, écrire le client et les filtres | Une liste de 30 à 50 titres est produite chaque nuit |
| 3. Interface minimale | Liste de surveillance, tâches, erreurs | Tu vois ce que le bot fait |
| 4. Collecte | SEC EDGAR, sites des entreprises, actualités (GDELT, communiqués), cours | Un nouveau dépôt apparaît en base sans intervention ni doublon |
| 5. Extraction | Client LLM, plafond de budget, schémas, vérification des citations | 20 documents vérifiés à la main sans fait inventé |
| 6. Analyse | Contexte, analyste, avocat du diable | Chaque affirmation d’une fiche renvoie à une source |
| 7. Signaux | Score, timing, notifications dans l’interface, journal des prédictions | Une opportunité apparaît dans l’interface |
| 8. Positions | Saisie des ordres, suivi, règles de sortie | Une position fictive déclenche le bon avis de vente |
| 9. Fonctionnement continu | Docker Compose sur une machine allumée en permanence, sauvegardes, arrêt du worker signalé dans l’interface | Deux semaines sans intervention |
| 10. Base de cas | Événements passés et rendements anormaux calculés avec les seules données connues à l’époque | L’analyste cite des statistiques réelles |
| 11. Paper trading | Au moins 6 mois sans toucher aux règles, ou en les versionnant | Tu sais si l’IA fait mieux que crible seul |
| 12. Argent réel | Seulement si l’étape 11 est concluante, avec de petites sommes | Règles de taille de position écrites |
| 13. Extension | Europe | Un marché ajouté sans casser les autres |

## Points de vigilance

- **SEC EDGAR** demande un en-tête d’identification et limite le débit : respecte ses règles d’accès.
- **Interface** : ne l’expose pas sur Internet sans authentification. Utilise un VPN. L’API de crible n’a pas d’authentification non plus.
- **Coût** : le plafond mensuel doit bloquer les appels, pas seulement prévenir.
- **Données** : affiche leur date, et ne génère aucun signal sur des cours périmés.
- **Résultats** : ce système n’est pas un conseil financier et ne garantit aucun gain. Six mois de paper trading donnent peu de prédictions indépendantes à 6 mois, donc conclus avec prudence.
