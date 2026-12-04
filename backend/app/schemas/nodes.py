from typing import Any

from pydantic import BaseModel


class NodePort(BaseModel):
    id: str
    label: str


class NodeCatalogItem(BaseModel):
    type: str
    label: str
    description: str
    category: str
    inputs: list[NodePort]
    outputs: list[NodePort]
    config: dict[str, Any]
