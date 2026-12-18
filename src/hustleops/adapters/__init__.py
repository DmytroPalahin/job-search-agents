"""The adapters: how the package speaks to the world outside it.

A source, a store, a model, a channel: each is reached through a library and an
address, and what is known of them stays here. An adapter may import the domain and
the ports; nothing of the domain or of a port imports an adapter (ADR-0012).
"""
