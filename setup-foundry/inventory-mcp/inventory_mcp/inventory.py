import json
import os
from pathlib import Path
from typing import Literal

from pydantic import BaseModel


def _default_data_dir() -> Path:
    if configured := os.environ.get("INVENTORY_DATA_DIR"):
        return Path(configured)
    # setup-foundry/inventory-mcp/inventory_mcp -> repository root
    root = Path(__file__).resolve().parents[3]
    return root / "data" / "synthetic" / "records" / "inventory"


Category = Literal[
    "clothing",
    "footwear",
    "bags",
    "accessories",
    "underwear",
    "swimwear",
    "beauty",
    "fragrance",
]


class Variant(BaseModel):
    variant_id: str
    sku: str
    attributes: dict[str, str | int]
    list_price_cents: int
    price_cents: int


class Image(BaseModel):
    path: str
    variant_id: str
    alt_text: str


class Product(BaseModel):
    product_id: str
    name: str
    category: Category
    subcategory: str
    description: str
    unit_of_measure: str
    protection: list[str]
    supplied_components: list[str]
    material_composition: dict | None = None
    care_instructions: str | None = None
    net_content: dict | None = None
    variants: list[Variant]
    image: Image


class Location(BaseModel):
    location_id: str
    name: str
    type: str
    state: str


class StockBalance(BaseModel):
    variant_id: str
    location_id: str
    assortment_status: Literal["carried", "not_carried"]
    on_hand: int
    reserved: int
    non_sellable: int


class ProductSummary(BaseModel):
    product_id: str
    name: str
    category: Category
    price_cents: int
    image_url: str


class ProductDetails(BaseModel):
    product_id: str
    name: str
    category: Category
    subcategory: str
    description: str
    unit_of_measure: str
    protection: list[str]
    supplied_components: list[str]
    material_composition: dict | None
    care_instructions: str | None
    net_content: dict | None
    variants: list[Variant]
    image_url: str
    alt_text: str
    image_variant_id: str


class ProductResult(BaseModel):
    product_id: str
    status: Literal["found", "not_found"]
    product: ProductDetails | None = None


class LocationStock(BaseModel):
    location_id: str
    location_name: str
    quantity_available: int
    status: Literal["in_stock", "out_of_stock", "not_carried"]


class StockResult(BaseModel):
    sku: str
    status: Literal["found", "unknown_sku"]
    product_id: str | None = None
    product_name: str | None = None
    locations: list[LocationStock] = []


def _read(data_dir: Path, name: str) -> list[dict]:
    return json.loads((data_dir / name).read_text(encoding="utf-8"))


class Inventory:
    """Read-only Street Archive catalog, locations, and stock balances."""

    def __init__(self, data_dir: Path | None = None) -> None:
        self.data_dir = data_dir or _default_data_dir()
        self.products = [Product(**p) for p in _read(self.data_dir, "products.json")]
        self.locations = [
            Location(**loc) for loc in _read(self.data_dir, "locations.json")
        ]
        stock = [StockBalance(**s) for s in _read(self.data_dir, "stock.json")]

        self._products_by_id = {p.product_id: p for p in self.products}
        self._variants_by_sku = {
            v.sku.casefold(): (p, v) for p in self.products for v in p.variants
        }
        self._locations_by_id = {loc.location_id: loc for loc in self.locations}
        self._stock = {(s.variant_id, s.location_id): s for s in stock}

    def image_path(self, product_id: str) -> Path | None:
        product = self._products_by_id.get(product_id)
        if product is None:
            return None
        path = self.data_dir / product.image.path
        return path if path.is_file() else None

    def search_products(
        self, query: str, category: Category | None, limit: int, base_url: str
    ) -> list[ProductSummary]:
        terms = query.casefold().split()

        def searchable(p: Product) -> str:
            colors = (v.attributes.get("color", "") for v in p.variants)
            skus = (v.sku for v in p.variants)
            return " ".join(
                [p.name, p.subcategory.replace("_", "-"), *skus, *map(str, colors)]
            ).casefold()

        # Every word must appear, so "cotton tee" finds "Archive Cotton Crew Tee".
        matches = [
            p
            for p in self.products
            if (category is None or p.category == category)
            and all(term in searchable(p) for term in terms)
        ]
        return [
            ProductSummary(
                product_id=p.product_id,
                name=p.name,
                category=p.category,
                price_cents=min(v.price_cents for v in p.variants),
                image_url=_image_url(base_url, p.product_id),
            )
            for p in matches[:limit]
        ]

    def get_product(self, product_id: str, base_url: str) -> ProductResult:
        p = self._products_by_id.get(product_id)
        if p is None:
            return ProductResult(product_id=product_id, status="not_found")
        return ProductResult(
            product_id=product_id,
            status="found",
            product=ProductDetails(
                **p.model_dump(exclude={"image"}),
                image_url=_image_url(base_url, p.product_id),
                alt_text=p.image.alt_text,
                image_variant_id=p.image.variant_id,
            ),
        )

    def get_stock(self, sku: str, location_id: str | None) -> StockResult:
        if location_id is not None and location_id not in self._locations_by_id:
            raise ValueError(f"Unknown location_id: {location_id}")
        found = self._variants_by_sku.get(sku.casefold())
        if found is None:
            return StockResult(sku=sku, status="unknown_sku")
        product, variant = found
        locations = (
            [self._locations_by_id[location_id]] if location_id else self.locations
        )
        rows = []
        for loc in locations:
            balance = self._stock[(variant.variant_id, loc.location_id)]
            available = balance.on_hand - balance.reserved - balance.non_sellable
            if balance.assortment_status == "not_carried":
                status = "not_carried"
            elif available > 0:
                status = "in_stock"
            else:
                status = "out_of_stock"
            rows.append(
                LocationStock(
                    location_id=loc.location_id,
                    location_name=loc.name,
                    quantity_available=available,
                    status=status,
                )
            )
        return StockResult(
            sku=variant.sku,
            status="found",
            product_id=product.product_id,
            product_name=product.name,
            locations=rows,
        )


def _image_url(base_url: str, product_id: str) -> str:
    return f"{base_url.rstrip('/')}/images/{product_id}.webp"
