import os
import pickle
import math
import networkx as nx
import matplotlib.pyplot as plt

DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "data")
FIG_DIR  = os.path.join(os.path.dirname(__file__), "..", "outputs", "figures")
RES_DIR  = os.path.join(os.path.dirname(__file__), "..", "outputs", "results")

# params cout (enonce)
COUT_FIXE  = 500.0
COUT_KM    = 1.1
VITESSE    = 10.0
T_NORMAL   = 1.1
T_SUP      = 1.3
H_MAX      = 8.0


def cout(dist_km, n=1):
    h = dist_km / VITESSE
    ch = H_MAX * T_NORMAL + (h - H_MAX) * T_SUP if h > H_MAX else h * T_NORMAL
    return {
        "distance_km":  round(dist_km, 2),
        "heures":       round(h, 2),
        "heures_sup":   round(max(0, h - H_MAX), 2),
        "cout_fixe":    round(n * COUT_FIXE, 2),
        "cout_km":      round(dist_km * COUT_KM, 2),
        "cout_horaire": round(ch, 2),
        "cout_total":   round(n * COUT_FIXE + dist_km * COUT_KM + ch, 2),
        "n_camions":    n,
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


def odd_nodes(H):
    return [n for n, d in H.degree() if d % 2 == 1]


# couplage glouton : dijkstra depuis chaque noeud impair,
# on couple au plus proche disponible - O(n * E log V)
def greedy_matching(H, odds):
    left = set(odds)
    pairs = []
    paths = {}
    while len(left) >= 2:
        u = next(iter(left))
        left.remove(u)
        dists, ps = nx.single_source_dijkstra(H, u, weight="length")
        best, bd = None, float("inf")
        for v in left:
            if dists.get(v, float("inf")) < bd:
                bd, best = dists[v], v
        if best is None:
            continue
        left.remove(best)
        pairs.append((u, best))
        paths[(u, best)] = ps.get(best, [])
    return pairs, paths


def eulerize(H, pairs, paths):
    M = nx.MultiGraph(H)
    for u, v in pairs:
        path = paths.get((u, v), paths.get((v, u), []))
        for i in range(len(path) - 1):
            a, b = path[i], path[i+1]
            l = H[a][b]["length"] if H.has_edge(a, b) else 0
            M.add_edge(a, b, length=l, dup=True)
    return M


def solve(name, G):
    print(f"\n=== {name} ===")
    H = to_undirected(G)

    dist_real = sum(d["length"] for _, _, d in H.edges(data=True)) / 1000
    print(f"  rues: {H.number_of_edges()} aretes, {dist_real:.1f} km")

    odds = odd_nodes(H)
    print(f"  noeuds impairs: {len(odds)}")

    pairs, paths = greedy_matching(H, odds)

    dist_dup = sum(
        nx.shortest_path_length(H, u, v, weight="length")
        for u, v in pairs if nx.has_path(H, u, v)
    ) / 1000

    dist_total = dist_real + dist_dup
    print(f"  doublage: {dist_dup:.1f} km  |  total: {dist_total:.1f} km")

    c = cout(dist_total)
    print(f"  duree: {c['heures']:.1f}h (sup: {c['heures_sup']:.1f}h)  |  cout: {c['cout_total']:.2f}$")

    # circuit eulerien
    M = eulerize(H, pairs, paths)
    circuit = list(nx.eulerian_circuit(M))

    # figure
    pos = {n: (d["x"], d["y"]) for n, d in G.nodes(data=True) if "x" in d}
    fig, ax = plt.subplots(figsize=(12, 12))
    ax.set_facecolor("white")
    ax.set_title(f"{name} — circuit CPP", fontsize=13)
    nx.draw_networkx_edges(H, pos, edge_color="#CCCCCC", width=0.7, ax=ax, arrows=False)
    dups = []
    for u, v in pairs:
        p = paths.get((u, v), paths.get((v, u), []))
        for i in range(len(p)-1):
            dups.append((p[i], p[i+1]))
    if dups:
        nx.draw_networkx_edges(H, pos, edgelist=dups, edge_color="#e05c00",
                               width=1.8, ax=ax, arrows=False, style="dashed")
    odd_vis = [n for n in odds if n in pos]
    nx.draw_networkx_nodes(H, pos, nodelist=odd_vis, node_color="red", node_size=15, ax=ax)
    fig.savefig(os.path.join(FIG_DIR, f"{name}_circuit.png"), dpi=150, bbox_inches="tight")
    plt.close(fig)

    return {
        "secteur": name,
        "dist_reelle_km": dist_real,
        "dist_doublage_km": dist_dup,
        "dist_totale_km": dist_total,
        "noeuds_impairs": len(odds),
        **c,
    }


def main():
    os.makedirs(RES_DIR, exist_ok=True)
    os.makedirs(FIG_DIR, exist_ok=True)

    secteurs = ["Outremont", "Verdun", "Anjou", "Rivière-des-Prairies"]
    results = []

    for name in secteurs:
        p = os.path.join(DATA_DIR, f"{name}.pkl")
        if not os.path.exists(p):
            print(f"[manquant] {name} — lancer step1 d'abord")
            continue
        with open(p, "rb") as f:
            G = pickle.load(f)
        results.append(solve(name, G))

    print("\n" + "="*60)
    print(f"{'Secteur':<28} {'km':>7} {'h':>6} {'cout':>9}")
    print("="*60)
    for r in results:
        print(f"{r['secteur']:<28} {r['dist_totale_km']:>7.1f} {r['heures']:>6.1f} {r['cout_total']:>9.2f}")
    print(f"{'':<28} {''} {''} {sum(r['cout_total'] for r in results):>9.2f}")

    import json
    with open(os.path.join(RES_DIR, "scenario_base.json"), "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
