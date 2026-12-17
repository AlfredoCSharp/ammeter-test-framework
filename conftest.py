# Loads the project's pytest plugin (fixtures: ammeter_run, ammeter_client, ammeter_name, ...) for
# every test in this checkout, including examples/. It is loaded here rather than with `-p` in
# pytest.ini because a root conftest is imported after pytest-cov starts measuring, so coverage
# sees the whole package. Installed copies load the same plugin through the pytest11 entry point;
# pytest then skips this line, because the plugin is already registered under the same name.
pytest_plugins = ["ammeter_framework.pytest_plugin"]
