"""The ports: what the domain asks of the outside world, without naming who answers.

A port is a `typing.Protocol` (ADR-0012): a source of postings today, a model, a store,
a notifier and a tracker as the pipeline grows. An adapter implements it for one
system, a test gives it a double that answers from a script. A port imports the domain
and nothing else of the package.
"""
