from concurrent.futures import ThreadPoolExecutor

from fastapi.testclient import TestClient
from rdflib import Graph

from app.kg.graph import PRESET_SPARQL, kg
from app.main import app
from app.storage.ome_zarr import OMEZarrStore
from app.storage.repository import repo


def test_knowledge_graph_api(tmp_path, monkeypatch):
    monkeypatch.setattr(repo, "store", OMEZarrStore(tmp_path))

    with TestClient(app) as client:
        summary_response = client.get("/api/kg/summary")
        assert summary_response.status_code == 200
        summary = summary_response.json()
        assert summary["triple_count"] > 16
        assert len(summary["presets"]) == len(PRESET_SPARQL)

        for preset in PRESET_SPARQL:
            response = client.post("/api/kg/sparql", json={"query": preset["query"]})
            assert response.status_code == 200
            assert response.json()["row_count"] > 0

        # Concurrent SPARQL queries must not trigger pyparsing/rdflib race conditions
        queries = [preset["query"] for preset in PRESET_SPARQL] * 3
        with ThreadPoolExecutor(max_workers=6) as pool:
            results = list(pool.map(kg.run_sparql, queries))
        assert all(r["row_count"] > 0 for r in results)

        export_response = client.get("/api/kg/export.ttl")
        assert export_response.status_code == 200
        exported_graph = Graph().parse(data=export_response.text, format="turtle")
        assert len(exported_graph) == summary["triple_count"]
