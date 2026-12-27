# Third-party materials

The [MIT license](LICENSE) covers OccSift code. Source documents, supplementary files, annotations, third-party code and local environments retain their own terms. Source-specific metadata is stored in the benchmark manifests and audit files. Model responses can include source excerpts.

## External baselines

[arete on CRAN](https://cran.r-project.org/web/packages/arete/index.html) is a GPL-3 package. The comparison used version 0.2 through a separate R process. The local instrumented source, installed library and runner are under `.tools/arete/`. The matching upstream source archive is `references/arete_0.2.tar.gz`. The separate `arete-main.zip` snapshot identifies itself as 0.1 in DESCRIPTION. The package examples in `benchmarks/human_external_v1/` originate from arete. Preserve attribution and distinguish original data from local review decisions.

`references/` also contains third-party LCIMiner and Specifind sources and background publications. They are local references, outside the Python package. Check each source's terms before redistribution.

## Dependencies

`requirements.lock` and `environment.json` record the Python validation environment. The OccSift package does not bundle these dependencies.
