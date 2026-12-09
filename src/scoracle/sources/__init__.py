"""Adapters: each external data source gets one module that writes into our own tables.

The models only read our tables, so switching or adding a source never touches model code.
"""
