"""LlamaIndex FunctionTools built from Zambo's live tool schemas.

The tools are generated from the server's own ``tools/list`` response,
so the set an agent sees always matches the endpoint: one FunctionTool
per Zambo tool, with a pydantic argument model derived from the tool's
JSON input schema.
"""

from __future__ import annotations

from typing import Any, List, Optional

from llama_index.core.tools import FunctionTool
from pydantic import Field, create_model

from .client import ZamboClient

_JSON_TYPES = {
    "string": str,
    "integer": int,
    "number": float,
    "boolean": bool,
    "array": list,
    "object": dict,
}


def _args_model(tool_name: str, schema: Optional[dict]):
    """Build a pydantic model for one tool's JSON input schema."""
    schema = schema or {}
    properties = schema.get("properties") or {}
    required = set(schema.get("required") or [])
    fields: dict = {}
    for prop, spec in properties.items():
        if prop == "zambo_key":
            continue  # injected by the client, never an agent argument
        spec = spec or {}
        raw_type = spec.get("type")
        nullable = False
        if isinstance(raw_type, list):
            non_null = [t for t in raw_type if t != "null"]
            nullable = len(non_null) != len(raw_type)
            raw_type = non_null[0] if non_null else None
        py_type = _JSON_TYPES.get(raw_type, Any)
        description = spec.get("description", "")
        if prop in required and not nullable:
            fields[prop] = (py_type, Field(description=description))
        else:
            fields[prop] = (
                Optional[py_type],
                Field(default=None, description=description),
            )
    return create_model(f"{tool_name}_args", **fields)


def _make_tool(client: ZamboClient, spec: dict) -> FunctionTool:
    name = spec["name"]
    model = _args_model(name, spec.get("inputSchema"))

    def _run(**kwargs: Any) -> str:
        args = {k: v for k, v in kwargs.items() if v is not None}
        return client.call_tool(name, args)

    _run.__name__ = name
    return FunctionTool.from_defaults(
        fn=_run,
        name=name,
        description=spec.get("description", ""),
        fn_schema=model,
    )


def get_zambo_tools(
    client: Optional[ZamboClient] = None,
    key: Optional[str] = None,
) -> List[FunctionTool]:
    """Return one LlamaIndex FunctionTool per live Zambo tool.

    Pass an existing :class:`ZamboClient` or a trial/pass ``key``
    (defaults to the ``ZAMBO_KEY`` environment variable). Calls made
    without a key return the trial claim path as a normal tool result.
    """
    client = client or ZamboClient(key=key)
    return [_make_tool(client, spec) for spec in client.list_tools()]


class ZamboToolSet:
    """Convenience holder: one client, its generated FunctionTools."""

    def __init__(self, key: Optional[str] = None,
                 client: Optional[ZamboClient] = None) -> None:
        self.client = client or ZamboClient(key=key)
        self.tools = [_make_tool(self.client, spec)
                      for spec in self.client.list_tools()]

    def to_tool_list(self) -> List[FunctionTool]:
        return list(self.tools)

    def call(self, tool_name: str, **arguments: Any) -> str:
        return self.client.call_tool(tool_name, arguments)
