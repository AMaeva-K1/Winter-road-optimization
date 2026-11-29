import osmnx as ox
import networkx as nx
import matplotlib.pyplot as plt
import os
import pickle

DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "data")
FIG_DIR  = os.path.join(os.path.dirname(__file__), "..", "outputs", "figures")

SECTEURS = {
    "Outremont":            "Outremont, Montréal, Québec, Canada",
    "Verdun":               "Verdun, Montréal, Québec, Canada",
    "Anjou":                "Anjou, Montréal, Québec, Canada",
    "Rivière-des-Prairies": "Rivière-des-Prairies–Pointe-aux-Trembles, Montréal, Québec, Canada",
}


def load_graph(name, query):
    path = os.path.join(DATA_DIR, f"{name}.pkl")
    if os.path.exists(path):
        print(f"  {name}: chargé depuis cache")
        with open(path, "rb") as f:
            return pickle.load(f)

    print(f"  {name}: téléchargement OSM...")
    G = ox.graph_from_place(query, network_type="drive")
    G = ox.add_edge_speeds(G)
    G = ox.add_edge_travel_times(G)
    with open(path, "wb") as f:
        pickle.dump(G, f)
    print(f"  {name}: {G.number_of_nodes()} noeuds, {G.number_of_edges()} arcs")
    return G


def show_stats(name, G):
    km = sum(d.get("length", 0) for _, _, d in G.edges(data=True)) / 1000
    print(f"  {name}: {km:.1f} km de routes, connexe={nx.is_weakly_connected(G)}")


def save_fig(name, G):
    fig, ax = ox.plot_graph(G, figsize=(10, 10), node_size=5,
                            node_color="#336699", edge_color="#AAAAAA",
                            edge_linewidth=0.5, bgcolor="white",
                            show=False, close=True)
    out = os.path.join(FIG_DIR, f"{name}_graph.png")
    fig.savefig(out, dpi=150, bbox_inches="tight")
    plt.close(fig)


def main():
    os.makedirs(DATA_DIR, exist_ok=True)
    os.makedirs(FIG_DIR,  exist_ok=True)

    graphs = {}
    for name, query in SECTEURS.items():
        G = load_graph(name, query)
        show_stats(name, G)
        save_fig(name, G)
        graphs[name] = G

    return graphs


if __name__ == "__main__":
    main()
