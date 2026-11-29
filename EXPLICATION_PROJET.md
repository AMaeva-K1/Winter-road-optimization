# Projet ERO1 — Optimisation du déneigement de Montréal
## Document explicatif — Algorithmes et résultats

---

## 1. Le problème

On doit déneiger **toutes les rues** de 4 secteurs de Montréal en minimisant la distance totale
parcourue par les déneigeuses. La contrainte fondamentale : chaque rue doit être parcourue au moins
une fois.

Ce problème s'appelle le **Chinese Postman Problem (CPP)** ou problème du facteur chinois,
formalisé par le mathématicien chinois Meigu Guan en 1962.

---

## 2. Les données récupérées (OpenStreetMap)

On a utilisé la bibliothèque **osmnx** pour télécharger le réseau routier réel de chaque secteur
directement depuis OpenStreetMap.

| Secteur                  | Nœuds | Arêtes | Km de routes |
|--------------------------|------:|-------:|-------------:|
| Outremont                |   236 |    362 |       44.3 km |
| Verdun                   |   305 |    504 |       73.0 km |
| Anjou                    |   737 |  1 116 |      154.2 km |
| Rivière-des-Prairies     | 1 927 |  2 981 |      415.9 km |

Chaque secteur est modélisé comme un **graphe non-orienté** : les nœuds sont les intersections,
les arêtes sont les segments de rue, pondérées par leur longueur en mètres.

---

## 3. L'algorithme principal — Chinese Postman Problem

### Pourquoi ce problème ?

Un circuit eulérien est un parcours qui passe par **chaque arête exactement une fois** et revient
au point de départ. C'est l'idéal pour une déneigeuse : zéro gaspillage, zéro rue parcourue deux fois.

