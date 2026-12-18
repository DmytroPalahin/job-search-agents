"""HustleOps: AI agents that run the job hunt like production ops."""

from importlib.metadata import version

# the version of the installed package: pyproject.toml is the only place that writes it
__version__: str = version(distribution_name="hustleops")
