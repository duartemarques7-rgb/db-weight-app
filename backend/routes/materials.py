from fastapi import APIRouter
from ..db import query, table

router = APIRouter(prefix="/api/v1/materials", tags=["materials"])


@router.get("")
def list_materials():
    return query(
        f"""SELECT material_id, material_name, material_type, recyclable,
                   co2_per_gram
            FROM {table('materials')}
            ORDER BY material_type, material_name"""
    )