**Théorème d'Euler (1736)** : un graphe connexe admet un circuit eulérien si et seulement si
**tous ses nœuds ont un degré pair** (degré = nombre d'arêtes connectées à ce nœud).

En pratique, les réseaux routiers ont toujours des nœuds de degré impair (culs-de-sac, carrefours
en T...). Il faut donc "corriger" le graphe avant de trouver le circuit.

### Les 4 étapes de l'algorithme

#### Étape 1 — Conversion en graphe non-orienté
Le graphe OSM est orienté (sens de circulation). On le convertit en graphe non-orienté car une
déneigeuse peut physiquement passer dans les deux sens. Pour chaque paire (u, v), on garde la
longueur minimale.

#### Étape 2 — Identification des nœuds de degré impair
Un nœud de degré impair est une intersection où le nombre de rues est impair (1, 3, 5...).
Ces nœuds empêchent l'existence d'un circuit eulérien.

```
Outremont :            134 nœuds impairs
Verdun :               152 nœuds impairs
Anjou :                484 nœuds impairs
Rivière-des-Prairies : 1232 nœuds impairs
```

#### Étape 3 — Couplage parfait de poids minimum (greedy matching)

Pour rendre le graphe eulérien, on doit **doubler certaines arêtes** (= la déneigeuse repasse
sur ces rues). L'objectif est de minimiser la longueur totale des arêtes doublées.

La solution exacte (algorithme de Blossom) est trop lente pour les grands graphes : avec 1232
nœuds impairs, il faudrait calculer ~757 000 paires de plus courts chemins.

On utilise à la place un **couplage glouton** :
1. Prendre le premier nœud impair disponible u
2. Faire un **Dijkstra** depuis u pour trouver les distances vers tous les autres nœuds
3. Coupler u avec le nœud impair le plus proche encore disponible v
4. Mémoriser le chemin u→v (ce sont les arêtes à doubler)
5. Répéter jusqu'à ce que tous les nœuds impairs soient couplés

**Complexité** : O(n × E log V) au lieu de O(n²) — environ 600× plus rapide pour Rivière-des-Prairies.

**Algorithme de Dijkstra** (utilisé en interne) : algorithme de plus court chemin dans un graphe
pondéré à poids positifs. À chaque étape, on visite le nœud non-visité le plus proche et on met
à jour les distances de ses voisins. Complexité : O((V + E) log V) avec un tas binaire.

#### Étape 4 — Circuit eulérien (algorithme de Hierholzer)

Une fois le graphe eulérisé (tous les degrés sont pairs), on trouve le circuit eulérien avec
**l'algorithme de Hierholzer** :
1. Partir d'un nœud quelconque, suivre les arêtes non visitées jusqu'à revenir au départ
2. Si des arêtes restent non visitées, partir d'un nœud déjà visité qui en a encore
3. Fusionner les sous-circuits jusqu'à obtenir un seul grand circuit

Implémenté via `networkx.eulerian_circuit()`.

### Résultats du scénario de base (1 camion par secteur)

| Secteur              | Rues réelles | + Doublage | Total circuit | Durée  | Coût      |
|----------------------|-------------:|-----------:|--------------:|-------:|----------:|
| Outremont            |      44.3 km |    16.2 km |       60.5 km |   6.0h |    573 $  |
| Verdun               |      73.0 km |    16.1 km |       89.1 km |   8.9h |    608 $  |
| Anjou                |     154.2 km |    49.0 km |      203.2 km |  20.3h |    748 $  |
| Rivière-des-Prairies |     415.9 km |   116.9 km |      532.8 km |  53.3h |  1 154 $  |
| **TOTAL**            |              |            |               |        | **3 083 $** |

Le **doublage** représente ~22% de la distance totale — c'est le "coût" de la non-euléricité
du réseau routier réel.

---

## 4. Le modèle de coût

Formule directement tirée de l'énoncé :

```
Coût = 500 (fixe/camion/jour)
     + 1.1 × distance_km
     + 1.1 × heures          (pour les 8 premières heures)
     + 1.3 × heures_sup      (au-delà de 8h)

Vitesse de déneigement : 10 km/h
```

---

## 5. Les 3 scénarios de priorisation

### Scénario 1 — Priorité axes principaux

**Principe** : le camion déneige d'abord les axes principaux (motorway, trunk, primary, secondary),
puis les rues résidentielles dans la même journée.

**Justification** : les axes principaux représentent les routes empruntées par les bus, ambulances,
camions de livraison. Les dégager en priorité minimise l'impact économique et social dès les
premières heures.

**Indicateur clé** : délai avant que les axes soient accessibles.

| Secteur              | Axes déneigés après | Distance axes | Distance résid. |
|----------------------|--------------------:|--------------:|----------------:|
| Outremont            |               0.5 h |         5.4 km |        55.1 km |
| Verdun               |               2.1 h |        20.9 km |        68.2 km |
| Anjou                |               5.3 h |        52.5 km |       150.7 km |
| Rivière-des-Prairies |              11.8 h |       118.4 km |       414.4 km |

**Même coût total** que le scénario de base (3 083 $) — la priorisation ne change pas la distance,
seulement l'ordre.

---

### Scénario 2 — Priorité services essentiels

**Principe** : on identifie les nœuds à fort degré dans le graphe (top 20% des intersections les
plus connectées). Ces nœuds correspondent aux zones d'activité dense : commerces, hôpitaux,
arrêts de transport en commun. On déneige d'abord les rues qui leur sont connectées.

**Justification** : dans un graphe routier, le degré d'un nœud reflète son importance dans la
circulation. Un nœud de degré élevé est un carrefour où convergent de nombreuses rues — c'est
typiquement une zone à fort trafic ou un point d'accès à un service essentiel.

**Indicateur clé** : délai avant que les zones essentielles soient accessibles.

| Secteur              | Seuil degré | Nœuds essentiels | Services accessibles après |
|----------------------|------------:|-----------------:|--------------------------:|
| Outremont            |           4 |               47 |                      3.8 h |
| Verdun               |           4 |               61 |                      7.1 h |
| Anjou                |           4 |              147 |                      9.0 h |
| Rivière-des-Prairies |           4 |              385 |                     27.4 h |

**Même coût total** que la base — même logique que S1.

---

### Scénario 3 — Multi-camions (parallélisation)

**Principe** : on calcule le nombre minimal de camions pour que chaque camion termine sa zone
en ≤ 8h (élimination des heures supplémentaires). Chaque camion prend une portion égale de la
distance totale.

**Formule** :
```
n_camions = ceil(distance_totale / (8h × 10 km/h))
           = ceil(distance_totale / 80 km)
```

| Secteur              | Distance | Camions | km/camion | h/camion | Coût total |
|----------------------|---------:|--------:|----------:|---------:|-----------:|
| Outremont            |   60.5 km |       1 |    60.5 km |     6.0h |     573 $  |
| Verdun               |   89.1 km |       2 |    44.6 km |     4.5h |   1 108 $  |
| Anjou                |  203.2 km |       3 |    67.7 km |     6.8h |   1 746 $  |
| Rivière-des-Prairies |  532.8 km |       7 |    76.1 km |     7.6h |   4 145 $  |
| **TOTAL**            |           |  **13** |           |          | **7 572 $** |

**Ce scénario coûte 2.5× plus cher** à cause des coûts fixes (500$/camion).
Son avantage est la **rapidité** : tout le secteur est déneigé en moins de 8h en parallèle.

---

## 6. Comparaison des scénarios

| Scénario | Coût total | Temps max (RdP) | Avantage principal |
|----------|-----------:|----------------:|--------------------|
| Base     |   3 083 $  |          53.3 h | Référence          |
| S1 Axes  |   3 083 $  |          53.3 h | Axes circulables rapidement |
| S2 Serv. |   3 083 $  |          53.3 h | Services essentiels accessibles |
| S3 Multi |   7 572 $  |           7.6 h | Tout déneigé en < 8h |

**Conclusion** : S1 et S2 sont équivalents en coût, et représentent la meilleure stratégie si le
budget est contraint. S3 est pertinent en cas de chute de neige majeure où la rapidité prime sur
le coût.

---

## 7. Structure du code

```
src/
  step1_fetch_graphs.py     — téléchargement OSM, mise en cache
  step2_chinese_postman.py  — CPP : couplage glouton + circuit eulérien
  step3_scenarios.py        — 3 scénarios de priorisation + comparaison

data/
  Outremont.pkl / Verdun.pkl / Anjou.pkl / Rivière-des-Prairies.pkl

outputs/
  figures/   — cartes des circuits et graphique de comparaison
  results/   — scenario_base.json, scenario1.json, scenario2.json, scenario3.json
```

---

## 8. Bibliothèques utilisées

| Bibliothèque | Rôle |
|---|---|
| `osmnx` | Téléchargement du réseau routier depuis OpenStreetMap |
| `networkx` | Manipulation des graphes, Dijkstra, circuit eulérien |
| `matplotlib` | Visualisation des circuits et comparaisons |
| `scipy` / `math` | Calculs numériques |
| `pickle` | Mise en cache des graphes (évite de re-télécharger) |
