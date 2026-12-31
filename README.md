# hc-example-plugin-python

An example Python plugin for [homeCore community plugins](https://plugins.homecore.io).
It is released the way a plugin by anyone else is: from its own repo, by the
shared release workflow, and listed by registration.

It adds make-believe lights, each a dimmable light that does nothing outside
homeCore. Install it to see how a Python plugin from a source other than
homeCore's own registry is offered, placed on a Python plugin runtime and
contained there.

- **What is in it:** `hc_example_python/main.py` starts the plugin from the
  config file homeCore hands it; `hc_example_python/lights.py` is the lights
  themselves, with tests in `tests/`. Two lights by default;
  `config/config.example.toml` shows how to name your own.
- **Releasing:** set `version` in `pyproject.toml`, commit, push a tag
  `v<version>`. `.github/workflows/release.yml` builds the packages and the
  manifest.
- **Writing your own:** see
  [Developing plugins](https://homecore.io/docs/plugins/developing-plugins).

Licensed under MIT or Apache-2.0, at your option.
