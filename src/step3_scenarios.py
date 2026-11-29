import os
import pickle
import json
import math
import statistics
import networkx as nx
import matplotlib.pyplot as plt

DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "data")
FIG_DIR  = os.path.join(os.path.dirname(__file__), "..", "outputs", "figures")
RES_DIR  = os.path.join(os.path.dirname(__file__), "..", "outputs", "results")

COUT_FIXE = 500.0
COUT_KM   = 1.1
VITESSE   = 10.0
T_NORMAL  = 1.1
T_SUP     = 1.3
H_MAX     = 8.0

# priorite des types de routes (1 = le plus prioritaire)
PRIO = {
    "motorway": 1, "motorway_link": 1,
    "trunk": 2, "trunk_link": 2,
    "primary": 3, "primary_link": 3,
    "secondary": 4, "secondary_link": 4,
    "tertiary": 5, "tertiary_link": 5,
    "residential": 6, "living_street": 7,
    "service": 8, "unclassified": 6,
}


def cout(dist_km, n=1):
    h = dist_km / VITESSE
    ch = H_MAX * T_NORMAL + (h - H_MAX) * T_SUP if h > H_MAX else h * T_NORMAL
    return {
        "dist_km": round(dist_km, 2),
        "heures": round(h, 2),
        "heures_sup": round(max(0, h - H_MAX), 2),
        "cout_total": round(n * COUT_FIXE + dist_km * COUT_KM + ch, 2),
        "n_camions": n,
    }


def to_undirected(G):
    H = nx.Graph()
    for u, v, d in G.edges(data=True):
        l = d.get("length", 1.0)
        hw = d.get("highway", "unclassified")
        if isinstance(hw, list):
            hw = hw[0]
        if H.has_edge(u, v):
            if l < H[u][v]["length"]:
                H[u][v].update({"length": l, "highway": hw})
        else:
            H.add_edge(u, v, length=l, highway=hw)
    for n, d in G.nodes(data=True):
        if n in H:
            H.nodes[n].update(d)
    return H


def greedy_matching(H, odds):
    left = set(odds)
    pairs, paths = [], {}
    while len(left) >= 2:
        u = next(iter(left))
        left.remove(u)
        dists, ps = nx.single_source_dijkstra(H, u, weight="length")
        best, bd = None, float("inf")
        for v in left:
            d = dists.get(v, float("inf"))
            if d < bd:
                bd, best = d, v
        if best is None:
            continue
        left.remove(best)
        pairs.append((u, best))
        paths[(u, best)] = ps.get(best, [])
    return pairs, paths


def doublage_km(H, pairs):
    return sum(
        nx.shortest_path_length(H, u, v, weight="length")
        for u, v in pairs if nx.has_path(H, u, v)
    ) / 1000


# Vitesses par defaut selon le type de route (si maxspeed absent dans OSM)
VITESSE_PAR_TYPE = {
    "motorway": 100, "motorway_link": 100,
    "trunk": 90,     "trunk_link": 90,
    "primary": 70,   "primary_link": 70,
    "secondary": 50, "secondary_link": 50,
    "tertiary": 40,  "tertiary_link": 40,
    "residential": 30, "living_street": 20,
    "service": 20,   "unclassified": 30,
}

# Types de routes consideres comme axes principaux
AXES_PRINCIPAUX = {
    "motorway", "motorway_link", "trunk", "trunk_link",
    "primary",  "primary_link",  "secondary", "secondary_link",
}


def get_highway(d):
    """Retourne le type de route (str) meme si OSM renvoie une liste."""
    hw = d.get("highway", "unclassified")
    return hw[0] if isinstance(hw, list) else hw


