"""Earth Truth: verify AquaLens science against the real planet.

This package holds the *verification* side of AquaLens's science, all of
it independent of the production scoring code it checks:

- :mod:`scene` — :class:`~app.science.scene.SceneCut`, the raw clipped
  Sentinel-2 windows (integer DNs, grids, STAC metadata) for one area, and
  its on-disk format with a SHA-256 integrity check.
- :mod:`fetch` — concurrent windowed COG reads that build a SceneCut.
- :mod:`golden` — pin, fetch and verify the reference scenes in ``truth/``.
- :mod:`invariants` — physics checks the outputs must satisfy.
- :mod:`earth_truth` — runs the production science on every reference scene
  and reports invariants and regressions.

Nothing here touches the network at test time: reference scenes are stored
in the repository and verified by hash.
"""
