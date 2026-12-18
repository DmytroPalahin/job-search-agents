"""The domain: the typed objects of the pipeline and the rules that hold between them.

Nothing here reads a file, asks a network or knows a library of the outside world: a
module of the domain imports the domain and nothing else of the package, so that what
a posting is can be read, and tested, without a source, a store or a model.
"""
