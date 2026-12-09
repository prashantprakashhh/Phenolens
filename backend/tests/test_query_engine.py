from app.query.engine import execute_multimodal_query
from app.storage.repository import PhenoLensRepository


def test_multimodal_query_filters_cohorts_and_phenotypes(tmp_path, monkeypatch):
    from app import config
    monkeypatch.setattr(config.settings, "data_dir", tmp_path)
    repo = PhenoLensRepository()
    repo.bootstrap()

    cells_by_slide = {sid: repo.features[(sid, "cellpose_cyto3")] for sid in repo.slides}
    res = execute_multimodal_query(
        "Show apoptotic cells in Bortezomib with high CASP3",
        list(repo.slides.values()),
        cells_by_slide,
    )
    assert len(res.executed_plan) >= 2
    assert all(s.cohort.compound.startswith("Bortezomib") for s in res.matched_slides)
    assert all(c.phenotype_class == "apoptotic" for c in res.matched_cells)
