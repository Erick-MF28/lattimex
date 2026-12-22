"""Adaptador para usar la misma red en la clausura y los trayectos del Planner."""
from pathlib import Path

from lattimex.network import RoadNetwork


class MapPreparation(RoadNetwork):
    def __init__(self, graph_path: Path | None = None):
        super().__init__(graph_path or Path(__file__).with_name("G_qro_urban.gpickle"))