def get_speed(d):
    """Retourne la vitesse max d'une arete.
    Cherche d'abord maxspeed dans OSM, sinon deduit du type de route."""
    ms = d.get("maxspeed", None)
    if ms is not None:
        if isinstance(ms, list):
            ms = ms[0]
        try:
            return int(str(ms).split()[0])  # ex. "50 km/h" -> 50
        except ValueError:
            pass
    return VITESSE_PAR_TYPE.get(get_highway(d), 30)


# Scénario 1 : on degage d'abord les axes principaux (prio <= 4),
# puis les rues residentielles. Meme camion, meme journee.
def scenario1(name, G):
    H = to_undirected(G)
    dist_tot = sum(d["length"] for _, _, d in H.edges(data=True)) / 1000

    odds = [n for n, d in H.degree() if d % 2 == 1]
    pairs, paths = greedy_matching(H, odds)
    ratio_dup = doublage_km(H, pairs) / dist_tot if dist_tot else 0

    p1 = [(u, v, d) for u, v, d in H.edges(data=True) if PRIO.get(d.get("highway", ""), 6) <= 4]
    p2 = [(u, v, d) for u, v, d in H.edges(data=True) if PRIO.get(d.get("highway", ""), 6) > 4]

    d1 = sum(d["length"] for _, _, d in p1) / 1000 * (1 + ratio_dup)
    d2 = sum(d["length"] for _, _, d in p2) / 1000 * (1 + ratio_dup)
    d_total = d1 + d2

    h1 = d1 / VITESSE
    h_tot = d_total / VITESSE
    ch = H_MAX * T_NORMAL + (h_tot - H_MAX) * T_SUP if h_tot > H_MAX else h_tot * T_NORMAL
    cout_total = COUT_FIXE + d_total * COUT_KM + ch

    print(f"  S1 {name}: axes={d1:.1f}km ({h1:.1f}h), total={d_total:.1f}km, cout={cout_total:.2f}$")
    return {
        "scenario": "S1", "secteur": name,
        "dist_phase1_km": round(d1, 2), "dist_phase2_km": round(d2, 2),
        "dist_totale_km": round(d_total, 2),
        "heures_avant_residentiel": round(h1, 2),
        "heures_totales": round(h_tot, 2),
        "heures_sup": round(max(0, h_tot - H_MAX), 2),
        "cout_total": round(cout_total, 2),
        "n_rues_prio": len(p1), "n_rues_autres": len(p2),
    }



