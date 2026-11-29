# ERO1 — Optimisation hivernale du déneigement de Montréal

Projet de recherche opérationnelle — Problème du Postier Chinois appliqué au déneigement de 4 secteurs de Montréal.

## Contexte

La ville de Montréal dépense environ 200 M$/an pour déneiger 10 000 km de routes. L'objectif est de minimiser le trajet des déneigeuses tout en garantissant que chaque rue est parcourue au moins une fois, en proposant plusieurs scénarios de priorisation.

---

## Algorithme central — Problème du Postier Chinois (CPP)

Un **circuit eulérien** permet de passer par chaque rue exactement une fois. Il existe si et seulement si tous les nœuds du graphe ont un degré pair (théorème d'Euler).

En pratique, les réseaux routiers ont toujours des nœuds de degré impair. L'algorithme appliqué est :

1. Conversion du graphe OSM orienté en graphe non-orienté
2. Identification des nœuds de degré impair
3. **Couplage glouton** (Dijkstra) pour trouver les paires de nœuds impairs les moins coûteuses à relier — ces arêtes seront parcourues deux fois
4. **Circuit eulérien** via l'algorithme de Hierholzer (`networkx.eulerian_circuit`)

---

## Modèle de coût

| Paramètre | Valeur |
|---|---|
| Coût fixe | 500 $/camion/jour |
| Coût kilométrique | 1,1 $/km |
| Coût horaire (≤ 8h) | 1,1 $/h |
| Coût horaire (> 8h) | 1,3 $/h |
| Vitesse de déneigement | 10 km/h |

---

## Résultats — Scénario de base (1 camion par secteur)

| Secteur | Rues réelles | + Doublage | Total circuit | Coût |
|---|---:|---:|---:|---:|
| Outremont | 44,3 km | 16,2 km | 60,5 km | 573 $ |
| Verdun | 73,0 km | 16,1 km | 89,1 km | 608 $ |
| Anjou | 154,2 km | 49,0 km | 203,2 km | 748 $ |
| Rivière-des-Prairies | 415,9 km | 116,9 km | 532,8 km | 1 154 $ |
| **TOTAL** | | | | **3 083 $** |

---

## Les 6 scénarios

### S1 — Priorité axes principaux
Déneige d'abord les axes principaux (motorway, primary, secondary…), puis le résidentiel. Même coût que la base, axes libres rapidement.

### S2 — Priorité services essentiels
Déneige d'abord les rues connectées aux nœuds à fort degré (top 20 % des intersections), considérés comme zones à forte activité. Même coût que la base.

### S3 — Multi-camions (parallélisation)
Calcule le nombre minimal de camions pour que chacun finisse en ≤ 8h. Plus rapide mais 2,5× plus cher (coûts fixes).

| Secteur | Camions | Coût |
|---|---:|---:|
| Outremont | 1 | 573 $ |
| Verdun | 2 | 1 108 $ |
| Anjou | 3 | 1 746 $ |
| Rivière-des-Prairies | 7 | 4 145 $ |
| **TOTAL** | **13** | **7 572 $** |

### S4 — Sécurité (priorité aux routes rapides)
Déneige en priorité les routes à grande vitesse (≥ 70 km/h), puis les moyennes (40–69 km/h), puis le résidentiel. Une route verglacée à 70 km/h est bien plus dangereuse qu'une rue à 30 km/h.

| Secteur | Routes rapides | Dégagées en |
|---|---:|---:|
| Outremont | 0 (secteur résidentiel) | — |
| Verdun | 0 (secteur résidentiel) | — |
| Anjou | 67 | 2,9 h |
| Rivière-des-Prairies | 235 | 6,2 h |

### S5 — Expansion concentrique (centre → périphérie)
Calcule le centroïde géographique du secteur, trie les rues par distance croissante à ce centre et les déneige dans cet ordre. Le cœur du secteur est toujours accessible en premier.

| Secteur | Zone centrale accessible en |
|---|---:|
| Outremont | 2,1 h |
| Verdun | 3,5 h |
| Anjou | 7,5 h |
| Rivière-des-Prairies | 18,8 h |

### S6 — Shift nocturne + shift diurne
La nuit (22h–6h), la circulation est quasi nulle : la déneigeuse roule à 15 km/h. On utilise ce créneau pour les axes principaux afin qu'ils soient libres avant l'heure de pointe du matin. Le jour, un second équipage déneige le résidentiel à 10 km/h. Contrepartie : surcharge horaire nocturne de +50 % et 2 coûts fixes (un par shift).

| Secteur | Axes avant 6h ? | Coût total |
|---|:---:|---:|
| Outremont | Oui | 1 073 $ |
| Verdun | Oui | 1 108 $ |
| Anjou | Oui | 1 247 $ |
| Rivière-des-Prairies | Oui | 1 651 $ |
| **TOTAL** | | **5 080 $** |

---

## Structure du projet

```
src/
  step1_fetch_graphs.py       — téléchargement des graphes OSM (mis en cache dans data/)
  step2_chinese_postman.py    — résolution CPP + circuit eulérien
  step3_scenarios.py          — 6 scénarios de priorisation + comparaisons

outputs/
  figures/                    — cartes des circuits et graphiques de comparaison
  results/                    — scenario_base.json, scenario1.json … scenario6.json
```

---

## Installation

```bash
pip install osmnx networkx matplotlib
```

---

## Exécution

```bash
# 1. Télécharger les graphes OSM
python src/step1_fetch_graphs.py

# 2. Calculer le scénario de base (CPP)
python src/step2_chinese_postman.py

# 3. Calculer et comparer les 6 scénarios
python src/step3_scenarios.py
```

Les résultats JSON sont sauvegardés dans `outputs/results/` et les graphiques dans `outputs/figures/`.

---

## Bibliothèques utilisées

| Bibliothèque | Rôle |
|---|---|
| `osmnx` | Téléchargement du réseau routier depuis OpenStreetMap |
| `networkx` | Manipulation des graphes, Dijkstra, circuit eulérien |
| `matplotlib` | Visualisation des circuits et comparaisons |
