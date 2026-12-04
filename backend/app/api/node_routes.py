from fastapi import APIRouter

from app.schemas.nodes import NodeCatalogItem
from app.services.node_catalog import get_node_catalog

router = APIRouter(prefix="/api/nodes", tags=["nodes"])


@router.get("", response_model=list[NodeCatalogItem])
def list_nodes() -> list[NodeCatalogItem]:
    return get_node_catalog()