# Scénario 2 : on degage d'abord les rues autour des carrefours principaux
# (noeuds de fort degre = zones commerciales / hopitaux / transports).
def scenario2(name, G):
    H = to_undirected(G)
    dist_tot = sum(d["length"] for _, _, d in H.edges(data=True)) / 1000

    odds = [n for n, d in H.degree() if d % 2 == 1]
    pairs, paths = greedy_matching(H, odds)
    ratio_dup = doublage_km(H, pairs) / dist_tot if dist_tot else 0

    # seuil = top 20% des noeuds par degre
    degs = sorted([d for _, d in H.degree()], reverse=True)
    seuil = degs[max(1, len(degs) // 5)]
    essentiels = {n for n, d in H.degree() if d >= seuil}

    p1 = [(u, v, d) for u, v, d in H.edges(data=True) if u in essentiels or v in essentiels]
    p2 = [(u, v, d) for u, v, d in H.edges(data=True) if u not in essentiels and v not in essentiels]

    d1 = sum(d["length"] for _, _, d in p1) / 1000 * (1 + ratio_dup)
    d2 = sum(d["length"] for _, _, d in p2) / 1000 * (1 + ratio_dup)
    d_total = d1 + d2

    h1 = d1 / VITESSE
    h_tot = d_total / VITESSE
    ch = H_MAX * T_NORMAL + (h_tot - H_MAX) * T_SUP if h_tot > H_MAX else h_tot * T_NORMAL
    cout_total = COUT_FIXE + d_total * COUT_KM + ch

    print(f"  S2 {name}: essentiels={d1:.1f}km ({h1:.1f}h), total={d_total:.1f}km, cout={cout_total:.2f}$")
    return {
        "scenario": "S2", "secteur": name,
        "seuil_degre": seuil, "n_noeuds_essentiels": len(essentiels),
        "dist_phase1_km": round(d1, 2), "dist_phase2_km": round(d2, 2),
        "dist_totale_km": round(d_total, 2),
        "heures_avant_residuel": round(h1, 2),
        "heures_totales": round(h_tot, 2),
        "heures_sup": round(max(0, h_tot - H_MAX), 2),
        "cout_total": round(cout_total, 2),
    }



# Scénario 3 : plusieurs camions en parallele pour finir en <= 8h chacun.
# On calcule le nb minimal de camions necessaires.
def scenario3(name, G, dist_base):
    n = math.ceil(dist_base / (H_MAX * VITESSE))  # nb camions min pour rester en 8h
    d_par_camion = dist_base / n
    h = d_par_camion / VITESSE
    ch = h * T_NORMAL  # plus d'heures sup
    cout_total = n * COUT_FIXE + dist_base * COUT_KM + n * ch

    print(f"  S3 {name}: {n} camions x {d_par_camion:.1f}km ({h:.1f}h), cout={cout_total:.2f}$")
    return {
        "scenario": "S3", "secteur": name,
        "dist_totale_km": round(dist_base, 2),
        "n_camions": n,
        "dist_par_camion_km": round(d_par_camion, 2),
        "heures_par_camion": round(h, 2),
        "cout_total": round(cout_total, 2),
    }


# Scénario 4 : priorité sécurité — les routes à grande vitesse d'abord.
# Idée : une route à 70 km/h verglacée provoque des accidents bien plus
# graves qu'une rue résidentielle à 30 km/h. On déneige donc en priorité
# les routes rapides, puis les moyennes, puis les lentes.
# Indicateur clé : temps avant que toutes les routes rapides soient dégagées.
def scenario4(name, G):
    H = to_undirected(G)
    dist_tot = sum(d["length"] for _, _, d in H.edges(data=True)) / 1000
    odds = [n for n, d in H.degree() if d % 2 == 1]
    pairs, _ = greedy_matching(H, odds)
    ratio_dup = doublage_km(H, pairs) / dist_tot if dist_tot else 0

    rapides  = [(u, v, d) for u, v, d in H.edges(data=True) if get_speed(d) >= 70]
    moyennes = [(u, v, d) for u, v, d in H.edges(data=True) if 40 <= get_speed(d) < 70]
    lentes   = [(u, v, d) for u, v, d in H.edges(data=True) if get_speed(d) < 40]

    d1 = sum(d["length"] for _, _, d in rapides)  / 1000 * (1 + ratio_dup)
    d2 = sum(d["length"] for _, _, d in moyennes) / 1000 * (1 + ratio_dup)
    d3 = sum(d["length"] for _, _, d in lentes)   / 1000 * (1 + ratio_dup)
    d_total = d1 + d2 + d3

    h_rapides  = d1 / VITESSE
    h_moyennes = (d1 + d2) / VITESSE
    h_tot = d_total / VITESSE
    ch = H_MAX * T_NORMAL + (h_tot - H_MAX) * T_SUP if h_tot > H_MAX else h_tot * T_NORMAL
    cout_total = COUT_FIXE + d_total * COUT_KM + ch

    print(f"  S4 {name}: {len(rapides)} routes rapides dégagées en {h_rapides:.1f}h, total={d_total:.1f}km, cout={cout_total:.2f}$")
    return {
        "scenario": "S4", "secteur": name,
        "n_routes_rapides": len(rapides),
        "n_routes_moyennes": len(moyennes),
        "n_routes_lentes": len(lentes),
        "dist_rapides_km": round(d1, 2),
        "dist_moyennes_km": round(d2, 2),
        "dist_lentes_km": round(d3, 2),
        "dist_totale_km": round(d_total, 2),
        "heures_routes_rapides_degagees": round(h_rapides, 2),
        "heures_routes_moyennes_degagees": round(h_moyennes, 2),
        "heures_totales": round(h_tot, 2),
        "heures_sup": round(max(0, h_tot - H_MAX), 2),
        "cout_total": round(cout_total, 2),
    }


# Scénario 5 : expansion concentrique — du centre géographique vers la périphérie.
# Idée : on calcule le centre géographique du secteur (moyenne des coordonnées
# de tous les carrefours), puis on trie les rues par distance croissante à ce
# centre. Le camion déneige d'abord le cœur du secteur, puis s'étend vers
# l'extérieur anneau par anneau.
# Indicateur clé : temps avant que la zone centrale (33% des rues les plus
# proches du centre) soit entièrement dégagée.
def scenario5(name, G):
    H = to_undirected(G)
    dist_tot = sum(d["length"] for _, _, d in H.edges(data=True)) / 1000
    odds = [n for n, d in H.degree() if d % 2 == 1]
    pairs, _ = greedy_matching(H, odds)
    ratio_dup = doublage_km(H, pairs) / dist_tot if dist_tot else 0

    # Centre géographique = moyenne des coordonnées de tous les noeuds
    lats = [H.nodes[n].get("y", 0) for n in H.nodes()]
    lons = [H.nodes[n].get("x", 0) for n in H.nodes()]
    cy = statistics.mean(lats)
    cx = statistics.mean(lons)

    def dist_au_centre(u, v):
        """Distance (en degrés) du milieu de l'arête au centre — suffit pour trier."""
        my = (H.nodes[u].get("y", cy) + H.nodes[v].get("y", cy)) / 2
        mx = (H.nodes[u].get("x", cx) + H.nodes[v].get("x", cx)) / 2
        return math.sqrt((my - cy) ** 2 + (mx - cx) ** 2)

    edges_triees = sorted(H.edges(data=True), key=lambda e: dist_au_centre(e[0], e[1]))

    n = len(edges_triees)
    t = n // 3
    zone1 = edges_triees[:t]       # coeur (33% les plus proches)
    zone2 = edges_triees[t:2 * t]  # anneau intermediaire
    zone3 = edges_triees[2 * t:]   # peripherie

    d1 = sum(d["length"] for _, _, d in zone1) / 1000 * (1 + ratio_dup)
    d2 = sum(d["length"] for _, _, d in zone2) / 1000 * (1 + ratio_dup)
    d3 = sum(d["length"] for _, _, d in zone3) / 1000 * (1 + ratio_dup)
    d_total = d1 + d2 + d3

    h_centre        = d1 / VITESSE
    h_intermediaire = (d1 + d2) / VITESSE
    h_tot = d_total / VITESSE
    ch = H_MAX * T_NORMAL + (h_tot - H_MAX) * T_SUP if h_tot > H_MAX else h_tot * T_NORMAL
    cout_total = COUT_FIXE + d_total * COUT_KM + ch

    print(f"  S5 {name}: zone centrale dégagée en {h_centre:.1f}h, total={d_total:.1f}km, cout={cout_total:.2f}$")
    return {
        "scenario": "S5", "secteur": name,
        "centroide": {"lat": round(cy, 5), "lon": round(cx, 5)},
        "n_aretes_centre": len(zone1),
        "n_aretes_intermediaire": len(zone2),
        "n_aretes_peripherie": len(zone3),
        "dist_zone_centrale_km": round(d1, 2),
        "dist_zone_intermediaire_km": round(d2, 2),
        "dist_zone_peripherique_km": round(d3, 2),
        "dist_totale_km": round(d_total, 2),
        "heures_centre_accessible": round(h_centre, 2),
        "heures_intermediaire_accessible": round(h_intermediaire, 2),
        "heures_totales": round(h_tot, 2),
        "heures_sup": round(max(0, h_tot - H_MAX), 2),
        "cout_total": round(cout_total, 2),
    }


# Scénario 6 : shift nocturne (axes principaux) + shift diurne (résidentiel).
# Idée : la nuit (22h–6h) les rues sont presque vides, la déneigeuse peut
# rouler à 15 km/h au lieu de 10 km/h. On utilise ce créneau pour les axes
# principaux afin qu'ils soient libres avant l'heure de pointe du matin.
# Le jour, un second équipage déneige le résidentiel au rythme normal.
# Contrepartie : travailleurs de nuit = +50% sur le coût horaire, et
# 2 camions mobilisés (un par shift) = 2 × coût fixe.
# Indicateur clé : les axes sont-ils tous dégagés avant 6h du matin ?
def scenario6(name, G):
    H = to_undirected(G)
    dist_tot = sum(d["length"] for _, _, d in H.edges(data=True)) / 1000
    odds = [n for n, d in H.degree() if d % 2 == 1]
    pairs, _ = greedy_matching(H, odds)
    ratio_dup = doublage_km(H, pairs) / dist_tot if dist_tot else 0

    VITESSE_NUIT = 15.0          # km/h (trafic quasi nul la nuit)
    T_NUIT = T_NORMAL * 1.5      # 1,65 $/h (surcharge nocturne +50%)

    nuit = [(u, v, d) for u, v, d in H.edges(data=True) if get_highway(d) in AXES_PRINCIPAUX]
    jour = [(u, v, d) for u, v, d in H.edges(data=True) if get_highway(d) not in AXES_PRINCIPAUX]

    d_nuit  = sum(d["length"] for _, _, d in nuit) / 1000 * (1 + ratio_dup)
    d_jour  = sum(d["length"] for _, _, d in jour) / 1000 * (1 + ratio_dup)
    d_total = d_nuit + d_jour

    h_nuit = d_nuit / VITESSE_NUIT
    h_jour = d_jour / VITESSE

    # Coût phase nuit : 1 camion, vitesse élevée, tarif majoré
    h_sup_nuit = max(0, h_nuit - H_MAX)
    ch_nuit = H_MAX * T_NUIT + h_sup_nuit * T_SUP if h_nuit > H_MAX else h_nuit * T_NUIT
    cout_nuit = COUT_FIXE + d_nuit * COUT_KM + ch_nuit

    # Coût phase jour : 1 camion, vitesse normale, tarif normal
    h_sup_jour = max(0, h_jour - H_MAX)
    ch_jour = H_MAX * T_NORMAL + h_sup_jour * T_SUP if h_jour > H_MAX else h_jour * T_NORMAL
    cout_jour = COUT_FIXE + d_jour * COUT_KM + ch_jour

    cout_total = cout_nuit + cout_jour
    axes_avant_6h = bool(h_nuit <= 8.0)  # la nuit dure 8h (22h -> 6h)

    print(f"  S6 {name}: nuit={d_nuit:.1f}km ({h_nuit:.1f}h, {cout_nuit:.0f}$) + "
          f"jour={d_jour:.1f}km ({h_jour:.1f}h, {cout_jour:.0f}$) = {cout_total:.0f}$")
    return {
        "scenario": "S6", "secteur": name,
        "n_aretes_nuit": len(nuit),
        "n_aretes_jour": len(jour),
        "dist_phase_nuit_km": round(d_nuit, 2),
        "dist_phase_jour_km": round(d_jour, 2),
        "dist_totale_km": round(d_total, 2),
        "vitesse_nuit_kmh": VITESSE_NUIT,
        "surcharge_nuit_pct": 50,
        "heures_phase_nuit": round(h_nuit, 2),
        "heures_phase_jour": round(h_jour, 2),
        "heures_sup_nuit": round(h_sup_nuit, 2),
        "heures_sup_jour": round(h_sup_jour, 2),
        "axes_deblays_avant_6h": axes_avant_6h,
        "cout_phase_nuit": round(cout_nuit, 2),
        "cout_phase_jour": round(cout_jour, 2),
        "cout_total": round(cout_total, 2),
    }


def plot_comparaison(base, s1, s2, s3):
    noms = [r["secteur"] for r in base]
    cb = [r["cout_total"] for r in base]
    c1 = [r["cout_total"] for r in s1]
    c2 = [r["cout_total"] for r in s2]
    c3 = [r["cout_total"] for r in s3]

    x = range(len(noms))
    w = 0.2

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(15, 6))

    for i, (vals, label, col) in enumerate([(cb, "Base", "#888"), (c1, "S1 axes", "#2196F3"),
                                             (c2, "S2 services", "#4CAF50"), (c3, "S3 multi", "#FF5722")]):
        ax1.bar([xi + (i-1.5)*w for xi in x], vals, w, label=label, color=col)
    ax1.set_xticks(list(x))
    ax1.set_xticklabels(noms, rotation=12, ha="right", fontsize=9)
    ax1.set_ylabel("Coût ($)")
    ax1.set_title("Coût par secteur")
    ax1.legend(fontsize=8)
    ax1.yaxis.grid(True, alpha=0.3)

    totaux = [sum(cb), sum(c1), sum(c2), sum(c3)]
    labels2 = ["Base", "S1\nAxes", "S2\nServices", "S3\nMulti-camions"]
    cols = ["#888", "#2196F3", "#4CAF50", "#FF5722"]
    bars = ax2.bar(labels2, totaux, color=cols)
    for b, v in zip(bars, totaux):
        ax2.text(b.get_x() + b.get_width()/2, v + 30, f"{v:.0f}$",
                 ha="center", va="bottom", fontsize=9, fontweight="bold")
    ax2.set_title("Coût total (4 secteurs)")
    ax2.yaxis.grid(True, alpha=0.3)

    plt.tight_layout()
    fig.savefig(os.path.join(FIG_DIR, "comparaison_scenarios.png"), dpi=150, bbox_inches="tight")
    plt.close(fig)


def plot_nouveaux_scenarios(base, s4, s5, s6):
    noms = [r["secteur"] for r in base]
    cb = [r["cout_total"] for r in base]
    c4 = [r["cout_total"] for r in s4]
    c5 = [r["cout_total"] for r in s5]
    c6 = [r["cout_total"] for r in s6]

    x = range(len(noms))
    w = 0.2

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(15, 6))

    for i, (vals, label, col) in enumerate([
        (cb, "Base",            "#888"),
        (c4, "S4 Sécurité",     "#e74c3c"),
        (c5, "S5 Concentrique", "#3498db"),
        (c6, "S6 Nuit/Jour",    "#2ecc71"),
    ]):
        ax1.bar([xi + (i - 1.5) * w for xi in x], vals, w, label=label, color=col)
    ax1.set_xticks(list(x))
    ax1.set_xticklabels(noms, rotation=12, ha="right", fontsize=9)
    ax1.set_ylabel("Coût ($)")
    ax1.set_title("Nouveaux scénarios — Coût par secteur")
    ax1.legend(fontsize=8)
    ax1.yaxis.grid(True, alpha=0.3)

    totaux = [sum(cb), sum(c4), sum(c5), sum(c6)]
    labels2 = ["Base", "S4\nSécurité", "S5\nConcentrique", "S6\nNuit/Jour"]
    cols = ["#888", "#e74c3c", "#3498db", "#2ecc71"]
    bars = ax2.bar(labels2, totaux, color=cols)
    for b, v in zip(bars, totaux):
        ax2.text(b.get_x() + b.get_width() / 2, v + 30, f"{v:.0f}$",
                 ha="center", va="bottom", fontsize=9, fontweight="bold")
    ax2.set_title("Coût total — 4 secteurs")
    ax2.yaxis.grid(True, alpha=0.3)

    plt.tight_layout()
    fig.savefig(os.path.join(FIG_DIR, "nouveaux_scenarios.png"), dpi=150, bbox_inches="tight")
    plt.close(fig)


