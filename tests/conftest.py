import pandas as pd
import pytest
from spa import generate, cleanse, model
from spa.config import CLEAN


@pytest.fixture(scope="session")
def pipeline():
    """Generate the default dataset once, cleanse it and build an in-memory warehouse."""
    generate.generate(seed=1)
    recon, log = cleanse.run()
    con = model.build(":memory:")
    releases = pd.read_parquet(CLEAN / "releases.parquet")
    return {"recon": recon, "log": log, "con": con, "releases": releases}
