"""Business manifests: one file per company, and everything rendered from it (docs/business.md).

A business is a company whose coding agents run as a fleet: a control repository on GitHub
holds their settings and workflows, and a lane in the lab runs their jobs. The same facts
used to be typed into several files by hand. A business manifest (schema
`bromigos.business/v1`) holds them once, and `bromigos business` renders the rest.

    manifest       load and check a manifest (manifest.schema.json is its JSON Schema)
    render_github  manifest → the control repository's business.yml, policy.yml, variables
    render_lab     manifest → the lab repository's lane values, Argo CD app, broker entry
    adopt          a live business → a manifest (read-only)
    diff           rendered vs live, one unified diff per file
    cli            bromigos business validate | render | adopt
    yamltext       strict YAML reading, and the writer both readers agree on

This version only reads: nothing here writes to GitHub, the lab repository or a secret store.
"""
