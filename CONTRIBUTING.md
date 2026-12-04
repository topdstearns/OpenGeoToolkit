# Contributing

Open an issue describing a reproducible problem or a concrete use case. Include synthetic or redistributable examples, assumptions and expected behavior. Keep changes focused and add tests. Run `python -m unittest discover -s tests -v`. Do not include confidential information, copyrighted data without permission, credentials or private coordinates. Review and understand any AI-assisted code before submission; disclose material AI assistance. No automated bulk contributions, fabricated usage or engagement metrics.

## Publishing a release wheel

Maintainers can run **Publish release wheel to PyPI** from the default branch with a published release tag. A preview checks the GitHub asset digest and the release's SHA256SUMS, verifies the wheel metadata, and installs the exact file offline. Select **Upload the verified wheel to PyPI** to publish it. Repeating a run with an identical wheel succeeds without uploading it again.

The PyPI trusted publisher uses this repository, the workflow filename `publish-pypi.yml`, and the GitHub environment `pypi`. A PyPI account holder can register a pending publisher before the project's first upload. [PyPI's instructions](https://docs.pypi.org/trusted-publishers/creating-a-project-through-oidc/)
