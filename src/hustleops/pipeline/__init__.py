"""The steps of the pipeline: what HustleOps does, said in terms of its ports.

A step asks the outside world for nothing by itself: it is given the ports it works
through, a source, a store, later a model, and may import the domain and the ports
only (ADR-0012). The command line builds the adapters and hands them over.
"""
