"""Step 2 check (READ-ONLY): config guard + read access to the real Firestore."""

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from app import config, firebase  # noqa: E402

try:
    cfg = config.load()
except config.ConfigError as e:
    print(f"[STOP] {e}")
    sys.exit(1)

print(f"[OK] project={cfg.project_id} key={cfg.credentials_path}")
firebase.init(cfg)

shop = firebase.shop_settings().get()
print(f"[OK] settings/shop exists={shop.exists} name={(shop.to_dict() or {}).get('name')!r}")

total = with_ingredients = with_temperature = 0
for doc in firebase.products().stream():
    data = doc.to_dict() or {}
    total += 1
    with_ingredients += bool(data.get("ingredients"))
    with_temperature += data.get("temperature") in ("hot", "cold", "both")
print(f"[OK] products: {total} (ingredients: {with_ingredients}, temperature: {with_temperature})")
print("[OK] Read-only check done; nothing was written.")