def main():
    os.makedirs(RES_DIR, exist_ok=True)
    os.makedirs(FIG_DIR,  exist_ok=True)

    with open(os.path.join(RES_DIR, "scenario_base.json"), encoding="utf-8") as f:
        base = json.load(f)

    secteurs = ["Outremont", "Verdun", "Anjou", "Rivière-des-Prairies"]
    s1, s2, s3 = [], [], []
    s4, s5, s6 = [], [], []

    for i, name in enumerate(secteurs):
        with open(os.path.join(DATA_DIR, f"{name}.pkl"), "rb") as f:
            G = pickle.load(f)
        s1.append(scenario1(name, G))
        s2.append(scenario2(name, G))
        s3.append(scenario3(name, G, base[i]["dist_totale_km"]))
        s4.append(scenario4(name, G))
        s5.append(scenario5(name, G))
        s6.append(scenario6(name, G))

    # -- Tableau scénarios originaux --
    print("\n" + "="*65)
    print(f"{'Secteur':<28} {'Base':>8} {'S1':>8} {'S2':>8} {'S3':>8}")
    print("="*65)
    for i, name in enumerate(secteurs):
        print(f"{name:<28} {base[i]['cout_total']:>8.2f} {s1[i]['cout_total']:>8.2f} "
              f"{s2[i]['cout_total']:>8.2f} {s3[i]['cout_total']:>8.2f}")
    print("-"*65)
    print(f"{'TOTAL':<28} {sum(r['cout_total'] for r in base):>8.2f} "
          f"{sum(r['cout_total'] for r in s1):>8.2f} "
          f"{sum(r['cout_total'] for r in s2):>8.2f} "
          f"{sum(r['cout_total'] for r in s3):>8.2f}")

    # -- Tableau nouveaux scénarios --
    print("\n" + "="*65)
    print(f"{'Secteur':<28} {'Base':>8} {'S4':>8} {'S5':>8} {'S6':>8}")
    print("="*65)
    for i, name in enumerate(secteurs):
        print(f"{name:<28} {base[i]['cout_total']:>8.2f} {s4[i]['cout_total']:>8.2f} "
              f"{s5[i]['cout_total']:>8.2f} {s6[i]['cout_total']:>8.2f}")
    print("-"*65)
    print(f"{'TOTAL':<28} {sum(r['cout_total'] for r in base):>8.2f} "
          f"{sum(r['cout_total'] for r in s4):>8.2f} "
          f"{sum(r['cout_total'] for r in s5):>8.2f} "
          f"{sum(r['cout_total'] for r in s6):>8.2f}")

    # -- Indicateurs temps nouveaux scénarios --
    print("\n  Indicateurs temps :")
    print(f"  {'Secteur':<28} {'S4 routes rapides':>20} {'S5 zone centrale':>18} {'S6 axes avant 6h ?':>20}")
    print(f"  {'-'*68}")
    for i, name in enumerate(secteurs):
        ok = "Oui" if s6[i]["axes_deblays_avant_6h"] else "Non"
        print(f"  {name:<28} "
              f"{s4[i]['heures_routes_rapides_degagees']:>18.1f}h "
              f"{s5[i]['heures_centre_accessible']:>16.1f}h "
              f"{ok:>20}")

    plot_comparaison(base, s1, s2, s3)
    plot_nouveaux_scenarios(base, s4, s5, s6)

    for fname, data in [
        ("scenario1.json", s1), ("scenario2.json", s2), ("scenario3.json", s3),
        ("scenario4.json", s4), ("scenario5.json", s5), ("scenario6.json", s6),
    ]:
        with open(os.path.join(RES_DIR, fname), "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
